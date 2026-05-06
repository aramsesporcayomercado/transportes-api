"""
flotillas/views.py
==================
Contratos de contexto que DEBEN cumplirse (definidos en serializers.py):
  - UnidadStatusSerializer            → context['unidad']
  - AsignacionOperadorCreateSerializer → context['unidad']
"""
from __future__ import annotations

import logging
from typing import Any

from django.db import transaction
from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.request import Request
from rest_framework.response import Response

from .models import AsignacionOperador, DocumentoUnidad, PlacasUnidad, Unidad
from .serializer import (
    AsignacionOperadorCreateSerializer,
    AsignacionOperadorSerializer,
    DocumentoUnidadSerializer,
    PlacasUnidadSerializer,
    UnidadCreateSerializer,
    UnidadDetailSerializer,
    UnidadListSerializer,
    UnidadStatusSerializer,
)

logger = logging.getLogger("flotillas.views")

ROL_SUPERADMIN = "superadmin"
ROL_LOGISTICA  = "logistica"
ROLES_ESCRITURA = {ROL_SUPERADMIN, ROL_LOGISTICA}


#  Permisos 

class EsLecturaOEscrituraConRol(permissions.BasePermission):
    message = "Solo 'superadmin' o 'logistica' pueden modificar flotillas."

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


#  UnidadViewSet

