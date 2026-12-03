"""
PDQ-Flow — Servidor MCP: Focos de Queimadas
============================================
Expõe ferramentas MCP para consultas individuais de focos.
Transporte: streamable-http (porta 8000, rota /mcp)
Consome: http://focos:5000
"""

import os
import httpx
from fastmcp import FastMCP

mcp = FastMCP(
    name="PDQ-Flow Focos",
    instructions=(
        "Servidor MCP responsável por consultas de focos individuais de incêndio "
        "(por estado, bioma ou alto risco) a partir dos dados do INPE."
    ),
)

URL_FOCOS = os.getenv("URL_FOCOS", "http://focos:5000")
TIMEOUT = 30


def _get(url: str, params: dict | None = None) -> dict:
    """Faz GET no serviço HTTP de focos e retorna o JSON ou um dict de erro."""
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
def focos_por_estado(estado: str, limite: int = 100, pagina: int = 1) -> dict:
    """
    Retorna focos de incêndio de um estado brasileiro específico.
    O parâmetro 'estado' deve ser a sigla de duas letras (ex: 'BA', 'MT', 'AM')
    ou o nome completo conforme registrado no INPE.

    Args:
        estado: Sigla ou nome do estado (ex: 'BA', 'MT', 'AM', 'PA')
        limite: Número máximo de registros por página (padrão 100)
        pagina: Número da página para paginação (padrão 1)
    """
    return _get(
        f"{URL_FOCOS}/focos/estado/{estado.upper()}",
        params={"limite": limite, "pagina": pagina},
    )


@mcp.tool()
def focos_por_bioma(bioma: str, limite: int = 100, pagina: int = 1) -> dict:
    """
    Retorna focos de incêndio de um bioma brasileiro específico.

    Args:
        bioma: Nome do bioma (ex: 'Amazônia', 'Cerrado', 'Mata Atlântica',
               'Caatinga', 'Pampa', 'Pantanal')
        limite: Número máximo de registros por página (padrão 100)
        pagina: Número da página para paginação (padrão 1)
    """
    return _get(
        f"{URL_FOCOS}/focos/bioma/{bioma}",
        params={"limite": limite, "pagina": pagina},
    )


@mcp.tool()
def focos_alto_risco(limite: int = 100) -> dict:
    """
    Retorna focos com risco_fogo maior ou igual a 0.8 (escala 0–1).
    Use para situações críticas de incêndio, 'focos mais perigosos',
    'alto risco de fogo' ou alertas de emergência.

    Args:
        limite: Número máximo de registros a retornar (padrão 100)
    """
    return _get(f"{URL_FOCOS}/focos/alto-risco", params={"limite": limite})


if __name__ == "__main__":
    mcp.run(transport="streamable-http", host="0.0.0.0", port=8000, path="/mcp")
