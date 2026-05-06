import uuid
from django.contrib.auth.models import AbstractUser
from django.db import models


class Usuario(AbstractUser):
    """
    Usuario base del sistema. Extiende AbstractUser para mantener
    compatibilidad con el sistema de auth de Django (permisos, admin, etc.)
    El rol define qué puede ver y hacer cada usuario en el sistema.
    """

    class Rol(models.TextChoices):
        SUPERADMIN       = 'superadmin',       'Super Administrador'
        LOGISTICA        = 'logistica',        'Jefa de Logística'
        SUPERVISOR       = 'supervisor',       'Supervisor'
        OPERADOR         = 'operador',         'Operador'
        CLIENTE          = 'cliente',          'Cliente'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    # Usamos email como campo de login en lugar de username
    email    = models.EmailField(unique=True)
    username = models.CharField(max_length=150, blank=True)  # requerido por AbstractUser pero no lo usamos para login

    rol      = models.CharField(max_length=20, choices=Rol.choices, default=Rol.CLIENTE, db_index=True)
    telefono = models.CharField(max_length=20, blank=True)
    foto     = models.ImageField(upload_to='usuarios/fotos/', blank=True, null=True)
    activo   = models.BooleanField(default=True)

    # Auditoría
    creado_en       = models.DateTimeField(auto_now_add=True)
    actualizado_en  = models.DateTimeField(auto_now=True)

    USERNAME_FIELD  = 'email'
    REQUIRED_FIELDS = ['first_name', 'last_name']

    class Meta:
        db_table = 'usuarios'
        verbose_name = 'Usuario'
        verbose_name_plural = 'Usuarios'
        indexes = [
            models.Index(fields=['email']),
            models.Index(fields=['rol', 'activo']),
        ]

    def __str__(self) -> str:
        return f'{self.get_full_name()} ({self.get_rol_display()})'

    @property
    def nombre_completo(self) -> str:
        return self.get_full_name()

    @property
    def es_superadmin(self) -> bool:
        return self.rol == self.Rol.SUPERADMIN

    @property
    def es_logistica(self) -> bool:
        return self.rol == self.Rol.LOGISTICA

    @property
    def es_operador(self) -> bool:
        return self.rol == self.Rol.OPERADOR

    @property
    def puede_gestionar_viajes(self) -> bool:
        """Roles que pueden crear/editar viajes."""
        return self.rol in (self.Rol.SUPERADMIN, self.Rol.LOGISTICA, self.Rol.SUPERVISOR)