class UnidadViewSet(SerializerPorAccion, viewsets.ModelViewSet):
    """
    list            GET    /flotillas/unidades/
    create          POST   /flotillas/unidades/
    retrieve        GET    /flotillas/unidades/{id}/
    update          PUT    /flotillas/unidades/{id}/
    partial_update  PATCH  /flotillas/unidades/{id}/
    destroy         DELETE /flotillas/unidades/{id}/           (solo superadmin)
    cambiar_status  POST   /flotillas/unidades/{id}/cambiar-status/
    asignar_operador POST  /flotillas/unidades/{id}/asignar-operador/
    desasignar      DELETE /flotillas/unidades/{id}/desasignar-operador/
    historial       GET    /flotillas/unidades/{id}/historial/
    """

    permission_classes = [EsLecturaOEscrituraConRol]
    filter_backends    = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields   = ["status", "tipo"]
    search_fields      = ["codigo", "descripcion", "modelo"]
    ordering_fields    = ["codigo", "anio", "creado_en"]
    ordering           = ["codigo"]

    serializer_class   = UnidadListSerializer
    serializer_classes = {
        "list":            UnidadListSerializer,
        "retrieve":        UnidadDetailSerializer,
        "create":          UnidadCreateSerializer,
        "update":          UnidadCreateSerializer,
        "partial_update":  UnidadCreateSerializer,
    }

    def get_queryset(self):  # type: ignore[override]
        qs = Unidad.objects.all()

        if self.action == "list":
            # operador_actual_nombre usa obj.operador_actual → asignaciones__operador
            return qs.prefetch_related("asignaciones__operador")

        if self.action == "retrieve":
            # UnidadDetailSerializer.placas    → select_related('placas')
            # UnidadDetailSerializer.dimensiones → select_related('dimensiones')
            # UnidadDetailSerializer.documentos  → prefetch('documentos')
            # UnidadDetailSerializer.asignaciones → prefetch('asignaciones__operador')
            return (
                qs.select_related("placas", "dimensiones")
                  .prefetch_related("documentos", "asignaciones__operador")
            )

        if self.action in ("update", "partial_update", "cambiar_status"):
            return qs.only("id", "codigo", "status")

        if self.action in ("asignar_operador", "desasignar_operador", "historial"):
            return qs.prefetch_related("asignaciones__operador")

        return qs

    def perform_create(self, serializer: serializers.Serializer) -> None:
        unidad = serializer.save(creado_por=self.request.user)
        logger.info("unidad.creada", extra={"codigo": unidad.codigo, "user": self.request.user.email})

    def perform_destroy(self, instance: Unidad) -> None:
        if getattr(self.request.user, "rol", None) != ROL_SUPERADMIN:
            raise PermissionDenied("Solo superadmin puede eliminar unidades.")
        logger.warning("unidad.eliminada", extra={"codigo": instance.codigo, "user": self.request.user.email})
        instance.delete()

    #  cambiar_status 

    @action(detail=True, methods=["post"], url_path="cambiar-status")
    def cambiar_status(self, request: Request, pk: str | None = None) -> Response:
        unidad: Unidad = self.get_object()

        # CONTRATO: UnidadStatusSerializer.validate requiere context['unidad']
        ser = UnidadStatusSerializer(
            data=request.data,
            context={"unidad": unidad, "request": request},
        )
        ser.is_valid(raise_exception=True)

        anterior       = unidad.status
        unidad.status  = ser.validated_data["status"]
        unidad.save(update_fields=["status"])

        logger.info("unidad.status", extra={"de": anterior, "a": unidad.status, "user": request.user.email})
        return Response({"detail": f"{anterior} → {unidad.status}"}, status=status.HTTP_200_OK)

    #  asignar_operador 

    @action(detail=True, methods=["post"], url_path="asignar-operador")
    @transaction.atomic
    def asignar_operador(self, request: Request, pk: str | None = None) -> Response:
        unidad: Unidad = self.get_object()

        # CONTRATO: AsignacionOperadorCreateSerializer.validate requiere context['unidad']
        ser = AsignacionOperadorCreateSerializer(
            data=request.data,
            context={"unidad": unidad, "request": request},
        )
        ser.is_valid(raise_exception=True)
        asig = ser.save()

        logger.info("unidad.operador_asignado", extra={"unidad": unidad.codigo, "operador": asig.operador_id})
        return Response(
            AsignacionOperadorSerializer(asig, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )

    #  desasignar_operador 

    @action(detail=True, methods=["delete"], url_path="desasignar-operador")
    def desasignar_operador(self, request: Request, pk: str | None = None) -> Response:
        unidad: Unidad = self.get_object()
        cerradas = AsignacionOperador.objects.filter(unidad=unidad, activa=True).update(
            activa=False, fecha_fin=request.data.get("fecha_fin")
        )
        if not cerradas:
            return Response({"detail": "Sin operador activo."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"detail": "Operador desasignado."})

    #  historial 

    @action(detail=True, methods=["get"], url_path="historial", permission_classes=[permissions.IsAuthenticated])
    def historial(self, request: Request, pk: str | None = None) -> Response:
        unidad: Unidad = self.get_object()
        qs = (
            AsignacionOperador.objects.filter(unidad=unidad)
            .select_related("operador")
            .order_by("-fecha_inicio")
        )
        return Response(AsignacionOperadorSerializer(qs, many=True, context={"request": request}).data)


#  PlacasUnidadViewSet 

class PlacasUnidadViewSet(viewsets.ModelViewSet):
    """GET/POST /flotillas/unidades/{unidad_pk}/placas/"""

    permission_classes = [EsLecturaOEscrituraConRol]
    serializer_class   = PlacasUnidadSerializer

    def get_queryset(self):
        return PlacasUnidad.objects.filter(unidad_id=self.kwargs["unidad_pk"]).select_related("unidad")

    def perform_create(self, serializer: serializers.Serializer) -> None:
        unidad = get_object_or_404(Unidad, pk=self.kwargs["unidad_pk"])
        serializer.save(unidad=unidad)


# DocumentoUnidadViewSet 

class DocumentoUnidadViewSet(viewsets.ModelViewSet):
    """
    GET/POST  /flotillas/unidades/{unidad_pk}/documentos/
    DELETE    /flotillas/unidades/{unidad_pk}/documentos/{id}/  → solo superadmin
    """

    permission_classes = [EsLecturaOEscrituraConRol]
    serializer_class   = DocumentoUnidadSerializer
    filter_backends    = [DjangoFilterBackend]
    filterset_fields   = ["tipo"]

    def get_queryset(self):
        return (
            DocumentoUnidad.objects.filter(unidad_id=self.kwargs["unidad_pk"])
            .select_related("unidad")
            .order_by("-subido_en")
        )

    def perform_create(self, serializer: serializers.Serializer) -> None:
        unidad = get_object_or_404(Unidad, pk=self.kwargs["unidad_pk"])
        doc    = serializer.save(unidad=unidad, subido_por=self.request.user)
        logger.info("doc_unidad.subido", extra={"doc": doc.pk, "tipo": doc.tipo})

    def perform_destroy(self, instance: DocumentoUnidad) -> None:
        if getattr(self.request.user, "rol", None) != ROL_SUPERADMIN:
            raise PermissionDenied("Solo superadmin puede eliminar documentos.")
        logger.warning("doc_unidad.eliminado", extra={"doc": instance.pk})
        instance.delete()


# AsignacionOperadorViewSet (solo lectura) 

class AsignacionOperadorViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /flotillas/asignaciones/   GET /flotillas/asignaciones/{id}/"""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class   = AsignacionOperadorSerializer
    filter_backends    = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields   = ["unidad", "operador", "activa"]
    ordering           = ["-fecha_inicio"]

    def get_queryset(self):
        return AsignacionOperador.objects.select_related("unidad", "operador").order_by("-fecha_inicio")