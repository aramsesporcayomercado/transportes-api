# 🚛 Transportes API

Sistema de gestión de flotillas y viajes en tiempo real con integración de IA vía Nanobot.

---

## 📋 Descripción

API REST construida con Django + DRF que gestiona el ciclo de vida completo de viajes de transporte de carga — desde la asignación del operador hasta el cierre del viaje — con rastreo GPS en tiempo real y consulta inteligente de ubicaciones vía agente IA.

---

## 🏗️ Stack Tecnológico

| Capa | Tecnología |
|------|-----------|
| Backend | Django 6 + Django REST Framework |
| WebSockets | Django Channels + Daphne |
| Base de datos | PostgreSQL |
| Autenticación | Token Authentication (DRF) |
| Agente IA | Nanobot + Gemini Flash |
| Protocolo IA | MCP (Model Context Protocol) |

---

## 📦 Apps y Modelos (21 modelos en 5 apps)

| App | Modelos |
|-----|---------|
| `usuarios` | Usuario (roles: superadmin, logistica, operador, cliente) |
| `flotillas` | Unidad, PlacasUnidad, DimensionesUnidad, DocumentoUnidad, AsignacionOperador |
| `operadores` | Operador, ContactoEmergencia, DocumentoOperador |
| `clientes` | Cliente, ContactoCliente, Punto, Ruta, ParadaRuta |
| `viajes` | Viaje, ParadaViaje, Evidencia, HistorialUbicacion, BitacoraViaje, Notificacion |

---

## 🔐 Roles y Permisos

| Acción | superadmin | logistica | operador | cliente |
|--------|-----------|-----------|----------|---------|
| GET (leer) | ✅ | ✅ | ✅ | ✅ |
| POST / PUT / PATCH | ✅ | ✅ | ❌ | ❌ |
| DELETE | ✅ | ❌ | ❌ | ❌ |
| GPS ping (su viaje) | ✅ | ✅ | ✅ | ❌ |
| Cambiar status | ✅ | ✅ | ✅* | ❌ |

*Solo sobre su propio viaje asignado.

---

## 🗺️ Mapa de la API — `/api/v1/`

### Flotillas
```
GET/POST        /api/v1/flotillas/unidades/
GET/PUT/DELETE  /api/v1/flotillas/unidades/{id}/
POST            /api/v1/flotillas/unidades/{id}/cambiar-status/
POST            /api/v1/flotillas/unidades/{id}/asignar-operador/
POST            /api/v1/flotillas/unidades/{id}/desasignar-operador/
GET             /api/v1/flotillas/unidades/{id}/historial/
```

### Operadores
```
GET/POST        /api/v1/operadores/
GET/PUT/DELETE  /api/v1/operadores/{id}/
POST            /api/v1/operadores/{id}/dar-baja/
POST            /api/v1/operadores/{id}/reactivar/
```

### Clientes
```
GET/POST        /api/v1/clientes/
GET/PUT/DELETE  /api/v1/clientes/{id}/
POST            /api/v1/clientes/{id}/desactivar/
GET/POST        /api/v1/clientes/{id}/rutas/
POST            /api/v1/clientes/{id}/rutas/{rid}/activar-ruta/
```

### Viajes
```
GET/POST        /api/v1/viajes/
GET/PUT/DELETE  /api/v1/viajes/{id}/
POST            /api/v1/viajes/{id}/cambiar-status/
POST            /api/v1/viajes/{id}/gps-ping/
GET             /api/v1/viajes/{id}/ubicacion/
GET             /api/v1/viajes/{id}/bitacora/
GET             /api/v1/viajes/{id}/notificaciones/
POST            /api/v1/viajes/{id}/notificaciones/{nid}/marcar-leida/
```

---

## ⚡ WebSockets — GPS en Tiempo Real

Canal WebSocket por viaje para rastreo GPS en tiempo real.

```
ws://localhost:8000/ws/viajes/{viaje_id}/
```

### Mensajes entrantes (cliente → servidor)

```json
{ "type": "gps_ping", "latitud": 32.5027, "longitud": -117.0037, "velocidad": 65 }
{ "type": "ping" }
```

### Mensajes salientes (servidor → todos en el grupo)

```json
{ "type": "location_update", "viaje_id": "uuid", "lat": 32.5027, "lng": -117.0037, "velocidad": 65, "timestamp": "..." }
{ "type": "status_change", "viaje_id": "uuid", "status_anterior": "cargando", "status_nuevo": "cargado_en_transito" }
{ "type": "error", "code": "forbidden", "detail": "Solo el operador asignado puede enviar ping." }
```

### Códigos de cierre WebSocket

| Código | Significado |
|--------|-------------|
| 4001 | No autenticado |
| 4003 | Sin permiso |
| 4004 | Viaje no encontrado |

---

## 🤖 Integración con Nanobot (IA)

