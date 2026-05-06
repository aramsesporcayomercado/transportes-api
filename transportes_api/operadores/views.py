"""
operadores/views.py
===================
Contratos de contexto (definidos en serializers.py):
  - ContactoEmergenciaSerializer.validate → context['operador']
  - DocumentoOperadorSerializer.get_archivo_url → context['request']
"""
from __future__ import annotations

import logging
from typing import Any

from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.request import Request
from rest_framework.response import Response

from .models import ContactoEmergenciaOperador, DocumentoOperador, Operador
from .serializer import (
    ContactoEmergenciaSerializer,
    DocumentoOperadorSerializer,
    OperadorCreateSerializer,
    OperadorDetailSerializer,
    OperadorListSerializer,
)

logger = logging.getLogger("operadores.views")

ROL_SUPERADMIN  = "superadmin"
ROL_LOGISTICA   = "logistica"
ROLES_ESCRITURA = {ROL_SUPERADMIN, ROL_LOGISTICA}


#  Permisos 

class EsLecturaOEscrituraConRol(permissions.BasePermission):
    message = "Solo 'superadmin' o 'logistica' pueden modificar operadores."

    def has_permission(self, request: Request, view: Any) -> bool:
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in permissions.SAFE_METHODS:
            return True
        return getattr(request.user, "rol", None) in ROLES_ESCRITURA


#  Mixin serializer por acción 

class SerializerPorAccion:
    serializer_classes: dict[str, type] = {}

    def get_serializer_class(self) -> type:  # type: ignore[override]
        return self.serializer_classes.get(self.action, super().get_serializer_class())  # type: ignore[misc]


#  OperadorViewSet 

class OperadorViewSet(SerializerPorAccion, viewsets.ModelViewSet):
    """
    list           GET    /operadores/
    create         POST   /operadores/
    retrieve       GET    /operadores/{id}/
    update         PUT    /operadores/{id}/
    partial_update PATCH  /operadores/{id}/
    destroy        DELETE /operadores/{id}/      → solo superadmin
    dar_baja       POST   /operadores/{id}/dar-baja/
    reactivar      POST   /operadores/{id}/reactivar/
    """

    permission_classes = [EsLecturaOEscrituraConRol]
    filter_backends    = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields   = ["activo", "tipo_licencia", "es_permisionario"]
    search_fields      = ["no_empleado", "nombre", "apellido_paterno", "no_licencia"]
    ordering_fields    = ["no_empleado", "apellido_paterno", "fecha_contratacion"]
    ordering           = ["apellido_paterno", "nombre"]

    serializer_class   = OperadorListSerializer
    serializer_classes = {
        "list":           OperadorListSerializer,
        "retrieve":       OperadorDetailSerializer,
        "create":         OperadorCreateSerializer,
        "update":         OperadorCreateSerializer,
        "partial_update": OperadorCreateSerializer,
    }

    def get_queryset(self):  # type: ignore[override]
        qs = Operador.objects.all()

        if self.action == "list":
            # operador_actual_codigo usa unidad_actual → AsignacionOperador inversa
            # OperadorListSerializer.get_unidad_actual_codigo llama obj.unidad_actual
            return qs.prefetch_related("asignaciones__unidad")

        if self.action == "retrieve":
            # OperadorDetailSerializer.contactos_emergencia + documentos
            return (
                qs.prefetch_related(
                    "contactos_emergencia",
                    "documentos",
                    "asignaciones__unidad",
                )
            )

        if self.action in ("update", "partial_update", "dar_baja", "reactivar"):
            return qs.only("id", "no_empleado", "nombre", "apellido_paterno", "activo")

        return qs

    def perform_create(self, serializer: serializers.Serializer) -> None:
        op = serializer.save()
        logger.info("operador.creado", extra={"no_empleado": op.no_empleado, "user": self.request.user.email})

    def perform_destroy(self, instance: Operador) -> None:
        if getattr(self.request.user, "rol", None) != ROL_SUPERADMIN:
            raise PermissionDenied("Solo superadmin puede eliminar operadores.")
        logger.warning("operador.eliminado", extra={"no_empleado": instance.no_empleado})
        instance.delete()

    #  dar_baja

    @action(detail=True, methods=["post"], url_path="dar-baja")
    def dar_baja(self, request: Request, pk: str | None = None) -> Response:
        """
        POST /operadores/{id}/dar-baja/
        Marca el operador como inactivo. Valida que no tenga viaje activo.
        """
        operador: Operador = self.get_object()

        # Guard: no dar de baja con viaje en curso
        from transportes_api.viajes.models import Viaje, STATUS_ACTIVOS
        if Viaje.objects.filter(operador=operador, status__in=STATUS_ACTIVOS).exists():
            return Response(
                {"detail": f"{operador.no_empleado} tiene un viaje activo. Finalízalo primero."},
                status=status.HTTP_409_CONFLICT,
            )

        operador.activo = False
        operador.save(update_fields=["activo"])
        logger.info("operador.baja", extra={"no_empleado": operador.no_empleado, "user": request.user.email})
        return Response({"detail": "Operador dado de baja."})

    #  reactivar 

    @action(detail=True, methods=["post"], url_path="reactivar")
    def reactivar(self, request: Request, pk: str | None = None) -> Response:
        """POST /operadores/{id}/reactivar/"""
        operador: Operador = self.get_object()
        operador.activo = True
        operador.save(update_fields=["activo"])
        logger.info("operador.reactivado", extra={"no_empleado": operador.no_empleado})
        return Response({"detail": "Operador reactivado."})


