# MICROLOGIS Stock Manager — version bureau (Windows)

Un seul programme : serveur Django, base SQLite et interface dans une fenêtre.
Pas de Docker, pas de navigateur, pas de connexion Internet.

## Construire l'installateur

GitHub > onglet **Actions** > **Application Windows** > **Run workflow** (numéro de version).
Le fichier `MicrologisStock-Setup-<version>.exe` est à télécharger en bas de la page de l'exécution
(rubrique *Artifacts*). L'exécution lance aussi les tests et un auto-test de l'exécutable
(vente, facture PDF, export Excel, sauvegarde) : si l'un échoue, aucun installateur n'est produit.

Essai local sans fenêtre : `python desktop/micrologis_desktop.py --selftest`
(dossier de données temporaire) ou `--server --data-dir <dossier>` puis http://127.0.0.1:8765.

## Chez le client

1. Lancer `MicrologisStock-Setup-<version>.exe`, puis l'icône **MICROLOGIS Stock Manager**.
2. Première connexion : `admin` / `micrologis2026` (à changer aussitôt).
3. Reprendre ses anciennes données : **Paramètres > Sauvegarde > Restaurer une sauvegarde**,
   choisir son fichier `db.sqlite3`. Le fichier est vérifié, mis à niveau si besoin ; la base
   actuelle est sauvegardée juste avant. Se reconnecter ensuite avec ses anciens comptes.

Données : `%LOCALAPPDATA%\MicrologisStock` (base, sauvegardes automatiques quotidiennes — les 20
dernières —, factures, journal `logs\app.log`). Une mise à jour ou une désinstallation n'y touche pas.
Prérequis : Windows 10 ou 11 64 bits (le composant Edge WebView2 y est déjà installé).
