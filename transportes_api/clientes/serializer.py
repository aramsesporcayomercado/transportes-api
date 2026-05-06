from __future__ import annotations

from rest_framework import serializers

from .models import (
    Cliente,
    ContactoCliente,
    Punto,
    Ruta,
    ParadaRuta,
)



# SERIALIZERS DE APOYO

class ContactoClienteSerializer(serializers.ModelSerializer):

    class Meta:
        model  = ContactoCliente
        fields = [
            'id', 'nombre', 'departamento',
            'email', 'telefono', 'es_principal',
        ]
        read_only_fields = ['id']

    def validate(self, attrs: dict) -> dict:
        # Si este contacto se marca como principal,
        # verificar que el cliente no tenga ya otro principal
        if attrs.get('es_principal'):
            cliente = self.context.get('cliente')
            qs = ContactoCliente.objects.filter(cliente=cliente, es_principal=True)
            # En update, excluir el propio registro
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError({
                    'es_principal': 'Este cliente ya tiene un contacto principal. Quita ese primero.'
                })
        return attrs


class PuntoSerializer(serializers.ModelSerializer):
    tipo_label       = serializers.CharField(source='get_tipo_display', read_only=True)
    coordenadas      = serializers.SerializerMethodField()
    direccion_completa = serializers.CharField(read_only=True)

    class Meta:
        model  = Punto
        fields = [
            'id', 'nombre', 'tipo', 'tipo_label',
            'calle', 'numero_ext', 'numero_int',
            'colonia', 'ciudad', 'estado', 'cp', 'pais',
            'referencia',
            'latitud', 'longitud', 'geocerca_metros',
            'coordenadas', 'direccion_completa',
            'tiempo_operacion_hrs', 'indicaciones', 'activo',
            'creado_en',
        ]
        read_only_fields = ['id', 'tipo_label', 'coordenadas', 'direccion_completa', 'creado_en']

    def get_coordenadas(self, obj: Punto) -> dict | None:
        coords = obj.coordenadas
        if coords:
            return {'lat': coords[0], 'lng': coords[1]}
        return None

    def validate_geocerca_metros(self, value: int) -> int:
        if value < 50:
            raise serializers.ValidationError('La geocerca mínima es 50 metros.')
        if value > 5000:
            raise serializers.ValidationError('La geocerca máxima es 5,000 metros.')
        return value


class ParadaRutaSerializer(serializers.ModelSerializer):
    """
    Parada dentro de una ruta plantilla — anidada en RutaDetailSerializer.
    """
    punto_nombre   = serializers.CharField(source='punto.nombre', read_only=True)
    punto_tipo     = serializers.CharField(source='punto.get_tipo_display', read_only=True)
    punto_direccion = serializers.CharField(source='punto.direccion_completa', read_only=True)

    class Meta:
        model  = ParadaRuta
        fields = [
            'id', 'orden',
            'punto', 'punto_nombre', 'punto_tipo', 'punto_direccion',
            'notas',
        ]
        read_only_fields = ['id', 'punto_nombre', 'punto_tipo', 'punto_direccion']

    def validate_orden(self, value: int) -> int:
        if value < 1:
            raise serializers.ValidationError('El orden debe ser mayor a 0.')
        return value

# RUTA PLANTILLA


class RutaListSerializer(serializers.ModelSerializer):
    tipo_viaje_label  = serializers.CharField(source='get_tipo_viaje_display', read_only=True)
    total_paradas     = serializers.SerializerMethodField()

    class Meta:
        model  = Ruta
        fields = [
            'id', 'nombre',
            'tipo_viaje', 'tipo_viaje_label',
            'tipo_carga',
            'kms_estimados', 'tiempo_estimado_min',
            'ruta_optimizada', 'activa',
            'total_paradas',
        ]
        read_only_fields = fields

    def get_total_paradas(self, obj: Ruta) -> int:
        # prefetch_related en la view evita N+1
        return obj.paradas.count()


class RutaDetailSerializer(serializers.ModelSerializer):
    tipo_viaje_label = serializers.CharField(source='get_tipo_viaje_display', read_only=True)
    paradas          = ParadaRutaSerializer(many=True, read_only=True)

    class Meta:
        model  = Ruta
        fields = [
            'id', 'nombre',
            'tipo_viaje', 'tipo_viaje_label', 'tipo_carga',
            'kms_estimados', 'tiempo_estimado_min',
            'kms_optimizados', 'tiempo_optimizado_min',
            'ruta_optimizada', 'activa',
            'paradas',
            'creado_en', 'actualizado_en',
        ]
        read_only_fields = ['id', 'tipo_viaje_label', 'paradas', 'creado_en', 'actualizado_en']