#  ContactoEmergenciaViewSet 

class ContactoEmergenciaViewSet(viewsets.ModelViewSet):
    """
    GET/POST   /operadores/{operador_pk}/contactos/
    PUT/PATCH  /operadores/{operador_pk}/contactos/{id}/
    DELETE     /operadores/{operador_pk}/contactos/{id}/

    CONTRATO: ContactoEmergenciaSerializer.validate requiere context['operador']
    """

    permission_classes = [EsLecturaOEscrituraConRol]
    serializer_class   = ContactoEmergenciaSerializer

    def get_queryset(self):
        return ContactoEmergenciaOperador.objects.filter(
            operador_id=self.kwargs["operador_pk"]
        ).select_related("operador")

    def get_serializer_context(self) -> dict:
        ctx = super().get_serializer_context()
        # Inyectar 'operador' para la validación del límite de 3 contactos
        ctx["operador"] = get_object_or_404(Operador, pk=self.kwargs["operador_pk"])
        return ctx

    def perform_create(self, serializer: serializers.Serializer) -> None:
        operador = get_object_or_404(Operador, pk=self.kwargs["operador_pk"])
        serializer.save(operador=operador)


#  DocumentoOperadorViewSet 

class DocumentoOperadorViewSet(viewsets.ModelViewSet):
    """
    GET/POST   /operadores/{operador_pk}/documentos/
    DELETE     /operadores/{operador_pk}/documentos/{id}/   → solo superadmin

    CONTRATO: DocumentoOperadorSerializer.get_archivo_url requiere context['request']
    (ya incluido automáticamente vía get_serializer_context)
    """

    permission_classes = [EsLecturaOEscrituraConRol]
    serializer_class   = DocumentoOperadorSerializer
    filter_backends    = [DjangoFilterBackend]
    filterset_fields   = ["tipo"]

    def get_queryset(self):
        return (
            DocumentoOperador.objects.filter(operador_id=self.kwargs["operador_pk"])
            .select_related("operador")
            .order_by("-subido_en")
        )

    def perform_create(self, serializer: serializers.Serializer) -> None:
        operador = get_object_or_404(Operador, pk=self.kwargs["operador_pk"])
        doc      = serializer.save(operador=operador, subido_por=self.request.user)
        logger.info("doc_operador.subido", extra={"doc": doc.pk, "tipo": doc.tipo})

    def perform_destroy(self, instance: DocumentoOperador) -> None:
        if getattr(self.request.user, "rol", None) != ROL_SUPERADMIN:
            raise PermissionDenied("Solo superadmin puede eliminar documentos.")
        logger.warning("doc_operador.eliminado", extra={"doc": instance.pk})
        instance.delete()