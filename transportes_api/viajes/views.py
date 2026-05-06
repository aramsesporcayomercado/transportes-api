"""
viajes/views.py
===============
Contratos de contexto (definidos en serializers.py):
  - ViajeUpdateStatusSerializer.validate_nuevo_status → context['viaje'] + context['request']
  - ViajeCreateSerializer.create                      → context['request']
  - EvidenciaCreateSerializer                         → solo data, sin contrato extra
  - GPSPingSerializer                                 → solo data, persiste HistorialUbicacion

Nota sobre Google Maps:
  Las coordenadas se almacenan aquí (lat/lng en HistorialUbicacion).
  La visualización en mapa se hace en React con la Google Maps JS API.
  El GPS en tiempo real usará el WebSocket Consumer (siguiente fase).
"""
from __future__ import annotations

import logging
from typing import Any

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from .models import (
    BitacoraViaje,
    Evidencia,
    HistorialUbicacion,
    Notificacion,
    ParadaViaje,
    Viaje,
    StatusViaje,
    STATUS_ACTIVOS,
)
from .serializer import (
    BitacoraViajeSerializer,
    EvidenciaCreateSerializer,
    EvidenciaSerializer,
    GPSPingSerializer,
    HistorialUbicacionSerializer,
    NotificacionSerializer,
    ParadaViajeCreateSerializer,
    ParadaViajeSerializer,
    ViajeCreateSerializer,
    ViajeDetailSerializer,
    ViajeListSerializer,
    ViajeUpdateStatusSerializer,
)

logger = logging.getLogger("viajes.views")

ROL_SUPERADMIN  = "superadmin"
ROL_LOGISTICA   = "logistica"
ROL_OPERADOR    = "operador"
ROLES_ESCRITURA = {ROL_SUPERADMIN, ROL_LOGISTICA}


#  Permisos 

class PermisosViaje(permissions.BasePermission):
    """
    - Lectura      → cualquier autenticado
    - Crear viaje  → logística / superadmin
    - Cambiar status → logística / superadmin / operador asignado al viaje
    - Eliminar     → solo superadmin (viajes PREVIEW únicamente)
    """

    message = "No tienes permiso para esta acción sobre viajes."

    def has_permission(self, request: Request, view: Any) -> bool:
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request: Request, view: Any, obj: Viaje) -> bool:
        if request.method in permissions.SAFE_METHODS:
            return True
        rol = getattr(request.user, "rol", None)
        if rol in ROLES_ESCRITURA:
            return True
        # Operador solo puede actuar sobre su propio viaje
        if rol == ROL_OPERADOR:
            return obj.operador_id == getattr(request.user, "operador_id", None)
        return False


#  Mixin serializer por acción

class SerializerPorAccion:
    serializer_classes: dict[str, type] = {}

    def get_serializer_class(self) -> type:  # type: ignore[override]
        return self.serializer_classes.get(self.action, super().get_serializer_class())  # type: ignore[misc]


#  ViajeViewSet

