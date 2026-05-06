import os
from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.auth import AuthMiddlewareStack

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'transportes_api.settings')

# Importamos las rutas WebSocket DESPUÉS de configurar el entorno
from viajes.routing import websocket_urlpatterns

application = ProtocolTypeRouter({
    # HTTP → Django normal (tus views, DRF, todo igual)
    "http": get_asgi_application(),

    # WebSocket → Django Channels
    "websocket": AuthMiddlewareStack(
        URLRouter(websocket_urlpatterns)
    ),
})