import uuid
from django.db import models
from django.conf import settings


class StatusViaje(models.TextChoices):
    """
    Ciclo de vida completo de un viaje.
    Los 'a' son opcionales/alternativos según el PDF de referencia.
    """
    PREVIEW                     = 'preview',                    'Preview'
    FLETE_FALSO                 = 'flete_falso',                'Flete en falso'
    VIAJE_ACCESORIAL            = 'viaje_accesorial',           'Viaje accesorial'
    CANCELADO                   = 'cancelado',                  'Cancelado'
    DOCUMENTADO                 = 'documentado',                'Documentado'
    ACEPTADO                    = 'aceptado',                   'Aceptado'
    EN_TRANSITO_CARGA           = 'en_transito_carga',          'En tránsito a carga'
    LLEGADA_ORIGEN              = 'llegada_origen',             'Llegada origen'
    ESPERA_CARGA                = 'espera_carga',               'Espera carga'
    CARGANDO                    = 'cargando',                   'Cargando'
    CARGADO_EN_TRANSITO         = 'cargado_en_transito',        'Cargado en tránsito'
    LLEGADA_PARADA              = 'llegada_parada',             'Llegada parada obligatoria'
    LLEGADA_DESTINO             = 'llegada_destino',            'Llegada destino'
    ESPERA_DESCARGA             = 'espera_descarga',            'Espera descarga'
    DESCARGANDO                 = 'descargando',                'Descargando'
    OPERADOR_FINALIZA           = 'operador_finaliza',          'Operador finaliza viaje'
    COMPROBANTE_ENTREGADO       = 'comprobante_entregado',      'Comprobante entregado'
    TERMINADO                   = 'terminado',                  'Terminado'
    CERRADO                     = 'cerrado',                    'Cerrado'
    ROBO_PARCIAL                = 'robo_parcial',               'Robo parcial'
    ROBO_TOTAL                  = 'robo_total',                 'Robo total'


# Status considerados "activos" para queries frecuentes
STATUS_ACTIVOS = [
    StatusViaje.EN_TRANSITO_CARGA,
    StatusViaje.LLEGADA_ORIGEN,
    StatusViaje.ESPERA_CARGA,
    StatusViaje.CARGANDO,
    StatusViaje.CARGADO_EN_TRANSITO,
    StatusViaje.LLEGADA_PARADA,
    StatusViaje.LLEGADA_DESTINO,
    StatusViaje.ESPERA_DESCARGA,
    StatusViaje.DESCARGANDO,
]


class ViajeManager(models.Manager):
    def activos(self):
        return self.filter(status__in=STATUS_ACTIVOS)

    def del_operador(self, operador):
        return self.filter(operador=operador)

    def del_cliente(self, cliente):
        return self.filter(cliente=cliente)

    def con_todo(self):
        """Para el mapa y listados — evita N+1."""
        return self.select_related(
            'cliente', 'unidad', 'operador', 'ruta'
        ).prefetch_related('paradas__punto')


