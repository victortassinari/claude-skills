"""Helpers do protocolo MCP (eras legada e 2026-07-28)."""
from __future__ import annotations

from typing import Any

SERVER_NAME = "canal"
SERVER_VERSION = "1.3.0"

VERSOES_SUPORTADAS = ["2026-07-28", "2025-11-25", "2025-06-18"]
VERSAO_NOVA = "2026-07-28"
VERSOES_LEGADAS = ["2025-11-25", "2025-06-18"]

META_PROTO = "io.modelcontextprotocol/protocolVersion"
META_CAPS = "io.modelcontextprotocol/clientCapabilities"
META_CLIENT = "io.modelcontextprotocol/clientInfo"
META_SERVER = "io.modelcontextprotocol/serverInfo"

INSTRUCTIONS = (
    "Canal de mensagens entre sessões Claude e agentes delegados. "
    "Em dúvida de escopo ou decisão, use perguntar em vez de assumir. "
    "Informe andamento a cada etapa relevante e chame ler entre etapas "
    "para correções do orquestrador. Ao começar, apresente-se com apresentar "
    "(nome curto e único, e uma linha sobre o que esta sessão faz), para as outras "
    "saberem quem é quem. Use quem_sou para seu id e nome, e sessoes para ver as "
    "outras abas ativas (id, nome e descrição) antes de enviar mensagem direta; "
    "em enviar e perguntar, o destino pode ser o id ou o nome."
)


def server_info() -> dict[str, str]:
    return {"name": SERVER_NAME, "version": SERVER_VERSION}


def meta_de(params: dict[str, Any] | None) -> dict[str, Any]:
    if not params:
        return {}
    m = params.get("_meta")
    return m if isinstance(m, dict) else {}


def eh_versao_nova(versao: str) -> bool:
    return versao == VERSAO_NOVA


def negociar_versao_legada(pedida: str | None) -> str:
    if pedida in VERSOES_SUPORTADAS:
        return pedida
    return VERSOES_LEGADAS[0]


def erro_rpc(
    req_id: Any,
    codigo: int,
    mensagem: str,
    dados: dict[str, Any] | None = None,
) -> dict[str, Any]:
    err: dict[str, Any] = {"code": codigo, "message": mensagem}
    if dados is not None:
        err["data"] = dados
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def erro_versao(req_id: Any, pedida: str) -> dict[str, Any]:
    return erro_rpc(
        req_id,
        -32022,
        "Unsupported protocol version",
        {"supported": list(VERSOES_SUPORTADAS), "requested": pedida},
    )


def ok_rpc(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def validar_meta_obrigatorio(
    params: dict[str, Any],
    req_id: Any,
) -> dict[str, Any] | None:
    m = meta_de(params)
    if META_PROTO not in m or META_CAPS not in m:
        return erro_rpc(
            req_id,
            -32602,
            f"params._meta deve incluir {META_PROTO} e {META_CAPS}",
        )
    versao = str(m[META_PROTO])
    if versao not in VERSOES_SUPORTADAS:
        return erro_versao(req_id, versao)
    return None


def versao_da_requisicao(
    params: dict[str, Any] | None,
    negociada: str | None,
) -> str | None:
    m = meta_de(params)
    if META_PROTO in m:
        return str(m[META_PROTO])
    return negociada


def resultado_com_meta(result: dict[str, Any], versao: str) -> dict[str, Any]:
    if eh_versao_nova(versao):
        saida = dict(result)
        saida.setdefault("resultType", "complete")
        meta = dict(saida.get("_meta") or {})
        meta[META_SERVER] = server_info()
        saida["_meta"] = meta
        return saida
    return result


def discover_resultado() -> dict[str, Any]:
    return {
        "resultType": "complete",
        "supportedVersions": list(VERSOES_SUPORTADAS),
        "capabilities": {"tools": {}},
        "instructions": INSTRUCTIONS,
        "ttlMs": 3_600_000,
        "cacheScope": "public",
        "_meta": {META_SERVER: server_info()},
    }