class ViajeViewSet(SerializerPorAccion, viewsets.ModelViewSet):
    """
    list            GET    /viajes/
    create          POST   /viajes/                              (logística/superadmin)
    retrieve        GET    /viajes/{id}/
    update          PUT    /viajes/{id}/                         (logística/superadmin)
    partial_update  PATCH  /viajes/{id}/
    destroy         DELETE /viajes/{id}/                         (solo superadmin, solo PREVIEW)

    cambiar_status  POST   /viajes/{id}/cambiar-status/
    gps_ping        POST   /viajes/{id}/gps-ping/               (operador — HTTP fallback)
    ubicacion       GET    /viajes/{id}/ubicacion/              (historial GPS)
    bitacora        GET    /viajes/{id}/bitacora/
    notificaciones  GET    /viajes/{id}/notificaciones/
    marcar_leida    POST   /viajes/{id}/notificaciones/{nid}/marcar-leida/
    """

    permission_classes = [PermisosViaje]
    filter_backends    = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields   = ["status", "cliente", "operador", "unidad"]
    search_fields      = ["folio", "referencia_cliente", "cliente__nombre_corto"]
    ordering_fields    = ["folio", "fecha_carga_programada", "creado_en"]
    ordering           = ["-creado_en"]

    serializer_class   = ViajeListSerializer
    serializer_classes = {
        "list":           ViajeListSerializer,
        "retrieve":       ViajeDetailSerializer,
        "create":         ViajeCreateSerializer,
        "update":         ViajeCreateSerializer,
        "partial_update": ViajeCreateSerializer,
    }

    def get_queryset(self):  # type: ignore[override]
        qs = Viaje.objects.all()

        if self.action == "list":
            # ViajeListSerializer.coordenadas_actuales → ultima_ubicacion (campo o property)
            # cliente_nombre, operador_nombre, unidad_codigo → select_related
            return (
                qs.select_related("cliente", "operador", "unidad", "ruta")
                  .only(
                      "id", "folio", "status",
                      "fecha_carga_programada", "fecha_descarga_programada",
                      "tipo_carga", "precio_viaje", "creado_en",
                      "ultima_ubicacion",
                      "cliente__nombre_corto",
                      "operador__nombre", "operador__apellido_paterno",
                      "unidad__codigo",
                  )
            )

        if self.action == "retrieve":
            # ViajeDetailSerializer: paradas + bitacora completo
            return (
                qs.select_related(
                    "cliente", "operador", "unidad", "ruta",
                    "cerrado_por", "creado_por",
                )
                .prefetch_related(
                    "paradas__evidencias__subida_por",
                    "bitacora__usuario",
                )
            )

        if self.action == "cambiar_status":
            return qs.select_related("operador", "unidad").only(
                "id", "folio", "status",
                "operador__id", "unidad__id",
            )

        if self.action == "gps_ping":
            return qs.filter(status__in=STATUS_ACTIVOS).only("id", "status", "operador_id")

        if self.action == "ubicacion":
            return qs.only("id", "folio")

        if self.action in ("bitacora", "notificaciones"):
            return qs.only("id", "folio")

        return qs

    #  Restricciones de escritura

    def _solo_roles_escritura(self, request: Request) -> None:
        if getattr(request.user, "rol", None) not in ROLES_ESCRITURA:
            raise PermissionDenied("Solo logística o superadmin pueden realizar esta acción.")

    def perform_create(self, serializer: serializers.Serializer) -> None:
        self._solo_roles_escritura(self.request)
        # CONTRATO: ViajeCreateSerializer.create usa context['request'].user como creado_por
        viaje = serializer.save()
        logger.info("viaje.creado", extra={"folio": viaje.folio, "user": self.request.user.email})

    def perform_destroy(self, instance: Viaje) -> None:
        if getattr(self.request.user, "rol", None) != ROL_SUPERADMIN:
            raise PermissionDenied("Solo superadmin puede eliminar viajes.")
        if instance.status != StatusViaje.PREVIEW:
            raise ValidationError("Solo se pueden eliminar viajes en estado PREVIEW.")
        logger.warning("viaje.eliminado", extra={"folio": instance.folio, "user": self.request.user.email})
        instance.delete()

    #  @action: cambiar_status 

    @action(detail=True, methods=["post"], url_path="cambiar-status")
    @transaction.atomic
    def cambiar_status(self, request: Request, pk: str | None = None) -> Response:
        """
        POST /viajes/{id}/cambiar-status/
        body: { nuevo_status, comentario? }

        CONTRATO: ViajeUpdateStatusSerializer requiere context['viaje'] + context['request']
        """
        viaje: Viaje = self.get_object()

        ser = ViajeUpdateStatusSerializer(
            data=request.data,
            context={"viaje": viaje, "request": request},
        )
        ser.is_valid(raise_exception=True)

        status_anterior = viaje.status
        nuevo_status    = ser.validated_data["nuevo_status"]
        comentario      = ser.validated_data.get("comentario", "")

        viaje.status = nuevo_status
        # Timestamps automáticos según transición
        if nuevo_status == StatusViaje.CARGADO_EN_TRANSITO:
            viaje.fecha_carga_real = timezone.now()
        elif nuevo_status in (StatusViaje.OPERADOR_FINALIZA, StatusViaje.TERMINADO):
            viaje.fecha_descarga_real = timezone.now()
        elif nuevo_status == StatusViaje.CERRADO:
            viaje.fecha_cierre  = timezone.now()
            viaje.cerrado_por   = request.user

        viaje.save()

        BitacoraViaje.objects.create(
            viaje=viaje,
            usuario=request.user,
            descripcion=comentario or f"Status cambiado por {request.user.email}",
            status_anterior=status_anterior,
            status_nuevo=nuevo_status,
        )

        logger.info(
            "viaje.status",
            extra={"folio": viaje.folio, "de": status_anterior, "a": nuevo_status, "user": request.user.email},
        )
        return Response(
            {"detail": f"{status_anterior} → {nuevo_status}", "folio": viaje.folio},
            status=status.HTTP_200_OK,
        )

    # @action: gps_ping (HTTP fallback — WebSocket es el canal principal) 

    @action(detail=True, methods=["post"], url_path="gps-ping")
    def gps_ping(self, request: Request, pk: str | None = None) -> Response:
        """
        POST /viajes/{id}/gps-ping/
        body: { latitud, longitud, velocidad? }

        Persiste en HistorialUbicacion y actualiza ultima_ubicacion del viaje.
        El canal principal será WebSocket (siguiente fase).
        Solo el operador asignado puede hacer ping.
        """
        viaje: Viaje = self.get_object()

        # Solo operador asignado o logística
        rol = getattr(request.user, "rol", None)
        if rol == ROL_OPERADOR and viaje.operador_id != getattr(request.user, "operador_id", None):
            raise PermissionDenied("Solo el operador asignado puede enviar ping GPS.")
        if rol not in ROLES_ESCRITURA and rol != ROL_OPERADOR:
            raise PermissionDenied("Sin permiso para enviar ping GPS.")

        if viaje.status not in STATUS_ACTIVOS:
            return Response(
                {"detail": "El viaje no está activo."},
                status=status.HTTP_409_CONFLICT,
            )

        ser = GPSPingSerializer(data=request.data)
        ser.is_valid(raise_exception=True)

        HistorialUbicacion.objects.create(
            viaje=viaje,
            latitud=ser.validated_data["latitud"],
            longitud=ser.validated_data["longitud"],
            velocidad=ser.validated_data.get("velocidad"),
        )

        # Actualizar cache de última ubicación en el viaje
        viaje.ultima_ubicacion = {
            "lat": float(ser.validated_data["latitud"]),
            "lng": float(ser.validated_data["longitud"]),
        }
        viaje.save(update_fields=["ultima_ubicacion"])

        return Response({"detail": "Ubicación registrada."}, status=status.HTTP_201_CREATED)

    #  @action: ubicacion (historial GPS) 

    @action(detail=True, methods=["get"], url_path="ubicacion")
    def ubicacion(self, request: Request, pk: str | None = None) -> Response:
        """
        GET /viajes/{id}/ubicacion/
        Retorna el historial de coordenadas. React lo usará para dibujar la ruta en Maps.
        """
        viaje: Viaje = self.get_object()
        limite = int(request.query_params.get("limite", 200))
        qs     = (
            HistorialUbicacion.objects.filter(viaje=viaje)
            .only("latitud", "longitud", "velocidad", "registrado_en")
            .order_by("-registrado_en")[:limite]
        )
        return Response(HistorialUbicacionSerializer(qs, many=True).data)

    #  @action: bitacora 

    @action(detail=True, methods=["get"], url_path="bitacora")
    def bitacora(self, request: Request, pk: str | None = None) -> Response:
        """GET /viajes/{id}/bitacora/"""
        viaje: Viaje = self.get_object()
        qs = (
            BitacoraViaje.objects.filter(viaje=viaje)
            .select_related("usuario")
            .order_by("-creado_en")
        )
        return Response(BitacoraViajeSerializer(qs, many=True).data)

    #  @action: notificaciones 

    @action(detail=True, methods=["get"], url_path="notificaciones")
    def notificaciones(self, request: Request, pk: str | None = None) -> Response:
        """GET /viajes/{id}/notificaciones/   ?solo_no_leidas=true"""
        viaje: Viaje = self.get_object()
        qs = Notificacion.objects.filter(viaje=viaje).order_by("-creado_en")
        if request.query_params.get("solo_no_leidas") == "true":
            qs = qs.filter(leida=False)
        return Response(NotificacionSerializer(qs, many=True).data)

    @action(
        detail=True,
        methods=["post"],
        url_path=r"notificaciones/(?P<nid>[^/.]+)/marcar-leida",
    )
    def marcar_notificacion_leida(self, request: Request, pk: str | None = None, nid: str | None = None) -> Response:
        """POST /viajes/{id}/notificaciones/{nid}/marcar-leida/"""
        viaje: Viaje = self.get_object()
        notif = get_object_or_404(Notificacion, pk=nid, viaje=viaje)
        notif.leida = True
        notif.save(update_fields=["leida"])
        return Response({"detail": "Notificación marcada como leída."})


