"""
Script de datos de prueba para Transportes API.
Crea clientes, unidades, operadores y viajes listos para probar con Nanobot.

Uso:
    python manage.py shell -c "exec(open('seed.py').read())"
"""

import datetime
from django.utils import timezone
from django.contrib.auth import get_user_model

from clientes.models import Cliente, ContactoCliente, Punto
from flotillas.models import Unidad, PlacasUnidad
from operadores.models import Operador
from viajes.models import (
    Viaje, HistorialUbicacion,
    BitacoraViaje, StatusViaje
)

User = get_user_model()

print("Iniciando seed de datos de prueba...")

# ─────────────────────────────────────────────
# USUARIO ADMIN
# ─────────────────────────────────────────────
user = User.objects.filter(email='arathramses1707@gmail.com').first()
if not user:
    user = User.objects.create_superuser(
        email='arathramses1707@gmail.com',
        password='TransportesDemo2026',
        username='arath',
        rol='superadmin'
    )
    print("Superusuario creado")
else:
    print("Superusuario ya existe")

# ─────────────────────────────────────────────
# CLIENTES
# ─────────────────────────────────────────────

barcel, _ = Cliente.objects.get_or_create(
    codigo="BAR-001",
    defaults=dict(
        nombre_fiscal="Barcel SA de CV",
        nombre_corto="Barcel",
        rfc="BAR850101ABC",
        tipo="nacional",
        telefono="8001234567",
        email="logistica@barcel.com.mx",
    )
)
ContactoCliente.objects.get_or_create(
    cliente=barcel,
    email="laura.gomez@barcel.com.mx",
    defaults=dict(
        nombre="Laura Gomez",
        departamento="Logistica",
        telefono="8001234568",
        es_principal=True,
    )
)
Punto.objects.get_or_create(
    cliente=barcel,
    nombre="CEDIS Barcel Monterrey",
    defaults=dict(
        tipo="origen",
        calle="Av. Industrial",
        numero_ext="500",
        colonia="Parque Industrial",
        ciudad="Monterrey",
        estado="Nuevo Leon",
        cp="64000",
        latitud=25.6866,
        longitud=-100.3161,
    )
)
Punto.objects.get_or_create(
    cliente=barcel,
    nombre="Centro Distribucion Tijuana",
    defaults=dict(
        tipo="destino",
        calle="Blvd. Insurgentes",
        numero_ext="1200",
        colonia="Zona Industrial",
        ciudad="Tijuana",
        estado="Baja California",
        cp="22000",
        latitud=32.5027,
        longitud=-117.0037,
    )
)
print("Cliente Barcel listo")

coala, _ = Cliente.objects.get_or_create(
    codigo="COA-001",
    defaults=dict(
        nombre_fiscal="Coala SA de CV",
        nombre_corto="Coala",
        rfc="COA900215XYZ",
        tipo="nacional",
        telefono="5551234567",
        email="operaciones@coala.com.mx",
    )
)
ContactoCliente.objects.get_or_create(
    cliente=coala,
    email="beatriz.luna@coala.com.mx",
    defaults=dict(
        nombre="Beatriz Luna",
        departamento="Operaciones",
        telefono="5551234568",
        es_principal=True,
    )
)
Punto.objects.get_or_create(
    cliente=coala,
    nombre="Planta Coala CDMX",
    defaults=dict(
        tipo="origen",
        calle="Calzada de la Viga",
        numero_ext="800",
        colonia="Iztapalapa",
        ciudad="Ciudad de Mexico",
        estado="CDMX",
        cp="09000",
        latitud=19.3910,
        longitud=-99.0880,
    )
)
Punto.objects.get_or_create(
    cliente=coala,
    nombre="Almacen Coala Guadalajara",
    defaults=dict(
        tipo="destino",
        calle="Av. Lopez Mateos",
        numero_ext="3000",
        colonia="Chapalita",
        ciudad="Guadalajara",
        estado="Jalisco",
        cp="45040",
        latitud=20.6597,
        longitud=-103.3496,
    )
)
print("Cliente Coala listo")