class Viaje(models.Model):
    """
    Instancia concreta de un viaje.
    La ruta es OPCIONAL — si es un recorrido nuevo ese día,
    se crean las paradas directamente sin plantilla.
    """

    id              = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    folio           = models.CharField(max_length=30, unique=True, db_index=True)

    # Relaciones principales
    cliente         = models.ForeignKey(
        'clientes.Cliente', on_delete=models.PROTECT, related_name='viajes'
    )
    unidad          = models.ForeignKey(
        'flotillas.Unidad', on_delete=models.PROTECT, related_name='viajes'
    )
    operador        = models.ForeignKey(
        'operadores.Operador', on_delete=models.PROTECT, related_name='viajes_asignados'
    )
    # Ruta plantilla OPCIONAL
    ruta            = models.ForeignKey(
        'clientes.Ruta',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='viajes'
    )

    status          = models.CharField(
        max_length=30, choices=StatusViaje.choices,
        default=StatusViaje.PREVIEW, db_index=True
    )

    # Fechas planificadas
    fecha_carga_programada      = models.DateTimeField(null=True, blank=True)
    fecha_descarga_programada   = models.DateTimeField(null=True, blank=True)
    # Fechas reales (se llenan automáticamente al cambiar status)
    fecha_carga_real            = models.DateTimeField(null=True, blank=True)
    fecha_descarga_real         = models.DateTimeField(null=True, blank=True)

    # Ubicación GPS actual del camión (actualizada vía WebSocket)
    ubicacion_lat   = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    ubicacion_lng   = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    ultima_ubicacion = models.DateTimeField(null=True, blank=True)

    # Tipo de carga y precio
    tipo_carga      = models.CharField(max_length=100, blank=True)
    precio_viaje    = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    referencia_cliente = models.CharField(max_length=100, blank=True)
    indicaciones    = models.TextField(blank=True)

    # Cierre — solo logística puede cerrar
    cerrado_por     = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='viajes_cerrados'
    )
    fecha_cierre    = models.DateTimeField(null=True, blank=True)

    # Auditoría
    creado_por      = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='viajes_creados'
    )
    creado_en       = models.DateTimeField(auto_now_add=True)
    actualizado_en  = models.DateTimeField(auto_now=True)

    objects = ViajeManager()

    class Meta:
        db_table = 'viajes'
        verbose_name = 'Viaje'
        verbose_name_plural = 'Viajes'
        ordering = ['-creado_en']
        indexes = [
            models.Index(fields=['status', 'creado_en']),
            models.Index(fields=['cliente', 'status']),
            models.Index(fields=['operador', 'status']),
            models.Index(fields=['unidad', 'status']),
        ]

    def __str__(self) -> str:
        return f'{self.folio} — {self.cliente.nombre_corto} ({self.get_status_display()})'

    @property
    def esta_activo(self) -> bool:
        return self.status in STATUS_ACTIVOS

    @property
    def coordenadas_actuales(self) -> tuple | None:
        if self.ubicacion_lat and self.ubicacion_lng:
            return (float(self.ubicacion_lat), float(self.ubicacion_lng))
        return None

    def save(self, *args, **kwargs):
        # Autogenerar folio si no tiene
        if not self.folio:
            from django.utils import timezone
            prefix = 'FV'
            fecha  = timezone.now().strftime('%Y%m%d')
            count  = Viaje.objects.filter(
                creado_en__date=timezone.now().date()
            ).count() + 1
            self.folio = f'{prefix}-{fecha}-{count:04d}'
        super().save(*args, **kwargs)


class ParadaViaje(models.Model):
    """
    Paradas concretas de ESTE viaje específico.
    Si viene de una ruta plantilla se copian aquí,
    pero pueden modificarse sin afectar la plantilla.
    Si no hay plantilla, se crean directamente aquí.
    """

    class StatusParada(models.TextChoices):
        PENDIENTE   = 'pendiente',  'Pendiente'
        EN_CAMINO   = 'en_camino',  'En camino'
        LLEGADA     = 'llegada',    'Llegada'
        COMPLETADA  = 'completada', 'Completada'
        OMITIDA     = 'omitida',    'Omitida'

    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    viaje       = models.ForeignKey(Viaje, on_delete=models.CASCADE, related_name='paradas')
    # Punto del cliente (opcional — si es una parada nueva sin punto registrado)
    punto       = models.ForeignKey(
        'clientes.Punto',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='en_viajes'
    )

    # Si no hay punto registrado, guardamos la dirección directamente
    nombre          = models.CharField(max_length=200)
    direccion       = models.CharField(max_length=300, blank=True)
    latitud         = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitud        = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)

    orden           = models.PositiveSmallIntegerField()
    status          = models.CharField(max_length=20, choices=StatusParada.choices, default=StatusParada.PENDIENTE, db_index=True)

    # Horarios
    hora_cita       = models.DateTimeField(null=True, blank=True)
    hora_llegada    = models.DateTimeField(null=True, blank=True)
    hora_salida     = models.DateTimeField(null=True, blank=True)
    notas           = models.TextField(blank=True)

    class Meta:
        db_table = 'viajes_paradas'
        verbose_name = 'Parada de Viaje'
        ordering = ['viaje', 'orden']
        unique_together = [('viaje', 'orden')]
        indexes = [
            models.Index(fields=['viaje', 'status']),
        ]

    def __str__(self) -> str:
        return f'{self.viaje.folio} — Parada {self.orden}: {self.nombre}'


