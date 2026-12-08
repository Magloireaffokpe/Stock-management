from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.db.models import Count
from .models import Store
from .serializers import StoreSerializer


class IsAdminOrReadOnly(IsAuthenticated):
    """Admin/superuser = écriture ; tout le monde connecté = lecture seule."""

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True
        return (
            request.user.is_staff
            or request.user.is_superuser
            or getattr(request.user, "role", "") == "admin"
        )


class StoreViewSet(viewsets.ModelViewSet):
    serializer_class = StoreSerializer
    permission_classes = [IsAdminOrReadOnly]
    # Une boutique ne se supprime jamais (cahier des charges multi-boutique) :
    # on la ferme avec is_active pour garder son historique. DELETE → 405.
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        return (
            Store.objects.annotate(
                product_count=Count("products", distinct=True),
                category_count=Count("categories", distinct=True),
            )
            .order_by("order", "name")
        )