#  ParadaViajeViewSet 

class ParadaViajeViewSet(viewsets.ModelViewSet):
    """
    GET/POST   /viajes/{viaje_pk}/paradas/
    PUT/PATCH  /viajes/{viaje_pk}/paradas/{id}/
    DELETE     /viajes/{viaje_pk}/paradas/{id}/

    Acciones extra:
      POST /viajes/{viaje_pk}/paradas/{id}/llegar/
      POST /viajes/{viaje_pk}/paradas/{id}/salir/
    """

    permission_classes = [PermisosViaje]
    filter_backends    = [filters.OrderingFilter]
    ordering           = ["orden"]

    def get_serializer_class(self) -> type:
        if self.action in ("create", "update", "partial_update"):
            return ParadaViajeCreateSerializer
        return ParadaViajeSerializer

    def get_queryset(self):
        qs = ParadaViaje.objects.filter(viaje_id=self.kwargs["viaje_pk"])
        if self.action == "retrieve":
            return qs.prefetch_related("evidencias__subida_por")
        return qs.order_by("orden")

    def perform_create(self, serializer: serializers.Serializer) -> None:
        viaje = get_object_or_404(Viaje, pk=self.kwargs["viaje_pk"])
        serializer.save(viaje=viaje)

    #  llegar

    @action(detail=True, methods=["post"], url_path="llegar")
    def llegar(self, request: Request, viaje_pk: str | None = None, pk: str | None = None) -> Response:
        """POST /viajes/{viaje_pk}/paradas/{id}/llegar/"""
        parada: ParadaViaje = self.get_object()
        if parada.hora_llegada:
            return Response({"detail": "Ya se registró llegada a esta parada."}, status=status.HTTP_409_CONFLICT)
        parada.hora_llegada = timezone.now()
        parada.save(update_fields=["hora_llegada"])
        return Response({"detail": "Llegada registrada.", "hora_llegada": parada.hora_llegada})

    #  salir 

    @action(detail=True, methods=["post"], url_path="salir")
    def salir(self, request: Request, viaje_pk: str | None = None, pk: str | None = None) -> Response:
        """POST /viajes/{viaje_pk}/paradas/{id}/salir/"""
        parada: ParadaViaje = self.get_object()
        if not parada.hora_llegada:
            return Response({"detail": "Registra la llegada antes de marcar salida."}, status=status.HTTP_400_BAD_REQUEST)
        parada.hora_salida = timezone.now()
        parada.save(update_fields=["hora_salida"])
        return Response({"detail": "Salida registrada.", "hora_salida": parada.hora_salida})


