from __future__ import annotations

import logging

from django.db import transaction
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import filters, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response


from .models import Incidencia, EvidenciaIncidencia, StatusIncidencia
from .serializer import (
    IncidenciaListSerializer,
    IncidenciaDetailSerializer,
    IncidenciaCreateSerializer,
    IncidenciaUpdateStatusSerializer,
    EvidenciaIncidenciaSerializer,
    EvidenciaIncidenciaCreateSerializer,
)

logger = logging.getLogger(__name__)

ROL_SUPERADMIN = 'superadmin'
ROL_LOGISTICA  = 'logistica'
ROL_OPERADOR   = 'operador'
ROLES_ESCRITURA = {ROL_SUPERADMIN, ROL_LOGISTICA}


class SerializerPorAccion:
    """Mixin reutilizable — igual que en viajes."""
    serializer_classes: dict = {}

    def get_serializer_class(self):
        return self.serializer_classes.get(self.action, self.serializer_class)


class IncidenciaViewSet(SerializerPorAccion, viewsets.ModelViewSet):
    """
    list           GET    /incidencias/
    create         POST   /incidencias/
    retrieve       GET    /incidencias/{id}/
    update         PUT    /incidencias/{id}/
    partial_update PATCH  /incidencias/{id}/
    destroy        DELETE /incidencias/{id}/   (solo superadmin)

    cambiar_status POST   /incidencias/{id}/cambiar-status/
    agregar_evidencia POST /incidencias/{id}/evidencias/
    evidencias     GET    /incidencias/{id}/evidencias/
    """

    filter_backends  = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['status', 'tipo', 'prioridad', 'operador', 'viaje', 'unidad']
    search_fields    = ['descripcion', 'operador__nombre', 'operador__apellido_paterno']
    ordering_fields  = ['creado_en', 'prioridad', 'status']
    ordering         = ['-creado_en']

    serializer_class   = IncidenciaListSerializer
    serializer_classes = {
        'list':           IncidenciaListSerializer,
        'retrieve':       IncidenciaDetailSerializer,
        'create':         IncidenciaCreateSerializer,
        'update':         IncidenciaCreateSerializer,
        'partial_update': IncidenciaCreateSerializer,
    }

    def get_queryset(self):
        qs = Incidencia.objects.all()

        if self.action == 'list':
            return (
                qs.select_related('operador', 'viaje', 'unidad')
                .prefetch_related('evidencias')
                .only(
                    'id', 'tipo', 'prioridad', 'status',
                    'descripcion', 'notificar_cliente', 'creado_en',
                    'operador__nombre', 'operador__apellido_paterno',
                    'viaje__folio', 'unidad__codigo',
                )
            )

        if self.action == 'retrieve':
            return qs.con_todo()

        if self.action == 'cambiar_status':
            return qs.select_related('operador').only(
                'id', 'status', 'operador_id',
                'notas_resolucion',
            )

        return qs

    #  Permisos 

    def _verificar_escritura(self, request: Request) -> None:
        """Solo logística y superadmin pueden crear/editar."""
        rol = getattr(request.user, 'rol', None)
        # El operador solo puede crear incidencias (reportar)
        if self.action == 'create' and rol == ROL_OPERADOR:
            return
        if rol not in ROLES_ESCRITURA:
            raise PermissionDenied('Solo logística o superadmin pueden realizar esta acción.')

    def perform_create(self, serializer: serializers.Serializer) -> None:
        self._verificar_escritura(self.request)
        incidencia = serializer.save()
        logger.info(
            'incidencia.creada',
            extra={
                'id': str(incidencia.id),
                'tipo': incidencia.tipo,
                'user': self.request.user.email,
            }
        )

    def perform_destroy(self, instance: Incidencia) -> None:
        if getattr(self.request.user, 'rol', None) != ROL_SUPERADMIN:
            raise PermissionDenied('Solo superadmin puede eliminar incidencias.')
        logger.warning(
            'incidencia.eliminada',
            extra={'id': str(instance.id), 'user': self.request.user.email}
        )
        instance.delete()

    #  @action: cambiar_status 

    @action(detail=True, methods=['post'], url_path='cambiar-status')
    @transaction.atomic
    def cambiar_status(self, request: Request, pk: str | None = None) -> Response:
        """
        POST /incidencias/{id}/cambiar-status/
        body: { nuevo_status, notas_resolucion? }

        Transiciones:
            abierta → en_proceso → resuelta → cerrada

        Solo logística/superadmin pueden cambiar status.
        Al resolver se registra quién y cuándo.
        Al cerrar solo superadmin.
        """
        incidencia: Incidencia = self.get_object()
        rol = getattr(request.user, 'rol', None)

        if rol not in ROLES_ESCRITURA:
            raise PermissionDenied('Solo logística o superadmin pueden cambiar el status.')

        # Solo superadmin puede cerrar
        nuevo_status_raw = request.data.get('nuevo_status')
        if nuevo_status_raw == StatusIncidencia.CERRADA and rol != ROL_SUPERADMIN:
            raise PermissionDenied('Solo superadmin puede cerrar una incidencia.')

        ser = IncidenciaUpdateStatusSerializer(
            data=request.data,
            context={'incidencia': incidencia, 'request': request},
        )
        ser.is_valid(raise_exception=True)

        status_anterior  = incidencia.status
        nuevo_status     = ser.validated_data['nuevo_status']
        notas            = ser.validated_data.get('notas_resolucion', '')

        incidencia.status = nuevo_status

        if nuevo_status == StatusIncidencia.RESUELTA:
            incidencia.resuelto_por      = request.user
            incidencia.fecha_resolucion  = timezone.now()
            if notas:
                incidencia.notas_resolucion = notas

        elif nuevo_status == StatusIncidencia.CERRADA:
            incidencia.cerrado_por  = request.user
            incidencia.fecha_cierre = timezone.now()

        incidencia.save()

        logger.info(
            'incidencia.status',
            extra={
                'id':   str(incidencia.id),
                'de':   status_anterior,
                'a':    nuevo_status,
                'user': request.user.email,
            }
        )

        return Response(
            {
                'detail': f'{status_anterior} → {nuevo_status}',
                'id':     str(incidencia.id),
            },
            status=status.HTTP_200_OK,
        )

    #  @action: evidencias 

    @action(detail=True, methods=['get', 'post'], url_path='evidencias')
    def evidencias(self, request: Request, pk: str | None = None) -> Response:
        """
        GET  /incidencias/{id}/evidencias/ → lista de evidencias
        POST /incidencias/{id}/evidencias/ → subir evidencia

        El operador puede subir evidencias de sus propias incidencias.
        Logística puede subir en cualquiera.
        """
        incidencia: Incidencia = self.get_object()

        if request.method == 'GET':
            qs  = incidencia.evidencias.all().order_by('-creado_en')
            return Response(EvidenciaIncidenciaSerializer(qs, many=True).data)

        # POST — subir evidencia
        rol = getattr(request.user, 'rol', None)
        if rol == ROL_OPERADOR:
            if incidencia.operador.usuario != request.user:
                raise PermissionDenied('Solo puedes subir evidencias de tus propias incidencias.')

        ser = EvidenciaIncidenciaCreateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        evidencia = EvidenciaIncidencia.objects.create(
            incidencia=incidencia,
            subida_por=request.user,
            **ser.validated_data,
        )

        logger.info(
            'incidencia.evidencia',
            extra={
                'incidencia': str(incidencia.id),
                'tipo':       evidencia.tipo,
                'user':       request.user.email,
            }
        )

        return Response(
            EvidenciaIncidenciaSerializer(evidencia).data,
            status=status.HTTP_201_CREATED,
        )