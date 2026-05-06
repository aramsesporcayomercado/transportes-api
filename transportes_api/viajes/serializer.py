from __future__ import annotations

import uuid
from decimal import Decimal
from django.utils import timezone
from rest_framework import serializers

from .models import (
    Viaje,
    ParadaViaje,
    Evidencia,
    HistorialUbicacion,
    BitacoraViaje,
    Notificacion,
    StatusViaje,
    STATUS_ACTIVOS,
)


# ─────────────────────────────────────────────
# FIX #2 — TRANSICIONES fuera de la clase
# Constante de módulo, inmutable, sin riesgo de mutación en runtime
# ─────────────────────────────────────────────

TRANSICIONES_VALIDAS: dict[str, list[str]] = {
    StatusViaje.PREVIEW:              [StatusViaje.DOCUMENTADO, StatusViaje.CANCELADO, StatusViaje.FLETE_FALSO],
    StatusViaje.DOCUMENTADO:          [StatusViaje.ACEPTADO, StatusViaje.CANCELADO],
    StatusViaje.ACEPTADO:             [StatusViaje.EN_TRANSITO_CARGA, StatusViaje.CANCELADO],
    StatusViaje.EN_TRANSITO_CARGA:    [StatusViaje.LLEGADA_ORIGEN],
    StatusViaje.LLEGADA_ORIGEN:       [StatusViaje.ESPERA_CARGA, StatusViaje.CARGANDO],
    StatusViaje.ESPERA_CARGA:         [StatusViaje.CARGANDO],
    StatusViaje.CARGANDO:             [StatusViaje.CARGADO_EN_TRANSITO],
    StatusViaje.CARGADO_EN_TRANSITO:  [StatusViaje.LLEGADA_PARADA, StatusViaje.LLEGADA_DESTINO],
    StatusViaje.LLEGADA_PARADA:       [StatusViaje.CARGADO_EN_TRANSITO, StatusViaje.LLEGADA_DESTINO],
    StatusViaje.LLEGADA_DESTINO:      [StatusViaje.ESPERA_DESCARGA, StatusViaje.DESCARGANDO],
    StatusViaje.ESPERA_DESCARGA:      [StatusViaje.DESCARGANDO],
    StatusViaje.DESCARGANDO:          [StatusViaje.OPERADOR_FINALIZA],
    StatusViaje.OPERADOR_FINALIZA:    [StatusViaje.COMPROBANTE_ENTREGADO, StatusViaje.TERMINADO],
    StatusViaje.COMPROBANTE_ENTREGADO:[StatusViaje.TERMINADO],
    StatusViaje.TERMINADO:            [StatusViaje.CERRADO],
    StatusViaje.ROBO_PARCIAL:         [StatusViaje.CERRADO],
    StatusViaje.ROBO_TOTAL:           [StatusViaje.CERRADO],
}


# ─────────────────────────────────────────────
# SERIALIZERS DE APOYO
# ─────────────────────────────────────────────

class EvidenciaSerializer(serializers.ModelSerializer):
    subida_por_email = serializers.CharField(
        source='subida_por.email', read_only=True
    )

    class Meta:
        model  = Evidencia
        fields = [
            'id', 'tipo', 'archivo', 'notas',
            'subida_por_email', 'creado_en',
        ]
        read_only_fields = ['id', 'creado_en', 'subida_por_email']


class EvidenciaCreateSerializer(serializers.ModelSerializer):

    class Meta:
        model  = Evidencia
        fields = ['tipo', 'archivo', 'notas']

    def validate_tipo(self, value: str) -> str:
        if value == Evidencia.TipoEvidencia.PDF and not self.initial_data.get('archivo'):
            raise serializers.ValidationError(
                'Un documento PDF requiere un archivo adjunto.'
            )
        return value

    def create(self, validated_data: dict) -> Evidencia:
        return Evidencia.objects.create(**validated_data)