[Nanobot](https://github.com/HKUDS/nanobot) es un agente IA ligero que se conecta a esta API vía MCP (Model Context Protocol). Permite consultar la ubicación de camiones en lenguaje natural.

### ¿Cómo funciona?

```
Usuario pregunta → Nanobot (Gemini Flash) → MCP Server → GET /viajes/{id}/ubicacion/ → coordenadas + link Google Maps
```

### Configurar Nanobot

1. Clona e instala Nanobot:
```bash
git clone https://github.com/HKUDS/nanobot.git
cd nanobot
pip install -e .
nanobot onboard
```

2. Configura Gemini en `~/.nanobot/config.json`:
```json
{
  "providers": {
    "gemini": { "apiKey": "TU_GEMINI_API_KEY" }
  },
  "agents": {
    "defaults": {
      "provider": "gemini",
      "model": "gemini-2.0-flash"
    }
  }
}
```

3. Registra el MCP server en `~/.nanobot/config.json`:
```json
{
  "tools": {
    "mcpServers": {
      "transportes": {
        "command": "python",
        "args": ["ruta/completa/al/archivo/mcp/mcp_transportes.py"],
        "env": {
          "API_TOKEN": "tu_token_de_django",
          "API_BASE": "http://127.0.0.1:8000/api/v1"
        }
      }
    }
  }
}
```

4. Genera tu token de API:
```bash
python manage.py shell
```
```python
from rest_framework.authtoken.models import Token
from django.contrib.auth import get_user_model
User = get_user_model()
user = User.objects.get(email='tu@email.com')
token, _ = Token.objects.get_or_create(user=user)
print(token.key)
```

5. Inicia Nanobot y pregunta:
```bash
nanobot agent
# → ¿Dónde está el camión del viaje {uuid}?
```

---

## 🚀 Instalación Local

### Prerrequisitos
- Python 3.11+
- PostgreSQL 15+

### Pasos

```bash
# 1. Clonar el repo
git clone https://github.com/tu-usuario/transportes-api.git
cd transportes-api/transportes_api

# 2. Crear entorno virtual
python -m venv venv
venv\Scripts\activate      # Windows
source venv/bin/activate   # Linux/Mac

# 3. Instalar dependencias
pip install -r requirements.txt

# 4. Configurar variables de entorno
cp .env.example .env
# Edita .env con tus credenciales

# 5. Crear base de datos transportes_db en PostgreSQL
# Usa pgAdmin o psql: CREATE DATABASE transportes_db;

# 6. Migraciones
python manage.py migrate

# 7. Crear superusuario
python manage.py shell
```
```python
from django.contrib.auth import get_user_model
User = get_user_model()
User.objects.create_superuser(
    email='admin@ejemplo.com',
    password='password',
    username='admin',
    rol='superadmin'
)
```

```bash
# 8. Levantar servidor
python manage.py runserver
```

---

## 🌱 Datos de Prueba (Seed)

El proyecto incluye un script `seed.py` que crea datos realistas para probar la API y Nanobot:

- **3 clientes:** Barcel, Coala y Vaquita Feliz
- **3 unidades:** 2 tractocamiones y 1 rabón
- **3 operadores** con licencias y datos completos
- **3 viajes activos** con historial GPS real para probar en el mapa

### Ejecutar el seed

```bash
python manage.py shell < seed.py
```

Al terminar imprime los IDs de cada viaje:

```
📋 IDs para probar en Nanobot:
   Barcel        → uuid-del-viaje
   Coala         → uuid-del-viaje
   Vaquita Feliz → uuid-del-viaje

💬 Pregúntale a Nanobot:
   ¿Dónde está el camión del viaje uuid-del-viaje?
```

---

## 🖥️ Django Admin

Para insertar y administrar datos visualmente entra al panel de administración:

```
http://127.0.0.1:8000/admin/
```

Inicia sesión con el superusuario que creaste. Desde ahí puedes crear clientes, unidades, operadores y viajes sin necesidad de frontend.

---

## 📁 Estructura del Proyecto

```
transportes-api/
├── transportes_api/
│   ├── clientes/
│   │   └── admin.py          ← Panel admin clientes
│   ├── flotillas/
│   │   └── admin.py          ← Panel admin flotillas
│   ├── operadores/
│   │   └── admin.py          ← Panel admin operadores
│   ├── usuarios/
│   │   └── admin.py          ← Panel admin usuarios
│   ├── viajes/
│   │   ├── models.py
│   │   ├── serializers.py
│   │   ├── views.py
│   │   ├── consumers.py      ← WebSocket GPS
│   │   ├── routing.py        ← Rutas WebSocket
│   │   └── admin.py          ← Panel admin viajes
│   ├── transportes_api/
│   │   ├── settings.py
│   │   ├── urls.py
│   │   └── asgi.py           ← ASGI + Channels
│   └── manage.py
├── mcp/
│   ├── mcp_transportes.py    ← MCP Server para Nanobot
│   └── .env.example
├── seed.py                   ← Datos de prueba
├── .env.example
├── requirements.txt
└── README.md
```

---

## 👨‍💻 Desarrollado por

Arath Porcayo — Sistema de gestión de flotillas con IA integrada.

> Construido con Django, DRF, Django Channels, Nanobot y mucho café ☕