vaquita, _ = Cliente.objects.get_or_create(
    codigo="VF-001",
    defaults=dict(
        nombre_fiscal="Vaquita Feliz SA de CV",
        nombre_corto="Vaquita Feliz",
        rfc="VAF010310MNO",
        tipo="nacional",
        telefono="6641234567",
        email="envios@vaquitafeliz.com.mx",
        indicaciones="Mercancia refrigerada. Mantener cadena de frio en todo momento.",
    )
)
ContactoCliente.objects.get_or_create(
    cliente=vaquita,
    email="ana.reyes@vaquitafeliz.com.mx",
    defaults=dict(
        nombre="Ana Reyes",
        departamento="Compras",
        telefono="6641234568",
        es_principal=True,
    )
)
Punto.objects.get_or_create(
    cliente=vaquita,
    nombre="Planta Vaquita Feliz Ensenada",
    defaults=dict(
        tipo="origen",
        calle="Av. Reforma",
        numero_ext="100",
        colonia="Centro",
        ciudad="Ensenada",
        estado="Baja California",
        cp="22800",
        latitud=31.8676,
        longitud=-116.5961,
    )
)
Punto.objects.get_or_create(
    cliente=vaquita,
    nombre="Supermercado Destino Tijuana",
    defaults=dict(
        tipo="destino",
        calle="Blvd. Agua Caliente",
        numero_ext="4500",
        colonia="Aviacion",
        ciudad="Tijuana",
        estado="Baja California",
        cp="22014",
        latitud=32.5149,
        longitud=-117.0382,
    )
)
print("Cliente Vaquita Feliz listo")

# ─────────────────────────────────────────────
# UNIDADES
# ─────────────────────────────────────────────

unidad1, _ = Unidad.objects.get_or_create(
    codigo="TRUCK-01",
    defaults=dict(
        descripcion="Tractocamion Kenworth T680",
        tipo="tractocamion",
        modelo="T680",
        anio=2022,
        color="Blanco",
        tipo_combustible="diesel",
        status="activa",
    )
)
PlacasUnidad.objects.get_or_create(
    unidad=unidad1,
    defaults=dict(placas_mx="BCN-1234", origen_placas="nacional")
)

unidad2, _ = Unidad.objects.get_or_create(
    codigo="TRUCK-02",
    defaults=dict(
        descripcion="Tractocamion Freightliner Cascadia",
        tipo="tractocamion",
        modelo="Cascadia",
        anio=2021,
        color="Rojo",
        tipo_combustible="diesel",
        status="activa",
    )
)
PlacasUnidad.objects.get_or_create(
    unidad=unidad2,
    defaults=dict(placas_mx="BCN-5678", origen_placas="nacional")
)

unidad3, _ = Unidad.objects.get_or_create(
    codigo="RABON-01",
    defaults=dict(
        descripcion="Rabon International DuraStar",
        tipo="rabon",
        modelo="DuraStar",
        anio=2020,
        color="Azul",
        tipo_combustible="diesel",
        status="activa",
    )
)
print("Unidades listas")

# ─────────────────────────────────────────────
# OPERADORES — curp unico por operador
# ─────────────────────────────────────────────

op1, _ = Operador.objects.get_or_create(
    no_empleado="OP-001",
    defaults=dict(
        nombre="Carlos",
        apellido_paterno="Ramirez",
        apellido_materno="Torres",
        curp="RATC800101HBCMRL0A",
        telefono="6641112233",
        email="carlos.ramirez@transportes.com",
        fecha_contratacion=datetime.date(2020, 3, 15),
        ciudad="Tijuana",
        estado="Baja California",
        no_licencia="BCN123456",
        tipo_licencia="E",
        vencimiento_licencia=datetime.date(2026, 12, 31),
    )
)

op2, _ = Operador.objects.get_or_create(
    no_empleado="OP-002",
    defaults=dict(
        nombre="Miguel",
        apellido_paterno="Hernandez",
        apellido_materno="Lopez",
        curp="HELM790215HBCRNG05",
        telefono="6642223344",
        email="miguel.hernandez@transportes.com",
        fecha_contratacion=datetime.date(2019, 7, 1),
        ciudad="Tijuana",
        estado="Baja California",
        no_licencia="BCN654321",
        tipo_licencia="E",
        vencimiento_licencia=datetime.date(2025, 6, 30),
    )
)

op3, _ = Operador.objects.get_or_create(
    no_empleado="OP-003",
    defaults=dict(
        nombre="Roberto",
        apellido_paterno="Sanchez",
        apellido_materno="Mendoza",
        curp="SAMR850310HBCNRB07",
        telefono="6643334455",
        email="roberto.sanchez@transportes.com",
        fecha_contratacion=datetime.date(2021, 1, 10),
        ciudad="Ensenada",
        estado="Baja California",
        no_licencia="BCN789012",
        tipo_licencia="E",
        vencimiento_licencia=datetime.date(2027, 3, 15),
    )
)
print("Operadores listos")

