from __future__ import annotations

from rest_framework import serializers

from .models import (
    Unidad,
    PlacasUnidad,
    DimensionesUnidad,
    DocumentoUnidad,
    AsignacionOperador,
    StatusUnidad,
)


class PlacasUnidadSerializer(serializers.ModelSerializer):

    class Meta:
        model  = PlacasUnidad
        fields = [
            'placas_mx', 'vencimiento_placas_mx',
            'placas_eua', 'vencimiento_placas_eua',
            'origen_placas', 'propietario',
            'venc_verificacion_fisica', 'venc_verificacion_ambiental',
            'permiso_sct', 'seguro_medio_ambiental', 'no_medio_ambiental',
            'tarjeta_iave', 'tarjeta_epass',
        ]


class DimensionesUnidadSerializer(serializers.ModelSerializer):

    class Meta:
        model  = DimensionesUnidad
        fields = [
            'largo_m', 'ancho_m', 'alto_m', 'capacidad_kg', 'ejes',
            'tipo_motor', 'tipo_transmision',
            'capacidad_tanque_l',
            'rendimiento_min', 'rendimiento_max',
            'odometro_actual', 'observaciones',
        ]


class DocumentoUnidadSerializer(serializers.ModelSerializer):
    tipo_label  = serializers.CharField(source='get_tipo_display', read_only=True)
    archivo_url = serializers.SerializerMethodField()

    class Meta:
        model  = DocumentoUnidad
        fields = [
            'id', 'tipo', 'tipo_label', 'nombre',
            'archivo', 'archivo_url',
            'vencimiento', 'notas', 'subido_en',
        ]
        read_only_fields = ['id', 'tipo_label', 'archivo_url', 'subido_en']

    def get_archivo_url(self, obj: DocumentoUnidad) -> str | None:
        if not obj.archivo:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(obj.archivo.url) if request else obj.archivo.url


class AsignacionOperadorSerializer(serializers.ModelSerializer):
    """Historial de operadores asignados a la unidad — solo lectura."""
    operador_nombre      = serializers.CharField(source='operador.nombre_completo', read_only=True)
    operador_no_empleado = serializers.CharField(source='operador.no_empleado', read_only=True)

    class Meta:
        model  = AsignacionOperador
        fields = [
            'id', 'operador', 'operador_nombre', 'operador_no_empleado',
            'fecha_inicio', 'fecha_fin', 'activa', 'notas', 'creado_en',
        ]
        read_only_fields = ['id', 'operador_nombre', 'operador_no_empleado', 'creado_en']


class AsignacionOperadorCreateSerializer(serializers.ModelSerializer):
    """
    Asigna un operador a una unidad.
    FIX #3 — guard explícito si el contexto 'unidad' llega None.
    """

    class Meta:
        model  = AsignacionOperador
        fields = ['operador', 'fecha_inicio', 'notas']

    def validate(self, attrs: dict) -> dict:
        # FIX #3 — sin este guard filtraría WHERE unidad_id IS NULL (bug silencioso)
        unidad = self.context.get('unidad')
        if unidad is None:
            raise serializers.ValidationError(
                'Contexto de unidad requerido. Este serializer debe usarse '
                'desde el endpoint /flotillas/{id}/asignar-operador/.'
            )

        operador = attrs.get('operador')

        # Solo puede haber una asignación activa por unidad
        asignacion_activa = AsignacionOperador.objects.filter(
            unidad=unidad, activa=True
        ).exclude(operador=operador).first()

        if asignacion_activa:
            raise serializers.ValidationError({
                'unidad': (
                    f'La unidad {unidad.codigo} ya tiene a '
                    f'{asignacion_activa.operador.nombre_completo} asignado. '
                    f'Desasigna primero al operador actual.'
                )
            })

        if not operador.activo:
            raise serializers.ValidationError({
                'operador': f'{operador.nombre_completo} está dado de baja.'
            })

        return attrs

    def create(self, validated_data: dict) -> AsignacionOperador:
        unidad = self.context.get('unidad')
        return AsignacionOperador.objects.create(unidad=unidad, **validated_data)


class UnidadListSerializer(serializers.ModelSerializer):
    """
    Vista compacta para listados y selectores.

    CONTRATO — la view debe usar:
        Unidad.objects.prefetch_related('asignaciones__operador')
    """
    tipo_label             = serializers.CharField(source='get_tipo_display', read_only=True)
    status_label           = serializers.CharField(source='get_status_display', read_only=True)
    operador_actual_nombre = serializers.SerializerMethodField()

    class Meta:
        model  = Unidad
        fields = [
            'id', 'codigo', 'descripcion',
            'tipo', 'tipo_label',
            'status', 'status_label',
            'es_externa', 'empresa_externa',
            'es_hazmat',
            'operador_actual_nombre',
        ]
        read_only_fields = fields

    def get_operador_actual_nombre(self, obj: Unidad) -> str | None:
        op = obj.operador_actual
        return op.nombre_completo if op else None