class Evidencia(models.Model):
    """
    Evidencias que sube el operador desde la app móvil en cada parada.
    Fotos, PDFs de facturas/tickets, o notas de texto.
    """

    class TipoEvidencia(models.TextChoices):
        FOTO        = 'foto',       'Fotografía'
        PDF         = 'pdf',        'Documento PDF'
        TEXTO       = 'texto',      'Nota de texto'

    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    parada      = models.ForeignKey(ParadaViaje, on_delete=models.CASCADE, related_name='evidencias')
    tipo        = models.CharField(max_length=10, choices=TipoEvidencia.choices)
    archivo     = models.FileField(upload_to='viajes/evidencias/', blank=True, null=True)
    notas       = models.TextField(blank=True)
    subida_por  = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True
    )
    creado_en   = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'viajes_evidencias'
        ordering = ['-creado_en']

    def __str__(self) -> str:
        return f'{self.get_tipo_display()} — {self.parada}'


class HistorialUbicacion(models.Model):
    """
    Rastro GPS completo del viaje para reproducir la ruta
    ante cualquier incidencia. Se escribe cada N segundos
    desde la app móvil del operador vía WebSocket.
    """

    viaje       = models.ForeignKey(Viaje, on_delete=models.CASCADE, related_name='historial_gps')
    latitud     = models.DecimalField(max_digits=10, decimal_places=7)
    longitud    = models.DecimalField(max_digits=10, decimal_places=7)
    velocidad   = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, help_text='km/h')
    registrado_en = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'viajes_historial_gps'
        ordering = ['viaje', 'registrado_en']
        indexes = [
            models.Index(fields=['viaje', 'registrado_en']),
        ]

    def __str__(self) -> str:
        return f'{self.viaje.folio} — GPS {self.registrado_en}'


class BitacoraViaje(models.Model):
    """
    Registro inmutable de todos los cambios del viaje.
    Nadie puede borrar estos registros — solo insertar.
    """

    viaje       = models.ForeignKey(Viaje, on_delete=models.CASCADE, related_name='bitacora')
    usuario     = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True
    )
    descripcion = models.TextField()
    status_anterior = models.CharField(max_length=30, blank=True)
    status_nuevo    = models.CharField(max_length=30, blank=True)
    creado_en   = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'viajes_bitacora'
        ordering = ['viaje', 'creado_en']
        # Nadie puede actualizar ni borrar — solo insertar
        default_permissions = ('add', 'view')

    def __str__(self) -> str:
        return f'{self.viaje.folio} — {self.creado_en}'


class Notificacion(models.Model):
    """
    Notificaciones del sistema — en app y por email.
    """

    class TipoNotificacion(models.TextChoices):
        VIAJE_INICIADO      = 'viaje_iniciado',     'Viaje iniciado'
        EN_CAMINO           = 'en_camino',          'Camión en camino'
        LLEGADA_PROXIMA     = 'llegada_proxima',    'Llegada próxima'
        PARADA_COMPLETADA   = 'parada_completada',  'Parada completada'
        VIAJE_TERMINADO     = 'viaje_terminado',    'Viaje terminado'
        INCIDENCIA          = 'incidencia',         'Incidencia reportada'

    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    viaje       = models.ForeignKey(Viaje, on_delete=models.CASCADE, related_name='notificaciones')
    destinatario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notificaciones'
    )
    tipo        = models.CharField(max_length=30, choices=TipoNotificacion.choices)
    mensaje     = models.TextField()
    leida       = models.BooleanField(default=False, db_index=True)
    email_enviado = models.BooleanField(default=False)
    creado_en   = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'viajes_notificaciones'
        ordering = ['-creado_en']
        indexes = [
            models.Index(fields=['destinatario', 'leida']),
            models.Index(fields=['viaje']),
        ]

    def __str__(self) -> str:
        return f'{self.get_tipo_display()} → {self.destinatario}'
