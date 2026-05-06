"""
clientes/views.py
=================
Contratos de contexto (definidos en serializers.py):
  - ContactoClienteSerializer.validate → context['cliente']
  - RutaCreateSerializer.create        → context['cliente']
  - PuntoSerializer.get_coordenadas    → solo lectura, sin contrato extra
  - ClienteListSerializer.get_foto_url → context['request']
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

from .models import Cliente, ContactoCliente, Punto, Ruta, ParadaRuta
from .serializer import (
    ClienteCreateSerializer,
    ClienteDetailSerializer,
    ClienteListSerializer,
    ContactoClienteSerializer,
    PuntoSerializer,
    RutaCreateSerializer,
    RutaDetailSerializer,
    RutaListSerializer,
)

logger = logging.getLogger("clientes.views")

ROL_SUPERADMIN  = "superadmin"
ROL_LOGISTICA   = "logistica"
ROLES_ESCRITURA = {ROL_SUPERADMIN, ROL_LOGISTICA}


#  Permisos 

class EsLecturaOEscrituraConRol(permissions.BasePermission):
    message = "Solo 'superadmin' o 'logistica' pueden modificar clientes."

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


#  ClienteViewSet 

class ClienteViewSet(SerializerPorAccion, viewsets.ModelViewSet):
    """
    list           GET    /clientes/
    create         POST   /clientes/
    retrieve       GET    /clientes/{id}/
    update         PUT    /clientes/{id}/
    partial_update PATCH  /clientes/{id}/
    destroy        DELETE /clientes/{id}/      → solo superadmin
    desactivar     POST   /clientes/{id}/desactivar/
    activar        POST   /clientes/{id}/activar/
    """

    permission_classes = [EsLecturaOEscrituraConRol]
    filter_backends    = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields   = ["tipo", "activo"]
    search_fields      = ["codigo", "nombre_corto", "nombre_fiscal", "rfc"]
    ordering_fields    = ["nombre_corto", "codigo", "creado_en"]
    ordering           = ["nombre_corto"]

    serializer_class   = ClienteListSerializer
    serializer_classes = {
        "list":           ClienteListSerializer,
        "retrieve":       ClienteDetailSerializer,
        "create":         ClienteCreateSerializer,
        "update":         ClienteCreateSerializer,
        "partial_update": ClienteCreateSerializer,
    }

    def get_queryset(self):  # type: ignore[override]
        qs = Cliente.objects.all()

        if self.action == "list":
            # ClienteListSerializer.get_total_viajes → viajes prefetch + STATUS_ACTIVOS filter
            return qs.prefetch_related("viajes")

        if self.action == "retrieve":
            # ClienteDetailSerializer: contactos, puntos, rutas (con paradas)
            return (
                qs.prefetch_related(
                    "contactos",
                    "puntos",
                    "rutas__paradas__punto",
                )
            )

        if self.action in ("update", "partial_update", "desactivar", "activar"):
            return qs.only("id", "codigo", "nombre_corto", "activo")

        return qs

    def perform_create(self, serializer: serializers.Serializer) -> None:
        cliente = serializer.save()
        logger.info("cliente.creado", extra={"codigo": cliente.codigo, "user": self.request.user.email})

    def perform_destroy(self, instance: Cliente) -> None:
        if getattr(self.request.user, "rol", None) != ROL_SUPERADMIN:
            raise PermissionDenied("Solo superadmin puede eliminar clientes.")
        logger.warning("cliente.eliminado", extra={"codigo": instance.codigo, "user": self.request.user.email})
        instance.delete()

    #  desactivar / activar 

    @action(detail=True, methods=["post"], url_path="desactivar")
    def desactivar(self, request: Request, pk: str | None = None) -> Response:
        """POST /clientes/{id}/desactivar/"""
        cliente: Cliente = self.get_object()
        cliente.activo = False
        cliente.save(update_fields=["activo"])
        logger.info("cliente.desactivado", extra={"codigo": cliente.codigo})
        return Response({"detail": f"Cliente {cliente.codigo} desactivado."})

    @action(detail=True, methods=["post"], url_path="activar")
    def activar(self, request: Request, pk: str | None = None) -> Response:
        """POST /clientes/{id}/activar/"""
        cliente: Cliente = self.get_object()
        cliente.activo = True
        cliente.save(update_fields=["activo"])
        logger.info("cliente.activado", extra={"codigo": cliente.codigo})
        return Response({"detail": f"Cliente {cliente.codigo} activado."})


#  ContactoClienteViewSet 

class ContactoClienteViewSet(viewsets.ModelViewSet):
    """
    GET/POST   /clientes/{cliente_pk}/contactos/
    PUT/PATCH  /clientes/{cliente_pk}/contactos/{id}/
    DELETE     /clientes/{cliente_pk}/contactos/{id}/

    CONTRATO: ContactoClienteSerializer.validate requiere context['cliente']
    """

    permission_classes = [EsLecturaOEscrituraConRol]
    serializer_class   = ContactoClienteSerializer

    def get_queryset(self):
        return ContactoCliente.objects.filter(
            cliente_id=self.kwargs["cliente_pk"]
        ).select_related("cliente").order_by("-es_principal", "nombre")

    def get_serializer_context(self) -> dict:
        ctx = super().get_serializer_context()
        # CONTRATO: inyectar 'cliente' para validar unicidad del contacto principal
        ctx["cliente"] = get_object_or_404(Cliente, pk=self.kwargs["cliente_pk"])
        return ctx

    def perform_create(self, serializer: serializers.Serializer) -> None:
        cliente = get_object_or_404(Cliente, pk=self.kwargs["cliente_pk"])
        serializer.save(cliente=cliente)


#  PuntoViewSet 

class PuntoViewSet(viewsets.ModelViewSet):
    """
    GET/POST   /clientes/{cliente_pk}/puntos/
    PUT/PATCH  /clientes/{cliente_pk}/puntos/{id}/
    DELETE     /clientes/{cliente_pk}/puntos/{id}/
    """

    permission_classes = [EsLecturaOEscrituraConRol]
    serializer_class   = PuntoSerializer
    filter_backends    = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields   = ["tipo", "activo"]
    search_fields      = ["nombre", "ciudad", "estado", "cp"]

    def get_queryset(self):
        return (
            Punto.objects.filter(cliente_id=self.kwargs["cliente_pk"])
            .select_related("cliente")
            .order_by("nombre")
        )

    def perform_create(self, serializer: serializers.Serializer) -> None:
        cliente = get_object_or_404(Cliente, pk=self.kwargs["cliente_pk"])
        punto   = serializer.save(cliente=cliente)
        logger.info("punto.creado", extra={"punto": punto.pk, "cliente": cliente.codigo})


#  RutaViewSet 

class RutaViewSet(SerializerPorAccion, viewsets.ModelViewSet):
    """
    GET/POST  /clientes/{cliente_pk}/rutas/
    GET       /clientes/{cliente_pk}/rutas/{id}/
    PUT/PATCH /clientes/{cliente_pk}/rutas/{id}/
    DELETE    /clientes/{cliente_pk}/rutas/{id}/
    activar   POST /clientes/{cliente_pk}/rutas/{id}/activar/
    desactivar POST /clientes/{cliente_pk}/rutas/{id}/desactivar/

    CONTRATO: RutaCreateSerializer.create requiere context['cliente']
    """

    permission_classes = [EsLecturaOEscrituraConRol]
    filter_backends    = [DjangoFilterBackend, filters.SearchFilter]
    filterset_fields   = ["tipo_viaje", "activa"]
    search_fields      = ["nombre", "tipo_carga"]

    serializer_class   = RutaListSerializer
    serializer_classes = {
        "list":           RutaListSerializer,
        "retrieve":       RutaDetailSerializer,
        "create":         RutaCreateSerializer,
        "update":         RutaCreateSerializer,
        "partial_update": RutaCreateSerializer,
    }

    def get_queryset(self):
        qs = Ruta.objects.filter(cliente_id=self.kwargs["cliente_pk"])

        if self.action == "list":
            # RutaListSerializer.get_total_paradas usa obj.paradas.count()
            return qs.prefetch_related("paradas")

        if self.action == "retrieve":
            # RutaDetailSerializer.paradas → ParadaRutaSerializer → punto
            return qs.prefetch_related("paradas__punto")

        return qs

    def get_serializer_context(self) -> dict:
        ctx = super().get_serializer_context()
        # CONTRATO: RutaCreateSerializer.create requiere context['cliente']
        ctx["cliente"] = get_object_or_404(Cliente, pk=self.kwargs["cliente_pk"])
        return ctx

    def perform_create(self, serializer: serializers.Serializer) -> None:
        # El serializer ya inyecta cliente desde context — no pasamos cliente aquí
        ruta = serializer.save()
        logger.info("ruta.creada", extra={"ruta": ruta.pk, "nombre": ruta.nombre})

    @action(detail=True, methods=["post"], url_path="activar")
    def activar(self, request: Request, pk: str | None = None) -> Response:
        ruta: Ruta = self.get_object()
        ruta.activa = True
        ruta.save(update_fields=["activa"])
        return Response({"detail": "Ruta activada."})

    @action(detail=True, methods=["post"], url_path="desactivar")
    def desactivar(self, request: Request, pk: str | None = None) -> Response:
        ruta: Ruta = self.get_object()
        ruta.activa = False
        ruta.save(update_fields=["activa"])
        return Response({"detail": "Ruta desactivada."})