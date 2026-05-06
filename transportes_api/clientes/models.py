import uuid
from django.db import models


class Cliente(models.Model):
    """
    Cliente de la empresa. Un cliente puede tener múltiples puntos
    de origen/destino y rutas frecuentes.
    Se vincula opcionalmente a un Usuario para que pueda consultar
    sus viajes en Nanobot o en el portal.
    """

    class TipoCliente(models.TextChoices):
        NACIONAL        = 'nacional',       'Nacional'
        INTERNACIONAL   = 'internacional',  'Internacional'

    id              = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    usuario         = models.OneToOneField(
        'usuarios.Usuario',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='perfil_cliente'
    )
    codigo          = models.CharField(max_length=30, unique=True, db_index=True)
    nombre_fiscal   = models.CharField(max_length=300, db_index=True)
    nombre_corto    = models.CharField(max_length=100)
    rfc             = models.CharField(max_length=13, blank=True)
    tipo            = models.CharField(max_length=20, choices=TipoCliente.choices, default=TipoCliente.NACIONAL)
    telefono        = models.CharField(max_length=20, blank=True)
    email           = models.EmailField(blank=True)
    foto            = models.ImageField(upload_to='clientes/fotos/', blank=True, null=True)
    activo          = models.BooleanField(default=True, db_index=True)
    indicaciones    = models.TextField(blank=True, help_text='Indicaciones generales para operadores')

    # Auditoría
    creado_en       = models.DateTimeField(auto_now_add=True)
    actualizado_en  = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'clientes'
        verbose_name = 'Cliente'
        verbose_name_plural = 'Clientes'
        ordering = ['nombre_corto']
        indexes = [
            models.Index(fields=['activo']),
            models.Index(fields=['codigo']),
        ]

    def __str__(self) -> str:
        return f'{self.codigo} — {self.nombre_corto}'


class ContactoCliente(models.Model):
    cliente      = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name='contactos')
    nombre       = models.CharField(max_length=200)
    departamento = models.CharField(max_length=100, blank=True)
    email        = models.EmailField(blank=True)
    telefono     = models.CharField(max_length=20, blank=True)
    es_principal = models.BooleanField(default=False)

    class Meta:
        db_table = 'clientes_contactos'

    def __str__(self) -> str:
        return f'{self.nombre} — {self.cliente.nombre_corto}'


class Punto(models.Model):
    """
    Ubicación geográfica asociada a un cliente.
    Puede ser origen, destino o parada intermedia.
    Guarda coordenadas para mostrar en el mapa y calcular geocercas.
    """

    class TipoPunto(models.TextChoices):
        ORIGEN              = 'origen',             'Origen / Recolección'
        DESTINO             = 'destino',            'Destino / Descarga'
        PARADA_AUTORIZADA   = 'parada_autorizada',  'Parada Autorizada'

    id              = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cliente         = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name='puntos')
    nombre          = models.CharField(max_length=200, db_index=True)
    tipo            = models.CharField(max_length=25, choices=TipoPunto.choices, db_index=True)

    # Dirección
    calle           = models.CharField(max_length=300)
    numero_ext      = models.CharField(max_length=20, blank=True)
    numero_int      = models.CharField(max_length=20, blank=True)
    colonia         = models.CharField(max_length=200, blank=True)
    ciudad          = models.CharField(max_length=100, blank=True)
    estado          = models.CharField(max_length=100, blank=True)
    cp              = models.CharField(max_length=10, blank=True)
    pais            = models.CharField(max_length=100, default='México')
    referencia      = models.TextField(blank=True)

    # Coordenadas GPS (para el mapa y geocercas)
    latitud         = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    longitud        = models.DecimalField(max_digits=10, decimal_places=7, null=True, blank=True)
    geocerca_metros = models.PositiveIntegerField(default=300, help_text='Radio de geocerca en metros')

    # Operación
    tiempo_operacion_hrs = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    indicaciones    = models.TextField(blank=True)
    activo          = models.BooleanField(default=True)

    creado_en       = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'clientes_puntos'
        verbose_name = 'Punto'
        verbose_name_plural = 'Puntos'
        ordering = ['cliente', 'nombre']
        indexes = [
            models.Index(fields=['cliente', 'tipo']),
            models.Index(fields=['tipo', 'activo']),
        ]

    def __str__(self) -> str:
        return f'{self.nombre} ({self.get_tipo_display()}) — {self.cliente.nombre_corto}'

    @property
    def coordenadas(self) -> tuple | None:
        if self.latitud and self.longitud:
            return (float(self.latitud), float(self.longitud))
        return None

    @property
    def direccion_completa(self) -> str:
        partes = filter(None, [
            self.calle,
            self.numero_ext,
            self.colonia,
            self.ciudad,
            self.estado,
            self.cp,
        ])
        return ', '.join(partes)


class Ruta(models.Model):
    """
    Plantilla de ruta reutilizable. COMPLETAMENTE OPCIONAL.
    Si el viaje de hoy es diferente al de siempre, creas el viaje
    directamente sin necesidad de una ruta plantilla.
    La ruta solo existe para ahorrar tiempo en recorridos frecuentes.
    """

    class TipoViaje(models.TextChoices):
        LOCAL    = 'local',    'Local'
        FORANEO  = 'foraneo',  'Foráneo'

    id              = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cliente         = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name='rutas')
    nombre          = models.CharField(max_length=200, db_index=True)
    tipo_viaje      = models.CharField(max_length=20, choices=TipoViaje.choices, default=TipoViaje.LOCAL)
    tipo_carga      = models.CharField(max_length=100, blank=True)

    # Datos calculados por Google Maps al crear la ruta
    kms_estimados           = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    tiempo_estimado_min     = models.PositiveIntegerField(null=True, blank=True, help_text='Tiempo en minutos')
    kms_optimizados         = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    tiempo_optimizado_min   = models.PositiveIntegerField(null=True, blank=True)
    ruta_optimizada         = models.BooleanField(default=False)

    activa          = models.BooleanField(default=True)
    creado_en       = models.DateTimeField(auto_now_add=True)
    actualizado_en  = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'clientes_rutas'
        verbose_name = 'Ruta'
        verbose_name_plural = 'Rutas'
        ordering = ['cliente', 'nombre']

    def __str__(self) -> str:
        return f'{self.nombre} — {self.cliente.nombre_corto}'


class ParadaRuta(models.Model):
    """
    Paradas de una ruta plantilla, ordenadas.
    Cada parada apunta a un Punto del cliente.
    """

    ruta    = models.ForeignKey(Ruta, on_delete=models.CASCADE, related_name='paradas')
    punto   = models.ForeignKey(Punto, on_delete=models.CASCADE, related_name='en_rutas')
    orden   = models.PositiveSmallIntegerField()
    notas   = models.TextField(blank=True)

    class Meta:
        db_table = 'clientes_paradas_ruta'
        verbose_name = 'Parada de Ruta'
        ordering = ['ruta', 'orden']
        unique_together = [('ruta', 'orden')]

    def __str__(self) -> str:
        return f'{self.ruta.nombre} — Parada {self.orden}: {self.punto.nombre}'