class ParadaViajeSerializer(serializers.ModelSerializer):
    """
    Parada con sus evidencias anidadas — para lectura en el detalle del viaje.
    """
    evidencias   = EvidenciaSerializer(many=True, read_only=True)
    status_label = serializers.CharField(source='get_status_display', read_only=True)

    class Meta:
        model  = ParadaViaje
        fields = [
            'id', 'orden', 'nombre', 'direccion',
            'latitud', 'longitud',
            'status', 'status_label',
            'hora_cita', 'hora_llegada', 'hora_salida',
            'notas', 'evidencias',
        ]
        read_only_fields = ['id', 'status_label', 'evidencias']


class ParadaViajeCreateSerializer(serializers.ModelSerializer):
    punto_id = serializers.UUIDField(required=False, allow_null=True)

    class Meta:
        model  = ParadaViaje
        fields = [
            'punto_id', 'nombre', 'direccion',
            'latitud', 'longitud', 'orden',
            'hora_cita', 'notas',
        ]

    def validate_orden(self, value: int) -> int:
        if value < 1:
            raise serializers.ValidationError('El orden debe ser mayor a 0.')
        return value

    def validate(self, attrs: dict) -> dict:
        if not attrs.get('punto_id') and not attrs.get('nombre', '').strip():
            raise serializers.ValidationError({
                'nombre': 'Si no hay punto registrado, el nombre de la parada es obligatorio.'
            })
        return attrs


class HistorialUbicacionSerializer(serializers.ModelSerializer):
    """Solo lectura — se escribe vía WebSocket."""

    class Meta:
        model  = HistorialUbicacion
        fields = ['latitud', 'longitud', 'velocidad', 'registrado_en']
        read_only_fields = fields


class BitacoraViajeSerializer(serializers.ModelSerializer):
    """Registro inmutable. Solo lectura total."""
    usuario_email         = serializers.CharField(source='usuario.email', read_only=True)
    status_anterior_label = serializers.SerializerMethodField()
    status_nuevo_label    = serializers.SerializerMethodField()

    class Meta:
        model  = BitacoraViaje
        fields = [
            'id', 'usuario_email', 'descripcion',
            'status_anterior', 'status_anterior_label',
            'status_nuevo',    'status_nuevo_label',
            'creado_en',
        ]
        read_only_fields = fields

    def get_status_anterior_label(self, obj: BitacoraViaje) -> str:
        if not obj.status_anterior:
            return ''
        try:
            return StatusViaje(obj.status_anterior).label
        except ValueError:
            return obj.status_anterior

    def get_status_nuevo_label(self, obj: BitacoraViaje) -> str:
        if not obj.status_nuevo:
            return ''
        try:
            return StatusViaje(obj.status_nuevo).label
        except ValueError:
            return obj.status_nuevo


class NotificacionSerializer(serializers.ModelSerializer):
    tipo_label = serializers.CharField(source='get_tipo_display', read_only=True)

    class Meta:
        model  = Notificacion
        fields = ['id', 'tipo', 'tipo_label', 'mensaje', 'leida', 'creado_en']
        read_only_fields = ['id', 'tipo_label', 'creado_en']


# ─────────────────────────────────────────────
# VIAJE — SERIALIZERS PRINCIPALES
# ─────────────────────────────────────────────

class ViajeListSerializer(serializers.ModelSerializer):
    """
    Vista compacta para listados (mapa, dashboard).

    CONTRATO — la view debe usar:
        Viaje.objects.select_related('cliente', 'operador', 'unidad', 'ruta')
    Sin esto, cada campo source='x.y' dispara una query adicional (N+1).
    """
    status_label         = serializers.CharField(source='get_status_display', read_only=True)
    cliente_nombre       = serializers.CharField(source='cliente.nombre_corto', read_only=True)
    operador_nombre      = serializers.CharField(source='operador.nombre_completo', read_only=True)
    unidad_codigo        = serializers.CharField(source='unidad.codigo', read_only=True)
    esta_activo          = serializers.BooleanField(read_only=True)
    coordenadas_actuales = serializers.SerializerMethodField()

    class Meta:
        model  = Viaje
        fields = [
            'id', 'folio', 'status', 'status_label', 'esta_activo',
            'cliente_nombre', 'operador_nombre', 'unidad_codigo',
            'tipo_carga', 'precio_viaje',
            'fecha_carga_programada', 'fecha_descarga_programada',
            'coordenadas_actuales', 'creado_en',
        ]
        read_only_fields = fields

    def get_coordenadas_actuales(self, obj: Viaje) -> dict | None:
        coords = obj.coordenadas_actuales
        if coords:
            return {'lat': coords[0], 'lng': coords[1]}
        return None


