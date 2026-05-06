
from __future__ import annotations

from django.utils import timezone
from rest_framework import serializers

from .models import (
    Operador,
    ContactoEmergenciaOperador,
    DocumentoOperador,
)


class ContactoEmergenciaSerializer(serializers.ModelSerializer):

    class Meta:
        model  = ContactoEmergenciaOperador
        fields = ['id', 'nombre', 'telefono', 'parentesco']
        read_only_fields = ['id']

    def validate(self, attrs: dict) -> dict:
        operador = self.context.get('operador')
        # Máximo 3 contactos de emergencia por operador
        if operador:
            qs = ContactoEmergenciaOperador.objects.filter(operador=operador)
            if self.instance:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.count() >= 3:
                raise serializers.ValidationError(
                    'Un operador puede tener máximo 3 contactos de emergencia.'
                )
        return attrs


class DocumentoOperadorSerializer(serializers.ModelSerializer):
    tipo_label  = serializers.CharField(source='get_tipo_display', read_only=True)
    archivo_url = serializers.SerializerMethodField()

    class Meta:
        model  = DocumentoOperador
        fields = [
            'id', 'tipo', 'tipo_label', 'nombre',
            'archivo', 'archivo_url',
            'descripcion', 'vencimiento', 'subido_en',
        ]
        read_only_fields = ['id', 'tipo_label', 'archivo_url', 'subido_en']

    def get_archivo_url(self, obj: DocumentoOperador) -> str | None:
        if not obj.archivo:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(obj.archivo.url) if request else obj.archivo.url

    def validate_vencimiento(self, value) -> object:
        if value and value < timezone.now().date():
            raise serializers.ValidationError(
                'La fecha de vencimiento no puede ser en el pasado.'
            )
        return value


class OperadorListSerializer(serializers.ModelSerializer):
    nombre_completo      = serializers.CharField(read_only=True)
    unidad_actual_codigo = serializers.SerializerMethodField()
    foto_url             = serializers.SerializerMethodField()

    class Meta:
        model  = Operador
        fields = [
            'id', 'no_empleado', 'nombre_completo',
            'telefono', 'activo', 'es_permisionario',
            'tipo_licencia', 'vencimiento_licencia',
            'foto_url', 'unidad_actual_codigo',
        ]
        read_only_fields = fields

    def get_unidad_actual_codigo(self, obj: Operador) -> str | None:
        unidad = obj.unidad_actual
        return unidad.codigo if unidad else None

    def get_foto_url(self, obj: Operador) -> str | None:
        if not obj.foto:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(obj.foto.url) if request else obj.foto.url


class OperadorDetailSerializer(serializers.ModelSerializer):
    nombre_completo      = serializers.CharField(read_only=True)
    unidad_actual_codigo = serializers.SerializerMethodField()
    foto_url             = serializers.SerializerMethodField()
    contactos_emergencia = ContactoEmergenciaSerializer(many=True, read_only=True)
    documentos           = DocumentoOperadorSerializer(many=True, read_only=True)

    class Meta:
        model  = Operador
        fields = [
            'id', 'no_empleado', 'nombre_completo',
            'nombre', 'apellido_paterno', 'apellido_materno',
            'curp', 'rfc', 'telefono', 'email',
            'fecha_contratacion', 'activo', 'es_permisionario',
            'estado', 'ciudad', 'direccion', 'cp',
            'no_licencia', 'tipo_licencia', 'vencimiento_licencia',
            'foto', 'foto_url',
            'unidad_actual_codigo',
            'contactos_emergencia', 'documentos',
            'creado_en', 'actualizado_en',
        ]
        read_only_fields = [
            'id', 'nombre_completo', 'foto_url',
            'unidad_actual_codigo',
            'contactos_emergencia', 'documentos',
            'creado_en', 'actualizado_en',
        ]

    def get_unidad_actual_codigo(self, obj: Operador) -> str | None:
        unidad = obj.unidad_actual
        return unidad.codigo if unidad else None

    def get_foto_url(self, obj: Operador) -> str | None:
        if not obj.foto:
            return None
        request = self.context.get('request')
        return request.build_absolute_uri(obj.foto.url) if request else obj.foto.url


class OperadorCreateSerializer(serializers.ModelSerializer):

    class Meta:
        model  = Operador
        fields = [
            'no_empleado', 'nombre', 'apellido_paterno', 'apellido_materno',
            'curp', 'rfc', 'telefono', 'email',
            'fecha_contratacion', 'es_permisionario',
            'estado', 'ciudad', 'direccion', 'cp',
            'no_licencia', 'tipo_licencia', 'vencimiento_licencia',
            'foto',
        ]

    def validate_curp(self, value: str) -> str:
        value = value.strip().upper()
        if value and len(value) != 18:
            raise serializers.ValidationError('La CURP debe tener exactamente 18 caracteres.')
        qs = Operador.objects.filter(curp=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if value and qs.exists():
            raise serializers.ValidationError('Esta CURP ya está registrada.')
        return value

    def validate_vencimiento_licencia(self, value) -> object:
        if value and value < timezone.now().date():
            raise serializers.ValidationError(
                'La licencia ya está vencida. Actualiza la fecha antes de registrar el operador.'
            )
        return value

    def validate_no_empleado(self, value: str) -> str:
        value = value.strip().upper()
        qs = Operador.objects.filter(no_empleado=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(
                f'El número de empleado "{value}" ya existe.'
            )
        return value