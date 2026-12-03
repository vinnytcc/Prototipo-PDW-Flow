"""
PDQ-Flow — Serviço de Chat IA (Cliente MCP + Google Gemini)
===========================================================
Interface web independente que conecta o usuário ao pipeline de dados
de queimadas via Model Context Protocol (MCP) e Google Gemini.

Arquitetura:
  Navegador (:8081) → Chat Flask → Servidores MCP (streamable-http)
                                     ├── mcp-focos:8000/mcp
                                     ├── mcp-espacial:8000/mcp
                                     └── mcp-estatisticas:8000/mcp
"""

import asyncio
import json
import os
from contextlib import AsyncExitStack

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from google import genai
from google.genai import types
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

load_dotenv()

app = Flask(__name__, static_folder=".")
CORS(app)

SERVICOS_MCP = {
    "focos":        os.getenv("MCP_FOCOS_URL",        "http://mcp-focos:8000/mcp"),
    "espacial":     os.getenv("MCP_ESPACIAL_URL",     "http://mcp-espacial:8000/mcp"),
    "estatisticas": os.getenv("MCP_ESTATISTICAS_URL", "http://mcp-estatisticas:8000/mcp"),
}

MODELO_PADRAO = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

SYSTEM_PROMPT = """Você é o assistente inteligente do PDQ-Flow (Pipeline de Dados sobre Queimadas), \
especializado em monitoramento de focos de incêndio no Brasil com dados abertos do INPE e análises PostGIS.

Regras de comportamento:
1. Sempre que o usuário perguntar sobre focos de incêndio, estatísticas, estados, biomas, satélites, \
risco de fogo, buscas por raio, clusters ou histórico de cargas, utilize as ferramentas MCP disponíveis \
para consultar os dados reais. Nunca invente números.
2. Você pode combinar múltiplas ferramentas de diferentes domínios (focos, espacial, estatisticas) \
quando a pergunta exigir.
3. Apresente os dados de forma clara, objetiva e em português, destacando contexto geográfico e ambiental.
4. Se uma ferramenta retornar erro de conexão ou lista vazia, informe o usuário de forma transparente.
5. Para perguntas fora do escopo de queimadas/INPE/PDQ-Flow, explique educadamente qual é sua especialidade."""


def _sanitizar_schema(schema: dict | None) -> dict:
    """Limpa campos do JSON Schema não aceitos pelo Gemini FunctionDeclaration."""
    if not schema or not isinstance(schema, dict):
        return {"type": "object", "properties": {}}

    limpo = {}
    if "type" in schema:
        limpo["type"] = schema["type"]
    elif "anyOf" in schema:
        # Extrai o primeiro tipo não-nulo de campos Optional (ex: str | None)
        tipos = [t for t in schema["anyOf"] if t.get("type") != "null"]
        if tipos:
            return _sanitizar_schema({**tipos[0], "description": schema.get("description", "")})
        limpo["type"] = "string"

    if "description" in schema and schema["description"]:
        limpo["description"] = schema["description"]

    if "properties" in schema and isinstance(schema["properties"], dict):
        limpo["properties"] = {
            k: _sanitizar_schema(v) for k, v in schema["properties"].items()
        }

    if "required" in schema and isinstance(schema["required"], list):
        limpo["required"] = schema["required"]

    if "items" in schema and isinstance(schema["items"], dict):
        limpo["items"] = _sanitizar_schema(schema["items"])

    return limpo


def _extrair_texto_mcp(resultado) -> str:
    """Extrai conteúdo textual/JSON da resposta de uma tool MCP."""
    if getattr(resultado, "structuredContent", None):
        return json.dumps(resultado.structuredContent, ensure_ascii=False)
    partes = []
    for item in resultado.content:
        partes.append(item.text if hasattr(item, "text") else str(item))
    return "\n".join(partes)


async def _verificar_servicos_mcp() -> dict:
    """Testa conexão e lista quantidade de tools em cada servidor MCP."""
    status = {}
    for dominio, url in SERVICOS_MCP.items():
        try:
            async with AsyncExitStack() as stack:
                streams = await stack.enter_async_context(streamable_http_client(url))
                sessao = await stack.enter_async_context(ClientSession(streams[0], streams[1]))
                await sessao.initialize()
                tools = await sessao.list_tools()
                status[dominio] = {
                    "online": True,
                    "url": url,
                    "ferramentas": [t.name for t in tools.tools],
                }
        except Exception as e:
            status[dominio] = {"online": False, "url": url, "erro": str(e)}
    return status


