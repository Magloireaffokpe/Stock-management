"""Sauvegarde et restauration sûres de la base SQLite.

On n'utilise pas shutil.copy2 :
- copier le fichier pendant qu'une écriture est en cours peut donner une copie
  incomplète. L'API « backup » de SQLite produit toujours une copie cohérente ;
- copy2 recopie la date de modification de la base : une sauvegarde neuve
  paraissait alors ancienne et était effacée aussitôt par le nettoyage.
"""
import sqlite3
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.db import connections

MAX_BACKUPS = 20
SQLITE_HEADER = b"SQLite format 3\x00"
# Tables qui prouvent qu'un fichier est bien une base de cette application
REQUIRED_TABLES = {"django_migrations", "auth_app_user", "catalog_product", "sales_sale"}


def sqlite_copy(src_path, dest_path):
    """Copie cohérente d'une base SQLite vers dest_path (écrasé s'il existe)."""
    src = sqlite3.connect(str(src_path))
    dest = sqlite3.connect(str(dest_path))
    try:
        with dest:
            src.backup(dest)
    finally:
        dest.close()
        src.close()


def create_backup(prefix):
    """Sauvegarde la base courante dans BACKUP_DIR, puis garde les 20 dernières."""
    db_path = Path(settings.DB_PATH)
    if not db_path.exists():
        raise FileNotFoundError(f"{db_path} introuvable")
    backup_dir = Path(settings.BACKUP_DIR)
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = backup_dir / f"{prefix}_{timestamp}.sqlite3"
    sqlite_copy(db_path, dest)
    prune_backups(backup_dir)
    return dest


def list_backups(backup_dir=None):
    """Sauvegardes, de la plus récente à la plus ancienne (date de création réelle)."""
    backup_dir = Path(backup_dir or settings.BACKUP_DIR)
    if not backup_dir.exists():
        return []
    return sorted(backup_dir.glob("*.sqlite3"), key=lambda f: f.stat().st_mtime, reverse=True)


def prune_backups(backup_dir=None, keep=MAX_BACKUPS):
    for old in list_backups(backup_dir)[keep:]:
        old.unlink(missing_ok=True)


def validate_database_file(path):
    """Vérifie qu'un fichier est une base SQLite saine de cette application.

    Renvoie None si tout va bien, sinon un message d'erreur en français.
    """
    path = Path(path)
    with open(path, "rb") as f:
        if f.read(16) != SQLITE_HEADER:
            return "Ce fichier n'est pas une base de données SQLite."
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                return "La base de données est endommagée (contrôle d'intégrité échoué)."
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            conn.close()
    except sqlite3.DatabaseError as e:
        return f"Base de données illisible : {e}"
    missing = REQUIRED_TABLES - tables
    if missing:
        return "Ce fichier n'est pas une sauvegarde de cette application (tables manquantes : " \
               + ", ".join(sorted(missing)) + ")."
    return None


def restore_from(path):
    """Remplace le contenu de la base courante par celui de `path` (déjà validé).

    Une sauvegarde « pre_restore » est faite d'abord. La copie passe par l'API
    SQLite : la base en service reste un fichier valide, sans redémarrage.
    """
    pre = create_backup("pre_restore")
    connections.close_all()
    sqlite_copy(path, settings.DB_PATH)
    try:
        # Une sauvegarde d'une version plus ancienne du logiciel est mise au
        # niveau de la version installée (tables et colonnes ajoutées depuis).
        call_command("migrate", interactive=False, verbosity=0)
        # Paramètres du magasin gardés en mémoire : relire ceux de la base restaurée
        from django.core.cache import cache
        cache.clear()
    except Exception:
        # Mise à niveau impossible : on remet la base d'avant, intacte.
        connections.close_all()
        sqlite_copy(pre, settings.DB_PATH)
        raise
    return pre
