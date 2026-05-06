import uuid
from django.db import models


class OperadorManager(models.Manager):
    def activos(self):
        return self.filter(activo=True)

    def disponibles(self):
        """Activos y sin viaje en curso actualmente."""
        return self.activos().exclude(
            viajes_asignados__status__in=['en_transito', 'cargando', 'descargando']
        )

    def con_unidad(self):
        return self.prefetch_related('asignaciones_unidad__unidad')


class Operador(models.Model):
    """
    Operador de unidad. Siempre es empleado de la empresa.
    Se vincula a un Usuario del sistema para que pueda hacer login
    y reportar su ubicación desde la app móvil.
    """

    id                  = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    usuario             = models.OneToOneField(
        'usuarios.Usuario',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='perfil_operador'
    )
    no_empleado         = models.CharField(max_length=30, unique=True)
    nombre              = models.CharField(max_length=100, db_index=True)
    apellido_paterno    = models.CharField(max_length=100)
    apellido_materno    = models.CharField(max_length=100, blank=True)
    curp                = models.CharField(max_length=18, unique=True, blank=True)
    rfc                 = models.CharField(max_length=13, blank=True)
    telefono            = models.CharField(max_length=20)
    email               = models.EmailField(blank=True)
    fecha_contratacion  = models.DateField()
    foto                = models.ImageField(upload_to='operadores/fotos/', blank=True, null=True)
    activo              = models.BooleanField(default=True, db_index=True)
    es_permisionario    = models.BooleanField(default=False)

    # Dirección
    estado              = models.CharField(max_length=100, blank=True)
    ciudad              = models.CharField(max_length=100, blank=True)
    direccion           = models.CharField(max_length=300, blank=True)
    cp                  = models.CharField(max_length=10, blank=True)

    # Licencia
    no_licencia         = models.CharField(max_length=50, blank=True)
    tipo_licencia       = models.CharField(max_length=20, blank=True)
    vencimiento_licencia = models.DateField(null=True, blank=True)

    # Auditoría
    creado_en           = models.DateTimeField(auto_now_add=True)
    actualizado_en      = models.DateTimeField(auto_now=True)

    objects = OperadorManager()

    class Meta:
        db_table = 'operadores'
        verbose_name = 'Operador'
        verbose_name_plural = 'Operadores'
        ordering = ['apellido_paterno', 'nombre']
        indexes = [
            models.Index(fields=['activo']),
            models.Index(fields=['no_empleado']),
        ]

    def __str__(self) -> str:
        return f'{self.no_empleado} — {self.nombre} {self.apellido_paterno}'

    @property
    def nombre_completo(self) -> str:
        return f'{self.nombre} {self.apellido_paterno} {self.apellido_materno}'.strip()

    @property
    def unidad_actual(self):
        asignacion = self.asignaciones_unidad.filter(activa=True).select_related('unidad').first()
        return asignacion.unidad if asignacion else None


class ContactoEmergenciaOperador(models.Model):
    operador   = models.ForeignKey(Operador, on_delete=models.CASCADE, related_name='contactos_emergencia')
    nombre     = models.CharField(max_length=200)
    telefono   = models.CharField(max_length=20)
    parentesco = models.CharField(max_length=50, blank=True)

    class Meta:
        db_table = 'operadores_contactos_emergencia'

    def __str__(self) -> str:
        return f'{self.nombre} ({self.parentesco})'


class DocumentoOperador(models.Model):
    class TipoDocumento(models.TextChoices):
        LICENCIA        = 'licencia',       'Licencia de conducir'
        INE             = 'ine',            'INE'
        CURP_DOC        = 'curp',           'CURP'
        COMPROBANTE_DOM = 'domicilio',      'Comprobante de domicilio'
        CONTRATO        = 'contrato',       'Contrato'
        OTRO            = 'otro',           'Otro'

    id          = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    operador    = models.ForeignKey(Operador, on_delete=models.CASCADE, related_name='documentos')
    tipo        = models.CharField(max_length=30, choices=TipoDocumento.choices)
    nombre      = models.CharField(max_length=200)
    archivo     = models.FileField(upload_to='operadores/documentos/')
    descripcion = models.TextField(blank=True)
    vencimiento = models.DateField(null=True, blank=True)
    subido_en   = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'operadores_documentos'
        ordering = ['-subido_en']

    def __str__(self) -> str:
        return f'{self.get_tipo_display()} — {self.operador}'
