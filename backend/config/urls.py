from django.contrib import admin
from django.urls import path, include, re_path
from django.http import FileResponse, JsonResponse
from django.views.static import serve
from django.conf import settings
from django.conf.urls.static import static
from rest_framework_simplejwt.views import TokenRefreshView

def health(request):
    return JsonResponse({'app': 'micrologis', 'status': 'ok'})


def spa_index(request):
    return FileResponse(open(settings.FRONTEND_DIR / 'index.html', 'rb'), content_type='text/html')


urlpatterns = [
    path('admin/', admin.site.urls),

    # Auth JWT
    path('api/auth/', include('apps.auth_app.urls')),

    # Apps métier
    path('api/stores/', include('apps.stores.urls')),
    path('api/catalog/', include('apps.catalog.urls')),
    path('api/sales/', include('apps.sales.urls')),
    path('api/stock/', include('apps.stock.urls')),
    path('api/reports/', include('apps.reports.urls')),
    path('api/settings/', include('apps.settings_app.urls')),

    # JWT refresh token direct
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
]

# Servir les fichiers media en développement
urlpatterns += [
    # Contrôle de vie, utilisé par le lanceur du logiciel de bureau
    path('api/health/', health),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static('/factures/', document_root=settings.FACTURES_DIR)
elif settings.DESKTOP_MODE:
    # Mode bureau : pas de Nginx, Django sert lui-même images et factures
    urlpatterns += [
        re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
        re_path(r'^factures/(?P<path>.*)$', serve, {'document_root': settings.FACTURES_DIR}),
    ]

if settings.DESKTOP_MODE and (settings.FRONTEND_DIR / 'index.html').exists():
    # Toute autre adresse (/catalog, /sales/12…) est une page de l'interface
    # React : on renvoie index.html et React affiche la bonne page.
    urlpatterns += [
        re_path(r'^(?!api/|admin/|static/|media/|factures/|ws/).*$', spa_index),
    ]
