from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import Usuario

@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display  = ['email', 'get_full_name', 'rol', 'activo']
    list_filter   = ['rol', 'activo']
    search_fields = ['email', 'first_name', 'last_name']
    ordering      = ['email']
    fieldsets     = (
        (None,          {'fields': ('email', 'password')}),
        ('Información', {'fields': ('first_name', 'last_name', 'telefono', 'foto')}),
        ('Rol y acceso',{'fields': ('rol', 'activo', 'is_staff', 'is_superuser')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'username', 'password1', 'password2', 'rol'),
        }),
    )