# ─────────────────────────────────────────────
# VIAJES
# ─────────────────────────────────────────────

viaje1, creado1 = Viaje.objects.get_or_create(
    operador=op1,
    unidad=unidad1,
    cliente=barcel,
    defaults=dict(
        status=StatusViaje.CARGADO_EN_TRANSITO,
        tipo_carga="Botanas y snacks",
        precio_viaje=18500.00,
        referencia_cliente="BAR-2026-001",
        indicaciones="Entrega en horario 08:00-17:00. Preguntar por el jefe de almacen.",
        fecha_carga_programada=timezone.now() - datetime.timedelta(hours=3),
        fecha_descarga_programada=timezone.now() + datetime.timedelta(hours=5),
        fecha_carga_real=timezone.now() - datetime.timedelta(hours=3),
        ubicacion_lat=32.5027,
        ubicacion_lng=-117.0037,
        creado_por=user,
    )
)
if creado1:
    for lat, lng, vel in [
        (32.6519, -115.4653, 88),
        (32.5800, -116.2000, 92),
        (32.5300, -116.8000, 85),
        (32.5027, -117.0037, 60),
    ]:
        HistorialUbicacion.objects.create(
            viaje=viaje1, latitud=lat, longitud=lng, velocidad=vel
        )
    BitacoraViaje.objects.create(
        viaje=viaje1, usuario=user,
        descripcion="Viaje creado. Barcel Monterrey a Tijuana.",
        status_nuevo=StatusViaje.CARGADO_EN_TRANSITO,
    )
print(f"Viaje Barcel     -> ID: {viaje1.id} | Folio: {viaje1.folio}")

viaje2, creado2 = Viaje.objects.get_or_create(
    operador=op2,
    unidad=unidad2,
    cliente=coala,
    defaults=dict(
        status=StatusViaje.CARGANDO,
        tipo_carga="Productos de limpieza",
        precio_viaje=12000.00,
        referencia_cliente="COA-2026-045",
        indicaciones="Carga fragil. Manejar con cuidado.",
        fecha_carga_programada=timezone.now(),
        fecha_descarga_programada=timezone.now() + datetime.timedelta(hours=8),
        ubicacion_lat=19.3910,
        ubicacion_lng=-99.0880,
        creado_por=user,
    )
)
if creado2:
    HistorialUbicacion.objects.create(
        viaje=viaje2, latitud=19.3910, longitud=-99.0880, velocidad=0
    )
    BitacoraViaje.objects.create(
        viaje=viaje2, usuario=user,
        descripcion="Viaje creado. Operador en proceso de carga.",
        status_nuevo=StatusViaje.CARGANDO,
    )
print(f"Viaje Coala      -> ID: {viaje2.id} | Folio: {viaje2.folio}")

viaje3, creado3 = Viaje.objects.get_or_create(
    operador=op3,
    unidad=unidad3,
    cliente=vaquita,
    defaults=dict(
        status=StatusViaje.CARGADO_EN_TRANSITO,
        tipo_carga="Lacteos refrigerados",
        precio_viaje=8500.00,
        referencia_cliente="VF-2026-012",
        indicaciones="Temperatura maxima 4C. Verificar sello de refrigeracion al entregar.",
        fecha_carga_programada=timezone.now() - datetime.timedelta(hours=1),
        fecha_descarga_programada=timezone.now() + datetime.timedelta(hours=2),
        fecha_carga_real=timezone.now() - datetime.timedelta(hours=1),
        ubicacion_lat=31.9000,
        ubicacion_lng=-116.7000,
        creado_por=user,
    )
)
if creado3:
    for lat, lng, vel in [
        (31.8676, -116.5961, 75),
        (31.9000, -116.7000, 80),
    ]:
        HistorialUbicacion.objects.create(
            viaje=viaje3, latitud=lat, longitud=lng, velocidad=vel
        )
    BitacoraViaje.objects.create(
        viaje=viaje3, usuario=user,
        descripcion="Viaje creado. Lacteos en transito Ensenada a Tijuana.",
        status_nuevo=StatusViaje.CARGADO_EN_TRANSITO,
    )
print(f"Viaje Vaquita    -> ID: {viaje3.id} | Folio: {viaje3.folio}")

print("\nSeed completado!")
print("\nIDs para probar en Nanobot:")
print(f"  Barcel        -> {viaje1.id}")
print(f"  Coala         -> {viaje2.id}")
print(f"  Vaquita Feliz -> {viaje3.id}")
print("\nPreguntale a Nanobot:")
print(f"  donde esta el camion del viaje {viaje1.id}")