class RutaCreateSerializer(serializers.ModelSerializer):
    """
    Crea una ruta plantilla con sus paradas en una sola operación.
    Las paradas son opcionales — se pueden agregar después.
    """
    paradas = ParadaRutaSerializer(many=True, required=False)

    class Meta:
        model  = Ruta
        fields = [
            'nombre', 'tipo_viaje', 'tipo_carga',
            'kms_estimados', 'tiempo_estimado_min',
            'paradas',
        ]

    def validate_paradas(self, paradas: list) -> list:
        ordenes = [p['orden'] for p in paradas]
        if len(ordenes) != len(set(ordenes)):
            raise serializers.ValidationError(
                'Dos paradas no pueden tener el mismo orden.'
            )
        return paradas

    def create(self, validated_data: dict) -> Ruta:
        paradas_data = validated_data.pop('paradas', [])
        cliente      = self.context.get('cliente')

        ruta = Ruta.objects.create(cliente=cliente, **validated_data)

        for parada_data in sorted(paradas_data, key=lambda p: p['orden']):
            ParadaRuta.objects.create(ruta=ruta, **parada_data)

        return ruta



# CLIENTE — SERIALIZER PRINCIPAL

class ClienteListSerializer(serializers.ModelSerializer):
    tipo_label    = serializers.CharField(source='get_tipo_display', read_only=True)
    foto_url      = serializers.SerializerMethodField()
    total_viajes  = serializers.SerializerMethodField()

    class Meta:
        model  = Cliente
        fields = [
            'id', 'codigo', 'nombre_corto', 'nombre_fiscal',
            'tipo', 'tipo_label',
            'telefono', 'email',
            'foto_url', 'activo',
            'total_viajes',
        ]
        read_only_fields = fields

    def get_foto_url(self, obj: Cliente) -> str | None:
        if not obj.foto:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(obj.foto.url) if request else obj.foto.url

    def get_total_viajes(self, obj: Cliente) -> int:
        # Solo los activos — el conteo completo iría en el detalle
        from transportes_api.viajes.models import STATUS_ACTIVOS
        return obj.viajes.filter(status__in=STATUS_ACTIVOS).count()


class ClienteDetailSerializer(serializers.ModelSerializer):
    tipo_label  = serializers.CharField(source='get_tipo_display', read_only=True)
    foto_url    = serializers.SerializerMethodField()
    contactos   = ContactoClienteSerializer(many=True, read_only=True)
    puntos      = PuntoSerializer(many=True, read_only=True)
    rutas       = RutaListSerializer(many=True, read_only=True)

    class Meta:
        model  = Cliente
        fields = [
            'id', 'codigo', 'nombre_fiscal', 'nombre_corto',
            'rfc', 'tipo', 'tipo_label',
            'telefono', 'email', 'foto', 'foto_url',
            'activo', 'indicaciones',
            'contactos', 'puntos', 'rutas',
            'creado_en', 'actualizado_en',
        ]
        read_only_fields = [
            'id', 'tipo_label', 'foto_url',
            'contactos', 'puntos', 'rutas',
            'creado_en', 'actualizado_en',
        ]

    def get_foto_url(self, obj: Cliente) -> str | None:
        if not obj.foto:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(obj.foto.url) if request else obj.foto.url


class ClienteCreateSerializer(serializers.ModelSerializer):

    class Meta:
        model  = Cliente
        fields = [
            'codigo', 'nombre_fiscal', 'nombre_corto',
            'rfc', 'tipo', 'telefono', 'email',
            'foto', 'indicaciones',
        ]

    def validate_codigo(self, value: str) -> str:
        value = value.strip().upper()
        if Cliente.objects.filter(codigo=value).exists():
            raise serializers.ValidationError(
                f'Ya existe un cliente con el código "{value}".'
            )
        return value

    def validate_rfc(self, value: str) -> str:
        value = value.strip().upper()
        if value and Cliente.objects.filter(rfc=value).exists():
            raise serializers.ValidationError(
                f'El RFC "{value}" ya está registrado.'
            )
        return value