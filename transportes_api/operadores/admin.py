from django.contrib import admin
from .models import Operador, ContactoEmergenciaOperador, DocumentoOperador

class ContactoEmergenciaInline(admin.TabularInline):
    model  = ContactoEmergenciaOperador
    extra  = 1

@admin.register(Operador)
class OperadorAdmin(admin.ModelAdmin):
    list_display  = ['no_empleado', 'nombre_completo', 'telefono', 'activo']
    list_filter   = ['activo', 'es_permisionario']
    search_fields = ['no_empleado', 'nombre', 'apellido_paterno', 'curp']
    inlines       = [ContactoEmergenciaInline]