class UnidadDetailSerializer(serializers.ModelSerializer):
    """
    Vista completa: unidad + placas + dimensiones + documentos + asignaciones.

    CONTRATO — la view debe usar:
        Unidad.objects.select_related('placas', 'dimensiones')
                      .prefetch_related('documentos', 'asignaciones__operador')
    """
    tipo_label             = serializers.CharField(source='get_tipo_display', read_only=True)
    status_label           = serializers.CharField(source='get_status_display', read_only=True)
    combustible_label      = serializers.CharField(source='get_tipo_combustible_display', read_only=True)
    operador_actual_nombre = serializers.SerializerMethodField()

    placas       = PlacasUnidadSerializer(read_only=True)
    dimensiones  = DimensionesUnidadSerializer(read_only=True)
    documentos   = DocumentoUnidadSerializer(many=True, read_only=True)
    asignaciones = AsignacionOperadorSerializer(many=True, read_only=True)

    class Meta:
        model  = Unidad
        fields = [
            'id', 'codigo', 'descripcion',
            'tipo', 'tipo_label',
            'modelo', 'anio', 'color', 'no_serie',
            'ident_satelital', 'ident_convoy',
            'tipo_combustible', 'combustible_label',
            'catalogo_sat', 'status', 'status_label',
            'es_externa', 'empresa_externa',
            'es_hazmat', 'es_permisionada',
            'operador_actual_nombre',
            'placas', 'dimensiones', 'documentos', 'asignaciones',
            'creado_en', 'actualizado_en',
        ]
        read_only_fields = [
            'id', 'tipo_label', 'status_label', 'combustible_label',
            'operador_actual_nombre',
            'placas', 'dimensiones', 'documentos', 'asignaciones',
            'creado_en', 'actualizado_en',
        ]

    def get_operador_actual_nombre(self, obj: Unidad) -> str | None:
        op = obj.operador_actual
        return op.nombre_completo if op else None


class UnidadCreateSerializer(serializers.ModelSerializer):
    """
    Crea una unidad. Placas y dimensiones son opcionales —
    se pueden completar después vía PATCH.
    """
    placas      = PlacasUnidadSerializer(required=False)
    dimensiones = DimensionesUnidadSerializer(required=False)

    class Meta:
        model  = Unidad
        fields = [
            'codigo', 'descripcion', 'tipo',
            'modelo', 'anio', 'color', 'no_serie',
            'ident_satelital', 'ident_convoy',
            'tipo_combustible', 'catalogo_sat',
            'es_externa', 'empresa_externa',
            'es_hazmat', 'es_permisionada',
            'placas', 'dimensiones',
        ]

    def validate_codigo(self, value: str) -> str:
        value = value.strip().upper()
        if Unidad.objects.filter(codigo=value).exists():
            raise serializers.ValidationError(
                f'Ya existe una unidad con el código "{value}".'
            )
        return value

    def validate(self, attrs: dict) -> dict:
        if attrs.get('es_externa') and not attrs.get('empresa_externa', '').strip():
            raise serializers.ValidationError({
                'empresa_externa': 'Las unidades externas requieren el nombre de la empresa.'
            })
        return attrs

    def create(self, validated_data: dict) -> Unidad:
        placas_data      = validated_data.pop('placas', None)
        dimensiones_data = validated_data.pop('dimensiones', None)

        unidad = Unidad.objects.create(**validated_data)

        if placas_data:
            PlacasUnidad.objects.create(unidad=unidad, **placas_data)
        if dimensiones_data:
            DimensionesUnidad.objects.create(unidad=unidad, **dimensiones_data)

        return unidad

    def update(self, instance: Unidad, validated_data: dict) -> Unidad:
        placas_data      = validated_data.pop('placas', None)
        dimensiones_data = validated_data.pop('dimensiones', None)

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        if placas_data:
            PlacasUnidad.objects.update_or_create(unidad=instance, defaults=placas_data)
        if dimensiones_data:
            DimensionesUnidad.objects.update_or_create(unidad=instance, defaults=dimensiones_data)

        return instance


class UnidadStatusSerializer(serializers.Serializer):
    """Cambia solo el status de la unidad con validación de negocio."""
    status = serializers.ChoiceField(choices=StatusUnidad.choices)
    motivo = serializers.CharField(required=False, allow_blank=True, max_length=300)

    def validate(self, attrs: dict) -> dict:
        unidad = self.context.get('unidad')
        if unidad is None:
            raise serializers.ValidationError('Contexto de unidad requerido.')

        if attrs.get('status') == StatusUnidad.BAJA:
            # Import dentro del método para evitar circular — ver viajes/models.py
            from transportes_api.viajes.models import Viaje, STATUS_ACTIVOS
            if Viaje.objects.filter(unidad=unidad, status__in=STATUS_ACTIVOS).exists():
                raise serializers.ValidationError(
                    f'No puedes dar de baja {unidad.codigo} — tiene un viaje activo.'
                )
        return attrs
