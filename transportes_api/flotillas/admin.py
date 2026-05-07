from django.contrib import admin
from .models import Unidad, PlacasUnidad, DimensionesUnidad, DocumentoUnidad, AsignacionOperador

class PlacasInline(admin.StackedInline):
    model  = PlacasUnidad
    extra  = 0

class DimensionesInline(admin.StackedInline):
    model  = DimensionesUnidad
    extra  = 0

@admin.register(Unidad)
class UnidadAdmin(admin.ModelAdmin):
    list_display  = ['codigo', 'descripcion', 'tipo', 'status', 'es_externa']
    list_filter   = ['tipo', 'status', 'es_externa']
    search_fields = ['codigo', 'descripcion', 'no_serie']
    inlines       = [PlacasInline, DimensionesInline]

@admin.register(AsignacionOperador)
class AsignacionOperadorAdmin(admin.ModelAdmin):
    list_display  = ['unidad', 'operador', 'fecha_inicio', 'activa']
    list_filter   = ['activa']