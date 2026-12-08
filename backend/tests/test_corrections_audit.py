"""
Tests de non-régression — corrections de l'audit du 8 décembre 2026.
Chaque test reproduit une anomalie constatée avant correction.
"""
import os
import sqlite3
import tempfile
import time
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework import status

from .base import BaseTestCase
from .factories import make_product, make_store, make_category

User = get_user_model()


def _sale(client, lines, amount_paid=0):
    return client.post('/api/sales/sales/create/', {
        'items': [{'product_id': p.id, 'quantity': q, 'unit_price': 1000} for p, q in lines],
        'payment_method': 'cash', 'amount_paid': amount_paid,
    }, format='json')


class StockIntegrityTest(BaseTestCase):

    def test_vente_deux_lignes_du_meme_produit_ne_depasse_pas_le_stock(self):
        p = make_product(stock_quantity=5)
        r = _sale(self.admin_client, [(p, 4), (p, 4)], 8000)
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertStockEquals(p, 5)

    def test_vente_deux_lignes_du_meme_produit_dans_le_stock_passe(self):
        p = make_product(stock_quantity=5)
        r = _sale(self.admin_client, [(p, 2), (p, 3)], 5000)
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertStockEquals(p, 0)

    def test_suppression_reappro_avec_lignes_du_meme_produit(self):
        p = make_product(stock_quantity=0)
        r = self.admin_client.post('/api/sales/restocks/create/', {'items': [
            {'product_id': p.id, 'quantity': 3}, {'product_id': p.id, 'quantity': 2},
        ]}, format='json')
        self.assertStockEquals(p, 5)
        r = self.admin_client.delete(f"/api/sales/restocks/{r.data['id']}/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertStockEquals(p, 0)

    def test_modification_reappro_avec_lignes_du_meme_produit(self):
        p = make_product(stock_quantity=0)
        r = self.admin_client.post('/api/sales/restocks/create/', {'items': [
            {'product_id': p.id, 'quantity': 3}, {'product_id': p.id, 'quantity': 2},
        ]}, format='json')
        r = self.admin_client.put(f"/api/sales/restocks/{r.data['id']}/", {'items': [
            {'product_id': p.id, 'quantity': 1},
        ]}, format='json')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertStockEquals(p, 1)

    def test_stock_negatif_refuse_dans_le_formulaire_produit(self):
        p = make_product(stock_quantity=5)
        r = self.admin_client.patch(f'/api/catalog/products/{p.id}/', {'stock_quantity': -7}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertStockEquals(p, 5)

    def test_prix_ou_montant_negatif_refuse(self):
        p = make_product(stock_quantity=5)
        r = self.admin_client.post('/api/sales/sales/create/', {
            'items': [{'product_id': p.id, 'quantity': 1, 'unit_price': -1000}],
            'payment_method': 'cash', 'amount_paid': 0,
        }, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertStockEquals(p, 5)

    def test_produit_vendu_non_supprimable_et_vente_annulable(self):
        p = make_product(stock_quantity=5)
        sale = _sale(self.admin_client, [(p, 1)], 1000).data
        r = self.admin_client.delete(f'/api/catalog/products/{p.id}/')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        r = self.admin_client.post(f"/api/sales/sales/{sale['id']}/cancel/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertStockEquals(p, 5)

    def test_annulation_vente_dont_le_produit_a_disparu(self):
        """Anciennes données : ligne de vente sans produit -> pas d'erreur 500."""
        from apps.sales.models import SaleItem
        p = make_product(stock_quantity=5)
        sale = _sale(self.admin_client, [(p, 1)], 1000).data
        SaleItem.objects.filter(sale_id=sale['id']).update(product=None)
        r = self.admin_client.post(f"/api/sales/sales/{sale['id']}/cancel/")
        self.assertEqual(r.status_code, status.HTTP_200_OK)


class QuotationConvertTest(BaseTestCase):

    def _quotation(self, product, quantities):
        from apps.sales.models import Quotation, QuotationItem
        q = Quotation.objects.create(total_amount=0, created_by=self.admin)
        for qty in quantities:
            QuotationItem.objects.create(quotation=q, product=product, quantity=qty,
                                         unit_price=1000, subtotal=1000 * qty)
        return q

    def test_montant_invalide_refuse_sans_erreur_500(self):
        p = make_product(stock_quantity=5)
        q = self._quotation(p, [1])
        r = self.admin_client.post(f'/api/sales/quotations/{q.id}/convert/', {'amount_paid': 'abc'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertStockEquals(p, 5)

    def test_moyen_de_paiement_inconnu_refuse(self):
        p = make_product(stock_quantity=5)
        q = self._quotation(p, [1])
        r = self.admin_client.post(f'/api/sales/quotations/{q.id}/convert/', {'payment_method': 'n_importe'}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_lignes_du_meme_produit_ne_depassent_pas_le_stock(self):
        p = make_product(stock_quantity=5)
        q = self._quotation(p, [4, 4])
        r = self.admin_client.post(f'/api/sales/quotations/{q.id}/convert/', {}, format='json')
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertStockEquals(p, 5)


class AdminRoleTest(BaseTestCase):
    """Un administrateur créé depuis l'application (rôle admin, sans is_staff)."""

    def setUp(self):
        super().setUp()
        self.admin_client.post('/api/auth/users/', {
            'username': 'chef', 'password': 'secret12', 'role': 'admin'}, format='json')
        self.chef = User.objects.get(username='chef')
        self.chef_client = self.get_auth_client(self.chef)

    def test_admin_par_role_a_tous_les_droits_admin(self):
        self.assertFalse(self.chef.is_staff)
        p = make_product(stock_quantity=0)
        r = self.chef_client.post('/api/sales/restocks/create/',
                                  {'items': [{'product_id': p.id, 'quantity': 1}]}, format='json')
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.chef_client.get('/api/auth/users/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.chef_client.get('/api/auth/activity/').status_code, status.HTTP_200_OK)

    def test_employe_toujours_refuse(self):
        self.assertEqual(self.employee_client.get('/api/auth/users/').status_code, status.HTTP_403_FORBIDDEN)


class MiscFixesTest(BaseTestCase):

    def test_journal_activite_filtrable(self):
        r = self.admin_client.get('/api/auth/activity/?action=login&search=x')
        self.assertEqual(r.status_code, status.HTTP_200_OK)

    def test_boutique_jamais_supprimee(self):
        s = make_store()
        make_category(store=s)
        r = self.admin_client.delete(f'/api/stores/{s.id}/')
        self.assertEqual(r.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertTrue(s.categories.exists())

    def test_une_seule_alerte_ouverte_par_produit(self):
        from apps.stock.models import StockAlert
        p = make_product(stock_quantity=10, low_stock_threshold=5)
        for qty in (-6, -3, -1):   # 4 (faible) -> 1 (critique) -> 0 (rupture)
            self.admin_client.post('/api/stock/adjust/', {
                'product_id': p.id, 'quantity': qty, 'movement_type': 'loss'}, format='json')
        open_alerts = StockAlert.objects.filter(product=p, is_resolved=False)
        self.assertEqual(list(open_alerts.values_list('alert_level', flat=True)), ['out'])


class EmployeeDashboardTest(BaseTestCase):

    def test_employe_ne_voit_pas_le_chiffre_d_affaires(self):
        p = make_product(stock_quantity=10)
        _sale(self.admin_client, [(p, 2)], 2000)     # vente d'un autre
        _sale(self.employee_client, [(p, 1)], 1000)  # sa propre vente
        r = self.employee_client.get('/api/reports/dashboard/')
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        for key in ('today', 'week', 'month', 'year'):
            self.assertNotIn(key, r.data)
        self.assertEqual(r.data['my_week']['count'], 1)
        self.assertIn('stock', r.data)

    def test_employe_voit_ses_ventes_de_la_semaine(self):
        p = make_product(stock_quantity=10)
        _sale(self.admin_client, [(p, 1)], 1000)
        mine = _sale(self.employee_client, [(p, 1)], 1000).data
        r = self.employee_client.get('/api/reports/dashboard/recent-sales/')
        self.assertEqual([s['id'] for s in r.data], [mine['id']])

    def test_admin_voit_toujours_le_chiffre_d_affaires(self):
        r = self.admin_client.get('/api/reports/dashboard/')
        self.assertIn('today', r.data)
        self.assertIn('revenue', r.data['month'])


class BackupRetentionTest(BaseTestCase):

    def test_la_nouvelle_sauvegarde_est_conservee_meme_avec_20_anciennes(self):
        """Avant : la copie gardait la date de la base et était effacée aussitôt."""
        from apps.settings_app.backup import create_backup
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            db = tmp / 'db.sqlite3'
            conn = sqlite3.connect(str(db)); conn.execute('CREATE TABLE t (x)'); conn.commit(); conn.close()
            old = time.time() - 30 * 86400
            os.utime(db, (old, old))                      # base modifiée il y a 30 jours
            backup_dir = tmp / 'backup'
            backup_dir.mkdir()
            for i in range(20):                          # 20 sauvegardes plus récentes que la base
                f = backup_dir / f'auto_ancienne_{i:02d}.sqlite3'
                f.write_bytes(b'x')
                os.utime(f, (old + 86400 * (i + 1),) * 2)
            with override_settings(DB_PATH=db, BACKUP_DIR=backup_dir):
                dest = create_backup('auto')
            self.assertTrue(dest.exists())
            self.assertEqual(len(list(backup_dir.glob('*.sqlite3'))), 20)
            self.assertFalse((backup_dir / 'auto_ancienne_00.sqlite3').exists())


class ProductCreationAlertTest(BaseTestCase):

    def test_produit_cree_avec_stock_bas_cree_une_alerte(self):
        """Avant : l'alerte n'apparaissait qu'au premier mouvement suivant."""
        from apps.stock.models import StockAlert
        cat = make_category()
        r = self.admin_client.post('/api/catalog/products/', {
            'name': 'Presque épuisé', 'store': cat.store_id, 'category': cat.pk,
            'selling_price': '5000', 'stock_quantity': 0, 'condition': 'new',
        }, format='json')
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        alerts = StockAlert.objects.filter(product_id=r.data['id'], is_resolved=False)
        self.assertEqual(alerts.count(), 1)


class DesktopRoutesTest(BaseTestCase):

    def test_health_repond_sans_authentification(self):
        from rest_framework.test import APIClient
        r = APIClient().get('/api/health/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {'app': 'micrologis', 'status': 'ok'})


class RestoreUpgradeTest(BaseTestCase):

    @staticmethod
    def _make_db(path, marker):
        conn = sqlite3.connect(str(path))
        for table in ('django_migrations', 'auth_app_user', 'catalog_product', 'sales_sale'):
            conn.execute(f'CREATE TABLE {table} (id INTEGER PRIMARY KEY, note TEXT)')
        conn.execute("INSERT INTO sales_sale (note) VALUES (?)", (marker,))
        conn.commit(); conn.close()

    @staticmethod
    def _marker(path):
        conn = sqlite3.connect(str(path))
        try:
            return conn.execute('SELECT note FROM sales_sale').fetchone()[0]
        finally:
            conn.close()

    def _restore(self, tmp, upload):
        from django.core.files.uploadedfile import SimpleUploadedFile
        return self.admin_client.post('/api/settings/backup/restore/', {
            'database': SimpleUploadedFile('b.sqlite3', upload.read_bytes()),
        }, format='multipart')

    def test_mise_a_niveau_impossible_remet_la_base_d_avant(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            live, upload = tmp / 'db.sqlite3', tmp / 'up.sqlite3'
            self._make_db(live, 'ANCIENNE'); self._make_db(upload, 'NOUVELLE')
            with override_settings(DB_PATH=live, BACKUP_DIR=tmp / 'backup'), \
                    mock.patch('apps.settings_app.backup.call_command',
                               side_effect=RuntimeError('migration impossible')):
                r = self._restore(tmp, upload)
            self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn('conservée', r.data['error'])
            self.assertEqual(self._marker(live), 'ANCIENNE')

    def test_restauration_lance_migrate_et_vide_le_cache(self):
        from unittest import mock
        from django.core.cache import cache
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            live, upload = tmp / 'db.sqlite3', tmp / 'up.sqlite3'
            self._make_db(live, 'ANCIENNE'); self._make_db(upload, 'NOUVELLE')
            cache.set('cle_de_test', 'valeur')
            with override_settings(DB_PATH=live, BACKUP_DIR=tmp / 'backup'), \
                    mock.patch('apps.settings_app.backup.call_command') as migrate:
                r = self._restore(tmp, upload)
            self.assertEqual(r.status_code, status.HTTP_200_OK)
            migrate.assert_called_once_with('migrate', interactive=False, verbosity=0)
            self.assertIsNone(cache.get('cle_de_test'))
            self.assertEqual(self._marker(live), 'NOUVELLE')
