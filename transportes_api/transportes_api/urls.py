
from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_nested import routers as nested
from django.http import JsonResponse
from incidencias.views import IncidenciaViewSet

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
from usuarios.views import LoginView, RefreshView, LogoutView, MeView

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
    path("auth/login/",   LoginView.as_view(),   name="auth-login"),
    path("auth/refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("auth/logout/",  LogoutView.as_view(),  name="auth-logout"),
    path("auth/me/",      MeView.as_view(),      name="auth-me"),
]

urlpatterns = [
    path('', api_root),
    path("admin/",      admin.site.urls),
    path("api/v1/",     include(api_v1)),
]