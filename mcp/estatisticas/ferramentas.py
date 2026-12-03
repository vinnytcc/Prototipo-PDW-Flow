"""
PDQ-Flow — Servidor MCP: Estatísticas e Agregações
===================================================
Expõe ferramentas MCP para análises agregadas, rankings e séries temporais.
Transporte: streamable-http (porta 8000, rota /mcp)
Consome: http://estatisticas:5000
"""

import os
import httpx
from fastmcp import FastMCP

mcp = FastMCP(
    name="PDQ-Flow Estatísticas",
    instructions=(
        "Servidor MCP responsável por estatísticas gerais, rankings por bioma, "
        "estado e satélite, séries temporais e histórico de cargas ETL."
    ),
)

URL_ESTATISTICAS = os.getenv("URL_ESTATISTICAS", "http://estatisticas:5000")
TIMEOUT = 30


def _get(url: str, params: dict | None = None) -> dict | list:
    """Faz GET no serviço HTTP de estatísticas e retorna o JSON ou um dict de erro."""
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
def total_focos() -> dict:
    """
    Retorna o total de focos de incêndio registrados no banco,
    além do intervalo de datas coberto e estados/biomas afetados.
    """
    return _get(f"{URL_ESTATISTICAS}/estatisticas/total")


@mcp.tool()
def estatisticas_por_bioma() -> dict | list:
    """
    Retorna estatísticas agregadas por bioma: total de focos, risco médio,
    FRP médio/máximo, dias sem chuva e centróide geográfico (ST_Centroid).
    """
    return _get(f"{URL_ESTATISTICAS}/estatisticas/por-bioma")


@mcp.tool()
def estatisticas_por_estado() -> dict | list:
    """
    Retorna estatísticas por estado: total de focos, focos de alto risco
    e envelope geográfico (ST_Envelope).
    """
    return _get(f"{URL_ESTATISTICAS}/estatisticas/por-estado")


@mcp.tool()
def serie_temporal(dias: int = 30) -> dict | list:
    """
    Retorna a série histórica diária de focos dos últimos N dias.

    Args:
        dias: Número de dias passados a incluir (padrão 30, máximo recomendado 365)
    """
    return _get(
        f"{URL_ESTATISTICAS}/estatisticas/serie-temporal",
        params={"dias": dias},
    )


@mcp.tool()
def estatisticas_por_satelite() -> dict | list:
    """
    Retorna a distribuição de focos por satélite detector (ex: NOAA-20, GOES-19).
    """
    return _get(f"{URL_ESTATISTICAS}/estatisticas/por-satelite")


@mcp.tool()
def historico_cargas() -> dict | list:
    """
    Retorna o histórico de execuções do ETL: data, arquivo processado,
    linhas importadas, duplicatas ignoradas e status.
    """
    return _get(f"{URL_ESTATISTICAS}/estatisticas/log-carga")


if __name__ == "__main__":
    mcp.run(transport="streamable-http", host="0.0.0.0", port=8000, path="/mcp")
