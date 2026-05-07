from django.contrib import admin
from .models import Cliente, ContactoCliente, Punto, Ruta, ParadaRuta

class ContactoClienteInline(admin.TabularInline):
    model  = ContactoCliente
    extra  = 1

class PuntoInline(admin.TabularInline):
    model  = Punto
    extra  = 1
    fields = ['nombre', 'tipo', 'ciudad', 'estado', 'latitud', 'longitud', 'activo']

@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display  = ['codigo', 'nombre_corto', 'tipo', 'telefono', 'activo']
    list_filter   = ['tipo', 'activo']
    search_fields = ['codigo', 'nombre_corto', 'nombre_fiscal', 'rfc']
    inlines       = [ContactoClienteInline, PuntoInline]

@admin.register(Punto)
class PuntoAdmin(admin.ModelAdmin):
    list_display  = ['nombre', 'cliente', 'tipo', 'ciudad', 'estado', 'activo']
    list_filter   = ['tipo', 'activo']
    search_fields = ['nombre', 'ciudad', 'estado']

@admin.register(Ruta)
class RutaAdmin(admin.ModelAdmin):
    list_display  = ['nombre', 'cliente', 'tipo_viaje', 'activa']
    list_filter   = ['tipo_viaje', 'activa']
    search_fields = ['nombre']