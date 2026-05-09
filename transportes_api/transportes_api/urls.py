"""
config/urls.py
==============
Router central del proyecto.

Estructura completa de la API v1:

FLOTILLAS
  /api/v1/flotillas/unidades/
  /api/v1/flotillas/unidades/{id}/cambiar-status/
  /api/v1/flotillas/unidades/{id}/asignar-operador/
  /api/v1/flotillas/unidades/{id}/desasignar-operador/
  /api/v1/flotillas/unidades/{id}/historial/
  /api/v1/flotillas/unidades/{pk}/placas/
  /api/v1/flotillas/unidades/{pk}/documentos/
  /api/v1/flotillas/asignaciones/

OPERADORES
  /api/v1/operadores/
  /api/v1/operadores/{id}/dar-baja/
  /api/v1/operadores/{id}/reactivar/
  /api/v1/operadores/{pk}/contactos/
  /api/v1/operadores/{pk}/documentos/

CLIENTES
  /api/v1/clientes/
  /api/v1/clientes/{id}/desactivar/
  /api/v1/clientes/{id}/activar/
  /api/v1/clientes/{pk}/contactos/
  /api/v1/clientes/{pk}/puntos/
  /api/v1/clientes/{pk}/rutas/
  /api/v1/clientes/{pk}/rutas/{id}/activar/
  /api/v1/clientes/{pk}/rutas/{id}/desactivar/

VIAJES
  /api/v1/viajes/
  /api/v1/viajes/{id}/cambiar-status/
  /api/v1/viajes/{id}/gps-ping/
  /api/v1/viajes/{id}/ubicacion/
  /api/v1/viajes/{id}/bitacora/
  /api/v1/viajes/{id}/notificaciones/
  /api/v1/viajes/{id}/notificaciones/{nid}/marcar-leida/
  /api/v1/viajes/{pk}/paradas/
  /api/v1/viajes/{pk}/paradas/{id}/llegar/
  /api/v1/viajes/{pk}/paradas/{id}/salir/
  /api/v1/viajes/{pk}/paradas/{id}/evidencias/

AUTH
  /api/v1/auth/token/
  /api/v1/auth/token/refresh/
"""

from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_nested import routers as nested
from django.http import JsonResponse
from incidencias.views import IncidenciaViewSet
# Imports de views 
from flotillas.views import (
    AsignacionOperadorViewSet,
    DocumentoUnidadViewSet,
    PlacasUnidadViewSet,
    UnidadViewSet,
)
from operadores.views import (
    ContactoEmergenciaViewSet,
    DocumentoOperadorViewSet,
    OperadorViewSet,
)
from clientes.views import (
    ClienteViewSet,
    ContactoClienteViewSet,
    PuntoViewSet,
    RutaViewSet,
)
from viajes.views import (
    EvidenciaViewSet,
    ParadaViajeViewSet,
    ViajeViewSet,
)

#  Router raíz
router = DefaultRouter()

# Flotillas
router.register(r"flotillas/unidades",    UnidadViewSet,            basename="unidad")
router.register(r"flotillas/asignaciones", AsignacionOperadorViewSet, basename="asignacion")

# Operadores
router.register(r"operadores", OperadorViewSet, basename="operador")

# Incidencias
router.register(r"incidencias", IncidenciaViewSet, basename="incidencia")

# Clientes
router.register(r"clientes", ClienteViewSet, basename="cliente")

# Viajes
router.register(r"viajes", ViajeViewSet, basename="viaje")

#  Routers anidados: Flotillas 
unidades_router = nested.NestedDefaultRouter(router, r"flotillas/unidades", lookup="unidad")
unidades_router.register(r"placas",    PlacasUnidadViewSet,   basename="unidad-placa")
unidades_router.register(r"documentos", DocumentoUnidadViewSet, basename="unidad-documento")

#  Routers anidados: Operadores 
operadores_router = nested.NestedDefaultRouter(router, r"operadores", lookup="operador")
operadores_router.register(r"contactos", ContactoEmergenciaViewSet, basename="operador-contacto")
operadores_router.register(r"documentos", DocumentoOperadorViewSet, basename="operador-documento")

#  Routers anidados: Clientes 
clientes_router = nested.NestedDefaultRouter(router, r"clientes", lookup="cliente")
clientes_router.register(r"contactos", ContactoClienteViewSet, basename="cliente-contacto")
clientes_router.register(r"puntos",    PuntoViewSet,           basename="cliente-punto")
clientes_router.register(r"rutas",     RutaViewSet,            basename="cliente-ruta")

# Routers anidados: Viajes 
viajes_router = nested.NestedDefaultRouter(router, r"viajes", lookup="viaje")
viajes_router.register(r"paradas", ParadaViajeViewSet, basename="viaje-parada")

paradas_router = nested.NestedDefaultRouter(viajes_router, r"paradas", lookup="parada")
paradas_router.register(r"evidencias", EvidenciaViewSet, basename="parada-evidencia")

def api_root(request):
    return JsonResponse({
        "message": "🚛 Transportes API",
        "version": "v1",
        "docs": "/api/v1/",
        "admin": "/admin/",
    })

#  URL patterns
api_v1 = [
    path("", include(router.urls)),
    path("", include(unidades_router.urls)),
    path("", include(operadores_router.urls)),
    path("", include(clientes_router.urls)),
    path("", include(viajes_router.urls)),
    path("", include(paradas_router.urls)),
]

urlpatterns = [
    path('', api_root),
    path("admin/",      admin.site.urls),
    path("api/v1/",     include(api_v1)),
    # Auth JWT (SimpleJWT)
    # path("api/v1/auth/", include("usuarios.urls")),
]