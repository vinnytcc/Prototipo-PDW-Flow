"""
PDQ-Flow — Servidor MCP: Consultas Espaciais (PostGIS)
=======================================================
Expõe ferramentas MCP para análises geoespaciais de focos de incêndio.
Transporte: streamable-http (porta 8000, rota /mcp)
Consome: http://espacial:5000
"""

import os
import httpx
from fastmcp import FastMCP

mcp = FastMCP(
    name="PDQ-Flow Espacial",
    instructions=(
        "Servidor MCP responsável por consultas geoespaciais PostGIS: "
        "busca por raio, clusters DBSCAN, exportação GeoJSON, envoltória convexa e densidade."
    ),
)

URL_ESPACIAL = os.getenv("URL_ESPACIAL", "http://espacial:5000")
TIMEOUT = 30


def _get(url: str, params: dict | None = None) -> dict:
    """Faz GET no serviço HTTP espacial e retorna o JSON ou um dict de erro."""
    try:
        with httpx.Client(timeout=TIMEOUT) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            return resp.json()
    except httpx.HTTPStatusError as e:
        return {"erro": f"HTTP {e.response.status_code}", "url": url}
    except httpx.RequestError as e:
        return {"erro": f"Falha de conexão: {e}", "url": url}


@mcp.tool()
def focos_em_raio(lat: float, lon: float, raio_km: float = 50.0) -> dict:
    """
    Busca focos de incêndio dentro de um raio a partir de um ponto geográfico.
    Usa ST_DWithin do PostGIS com cálculo real via projeção geography (metros).

    Args:
        lat: Latitude do ponto central (ex: -15.7801 para Brasília)
        lon: Longitude do ponto central (ex: -47.9292 para Brasília)
        raio_km: Raio de busca em quilômetros (padrão 50 km)
    """
    return _get(
        f"{URL_ESPACIAL}/espacial/raio",
        params={"lat": lat, "lon": lon, "raio": raio_km},
    )


@mcp.tool()
def clusters_espaciais(eps: float = 0.5, min_pts: int = 5) -> dict:
    """
    Agrupa focos em clusters usando ST_ClusterDBSCAN do PostGIS.
    Identifica concentrações geográficas de incêndios.

    Args:
        eps: Raio do cluster em graus decimais (padrão 0.5 ≈ 55 km)
        min_pts: Número mínimo de pontos para formar um cluster (padrão 5)
    """
    return _get(
        f"{URL_ESPACIAL}/espacial/clusters",
        params={"eps": eps, "min_pts": min_pts},
    )


@mcp.tool()
def exportar_geojson(estado: str | None = None, bioma: str | None = None) -> dict:
    """
    Exporta focos de incêndio no formato GeoJSON (FeatureCollection),
    com coordenadas e propriedades de cada foco.

    Args:
        estado: Sigla do estado para filtrar (opcional, ex: 'BA')
        bioma: Nome do bioma para filtrar (opcional, ex: 'Cerrado')
    """
    params = {}
    if estado:
        params["estado"] = estado.upper()
    if bioma:
        params["bioma"] = bioma
    return _get(f"{URL_ESPACIAL}/espacial/geojson", params=params or None)


@mcp.tool()
def convex_hull_estado(estado: str) -> dict:
    """
    Retorna a envoltória convexa (convex hull) dos focos de um estado,
    área coberta em km² e contagem de focos (ST_ConvexHull + ST_Area).

    Args:
        estado: Sigla do estado (ex: 'MT', 'PA', 'BA')
    """
    return _get(f"{URL_ESPACIAL}/espacial/convex-hull/{estado.upper()}")


@mcp.tool()
def densidade_focos() -> dict:
    """
    Retorna a densidade de focos em grade regular de 1° × 1°
    usando ST_SnapToGrid do PostGIS.
    """
    return _get(f"{URL_ESPACIAL}/espacial/densidade")


if __name__ == "__main__":
    mcp.run(transport="streamable-http", host="0.0.0.0", port=8000, path="/mcp")