#  EvidenciaViewSet 

class EvidenciaViewSet(viewsets.ModelViewSet):
    """
    GET/POST   /viajes/{viaje_pk}/paradas/{parada_pk}/evidencias/
    DELETE     /viajes/{viaje_pk}/paradas/{parada_pk}/evidencias/{id}/  → solo superadmin/logística
    """

    permission_classes = [PermisosViaje]

    def get_serializer_class(self) -> type:
        if self.action == "create":
            return EvidenciaCreateSerializer
        return EvidenciaSerializer

    def get_queryset(self):
        return (
            Evidencia.objects.filter(
                parada_id=self.kwargs["parada_pk"],
                parada__viaje_id=self.kwargs["viaje_pk"],
            )
            .select_related("subida_por")
            .order_by("creado_en")
        )

    def perform_create(self, serializer: serializers.Serializer) -> None:
        parada = get_object_or_404(
            ParadaViaje,
            pk=self.kwargs["parada_pk"],
            viaje_id=self.kwargs["viaje_pk"],
        )
        evidencia = serializer.save(parada=parada, subida_por=self.request.user)
        logger.info("evidencia.subida", extra={"ev": evidencia.pk, "tipo": evidencia.tipo, "user": self.request.user.email})

    def perform_destroy(self, instance: Evidencia) -> None:
        if getattr(self.request.user, "rol", None) not in ROLES_ESCRITURA:
            raise PermissionDenied("Solo logística o superadmin pueden eliminar evidencias.")
        logger.warning("evidencia.eliminada", extra={"ev": instance.pk, "user": self.request.user.email})
        instance.delete()