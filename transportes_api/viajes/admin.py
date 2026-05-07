from django.contrib import admin
from .models import Viaje, ParadaViaje, HistorialUbicacion, BitacoraViaje, Notificacion

class ParadaViajeInline(admin.TabularInline):
    model  = ParadaViaje
    extra  = 0
    fields = ['orden', 'nombre', 'status', 'hora_cita', 'hora_llegada']

class BitacoraInline(admin.TabularInline):
    model   = BitacoraViaje
    extra   = 0
    fields  = ['usuario', 'descripcion', 'status_anterior', 'status_nuevo', 'creado_en']
    readonly_fields = ['usuario', 'descripcion', 'status_anterior', 'status_nuevo', 'creado_en']
    can_delete = False

@admin.register(Viaje)
class ViajeAdmin(admin.ModelAdmin):
    list_display  = ['folio', 'cliente', 'operador', 'unidad', 'status', 'creado_en']
    list_filter   = ['status']
    search_fields = ['folio', 'referencia_cliente']
    readonly_fields = ['folio', 'creado_en', 'actualizado_en']
    inlines       = [ParadaViajeInline, BitacoraInline]

@admin.register(HistorialUbicacion)
class HistorialUbicacionAdmin(admin.ModelAdmin):
    list_display = ['viaje', 'latitud', 'longitud', 'velocidad', 'registrado_en']
    list_filter  = ['viaje']