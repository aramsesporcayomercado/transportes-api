import uuid
from django.db import models
from django.core.validators import MinValueValidator


class TipoUnidad(models.TextChoices):
    TRACTOCAMION = 'tractocamion', 'Tractocamión'
    TORTON       = 'torton',       'Tórtón'
    RABON        = 'rabon',        'Rabón'
    CAMIONETA    = 'camioneta',    'Camioneta'
    OTRO         = 'otro',         'Otro'


class TipoCombustible(models.TextChoices):
    DIESEL      = 'diesel',     'Diesel'
    GASOLINA    = 'gasolina',   'Gasolina'
    GAS         = 'gas',        'Gas'
    ELECTRICO   = 'electrico',  'Eléctrico'
    HIBRIDO     = 'hibrido',    'Híbrido'


class StatusUnidad(models.TextChoices):
    ACTIVA      = 'activa',     'Activa'
    INACTIVA    = 'inactiva',   'Inactiva'
    TALLER      = 'taller',     'En taller'
    BAJA        = 'baja',       'Baja'


class UnidadManager(models.Manager):
    def activas(self):
        return self.filter(status=StatusUnidad.ACTIVA)

    def propias(self):
        return self.filter(es_externa=False)

    def externas(self):
        return self.filter(es_externa=True)

    def disponibles(self):
        """Activas y no asignadas a un viaje en curso."""
        return self.activas().exclude(
            viajes__status__in=['en_transito', 'cargando', 'descargando']
        )

    def con_operador(self):
        return self.prefetch_related('asignaciones__operador')


class Unidad(models.Model):
    """
    Unidad de tracción. Puede ser propia o externa (prestada de otra empresa).
    Los campos de dimensiones, llantas y motor son opcionales para unidades
    externas donde no siempre se tiene toda la info.
    """

    id               = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    codigo           = models.CharField(max_length=30, unique=True, db_index=True)
    descripcion      = models.CharField(max_length=200)
    tipo             = models.CharField(max_length=20, choices=TipoUnidad.choices, db_index=True)
    modelo           = models.CharField(max_length=100, blank=True)
    anio             = models.PositiveSmallIntegerField(null=True, blank=True)
    color            = models.CharField(max_length=50, blank=True)
    no_serie         = models.CharField(max_length=100, blank=True)
    ident_satelital  = models.CharField(max_length=100, blank=True)
    ident_convoy     = models.CharField(max_length=100, blank=True)
    tipo_combustible = models.CharField(max_length=20, choices=TipoCombustible.choices, default=TipoCombustible.DIESEL)
    catalogo_sat     = models.CharField(max_length=100, blank=True, help_text='Clave SAT del tipo de unidad')
    status           = models.CharField(max_length=20, choices=StatusUnidad.choices, default=StatusUnidad.ACTIVA, db_index=True)

    # Externas
    es_externa       = models.BooleanField(default=False, db_index=True)
    empresa_externa  = models.CharField(max_length=200, blank=True)

    # Flags especiales
    es_hazmat        = models.BooleanField(default=False, verbose_name='Unidad HazMat')
    es_permisionada  = models.BooleanField(default=False, verbose_name='Permisionada')

    # Auditoría
    creado_en        = models.DateTimeField(auto_now_add=True)
    actualizado_en   = models.DateTimeField(auto_now=True)
    creado_por = models.ForeignKey('usuarios.Usuario', on_delete=models.SET_NULL, null=True, blank=True, related_name='unidades_creadas')

    objects = UnidadManager()

    class Meta:
        db_table = 'flotillas_unidades'
        verbose_name = 'Unidad'
        verbose_name_plural = 'Unidades'
        ordering = ['codigo']
        indexes = [
            models.Index(fields=['status', 'es_externa']),
            models.Index(fields=['tipo', 'status']),
        ]

    def __str__(self) -> str:
        return f'{self.codigo} — {self.descripcion}'

    @property
    def operador_actual(self):
        """Retorna el operador actualmente asignado, si existe."""
        asignacion = self.asignaciones.filter(activa=True).select_related('operador').first()
        return asignacion.operador if asignacion else None


