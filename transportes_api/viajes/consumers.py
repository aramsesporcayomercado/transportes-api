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

# ─────────────────────────────────────────────────────────────
# CONSTANTES DE ROLES
# ─────────────────────────────────────────────────────────────
ROL_OPERADOR   = "operador"
ROL_SUPERADMIN = "superadmin"
ROL_LOGISTICA  = "logistica"
ROLES_LECTURA  = {ROL_OPERADOR, ROL_SUPERADMIN, ROL_LOGISTICA}
ROLES_ESCRITURA = {ROL_SUPERADMIN, ROL_LOGISTICA}


# ─────────────────────────────────────────────────────────────
# TIPOS DE MENSAJE (contrato con el frontend y la app móvil)
# ─────────────────────────────────────────────────────────────
# Entrantes (cliente → servidor):
#   gps_ping   → { type, latitud, longitud, velocidad? }
#   ping       → { type }  (keepalive)
#
# Salientes (servidor → todos en el grupo):
#   location_update → { type, viaje_id, lat, lng, velocidad, timestamp }
#   status_change   → { type, viaje_id, status_anterior, status_nuevo }
#   error           → { type, code, detail }
#   pong            → { type }


class ViajeConsumer(AsyncWebsocketConsumer):
    """
    Canal WebSocket por viaje.

    URL: ws://host/ws/viajes/<viaje_id>/

    Grupo de canal: "viaje_{viaje_id}"
    Todos los conectados a ese grupo reciben location_update en tiempo real.

    Flujo:
        connect()    → autenticar → verificar viaje → unirse al grupo
        receive()    → procesar mensaje según type
        disconnect() → salir del grupo + limpiar
    """

    # ─── CONNECT ────────────────────────────────────────────
    async def connect(self):
        """
        Se llama cuando alguien abre la conexión WebSocket.
        Aquí hacemos TODO lo que en HTTP harías en cada request,
        pero UNA SOLA VEZ por conexión.
        """
        self.viaje_id   = self.scope["url_route"]["kwargs"]["viaje_id"]
        self.group_name = f"viaje_{self.viaje_id}"
        self.user       = self.scope["user"]

        # 1. ¿Está autenticado?
        if not self.user or not self.user.is_authenticated:
            await self.close(code=4001)   # 4001 = no autenticado (código custom)
            return

        # 2. ¿Tiene rol permitido?
        rol = getattr(self.user, "rol", None)
        if rol not in ROLES_LECTURA:
            await self.close(code=4003)   # 4003 = sin permiso
            return

        # 3. ¿El viaje existe?
        self.viaje = await self._get_viaje()
        if self.viaje is None:
            await self.close(code=4004)   # 4004 = viaje no encontrado
            return

        # 4. Si es operador, ¿es el asignado a este viaje?
        if rol == ROL_OPERADOR:
            operador_id = getattr(self.user, "operador_id", None)
            if self.viaje.operador_id != operador_id:
                await self.close(code=4003)
                return

        # Todo OK → unirse al grupo y aceptar la conexión
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

        # Mandar la última ubicación conocida al recién conectado
        ultima = self.viaje.ultima_ubicacion
        if ultima:
            await self.send(text_data=json.dumps({
                "type":      "location_update",
                "viaje_id":  str(self.viaje_id),
                "lat":       ultima.get("lat"),
                "lng":       ultima.get("lng"),
                "velocidad": ultima.get("velocidad"),
                "timestamp": str(timezone.now()),
                "inicial":   True,   # flag para que React sepa que es el estado actual
            }))

        logger.info(
            "ws.connect",
            extra={"viaje": self.viaje_id, "user": self.user.email, "rol": rol},
        )

    # ─── DISCONNECT ─────────────────────────────────────────
    async def disconnect(self, close_code: int):
        """
        Se llama cuando la conexión se cierra (normal o por error).
        Siempre salimos del grupo para no acumular canales muertos.
        """
        await self.channel_layer.group_discard(self.group_name, self.channel_name)
        logger.info(
            "ws.disconnect",
            extra={"viaje": self.viaje_id, "code": close_code},
        )

    # ─── RECEIVE ────────────────────────────────────────────
    async def receive(self, text_data: str):
        """
        Se llama cada vez que llega un mensaje del cliente.
        El cliente manda JSON con un campo "type" que indica qué hacer.
        """
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            await self._send_error("invalid_json", "El mensaje debe ser JSON válido.")
            return

        msg_type = data.get("type")

        if msg_type == "gps_ping":
            await self._handle_gps_ping(data)

        elif msg_type == "ping":
            # Keepalive — la app móvil manda esto cada 30s para no perder conexión
            await self.send(text_data=json.dumps({"type": "pong"}))

        else:
            await self._send_error("unknown_type", f"Tipo de mensaje desconocido: {msg_type}")

    # ─── HANDLER: GPS PING ──────────────────────────────────
    async def _handle_gps_ping(self, data: dict):
        """
        Procesa una ubicación GPS del operador.

        1. Solo el operador asignado puede mandar pings
        2. Valida coordenadas con GPSPingSerializer (el que ya tienes)
        3. Guarda en HistorialUbicacion (base de datos)
        4. Actualiza ultima_ubicacion en el viaje
        5. Hace broadcast a TODOS en el grupo (logística, clientes, etc.)
        """
        rol = getattr(self.user, "rol", None)
        if rol not in {ROL_OPERADOR, ROL_SUPERADMIN, ROL_LOGISTICA}:
            await self._send_error("forbidden", "Sin permiso para enviar GPS ping.")
            return

        if rol == ROL_OPERADOR:
            operador_id = getattr(self.user, "operador_id", None)
            if self.viaje.operador_id != operador_id:
                await self._send_error("forbidden", "Solo el operador asignado puede enviar ping.")
                return

        # Verificar que el viaje sigue activo (puede haber cambiado desde que conectó)
        viaje_activo = await self._viaje_esta_activo()
        if not viaje_activo:
            await self._send_error("viaje_inactivo", "El viaje no está activo.")
            return

        # Validar coordenadas con el serializer existente
        ser = GPSPingSerializer(data=data)
        if not ser.is_valid():
            await self._send_error("validation_error", str(ser.errors))
            return

        latitud   = ser.validated_data["latitud"]
        longitud  = ser.validated_data["longitud"]
        velocidad = ser.validated_data.get("velocidad")

        # Guardar en DB (sync → async con database_sync_to_async)
        await self._guardar_ubicacion(latitud, longitud, velocidad)

        # Broadcast a todos los conectados al grupo
        # Esto llama a location_update() en cada consumer del grupo
        await self.channel_layer.group_send(
            self.group_name,
            {
                "type":      "location_update",   # ← nombre del método receptor
                "viaje_id":  str(self.viaje_id),
                "lat":       float(latitud),
                "lng":       float(longitud),
                "velocidad": float(velocidad) if velocidad else None,
                "timestamp": str(timezone.now()),
            },
        )

    # ─── HANDLER DE GRUPO: location_update ──────────────────
    async def location_update(self, event: dict):
        """
        Channels llama este método en CADA consumer del grupo
        cuando alguien hace group_send con type="location_update".

        Aquí simplemente reenviamos el mensaje al cliente WebSocket.
        """
        await self.send(text_data=json.dumps(event))

    # ─── MÉTODO PÚBLICO: broadcast desde views.py ───────────
    @classmethod
    async def broadcast_status_change(
        cls,
        channel_layer,
        viaje_id: str,
        status_anterior: str,
        status_nuevo: str,
    ):
        """
        Llamado desde cambiar_status en views.py para notificar
        a todos los conectados cuando el status del viaje cambia.

        Uso en views.py:
            from channels.layers import get_channel_layer
            from asgiref.sync import async_to_sync

            channel_layer = get_channel_layer()
            async_to_sync(ViajeConsumer.broadcast_status_change)(
                channel_layer, viaje.id, status_anterior, nuevo_status
            )
        """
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
        """Reenvía el cambio de status al cliente WebSocket."""
        await self.send(text_data=json.dumps(event))

    # ─── HELPERS DB (sync → async) ───────────────────────────
    @database_sync_to_async
    def _get_viaje(self) -> Viaje | None:
        """
        database_sync_to_async convierte una query Django (síncrona)
        en una coroutine que no bloquea el event loop de Channels.
        Sin esto, una query bloquearía TODOS los WebSockets del servidor.
        """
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
        Viaje.objects.filter(pk=self.viaje_id).update(
            ultima_ubicacion={
                "lat": float(latitud),
                "lng": float(longitud),
            }
        )

    # ─── HELPER: mandar error al cliente ─────────────────────
    async def _send_error(self, code: str, detail: str) -> None:
        await self.send(text_data=json.dumps({
            "type":   "error",
            "code":   code,
            "detail": detail,
        }))