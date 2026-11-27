"""Permisos, auditoría y utilidades compartidas por los módulos de la API."""

from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
import json
from uuid import UUID

from django.db import connection
from django.utils import timezone
from rest_framework import permissions, serializers, status
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.generics import GenericAPIView
from rest_framework.negotiation import DefaultContentNegotiation
from rest_framework.pagination import PageNumberPagination
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from .models import Audit


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "La operación entra en conflicto con el estado actual."

    def __init__(self, detail=None, *, extra=None):
        self.extra = extra or {}
        super().__init__(detail)


class Pagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100


class RolePermission(permissions.BasePermission):
    """Exige una cuenta autenticada, con contraseña actualizada y rol permitido."""

    def has_permission(self, request, view):
        if request.user.is_authenticated and request.user.must_change_password:
            raise PermissionDenied("Debes cambiar tu contraseña.")
        return request.user.is_authenticated and request.user.role in view.roles


class RoleView(GenericAPIView):
    permission_classes = [RolePermission]
    pagination_class = Pagination
    roles = ()

    def handle_exception(self, exc):
        response = super().handle_exception(exc)
        if isinstance(exc, Conflict):
            response.data.update(exc.extra)
        return response

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "private, no-store"
        return response

    def input(self, serializer_class=None, **kwargs):
        serializer = (serializer_class or self.get_serializer_class())(
            data=self.request.data, context=self.get_serializer_context(), **kwargs
        )
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data

    def collection(self, queryset, serializer_class=None):
        page = self.paginate_queryset(queryset)
        serializer = (serializer_class or self.get_serializer_class())(
            page, many=True, context=self.get_serializer_context(),
        )
        return self.get_paginated_response(serializer.data)


class Detail(serializers.Serializer):
    detail = serializers.CharField()


class DownloadNegotiation(DefaultContentNegotiation):
    def select_renderer(self, request, renderers, format_suffix=None):
        # Las descargas exitosas fijan su tipo de contenido y DRF devuelve los errores en JSON.
        return renderers[0], renderers[0].media_type


class FileView(RoleView):
    content_negotiation_class = DownloadNegotiation
    renderer_classes = [JSONRenderer]


def output(serializer_class, instance, *, code=200):
    return Response(serializer_class(instance).data, status=code)


def validate_birth_date(value):
    if value > timezone.localdate() or value.year < 1900:
        raise serializers.ValidationError("Fecha de nacimiento inválida.")
    return value


def age_on(date_of_birth):
    if date_of_birth is None:
        return None
    today = timezone.localdate()
    return today.year - date_of_birth.year - (
        (today.month, today.day) < (date_of_birth.month, date_of_birth.day)
    )


def audit(user, event, target, **details):
    Audit.objects.create(actor=user, event=event, target=str(target), details=details)


def transaction_lock(key):
    """Serializa las escrituras que usan la misma clave hasta el fin de la transacción."""

    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [key])


def json_default(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (Decimal, UUID)):
        return str(value)
    raise TypeError(type(value))


def canonical(data):
    """Serializa los datos de forma estable para calcular una huella reproducible."""

    return json.dumps(
        data, default=json_default, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def digest(data):
    return sha256(data).hexdigest()


def signed_fields(user, snapshot):
    """Congela el contenido, el firmante y la fecha de la firma de demostración."""

    signed_at = timezone.now()
    snapshot = {
        **snapshot,
        "signer": {"id": user.pk, "name": user.get_full_name(), "cmp": user.cmp},
        "signed_at": signed_at,
        "signature_type": "demo",
    }
    payload = canonical(snapshot)
    return {"signer": user, "signed_at": signed_at, "snapshot": json.loads(payload), "digest": digest(payload)}
