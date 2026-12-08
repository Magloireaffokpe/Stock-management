# -*- mode: python ; coding: utf-8 -*-
# Construction : pyinstaller desktop/micrologis.spec  (depuis la racine du dépôt)
# Avant : npm run build (frontend/dist) et manage.py collectstatic (backend/staticfiles).
# Windows : les DLL GTK/Pango (pour les factures PDF) sont attendues dans build/gtk.
import os
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = Path(SPECPATH).parent
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

datas = [
    (str(BACKEND / "templates"), "templates"),
    (str(BACKEND / "staticfiles"), "staticfiles"),
    (str(ROOT / "frontend" / "dist"), "frontend_dist"),
]
binaries = []
hiddenimports = collect_submodules("apps") + collect_submodules("config")

for pkg in ("django", "rest_framework", "rest_framework_simplejwt", "corsheaders",
            "django_filters", "channels", "whitenoise", "openpyxl", "weasyprint",
            "pydyf", "tinycss2", "tinyhtml5", "cssselect2", "fontTools", "pyphen",
            "uvicorn", "websockets", "webview"):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h

if sys.platform == "win32":
    # Fenêtre Edge WebView2 pilotée via .NET (pythonnet)
    for pkg in ("clr_loader", "pythonnet"):
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hiddenimports += h

gtk = ROOT / "build" / "gtk"
if sys.platform == "win32" and gtk.is_dir():
    datas.append((str(gtk), "gtk"))

a = Analysis(
    [str(ROOT / "desktop" / "micrologis_desktop.py")],
    pathex=[str(BACKEND)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    # Code Django gardé en fichiers .py : migrations et BASE_DIR fonctionnent comme d'habitude
    module_collection_mode={"apps": "py", "config": "py"},
    excludes=["pytest", "daphne", "tkinter", "IPython", "matplotlib"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="MicrologisStock",
    console=False,
    icon=str(ROOT / "desktop" / "micrologis.ico") if (ROOT / "desktop" / "micrologis.ico").exists() else None,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="MicrologisStock", upx=False)