class PlacasUnidad(models.Model):
    """
    Separamos placas y permisos en tabla propia para mantener
    el historial de placas y no saturar el modelo principal.
    """

    class OrigenPlacas(models.TextChoices):
        NACIONAL    = 'nacional',    'Nacional'
        EXTRANJERO  = 'extranjero',  'Extranjero'

    unidad                   = models.OneToOneField(Unidad, on_delete=models.CASCADE, related_name='placas')
    placas_mx                = models.CharField(max_length=20, blank=True)
    vencimiento_placas_mx    = models.DateField(null=True, blank=True)
    placas_eua               = models.CharField(max_length=20, blank=True)
    vencimiento_placas_eua   = models.DateField(null=True, blank=True)
    origen_placas            = models.CharField(max_length=20, choices=OrigenPlacas.choices, blank=True)
    propietario              = models.CharField(max_length=200, blank=True)

    # Verificaciones
    venc_verificacion_fisica = models.DateField(null=True, blank=True)
    venc_verificacion_ambiental = models.DateField(null=True, blank=True)

    # Permiso SCT
    permiso_sct              = models.CharField(max_length=100, blank=True)
    seguro_medio_ambiental   = models.CharField(max_length=200, blank=True)
    no_medio_ambiental       = models.CharField(max_length=100, blank=True)

    # Otros
    tarjeta_iave             = models.CharField(max_length=100, blank=True)
    tarjeta_epass            = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = 'flotillas_placas'
        verbose_name = 'Placas de Unidad'

    def __str__(self) -> str:
        return f'Placas {self.unidad.codigo}'


class DimensionesUnidad(models.Model):
    """Datos físicos y mecánicos de la unidad."""

    unidad              = models.OneToOneField(Unidad, on_delete=models.CASCADE, related_name='dimensiones')
    largo_m             = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    ancho_m             = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    alto_m              = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    capacidad_kg        = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    ejes                = models.PositiveSmallIntegerField(null=True, blank=True)

    # Motor
    tipo_motor          = models.CharField(max_length=100, blank=True)
    tipo_transmision    = models.CharField(max_length=100, blank=True)
    capacidad_tanque_l  = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    rendimiento_min     = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, help_text='km/l mínimo')
    rendimiento_max     = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, help_text='km/l máximo')
    odometro_actual     = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, help_text='km actuales')
    observaciones       = models.TextField(blank=True)

    class Meta:
        db_table = 'flotillas_dimensiones'
        verbose_name = 'Dimensiones de Unidad'

    def __str__(self) -> str:
        return f'Dimensiones {self.unidad.codigo}'


class DocumentoUnidad(models.Model):
    """
    Documentos adjuntos a una unidad (póliza de seguro, permiso, etc.).
    Diseñado para ser extensible — cualquier tipo de documento.
    """

    class TipoDocumento(models.TextChoices):
        SEGURO      = 'seguro',     'Póliza de seguro'
        PERMISO     = 'permiso',    'Permiso'
        VERIFICACION = 'verificacion', 'Verificación'
        OTRO        = 'otro',       'Otro'

    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    unidad      = models.ForeignKey(Unidad, on_delete=models.CASCADE, related_name='documentos')
    tipo        = models.CharField(max_length=30, choices=TipoDocumento.choices)
    nombre      = models.CharField(max_length=200)
    archivo     = models.FileField(upload_to='flotillas/documentos/')
    vencimiento = models.DateField(null=True, blank=True)
    notas       = models.TextField(blank=True)
    subido_en   = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'flotillas_documentos'
        verbose_name = 'Documento de Unidad'
        ordering = ['-subido_en']

    def __str__(self) -> str:
        return f'{self.get_tipo_display()} — {self.unidad.codigo}'


class AsignacionOperador(models.Model):
    """
    M:M entre Unidad y Operador con historial.
    Una unidad puede tener varios operadores en el tiempo,
    y un operador puede manejar varias unidades (si la suya está en taller).
    Solo puede haber UNA asignación activa por unidad.
    """

    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    unidad      = models.ForeignKey(Unidad, on_delete=models.CASCADE, related_name='asignaciones')
    operador    = models.ForeignKey(
        'operadores.Operador',
        on_delete=models.CASCADE,
        related_name='asignaciones_unidad'
    )
    fecha_inicio = models.DateField()
    fecha_fin    = models.DateField(null=True, blank=True)
    activa       = models.BooleanField(default=True, db_index=True)
    notas        = models.TextField(blank=True)
    creado_en    = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'flotillas_asignaciones'
        verbose_name = 'Asignación Operador-Unidad'
        verbose_name_plural = 'Asignaciones'
        ordering = ['-fecha_inicio']
        indexes = [
            models.Index(fields=['unidad', 'activa']),
            models.Index(fields=['operador', 'activa']),
        ]
        # Solo una asignación activa por unidad
        constraints = [
            models.UniqueConstraint(
                fields=['unidad'],
                condition=models.Q(activa=True),
                name='unique_asignacion_activa_por_unidad'
            )
        ]

    def __str__(self) -> str:
        return f'{self.unidad.codigo} → {self.operador}'

    def save(self, *args, **kwargs):
        # Al activar esta asignación, desactivar las anteriores de la misma unidad
        if self.activa:
            AsignacionOperador.objects.filter(
                unidad=self.unidad, activa=True
            ).exclude(pk=self.pk).update(activa=False)
        super().save(*args, **kwargs)
