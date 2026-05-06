import httpx
from mcp.server.fastmcp import FastMCP
from dotenv import load_dotenv
import os

load_dotenv()

mcp = FastMCP("Transportes API")

API_TOKEN = os.getenv("API_TOKEN")
API_BASE = os.getenv("API_BASE", "http://127.0.0.1:8000/api/v1")

@mcp.tool()
def ubicacion_camion(viaje_id: str) -> str:
    """
    Obtiene la ubicación actual de un camión dado su ID de viaje.
    Retorna coordenadas y un link de Google Maps.
    """
    headers = {"Authorization": f"Token {API_TOKEN}"}
    
    response = httpx.get(
        f"{API_BASE}/viajes/{viaje_id}/ubicacion/",
        headers=headers
    )
    
    if response.status_code != 200:
        return f"No se pudo obtener la ubicación. Error: {response.status_code}"
    
    data = response.json()
    
    if not data:
        return "No hay ubicaciones registradas para este viaje."
    
    ultima = data[0]  # la más reciente
    lat = ultima["latitud"]
    lng = ultima["longitud"]
    maps_url = f"https://www.google.com/maps?q={lat},{lng}"
    
    return f"📍 Última ubicación del camión:\nLatitud: {lat}\nLongitud: {lng}\n🗺️ Ver en Maps: {maps_url}"

if __name__ == "__main__":
    mcp.run()