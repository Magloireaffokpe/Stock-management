"""
MICROLOGIS Stock Manager — lanceur du logiciel de bureau (Windows).

Un seul programme fait tout :
  1. prépare le dossier de données de l'utilisateur
     (%LOCALAPPDATA%\\MicrologisStock : base, images, factures, sauvegardes) ;
  2. met la base à niveau (migrations) et crée le compte admin au 1er lancement ;
  3. démarre le serveur (API + WebSocket + interface) sur 127.0.0.1 seulement ;
  4. ouvre la fenêtre de l'application ; la fermer arrête tout.

Options (pour les tests) :
  --server            serveur seul, sans fenêtre (Ctrl+C pour arrêter)
  --selftest          démarre, vérifie les fonctions clés, s'arrête (code 0 = OK)
  --data-dir CHEMIN   autre dossier de données
  --port N            autre port
"""
import argparse
import base64
import os
import socket
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path

APP_NAME = "MICROLOGIS Stock Manager"
APP_ID = "MicrologisStock"
DEFAULT_PORT = 8765          # fixe : la session (connexion) est gardée d'un lancement à l'autre
FROZEN = getattr(sys, "frozen", False)


# ── Emplacements ────────────────────────────────────────────────────────────

def bundle_dir():
    """Dossier des fichiers du programme (backend, interface compilée…)."""
    if FROZEN:
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def backend_dir():
    # Exécutable : le code Django est copié tel quel à la racine du paquet
    # (config/, apps/, templates/, staticfiles/), voir micrologis.spec.
    return bundle_dir() if FROZEN else bundle_dir() / "backend"


def frontend_dir():
    return bundle_dir() / ("frontend_dist" if FROZEN else "frontend/dist")


def default_data_dir():
    if os.name == "nt":
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        root = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return root / APP_ID


# ── Journal ─────────────────────────────────────────────────────────────────

def setup_logging(data_dir):
    """Un exe sans console n'a pas de sortie : tout va dans logs/app.log."""
    log_dir = data_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "app.log"
    if log_file.exists() and log_file.stat().st_size > 5_000_000:
        log_file.replace(log_dir / "app.old.log")
    stream = open(log_file, "a", encoding="utf-8", buffering=1)
    if FROZEN or sys.stdout is None:
        sys.stdout = stream
        sys.stderr = stream
    print(f"\n===== {APP_NAME} — démarrage {time.strftime('%Y-%m-%d %H:%M:%S')} =====")
    return log_file


def show_error(message):
    print("ERREUR :", message)
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, APP_NAME, 0x10)


# ── Une seule instance ──────────────────────────────────────────────────────

_lock_handle = None


