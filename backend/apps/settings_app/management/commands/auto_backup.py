"""
Commande : python manage.py auto_backup
Copie cohérente de la base dans /backup/ (API SQLite), garde les 20 dernières.
"""
from django.core.management.base import BaseCommand

from apps.settings_app.backup import create_backup


class Command(BaseCommand):
    help = 'Sauvegarde automatique de la base de données SQLite'

    def handle(self, *args, **options):
        try:
            dest = create_backup('auto')
        except FileNotFoundError as e:
            self.stderr.write(str(e))
            return
        self.stdout.write(self.style.SUCCESS(f'Sauvegarde créée : {dest.name}'))
