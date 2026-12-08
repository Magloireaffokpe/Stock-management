"""
MICROLOGIS Stock Manager — Django Settings
100% local, SQLite, no cloud dependency
"""

import os
from pathlib import Path
from datetime import timedelta

BASE_DIR = Path(__file__).resolve().parent.parent

# Mode « logiciel de bureau » (exe Windows) : lancé par desktop.py.
# Toutes les données (base, images, factures, sauvegardes) vont dans DATA_DIR,
# un dossier de l'utilisateur qui survit aux mises à jour du logiciel.
DESKTOP_MODE = os.environ.get('MICROLOGIS_DESKTOP') == '1'
DATA_DIR = Path(os.environ['MICROLOGIS_DATA_DIR']) if os.environ.get('MICROLOGIS_DATA_DIR') else None
# Interface React compilée (npm run build), servie par Django en mode bureau
FRONTEND_DIR = Path(os.environ.get('MICROLOGIS_FRONTEND_DIR', BASE_DIR.parent / 'frontend' / 'dist'))


def _data_path(name):
    return (DATA_DIR if DATA_DIR else BASE_DIR) / name


DEBUG = os.environ.get('DJANGO_DEBUG', 'False' if DESKTOP_MODE else 'True') == 'True'

ALLOWED_HOSTS = ['localhost', '127.0.0.1', '0.0.0.0', '*']

# --- APPLICATIONS ---

DJANGO_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
]

THIRD_PARTY_APPS = [
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    'django_filters',
    'channels',
]

LOCAL_APPS = [
    'apps.settings_app',
    'apps.auth_app',
    'apps.catalog',
    'apps.sales',
    'apps.stock',
    'apps.reports',
    'apps.stores',
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

# --- MIDDLEWARE ---

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    # Sert l'interface compilée et les fichiers statiques sans Nginx
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'

# --- BASE DE DONNÉES (SQLite local) ---

# Emplacement de la BDD, surchargeable via la variable d'env DB_PATH
# (mode Docker : /app/data/db.sqlite3, mode local : backend/db.sqlite3)
DB_PATH = Path(os.environ.get('DB_PATH', _data_path('db.sqlite3')))

# Clé secrète : variable d'environnement, sinon générée au premier lancement et
# conservée à côté de la base (jamais écrite dans le code ni dans git).
def _load_secret_key():
    env_key = os.environ.get('DJANGO_SECRET_KEY')
    if env_key:
        return env_key
    key_file = DB_PATH.parent / 'secret_key.txt'
    if key_file.exists():
        return key_file.read_text(encoding='utf-8').strip()
    from django.core.management.utils import get_random_secret_key
    key = get_random_secret_key()
    key_file.parent.mkdir(parents=True, exist_ok=True)
    key_file.write_text(key, encoding='utf-8')
    return key


SECRET_KEY = _load_secret_key()

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': DB_PATH,
        'OPTIONS': {
            'timeout': 30,
        }
    }
}

# --- CHANNELS (WebSocket) ---

CHANNEL_LAYERS = {
    'default': {
        'BACKEND': 'channels.layers.InMemoryChannelLayer',
    }
}

# --- AUTH ---

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 6}},
]

LANGUAGE_CODE = 'fr-fr'
TIME_ZONE = 'Africa/Porto-Novo'
USE_I18N = True
USE_TZ = True

# --- STATIC & MEDIA ---

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

# WhiteNoise : l'interface React est servie à la racine (/, /assets/…)
if FRONTEND_DIR.is_dir():
    WHITENOISE_ROOT = FRONTEND_DIR
    WHITENOISE_INDEX_FILE = True

MEDIA_URL = '/media/'
MEDIA_ROOT = _data_path('media')

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# --- DRF ---

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ],
    'DEFAULT_PAGINATION_CLASS': 'config.pagination.PageNumberPaginationWithSize',
    'PAGE_SIZE': 50,
}

# --- JWT ---

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(hours=8),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=30),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN': True,
    'AUTH_HEADER_TYPES': ('Bearer',),
}

# --- CORS ---

CORS_ALLOWED_ORIGINS = [
    'http://localhost:3000',
    'http://127.0.0.1:3000',
    'http://localhost:5173',
    'http://127.0.0.1:5173',
]
CORS_ALLOW_CREDENTIALS = True

# --- CSRF ---
CSRF_TRUSTED_ORIGINS = [
    'http://localhost',
    'http://127.0.0.1',
]

# --- FACTURES PDF ---

FACTURES_DIR = _data_path('factures')
BACKUP_DIR = _data_path('backup')

# --- CUSTOM AUTH USER ---
AUTH_USER_MODEL = 'auth_app.User'
