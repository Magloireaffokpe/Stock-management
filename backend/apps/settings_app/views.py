import io
import tempfile
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404
from rest_framework import status
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.permissions import IsAuthenticated, IsAdminUser


class IsAdminRole(IsAuthenticated):
    """Allow only admin-role users to access sensitive settings and audit endpoints."""

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        return (
            request.user.is_staff
            or request.user.is_superuser
            or getattr(request.user, "role", "") == "admin"
        )


from rest_framework.response import Response
from rest_framework.views import APIView

from .models import StoreSettings
from .backup import create_backup, list_backups, restore_from, sqlite_copy, validate_database_file
from .serializers import StoreSettingsSerializer


class StoreSettingsView(APIView):
    """GET / PATCH du singleton paramètres magasin"""

    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_permissions(self):
        if self.request.method == "GET":
            return [IsAuthenticated()]
        return [IsAdminRole()]

    def get(self, request):
        instance = StoreSettings.get()
        serializer = StoreSettingsSerializer(instance, context={"request": request})
        return Response(serializer.data)

    def patch(self, request):
        instance = StoreSettings.get()
        serializer = StoreSettingsSerializer(
            instance, data=request.data, partial=True, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class DatabaseExportView(APIView):
    """Télécharge une copie cohérente de la base — admin seulement"""

    permission_classes = [IsAdminRole]

    def get(self, request):
        db_path = settings.DB_PATH
        if not db_path.exists():
            raise Http404("Base de données introuvable")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"micrologis_backup_{timestamp}.sqlite3"
        with tempfile.TemporaryDirectory() as tmp:
            copy_path = Path(tmp) / filename
            sqlite_copy(db_path, copy_path)
            content = io.BytesIO(copy_path.read_bytes())
        return FileResponse(
            content, as_attachment=True, filename=filename,
            content_type="application/octet-stream",
        )


class DatabaseRestoreView(APIView):
    """Restaure une sauvegarde — admin seulement.

    Le fichier est d'abord vérifié (vraie base SQLite, intacte, de cette
    application) ; la base actuelle est sauvegardée avant d'être remplacée.
    """

    permission_classes = [IsAdminRole]
    parser_classes = [MultiPartParser]

    def post(self, request):
        uploaded = request.FILES.get("database")
        if not uploaded:
            return Response(
                {"error": "Fichier manquant"}, status=status.HTTP_400_BAD_REQUEST
            )

        with tempfile.TemporaryDirectory() as tmp:
            candidate = Path(tmp) / "restore.sqlite3"
            with open(candidate, "wb") as f:
                for chunk in uploaded.chunks():
                    f.write(chunk)

            error = validate_database_file(candidate)
            if error:
                return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)

            try:
                pre = restore_from(candidate)
            except Exception as e:
                return Response(
                    {"error": "La sauvegarde n'a pas pu être mise à niveau ; "
                              f"la base actuelle est conservée. Détail : {e}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        return Response(
            {"message": "Base de données restaurée avec succès. "
                        f"L'ancienne base a été sauvegardée ({pre.name}). "
                        "Reconnectez-vous pour continuer."}
        )


class BackupListView(APIView):
    """Liste les 10 dernières sauvegardes"""

    permission_classes = [IsAdminRole]

    def get(self, request):
        data = [
            {
                "filename": f.name,
                "size_kb": round(f.stat().st_size / 1024, 1),
                "created_at": datetime.fromtimestamp(f.stat().st_mtime).isoformat(),
            }
            for f in list_backups()[:10]
        ]
        return Response(data)


class ManualBackupView(APIView):
    """Déclenche une sauvegarde manuelle dans /backup/"""

    permission_classes = [IsAdminRole]

    def post(self, request):
        try:
            dest = create_backup("manual")
        except FileNotFoundError:
            return Response({"error": "BDD introuvable"}, status=404)
        return Response({"message": f"Sauvegarde créée : {dest.name}"})


from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogPagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 200


class AuditLogListView(ListAPIView):
    """
    Liste les journaux d'audit (Admin seulement).
    Filtrable par action_type, user_id, date.
    """

    permission_classes = [IsAdminRole]
    serializer_class = AuditLogSerializer
    pagination_class = AuditLogPagination

    def get_queryset(self):
        qs = AuditLog.objects.select_related("user").all()

        action_type = self.request.query_params.get("action_type")
        user_id = self.request.query_params.get("user_id")
        date_from = self.request.query_params.get("date_from")
        date_to = self.request.query_params.get("date_to")
        search = self.request.query_params.get("search")

        if action_type:
            qs = qs.filter(action_type=action_type)
        if user_id:
            qs = qs.filter(user_id=user_id)
        if date_from:
            qs = qs.filter(created_at__date__gte=date_from)
        if date_to:
            qs = qs.filter(created_at__date__lte=date_to)
        if search:
            qs = qs.filter(description__icontains=search)

        return qs
