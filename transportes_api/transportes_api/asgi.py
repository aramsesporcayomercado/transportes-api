import os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "transportes_api.settings")

from django.core.asgi import get_asgi_application
django_asgi_app = get_asgi_application()  

from channels.routing import ProtocolTypeRouter, URLRouter
from channels.security.websocket import AllowedHostsOriginValidator
from transportes_api.middleware import JWTAuthMiddleware
from viajes.routing import websocket_urlpatterns

application = ProtocolTypeRouter({
    "http": django_asgi_app,
    "websocket": JWTAuthMiddleware(
        URLRouter(websocket_urlpatterns)
    ),
})