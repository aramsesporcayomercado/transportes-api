from django.urls import re_path
from . import consumers

websocket_urlpatterns = [
    re_path(r"^ws/viajes/(?P<viaje_id>[^/]+)/$", consumers.ViajeConsumer.as_asgi()),
]