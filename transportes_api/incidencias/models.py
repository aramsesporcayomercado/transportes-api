from __future__ import annotations

import uuid
from django.db import models
from django.conf import settings


class TipoIncidencia(models.TextChoices):
    MECANICA   = 'mecanica',   'Falla mecánica'
    ACCIDENTE  = 'accidente',  'Accidente vial'
    ROBO       = 'robo',       'Robo o asalto'
    RETRASO    = 'retraso',    'Retraso en carga/descarga'
    OPERADOR   = 'operador',   'Operador no se presentó'
    OPERATIVA  = 'operativa',  'Incidencia operativa'
    CLIMA      = 'clima',      'Condiciones climáticas'
    OTRO       = 'otro',       'Otro'


class PrioridadIncidencia(models.TextChoices):
    BAJA    = 'baja',    'Baja'
    MEDIA   = 'media',   'Media'
    ALTA    = 'alta',    'Alta'
    CRITICA = 'critica', 'Crítica'


class StatusIncidencia(models.TextChoices):
    ABIERTA    = 'abierta',    'Abierta'
    EN_PROCESO = 'en_proceso', 'En proceso'
    RESUELTA   = 'resuelta',   'Resuelta'
    CERRADA    = 'cerrada',    'Cerrada'


class IncidenciaManager(models.Manager):
    def abiertas(self):
        return self.filter(status=StatusIncidencia.ABIERTA)

    def criticas(self):
        return self.filter(prioridad=PrioridadIncidencia.CRITICA)

    def del_operador(self, operador):
        return self.filter(operador=operador)

    def del_viaje(self, viaje):
        return self.filter(viaje=viaje)

    def con_todo(self):
        return self.select_related(
            'operador', 'viaje', 'unidad',
            'creado_por', 'resuelto_por', 'cerrado_por'
        ).prefetch_related('evidencias')


class Incidencia(models.Model):
    id         = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    # Quién y qué — operador OBLIGATORIO, viaje y unidad opcionales
    operador   = models.ForeignKey(
        'operadores.Operador',
        on_delete=models.PROTECT,
        related_name='incidencias',
    )
    viaje      = models.ForeignKey(
        'viajes.Viaje',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='incidencias',
    )
    unidad     = models.ForeignKey(
        'flotillas.Unidad',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='incidencias',
    )

    tipo       = models.CharField(
        max_length=20, choices=TipoIncidencia.choices, db_index=True
    )
    prioridad  = models.CharField(
        max_length=10,
        choices=PrioridadIncidencia.choices,
        default=PrioridadIncidencia.MEDIA,
        db_index=True,
    )
    status     = models.CharField(
        max_length=15,
        choices=StatusIncidencia.choices,
        default=StatusIncidencia.ABIERTA,
        db_index=True,
    )

    descripcion        = models.TextField()
    notas_resolucion   = models.TextField(blank=True)

    # Dónde ocurrió (opcional — puede ser en CEDIS sin coords)
    ubicacion_lat      = models.DecimalField(
        max_digits=10, decimal_places=7, null=True, blank=True
    )
    ubicacion_lng      = models.DecimalField(
        max_digits=10, decimal_places=7, null=True, blank=True
    )

    notificar_cliente  = models.BooleanField(default=False)

    # Auditoría completa — quién hizo qué y cuándo
    creado_por         = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='incidencias_creadas',
    )
    resuelto_por       = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='incidencias_resueltas',
    )
    cerrado_por        = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='incidencias_cerradas',
    )

    fecha_resolucion   = models.DateTimeField(null=True, blank=True)
    fecha_cierre       = models.DateTimeField(null=True, blank=True)
    creado_en          = models.DateTimeField(auto_now_add=True)
    actualizado_en     = models.DateTimeField(auto_now=True)

    objects = IncidenciaManager()

    class Meta:
        db_table         = 'incidencias'
        verbose_name     = 'Incidencia'
        verbose_name_plural = 'Incidencias'
        ordering         = ['-creado_en']
        indexes          = [
            models.Index(fields=['status', 'prioridad']),
            models.Index(fields=['operador', 'status']),
            models.Index(fields=['viaje', 'status']),
            models.Index(fields=['tipo', 'status']),
            models.Index(fields=['creado_en']),
        ]

    def __str__(self) -> str:
        return f'{self.get_tipo_display()} — {self.operador} ({self.get_status_display()})'

    @property
    def tiene_ubicacion(self) -> bool:
        return bool(self.ubicacion_lat and self.ubicacion_lng)

    @property
    def coordenadas(self) -> tuple | None:
        if self.tiene_ubicacion:
            return (float(self.ubicacion_lat), float(self.ubicacion_lng))
        return None


class EvidenciaIncidencia(models.Model):

    class TipoEvidencia(models.TextChoices):
        FOTO   = 'foto',   'Fotografía'
        PDF    = 'pdf',    'Documento PDF'
        TEXTO  = 'texto',  'Nota de texto'

    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    incidencia  = models.ForeignKey(
        Incidencia,
        on_delete=models.CASCADE,
        related_name='evidencias',
    )
    tipo        = models.CharField(max_length=10, choices=TipoEvidencia.choices)
    archivo     = models.FileField(
        upload_to='incidencias/evidencias/',
        blank=True, null=True
    )
    notas       = models.TextField(blank=True)
    subida_por  = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='evidencias_incidencias',
    )
    creado_en   = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table     = 'incidencias_evidencias'
        verbose_name = 'Evidencia de Incidencia'
        ordering     = ['-creado_en']

    def __str__(self) -> str:
        return f'{self.get_tipo_display()} — {self.incidencia}'