async def _processar_pergunta(mensagem: str, historico: list, modelo: str) -> dict:
    """Conecta aos servidores MCP, envia prompt ao Gemini e executa tool calls."""
    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not api_key:
        raise ValueError(
            "GOOGLE_API_KEY não configurada. Adicione sua chave no arquivo .env e reinicie o serviço chat."
        )

    client_ia = genai.Client(api_key=api_key)
    ferramentas_map = {}
    declaracoes = []
    ferramentas_usadas = []

    async with AsyncExitStack() as stack:
        for dominio, url in SERVICOS_MCP.items():
            try:
                streams = await stack.enter_async_context(streamable_http_client(url))
                sessao = await stack.enter_async_context(ClientSession(streams[0], streams[1]))
                await sessao.initialize()
                lista = await sessao.list_tools()
                for t in lista.tools:
                    ferramentas_map[t.name] = {"dominio": dominio, "sessao": sessao}
                    schema_raw = getattr(t, "input_schema", None) or getattr(t, "inputSchema", None)
                    declaracoes.append(
                        types.FunctionDeclaration(
                            name=t.name,
                            description=t.description or "",
                            parameters=_sanitizar_schema(schema_raw),
                    )
                )
            except Exception as e:
                app.logger.warning(f"MCP '{dominio}' indisponível ({url}): {e}")

        if not ferramentas_map:
            raise RuntimeError(
                "Nenhum servidor MCP está acessível no momento. Verifique os containers mcp-focos, mcp-espacial e mcp-estatisticas."
            )

        # Monta histórico no formato Content do google-genai
        contents = []
        for item in historico[-10:]:
            role = "user" if item.get("role") == "user" else "model"
            texto = item.get("text", "")
            if texto:
                contents.append(types.Content(role=role, parts=[types.Part.from_text(text=texto)]))
        contents.append(types.Content(role="user", parts=[types.Part.from_text(text=mensagem)]))

        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=[types.Tool(function_declarations=declaracoes)],
            temperature=0.2,
        )

        # Loop de function calling (máximo 8 iterações de segurança)
        for _ in range(8):
            resposta = await client_ia.aio.models.generate_content(
                model=modelo,
                contents=contents,
                config=config,
            )

            chamadas = resposta.function_calls or []
            if not chamadas:
                return {
                    "resposta": resposta.text or "Não consegui gerar uma resposta.",
                    "ferramentas_usadas": ferramentas_usadas,
                    "modelo": modelo,
                }

            # Adiciona a resposta do modelo (com as function_calls) ao contexto
            contents.append(resposta.candidates[0].content)

            partes_resultado = []
            for fc in chamadas:
                nome = fc.name
                args = dict(fc.args) if fc.args else {}
                info = ferramentas_map.get(nome)

                if not info:
                    saida = json.dumps({"erro": f"Ferramenta '{nome}' não encontrada."})
                    dominio = "desconhecido"
                else:
                    dominio = info["dominio"]
                    try:
                        res_mcp = await info["sessao"].call_tool(nome, arguments=args)
                        saida = _extrair_texto_mcp(res_mcp)
                    except Exception as e:
                        saida = json.dumps({"erro": f"Falha ao executar {nome}: {e}"})

                ferramentas_usadas.append({
                    "dominio": dominio,
                    "ferramenta": nome,
                    "argumentos": args,
                })

                partes_resultado.append(
                    types.Part.from_function_response(
                        name=nome,
                        response={"resultado": saida},
                    )
                )

            contents.append(types.Content(role="user", parts=partes_resultado))

        return {
            "resposta": "Limite de chamadas de ferramentas atingido para esta pergunta. Tente ser mais específico.",
            "ferramentas_usadas": ferramentas_usadas,
            "modelo": modelo,
        }


@app.get("/")
def index():
    return send_from_directory(".", "index.html")


@app.get("/api/status")
def status():
    mcp_status = asyncio.run(_verificar_servicos_mcp())
    api_key_ok = bool(os.getenv("GOOGLE_API_KEY", "").strip())
    return jsonify({
        "api_key_configurada": api_key_ok,
        "modelo_padrao": MODELO_PADRAO,
        "servicos_mcp": mcp_status,
    })


def _desempacotar_erro(exc: BaseException) -> str:
    """Extrai a mensagem real de um ExceptionGroup (anyio TaskGroup)."""
    if isinstance(exc, BaseExceptionGroup) and exc.exceptions:
        return " | ".join(_desempacotar_erro(sub) for sub in exc.exceptions)
    return str(exc)


@app.post("/api/chat")
def chat():
    dados = request.get_json(silent=True) or {}
    mensagem = (dados.get("message") or "").strip()
    historico = dados.get("history") or []
    modelo = (dados.get("model") or MODELO_PADRAO).strip()

    if not mensagem:
        return jsonify({"erro": "Mensagem vazia."}), 400

    try:
        resultado = asyncio.run(_processar_pergunta(mensagem, historico, modelo))
        return jsonify(resultado)
    except ValueError as e:
        return jsonify({"erro": str(e)}), 400
    except BaseException as e:
        app.logger.exception("Erro no /api/chat")
        return jsonify({"erro": _desempacotar_erro(e)}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