def acquire_single_instance(data_dir):
    """Empêche d'ouvrir deux fois le logiciel sur la même base."""
    global _lock_handle
    lock_path = data_dir / "app.lock"
    _lock_handle = open(lock_path, "a+")
    try:
        if os.name == "nt":
            import msvcrt
            _lock_handle.seek(0)
            msvcrt.locking(_lock_handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(_lock_handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def instance_file(data_dir):
    return data_dir / "instance.json"


def write_instance_info(data_dir, port):
    import json
    instance_file(data_dir).write_text(json.dumps({"pid": os.getpid(), "port": port}))


def resolve_existing_instance(data_dir):
    """Le verrou est pris. Renvoie True si on a pu le récupérer.

    - si l'autre instance répond, elle est vraiment ouverte : on la laisse ;
    - si elle ne répond pas (logiciel figé, fermeture ratée), on l'arrête,
      sinon le client ne pourrait plus rouvrir le logiciel sans redémarrer.
    """
    import json
    import signal
    try:
        info = json.loads(instance_file(data_dir).read_text())
    except (OSError, ValueError):
        info = {}
    port, pid = info.get("port"), info.get("pid")
    if port and wait_until_ready(f"http://127.0.0.1:{port}", timeout=5):
        return False
    if pid and pid != os.getpid():
        print(f"Instance précédente (pid {pid}) sans réponse : arrêt.")
        try:
            os.kill(pid, signal.SIGTERM)       # Windows : TerminateProcess (arrêt forcé)
            if os.name != "nt":
                time.sleep(3)
                os.kill(pid, signal.SIGKILL)   # processus figé qui ignore SIGTERM
        except OSError:
            pass                               # déjà arrêté
    for _ in range(20):
        time.sleep(0.5)
        if acquire_single_instance(data_dir):
            return True
    return False


# ── Django ──────────────────────────────────────────────────────────────────

def configure_django(data_dir):
    os.environ["MICROLOGIS_DESKTOP"] = "1"
    os.environ["MICROLOGIS_DATA_DIR"] = str(data_dir)
    os.environ["MICROLOGIS_FRONTEND_DIR"] = str(frontend_dir())
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    if os.name == "nt" and FROZEN:
        # Bibliothèques GTK/Pango embarquées, nécessaires aux factures PDF
        gtk = bundle_dir() / "gtk"
        if gtk.is_dir():
            os.environ["WEASYPRINT_DLL_DIRECTORIES"] = str(gtk)
            os.add_dll_directory(str(gtk))
            # Configuration fontconfig embarquée : elle pointe vers C:\\Windows\\Fonts
            fonts_conf = gtk / "etc" / "fonts"
            if fonts_conf.is_dir():
                os.environ.setdefault("FONTCONFIG_PATH", str(fonts_conf))
                os.environ.setdefault("FONTCONFIG_FILE", str(fonts_conf / "fonts.conf"))
    sys.path.insert(0, str(backend_dir()))
    import django
    django.setup()


def prepare_database():
    """Met la base à niveau et crée le compte admin s'il n'y a aucun compte."""
    from django.core.management import call_command
    call_command("migrate", interactive=False, verbosity=1)
    from django.contrib.auth import get_user_model
    User = get_user_model()
    if not User.objects.exists():
        call_command("setup_admin")
    from apps.settings_app.models import StoreSettings
    StoreSettings.get()


# ── Serveur ─────────────────────────────────────────────────────────────────

def port_is_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if os.name != "nt":
            # Comme uvicorn : un port qui ne garde que des connexions en fin de
            # vie (TIME_WAIT) est réutilisable. Sous Windows, cette option
            # permettrait au contraire de voler un port réellement occupé.
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def choose_port(preferred):
    # Le port habituel garde la connexion de l'utilisateur (même adresse) :
    # on attend un peu qu'il se libère (instance précédente qui se ferme).
    for _ in range(10):
        if port_is_free(preferred):
            return preferred
        time.sleep(0.5)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class ServerThread(threading.Thread):
    """Serveur ASGI (uvicorn) : API, WebSocket et interface, en local seulement."""

    def __init__(self, port):
        super().__init__(daemon=True)
        import uvicorn
        from config.asgi import application
        config = uvicorn.Config(
            application, host="127.0.0.1", port=port,
            log_level="warning", lifespan="off", ws="websockets-sansio",
        )
        self.server = uvicorn.Server(config)
        self.port = port

    def run(self):
        self.server.run()

    def stop(self):
        self.server.should_exit = True
        self.join(timeout=10)


def wait_until_ready(url, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url + "/api/health/", timeout=2) as r:
                if r.status == 200:
                    return True
        except OSError:
            time.sleep(0.2)
    return False


# ── Fonctions appelées par la page (téléchargements) ───────────────────────

class DesktopApi:
    """Exposé à la page sous window.pywebview.api."""

    def __init__(self, data_dir):
        self.data_dir = data_dir
        self.window = None

    def save_file(self, filename, b64):
        """Fenêtre « Enregistrer sous » ; renvoie le chemin choisi ou None."""
        import webview
        name = Path(filename).name
        result = self.window.create_file_dialog(
            webview.FileDialog.SAVE,
            directory=str(Path.home() / "Documents"),
            save_filename=name,
        )
        if not result:
            return None
        target = Path(result if isinstance(result, str) else result[0])
        target.write_bytes(base64.b64decode(b64))
        return str(target)

    def open_file(self, filename, b64):
        """Enregistre le fichier (ex. facture) puis l'ouvre avec le logiciel par défaut."""
        target_dir = self.data_dir / "factures_ouvertes"
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / Path(filename).name
        target.write_bytes(base64.b64decode(b64))
        if os.name == "nt":
            os.startfile(str(target))
        else:
            import subprocess
            subprocess.Popen(["xdg-open", str(target)])
        return str(target)


# ── Auto-test (intégration continue) ───────────────────────────────────────

def pdf_has_fonts(pdf):
    """Vrai si le PDF embarque au moins une police (objets compressés compris)."""
    import re
    import zlib
    parts = [pdf]
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", pdf, re.S):
        try:
            parts.append(zlib.decompress(m.group(1)))
        except zlib.error:
            pass
    return any(b"/FontFile" in p for p in parts)


def selftest(base_url):
    """Parcourt les fonctions clés sur une base neuve ; lève une erreur si l'une échoue."""
    import json

    def call(method, path, token=None, data=None, raw=False):
        req = urllib.request.Request(base_url + path, method=method)
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        body = None
        if data is not None:
            body = json.dumps(data).encode()
            req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, body, timeout=60) as r:
            content = r.read()
            return content if raw else json.loads(content or b"null")

    index = call("GET", "/", raw=True)
    assert b'<div id="root">' in index, "interface introuvable"
    assert b'<div id="root">' in call("GET", "/catalog", raw=True), "routage de l'interface"
    token = call("POST", "/api/auth/login/", data={"username": "admin", "password": "micrologis2026"})["access"]
    tag = time.strftime("%Y%m%d-%H%M%S")
    store = call("POST", "/api/stores/", token, {"name": f"Boutique test {tag}"})
    cat = call("POST", "/api/catalog/categories/", token, {"name": f"Test {tag}", "store": store["id"]})
    prod = call("POST", "/api/catalog/products/", token, {
        "name": "Produit test", "store": store["id"], "category": cat["id"],
        "selling_price": 1000, "stock_quantity": 5})
    sale = call("POST", "/api/sales/sales/create/", token, {
        "items": [{"product_id": prod["id"], "quantity": 2, "unit_price": 1000}],
        "payment_method": "cash", "amount_paid": 2000})
    pdf = call("GET", f"/api/reports/invoice/{sale['id']}/pdf/", token, raw=True)
    assert pdf.startswith(b"%PDF"), "facture PDF"
    # Sans polices trouvées (Pango/fontconfig mal embarqués), le PDF n'aurait aucun texte
    assert pdf_has_fonts(pdf), "facture PDF sans police (texte absent)"
    xlsx = call("GET", "/api/reports/export/sales/", token, raw=True)
    assert xlsx.startswith(b"PK"), "export Excel"
    call("POST", "/api/settings/backup/manual/", token)
    print("SELFTEST OK")


# ── Programme principal ────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(prog=APP_ID)
    parser.add_argument("--server", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--data-dir")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()

    if args.data_dir:
        data_dir = Path(args.data_dir)
    elif args.selftest:
        # Jamais sur les vraies données du client
        import tempfile
        data_dir = Path(tempfile.mkdtemp(prefix="micrologis-selftest-"))
    else:
        data_dir = default_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    log_file = setup_logging(data_dir)

    if not acquire_single_instance(data_dir) and not resolve_existing_instance(data_dir):
        show_error(f"{APP_NAME} est déjà ouvert sur cet ordinateur.\n\n"
                   "Regardez dans la barre des tâches, en bas de l'écran.")
        return 1

    try:
        configure_django(data_dir)
        prepare_database()
        port = choose_port(args.port)
        server = ServerThread(port)
        server.start()
        url = f"http://127.0.0.1:{port}"
        if not wait_until_ready(url):
            raise RuntimeError("le serveur interne n'a pas démarré")
        write_instance_info(data_dir, port)
        print(f"Serveur prêt : {url} — données : {data_dir}")
    except Exception:
        traceback.print_exc()
        show_error("Le logiciel n'a pas pu démarrer.\n\n"
                   f"Détails dans le journal :\n{log_file}")
        return 1

    if args.selftest:
        try:
            selftest(url)
            return 0
        except Exception:
            traceback.print_exc()
            print("SELFTEST ÉCHEC")
            return 1
        finally:
            server.stop()

    if args.server:
        try:
            while server.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        server.stop()
        return 0

    import webview
    webview.settings["ALLOW_DOWNLOADS"] = True
    api = DesktopApi(data_dir)
    window = webview.create_window(
        APP_NAME, url, js_api=api,
        width=1366, height=860, min_size=(1100, 680),
        confirm_close=False, text_select=True,
    )
    api.window = window
    webview.start(
        private_mode=False,                       # garder la connexion entre deux lancements
        storage_path=str(data_dir / "webview"),
    )
    server.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