class ViajeDetailSerializer(serializers.ModelSerializer):
    """
    Vista completa — paradas + bitácora.

    CONTRATO — la view debe usar:
        Viaje.objects.select_related('cliente', 'operador', 'unidad', 'ruta', 'cerrado_por', 'creado_por')
                     .prefetch_related('paradas__evidencias', 'bitacora__usuario')
    """
    status_label         = serializers.CharField(source='get_status_display', read_only=True)
    cliente_nombre       = serializers.CharField(source='cliente.nombre_corto', read_only=True)
    operador_nombre      = serializers.CharField(source='operador.nombre_completo', read_only=True)
    unidad_codigo        = serializers.CharField(source='unidad.codigo', read_only=True)
    esta_activo          = serializers.BooleanField(read_only=True)
    coordenadas_actuales = serializers.SerializerMethodField()

    # FIX #5 — SerializerMethodField para campos opcionales
    # CharField(source='ruta.nombre', default=None) puede devolver None donde DRF espera str
    ruta_nombre       = serializers.SerializerMethodField()
    cerrado_por_email = serializers.SerializerMethodField()
    creado_por_email  = serializers.SerializerMethodField()

    paradas  = ParadaViajeSerializer(many=True, read_only=True)
    bitacora = BitacoraViajeSerializer(many=True, read_only=True)

    class Meta:
        model  = Viaje
        fields = [
            'id', 'folio', 'status', 'status_label', 'esta_activo',
            'cliente', 'cliente_nombre',
            'operador', 'operador_nombre',
            'unidad', 'unidad_codigo',
            'ruta', 'ruta_nombre',
            'fecha_carga_programada', 'fecha_descarga_programada',
            'fecha_carga_real', 'fecha_descarga_real',
            'coordenadas_actuales', 'ultima_ubicacion',
            'tipo_carga', 'precio_viaje', 'referencia_cliente', 'indicaciones',
            'cerrado_por_email', 'fecha_cierre',
            'creado_por_email', 'creado_en', 'actualizado_en',
            'paradas', 'bitacora',
        ]
        read_only_fields = [
            'id', 'folio', 'status_label', 'esta_activo',
            'cliente_nombre', 'operador_nombre', 'unidad_codigo',
            'ruta_nombre', 'cerrado_por_email', 'creado_por_email',
            'fecha_carga_real', 'fecha_descarga_real',
            'coordenadas_actuales', 'ultima_ubicacion',
            'creado_en', 'actualizado_en',
            'paradas', 'bitacora',
        ]

    def get_coordenadas_actuales(self, obj: Viaje) -> dict | None:
        coords = obj.coordenadas_actuales
        return {'lat': coords[0], 'lng': coords[1]} if coords else None

    def get_ruta_nombre(self, obj: Viaje) -> str | None:
        return obj.ruta.nombre if obj.ruta else None

    def get_cerrado_por_email(self, obj: Viaje) -> str | None:
        return obj.cerrado_por.email if obj.cerrado_por else None

    def get_creado_por_email(self, obj: Viaje) -> str | None:
        return obj.creado_por.email if obj.creado_por else None


