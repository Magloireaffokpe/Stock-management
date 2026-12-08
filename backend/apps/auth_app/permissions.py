"""Permissions partagées : une seule définition de « administrateur ».

Un utilisateur est administrateur s'il a le rôle « admin » (choisi dans
l'application), ou s'il est is_staff / superuser (compte créé en ligne de
commande). Le frontend applique la même règle (authStore.isAdmin).
"""
from rest_framework.permissions import BasePermission, SAFE_METHODS


def user_is_admin(user):
    return bool(
        user
        and user.is_authenticated
        and (
            user.is_staff
            or user.is_superuser
            or getattr(user, "role", "") == "admin"
        )
    )


class IsAdminRole(BasePermission):
    """Réservé aux administrateurs."""

    def has_permission(self, request, view):
        return user_is_admin(request.user)
