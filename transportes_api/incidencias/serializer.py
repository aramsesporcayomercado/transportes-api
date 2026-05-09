from __future__ import annotations

from rest_framework import serializers
from .models import Incidencia, EvidenciaIncidencia, StatusIncidencia



# TRANSICIONES VÁLIDAS 
TRANSICIONES_VALIDAS: dict[str, list[str]] = {
    StatusIncidencia.ABIERTA:    [StatusIncidencia.EN_PROCESO],
    StatusIncidencia.EN_PROCESO: [StatusIncidencia.RESUELTA],
    StatusIncidencia.RESUELTA:   [StatusIncidencia.CERRADA],
}


# EVIDENCIA


class EvidenciaIncidenciaSerializer(serializers.ModelSerializer):
    subida_por_email = serializers.CharField(
        source='subida_por.email', read_only=True
    )

    class Meta:
        model  = EvidenciaIncidencia
        fields = [
            'id', 'tipo', 'archivo', 'notas',
            'subida_por_email', 'creado_en',
        ]
        read_only_fields = fields


class EvidenciaIncidenciaCreateSerializer(serializers.ModelSerializer):

    class Meta:
        model  = EvidenciaIncidencia
        fields = ['tipo', 'archivo', 'notas']

    def validate(self, attrs: dict) -> dict:
        if attrs.get('tipo') == EvidenciaIncidencia.TipoEvidencia.PDF:
            if not attrs.get('archivo'):
                raise serializers.ValidationError({
                    'archivo': 'Un PDF requiere archivo adjunto.'
                })
        return attrs


# INCIDENCIA — LIST


class IncidenciaListSerializer(serializers.ModelSerializer):
    """
    Vista compacta para tabla — logística ve muchas a la vez.
    CONTRATO: view debe usar select_related('operador', 'viaje', 'unidad')
    """
    tipo_label      = serializers.CharField(source='get_tipo_display', read_only=True)
    prioridad_label = serializers.CharField(source='get_prioridad_display', read_only=True)
    status_label    = serializers.CharField(source='get_status_display', read_only=True)

    operador_nombre = serializers.CharField(
        source='operador.nombre_completo', read_only=True
    )
    viaje_folio     = serializers.SerializerMethodField()
    unidad_codigo   = serializers.SerializerMethodField()
    total_evidencias = serializers.SerializerMethodField()

    class Meta:
        model  = Incidencia
        fields = [
            'id', 'tipo', 'tipo_label',
            'prioridad', 'prioridad_label',
            'status', 'status_label',
            'operador_nombre', 'viaje_folio', 'unidad_codigo',
            'descripcion', 'total_evidencias',
            'notificar_cliente', 'creado_en',
        ]
        read_only_fields = fields

    def get_viaje_folio(self, obj: Incidencia) -> str | None:
        return obj.viaje.folio if obj.viaje else None

    def get_unidad_codigo(self, obj: Incidencia) -> str | None:
        return obj.unidad.codigo if obj.unidad else None

    def get_total_evidencias(self, obj: Incidencia) -> int:
        # prefetch_related en la view evita N+1
        return obj.evidencias.count()



# INCIDENCIA — DETAIL


class IncidenciaDetailSerializer(serializers.ModelSerializer):
    """
    Vista completa — evidencias + auditoría completa.
    CONTRATO: view debe usar con_todo() del manager.
    """
    tipo_label      = serializers.CharField(source='get_tipo_display', read_only=True)
    prioridad_label = serializers.CharField(source='get_prioridad_display', read_only=True)
    status_label    = serializers.CharField(source='get_status_display', read_only=True)

    operador_nombre  = serializers.CharField(source='operador.nombre_completo', read_only=True)
    viaje_folio      = serializers.SerializerMethodField()
    unidad_codigo    = serializers.SerializerMethodField()

    creado_por_email  = serializers.SerializerMethodField()
    resuelto_por_email = serializers.SerializerMethodField()
    cerrado_por_email  = serializers.SerializerMethodField()

    evidencias = EvidenciaIncidenciaSerializer(many=True, read_only=True)
    coordenadas = serializers.SerializerMethodField()

    class Meta:
        model  = Incidencia
        fields = [
            'id', 'tipo', 'tipo_label',
            'prioridad', 'prioridad_label',
            'status', 'status_label',
            'operador', 'operador_nombre',
            'viaje', 'viaje_folio',
            'unidad', 'unidad_codigo',
            'descripcion', 'notas_resolucion',
            'coordenadas', 'ubicacion_lat', 'ubicacion_lng',
            'notificar_cliente',
            'evidencias',
            'creado_por_email', 'resuelto_por_email', 'cerrado_por_email',
            'fecha_resolucion', 'fecha_cierre',
            'creado_en', 'actualizado_en',
        ]
        read_only_fields = fields

    def get_viaje_folio(self, obj: Incidencia) -> str | None:
        return obj.viaje.folio if obj.viaje else None

    def get_unidad_codigo(self, obj: Incidencia) -> str | None:
        return obj.unidad.codigo if obj.unidad else None

    def get_creado_por_email(self, obj: Incidencia) -> str | None:
        return obj.creado_por.email if obj.creado_por else None

    def get_resuelto_por_email(self, obj: Incidencia) -> str | None:
        return obj.resuelto_por.email if obj.resuelto_por else None

    def get_cerrado_por_email(self, obj: Incidencia) -> str | None:
        return obj.cerrado_por.email if obj.cerrado_por else None

    def get_coordenadas(self, obj: Incidencia) -> dict | None:
        coords = obj.coordenadas
        return {'lat': coords[0], 'lng': coords[1]} if coords else None



# INCIDENCIA — CREATE


class IncidenciaCreateSerializer(serializers.ModelSerializer):
    """
    Crea una incidencia. operador OBLIGATORIO, viaje y unidad opcionales.
    """

    class Meta:
        model  = Incidencia
        fields = [
            'operador', 'viaje', 'unidad',
            'tipo', 'prioridad', 'descripcion',
            'ubicacion_lat', 'ubicacion_lng',
            'notificar_cliente',
        ]

    def validate(self, attrs: dict) -> dict:
        # Si viene viaje, la unidad y operador deben coincidir
        viaje = attrs.get('viaje')
        if viaje:
            if attrs.get('operador') and viaje.operador != attrs['operador']:
                raise serializers.ValidationError({
                    'operador': 'El operador no coincide con el asignado al viaje.'
                })
            if attrs.get('unidad') and viaje.unidad != attrs['unidad']:
                raise serializers.ValidationError({
                    'unidad': 'La unidad no coincide con la asignada al viaje.'
                })
        return attrs

    def create(self, validated_data: dict) -> Incidencia:
        request = self.context.get('request')
        return Incidencia.objects.create(
            creado_por=request.user if request else None,
            **validated_data,
        )



# INCIDENCIA — UPDATE STATUS


class IncidenciaUpdateStatusSerializer(serializers.Serializer):
    """
    Cambia el status con validación de transiciones.
    Igual al patrón de ViajeUpdateStatusSerializer.
    """
    nuevo_status     = serializers.ChoiceField(choices=StatusIncidencia.choices)
    notas_resolucion = serializers.CharField(required=False, allow_blank=True, max_length=1000)

    def validate_nuevo_status(self, value: str) -> str:
        incidencia    = self.context.get('incidencia')
        status_actual = incidencia.status

        permitidos = TRANSICIONES_VALIDAS.get(status_actual, [])
        if value not in permitidos:
            raise serializers.ValidationError(
                f'No se puede pasar de "{status_actual}" a "{value}". '
                f'Permitidos: {permitidos or ["ninguno"]}'
            )
        return value