class ViajeCreateSerializer(serializers.ModelSerializer):
    """
    Crea un viaje. Solo logística puede llamar este endpoint.
    Las paradas son opcionales al crear — se agregan después si se necesita.
    """
    paradas = ParadaViajeCreateSerializer(many=True, required=False)

    class Meta:
        model  = Viaje
        fields = [
            'cliente', 'unidad', 'operador', 'ruta',
            'fecha_carga_programada', 'fecha_descarga_programada',
            'tipo_carga', 'precio_viaje', 'referencia_cliente', 'indicaciones',
            'paradas',
        ]

    def validate(self, attrs: dict) -> dict:
        unidad   = attrs.get('unidad')
        operador = attrs.get('operador')

        if Viaje.objects.filter(unidad=unidad, status__in=STATUS_ACTIVOS).exists():
            raise serializers.ValidationError({
                'unidad': f'La unidad {unidad.codigo} ya tiene un viaje activo.'
            })

        if Viaje.objects.filter(operador=operador, status__in=STATUS_ACTIVOS).exists():
            raise serializers.ValidationError({
                'operador': f'{operador.nombre_completo} ya tiene un viaje activo.'
            })

        ruta = attrs.get('ruta')
        if ruta and ruta.cliente != attrs.get('cliente'):
            raise serializers.ValidationError({
                'ruta': 'La ruta no pertenece al cliente seleccionado.'
            })

        return attrs

    def create(self, validated_data: dict) -> Viaje:
        paradas_data = validated_data.pop('paradas', [])
        request      = self.context.get('request')

        viaje = Viaje.objects.create(
            creado_por=request.user if request else None,
            **validated_data,
        )

        for idx, parada_data in enumerate(paradas_data, start=1):
            punto_id = parada_data.pop('punto_id', None)
            ParadaViaje.objects.create(
                viaje=viaje,
                punto_id=punto_id,
                orden=parada_data.get('orden', idx),
                **{k: v for k, v in parada_data.items() if k != 'orden'},
            )

        BitacoraViaje.objects.create(
            viaje=viaje,
            usuario=request.user if request else None,
            descripcion='Viaje creado.',
            status_nuevo=StatusViaje.PREVIEW,
        )

        return viaje


class ViajeUpdateStatusSerializer(serializers.Serializer):
    """
    Cambio de status con validación de transiciones.
    Usa TRANSICIONES_VALIDAS definida a nivel de módulo (fix #2).
    """
    nuevo_status = serializers.ChoiceField(choices=StatusViaje.choices)
    comentario   = serializers.CharField(required=False, allow_blank=True, max_length=500)

    def validate_nuevo_status(self, value: str) -> str:
        viaje         = self.context.get('viaje')
        request       = self.context.get('request')
        status_actual = viaje.status

        # Robos: solo logística/superadmin desde cualquier status activo
        if value in [StatusViaje.ROBO_PARCIAL, StatusViaje.ROBO_TOTAL]:
            rol = getattr(getattr(request, 'user', None), 'rol', '')
            if rol not in ('logistica', 'superadmin'):
                raise serializers.ValidationError(
                    'Solo logística puede registrar un robo.'
                )
            return value

        permitidos = TRANSICIONES_VALIDAS.get(status_actual, [])
        if value not in permitidos:
            raise serializers.ValidationError(
                f'No se puede pasar de "{status_actual}" a "{value}". '
                f'Transiciones permitidas: {permitidos or ["ninguna"]}'
            )
        return value


class GPSPingSerializer(serializers.Serializer):
    """
    Ping de ubicación GPS desde la app del operador.
    Recibido vía WebSocket, validado aquí antes de guardar.
    """
    latitud   = serializers.DecimalField(max_digits=10, decimal_places=7)
    longitud  = serializers.DecimalField(max_digits=10, decimal_places=7)
    velocidad = serializers.DecimalField(
        max_digits=6, decimal_places=2,
        required=False, allow_null=True
    )

    def validate_latitud(self, value: Decimal) -> Decimal:
        if not (Decimal('-90') <= value <= Decimal('90')):
            raise serializers.ValidationError('Latitud fuera de rango (-90 a 90).')
        return value

    def validate_longitud(self, value: Decimal) -> Decimal:
        if not (Decimal('-180') <= value <= Decimal('180')):
            raise serializers.ValidationError('Longitud fuera de rango (-180 a 180).')
        return value
