from __future__ import annotations

import json
import logging

from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.utils import timezone

from .models import (
    Viaje,
    HistorialUbicacion,
    BitacoraViaje,
    Notificacion,
    STATUS_ACTIVOS,
    StatusViaje,
)
from .serializer import GPSPingSerializer

logger = logging.getLogger(__name__)

ROL_OPERADOR    = "operador"
ROL_SUPERADMIN  = "superadmin"
ROL_LOGISTICA   = "logistica"
ROLES_LECTURA   = {ROL_OPERADOR, ROL_SUPERADMIN, ROL_LOGISTICA}
ROLES_ESCRITURA = {ROL_SUPERADMIN, ROL_LOGISTICA}


class ViajeConsumer(AsyncWebsocketConsumer):


    async def connect(self):
    
        self.viaje_id   = self.scope["url_route"]["kwargs"]["viaje_id"]
        self.group_name = f"viaje_{self.viaje_id}"
        self.user       = self.scope["user"]
    
        if not self.user or not self.user.is_authenticated:
            await self.close(code=4001)
            return

        rol = getattr(self.user, "rol", None)
        if rol not in ROLES_LECTURA:
            await self.close(code=4003)
            return

        self.viaje = await self._get_viaje()
        if self.viaje is None:
            await self.close(code=4004)
            return

        if rol == ROL_OPERADOR:
            operador_id = getattr(self.user, "operador_id", None)
            if self.viaje.operador_id != operador_id:
                await self.close(code=4003)
                return

        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

        # Enviar última ubicación conocida si existe
        # ubicacion_lat y ubicacion_lng son DecimalField, ultima_ubicacion es DateTimeField
        if self.viaje.ubicacion_lat and self.viaje.ubicacion_lng:
            await self.send(text_data=json.dumps({
                "type":      "location_update",
                "viaje_id":  str(self.viaje_id),
                "lat":       float(self.viaje.ubicacion_lat),
                "lng":       float(self.viaje.ubicacion_lng),
                "velocidad": None,
                "timestamp": str(self.viaje.ultima_ubicacion),
                "inicial":   True,
            }))

        logger.info("ws.connect", extra={
            "viaje": self.viaje_id,
            "user":  self.user.email,
            "rol":   rol,
        })

    async def disconnect(self, close_code: int):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)
        logger.info("ws.disconnect", extra={
            "viaje": self.viaje_id,
            "code":  close_code,
        })

    async def receive(self, text_data: str):
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            await self._send_error("invalid_json", "El mensaje debe ser JSON válido.")
            return

        msg_type = data.get("type")

        if msg_type == "gps_ping":
            await self._handle_gps_ping(data)
        elif msg_type == "ping":
            await self.send(text_data=json.dumps({"type": "pong"}))
        else:
            await self._send_error("unknown_type", f"Tipo de mensaje desconocido: {msg_type}")

    async def _handle_gps_ping(self, data: dict):
        rol = getattr(self.user, "rol", None)
        if rol not in {ROL_OPERADOR, ROL_SUPERADMIN, ROL_LOGISTICA}:
            await self._send_error("forbidden", "Sin permiso para enviar GPS ping.")
            return

        if rol == ROL_OPERADOR:
            operador_id = getattr(self.user, "operador_id", None)
            if self.viaje.operador_id != operador_id:
                await self._send_error("forbidden", "Solo el operador asignado puede enviar ping.")
                return

        viaje_activo = await self._viaje_esta_activo()
        if not viaje_activo:
            await self._send_error("viaje_inactivo", "El viaje no está activo.")
            return

        ser = GPSPingSerializer(data=data)
        if not ser.is_valid():
            await self._send_error("validation_error", str(ser.errors))
            return

        latitud   = ser.validated_data["latitud"]
        longitud  = ser.validated_data["longitud"]
        velocidad = ser.validated_data.get("velocidad")

        await self._guardar_ubicacion(latitud, longitud, velocidad)

        await self.channel_layer.group_send(
            self.group_name,
            {
                "type":      "location_update",
                "viaje_id":  str(self.viaje_id),
                "lat":       float(latitud),
                "lng":       float(longitud),
                "velocidad": float(velocidad) if velocidad else None,
                "timestamp": str(timezone.now()),
            },
        )

    async def location_update(self, event: dict):
        await self.send(text_data=json.dumps(event))

    @classmethod
    async def broadcast_status_change(
        cls,
        channel_layer,
        viaje_id: str,
        status_anterior: str,
        status_nuevo: str,
    ):
        await channel_layer.group_send(
            f"viaje_{viaje_id}",
            {
                "type":            "status_change",
                "viaje_id":        str(viaje_id),
                "status_anterior": status_anterior,
                "status_nuevo":    status_nuevo,
                "timestamp":       str(timezone.now()),
            },
        )

    async def status_change(self, event: dict):
        await self.send(text_data=json.dumps(event))

    @database_sync_to_async
    def _get_viaje(self) -> Viaje | None:
        try:
            return Viaje.objects.select_related("operador").get(pk=self.viaje_id)
        except (Viaje.DoesNotExist, Exception):
            return None

    @database_sync_to_async
    def _viaje_esta_activo(self) -> bool:
        try:
            viaje = Viaje.objects.only("status").get(pk=self.viaje_id)
            return viaje.status in STATUS_ACTIVOS
        except Viaje.DoesNotExist:
            return False

    @database_sync_to_async
    def _guardar_ubicacion(self, latitud, longitud, velocidad) -> None:
        HistorialUbicacion.objects.create(
            viaje_id=self.viaje_id,
            latitud=latitud,
            longitud=longitud,
            velocidad=velocidad,
        )
        # ubicacion_lat y ubicacion_lng guardan la posición actual
        # ultima_ubicacion es DateTimeField que registra cuándo fue el último ping
        Viaje.objects.filter(pk=self.viaje_id).update(
            ubicacion_lat=latitud,
            ubicacion_lng=longitud,
            ultima_ubicacion=timezone.now(),
        )

    async def _send_error(self, code: str, detail: str) -> None:
        await self.send(text_data=json.dumps({
            "type":   "error",
            "code":   code,
            "detail": detail,
        }))