# Transportes API

> Plataforma de gestión de flotillas y rastreo GPS en tiempo real.

---

## ¿Qué es esto?

Backend para operaciones de transporte de carga. Cubre el ciclo completo de un viaje — asignación, tránsito, entregas y cierre — con rastreo GPS en tiempo real desde la app del operador hacia logística y clientes.

---

## Características

- Gestión de unidades, operadores, clientes y rutas
- Ciclo de vida completo de viajes con bitácora inmutable
- Rastreo GPS en tiempo real vía WebSocket
- Notificaciones por evento (status, llegadas, incidencias)
- Autenticación por roles con acceso granular
- Consulta en lenguaje natural vía agente IA (Nanobot + Gemini)

---

## Roles

| Rol | Acceso |
|-----|--------|
| `superadmin` | Acceso completo |
| `logistica` | Lectura y escritura, sin eliminación |
| `operador` | Lectura y actualización de su propio viaje |
| `cliente` | Solo lectura de sus viajes |

---

## Requisitos

- Python 3.11+
- PostgreSQL 15+
- Node.js 18+ *(frontend, opcional)*

---

## Instalación

```bash
git clone https://github.com/tu-usuario/transportes-api.git
cd transportes-api/transportes_api

python -m venv ../venv
source ../venv/bin/activate   # Windows: ..\venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env
# Completa las variables en .env

python manage.py migrate
python manage.py runserver
```

### Variables de entorno

```env
SECRET_KEY=
DEBUG=False
DATABASE_URL=postgresql://usuario:password@localhost:5432/transportes_db
ALLOWED_HOSTS=localhost,127.0.0.1
CORS_ALLOWED_ORIGINS=http://localhost:5173
```

---

## API

Base URL: `http://localhost:8000/api/v1/`

Todas las rutas protegidas requieren el header:
```
Authorization: Bearer <token>
```

### Autenticación

```
POST   /auth/login/
POST   /auth/refresh/
POST   /auth/logout/
GET    /auth/me/
```

### Recursos principales

```
/flotillas/unidades/
/operadores/
/clientes/
/viajes/
```

---

## WebSocket — GPS en tiempo real

Conexión por viaje:

```
ws://localhost:8000/ws/viajes/{viaje_id}/
```

La autenticación se pasa como parámetro en la URL al conectar.

**Mensajes disponibles:**

```json
{ "type": "gps_ping", "latitud": 32.5027, "longitud": -117.0037, "velocidad": 65 }
{ "type": "ping" }
```

El servidor emite actualizaciones de ubicación y cambios de status a todos los conectados al viaje en tiempo real.

---

## Datos de prueba

```bash
python manage.py shell < seed.py
```

Crea clientes, unidades, operadores y viajes activos con historial GPS para desarrollo.

---

## Agente IA (Nanobot)

Consulta la ubicación de unidades en lenguaje natural:

```
¿Dónde está el camión del viaje abc-123?
```

Requiere configurar Nanobot con una API key de Gemini. Ver guía en `/docs/nanobot.md`.

---

## Stack

Django 6 · Django REST Framework · Django Channels · PostgreSQL · SimpleJWT · Nanobot

---

## Contribución

Repositorio privado. Revisa [CONTRIBUTING.md](./CONTRIBUTING.md) para la guía de ramas, commits y pull requests.