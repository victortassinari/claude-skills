#!/usr/bin/env python3
"""Servidor MCP (stdio, JSON-RPC 2.0) do canal de mensagens."""
from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import threading
from pathlib import Path
from typing import Any, Callable

from nucleo import (
    CANCELADO_ESPERA,
    abrir_dm_se_necessario,
    aguardar_resposta_pergunta,
    enviar,
    filtrar_novas,
    sincronizar_marca_caixa,
    formatar_mensagem_legivel,
    listar_conversas,
    nome_do_remetente,
    resolver_canal_dir,
    resolver_destino_orquestrador,
)
from apresentacao import apresentar, ler_apresentacao, resolver_id
from presenca import (
    GerenciadorPresenca,
    detectar_ambiente,
    formatar_linha_sessao,
    listar_sessoes_ativas,
    projeto_do_cwd,
)
from mcp_protocolo import (
    INSTRUCTIONS,
    META_SERVER,
    VERSOES_SUPORTADAS,
    discover_resultado,
    eh_versao_nova,
    erro_rpc,
    erro_versao,
    meta_de,
    negociar_versao_legada,
    ok_rpc,
    resultado_com_meta,
    server_info,
    validar_meta_obrigatorio,
    versao_da_requisicao,
)

AQUI = Path(__file__).resolve().parent

ANNOT_LEITURA = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}
ANNOT_ESCRITA = {
    "readOnlyHint": False,
    "destructiveHint": False,
    "idempotentHint": False,
    "openWorldHint": False,
}

SCHEMA_VAZIO = {"type": "object", "additionalProperties": False}


def _stderr(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _texto_resultado(
    texto: str,
    erro: bool = False,
    estruturado: Any | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "content": [{"type": "text", "text": texto}],
        "isError": erro,
    }
    if estruturado is not None:
        out["structuredContent"] = estruturado
    return out


def gerar_id_automatico_claude() -> str:
    from sessao_id import id_da_sessao

    return id_da_sessao()


class ServidorCanalMcp:
    def __init__(
        self,
        como: str,
        conversa_padrao: str | None,
        projeto: str,
        pasta: str,
        ambiente: str,
        ler_todos_broadcast: bool = False,
    ) -> None:
        self.como = como
        self.conversa_padrao = conversa_padrao
        self.projeto = projeto
        self.pasta = pasta
        self.ambiente = ambiente
        self.ler_todos_broadcast = ler_todos_broadcast
        self.versao_negociada: str | None = None
        self._stdout_lock = threading.Lock()
        self._cancelamentos: dict[Any, threading.Event] = {}
        self._cancel_lock = threading.Lock()
        self._escrever_stdout: Callable[[dict[str, Any]], None] | None = None

    def configurar_saida(self, escrever: Callable[[dict[str, Any]], None]) -> None:
        self._escrever_stdout = escrever

    def _registrar_cancelamento(self, req_id: Any) -> threading.Event:
        ev = threading.Event()
        with self._cancel_lock:
            self._cancelamentos[req_id] = ev
        return ev

    def _remover_cancelamento(self, req_id: Any) -> None:
        with self._cancel_lock:
            self._cancelamentos.pop(req_id, None)

    def cancelar_requisicao(self, req_id: Any) -> None:
        with self._cancel_lock:
            ev = self._cancelamentos.get(req_id)
            if ev is not None:
                ev.set()

    def _notificar_progresso(
        self,
        token: Any,
        progress: int,
        total: int,
        mensagem: str,
    ) -> None:
        if self._escrever_stdout is None or token is None:
            return
        self._escrever_stdout(
            {
                "jsonrpc": "2.0",
                "method": "notifications/progress",
                "params": {
                    "progressToken": token,
                    "progress": progress,
                    "total": total,
                    "message": mensagem,
                },
            }
        )

    def _conversa_explicita(self, nome: str | None) -> str | None:
        if nome:
            return nome
        return self.conversa_padrao

    def _resolver_conversa_e_para(
        self,
        conversa: str | None,
        para: str | None,
        eu: str | None = None,
    ) -> tuple[str, str]:
        eu = eu or self.como
        # `para` aceita o nome (apresentação) de outra sessão: troca pelo id, que é quem tem a caixa de entrada.
        para_val = resolver_id((para or "orquestrador").strip()) or "orquestrador"
        conv = self._conversa_explicita(conversa)
        if conv:
            if para_val == "orquestrador":
                para_val = resolver_destino_orquestrador(conv)
            return conv, para_val
        if para_val == "orquestrador":
            raise ValueError(
                "informe conversa (ou CANAL_CONVERSA) para falar com o orquestrador, "
                "ou use para com o id de outra sessão"
            )
        conv_dm = abrir_dm_se_necessario(eu, para_val, eu)
        return conv_dm, para_val

    def ferramentas(self) -> list[dict[str, Any]]:
        """As ferramentas, todas com o argumento opcional `como`: agente cujo CLI inicia o MCP num serviço compartilhado (o
        opencode) não tem identidade própria no processo, então diz quem é em cada chamada."""
        saida = []
        for f in self._ferramentas_base():
            esquema = dict(f["inputSchema"])
            props = dict(esquema.get("properties") or {})
            props["como"] = {
                "type": "string",
                "description": "Sua identidade no canal, quando quem delegou a informou (ex.: opencode-merge-r). Sem ela, vale a do processo.",
            }
            props.setdefault("conversa", {
                "type": ["string", "null"],
                "description": "Conversa do canal (a que quem delegou informou). Sem ela, a padrão do processo.",
            })
            esquema["type"] = "object"
            esquema["properties"] = props
            esquema["additionalProperties"] = False
            saida.append({**f, "inputSchema": esquema})
        return saida

    def _ferramentas_base(self) -> list[dict[str, Any]]:
        return [
            {
                "name": "quem_sou",
                "title": "Quem sou nesta sessão",
                "description": (
                    "Mostra seu id nesta sessão, seu nome e descrição (se já se apresentou), o projeto, a pasta de "
                    "trabalho e o ambiente. Chame uma vez ao começar; sem nome, apresente-se com `apresentar`."
                ),
                "inputSchema": dict(SCHEMA_VAZIO),
                "outputSchema": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "nome": {"type": ["string", "null"]},
                        "descricao": {"type": ["string", "null"]},
                        "projeto": {"type": "string"},
                        "pasta": {"type": "string"},
                        "ambiente": {"type": "string"},
                        "canal_dir": {"type": "string"},
                        "vigiar": {"type": "string"},
                    },
                    "required": ["id", "projeto", "pasta", "ambiente", "canal_dir", "vigiar"],
                },
                "annotations": ANNOT_LEITURA,
            },
            {
                "name": "apresentar",
                "title": "Apresentar-se (nome e descrição)",
                "description": (
                    "Dá a esta sessão um nome curto e uma descrição de uma linha (o que ela está fazendo), para as "
                    "outras saberem quem é quem em `sessoes`. Faça isso ao começar a usar o canal, e de novo quando "
                    "mudar de tarefa. O id continua valendo; o nome também serve de destino em `enviar`/`perguntar`. "
                    "Nome: a-z, 0-9, ponto, hífen e sublinhado, de 2 a 40 caracteres, único entre as sessões ativas "
                    "(repetido é recusado). Ex.: nome='editor-videos-acervo', descricao='edita os vídeos do manual'."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "nome": {"type": "string", "description": "Apelido curto e único (ex.: editor-videos-acervo)."},
                        "descricao": {"type": "string", "description": "Uma linha: o que esta sessão está fazendo."},
                    },
                    "required": ["nome", "descricao"],
                    "additionalProperties": False,
                },
                "outputSchema": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "nome": {"type": "string"},
                        "descricao": {"type": "string"},
                        "quando": {"type": "string"},
                    },
                    "required": ["id", "nome", "descricao"],
                },
                "annotations": {**ANNOT_ESCRITA, "idempotentHint": True},
            },
            {
                "name": "sessoes",
                "title": "Sessões ativas",
                "description": (
                    "Lista as sessões Claude Code (e vigias) ativas nesta máquina, com id, nome e descrição. "
                    "Use antes de enviar mensagem direta para achar o destino (id ou nome)."
                ),
                "inputSchema": dict(SCHEMA_VAZIO),
                "outputSchema": {
                    "type": "object",
                    "properties": {
                        "sessoes": {
                            "type": "array",
                            "items": {"type": "object"},
                        }
                    },
                    "required": ["sessoes"],
                },
                "annotations": ANNOT_LEITURA,
            },
            {
                "name": "enviar",
                "title": "Enviar mensagem",
                "description": (
                    "Envia mensagem a outro id ou nome (sessão, agente ou orquestrador). "
                    "Sem conversa, abre ou usa dm--<idA>--<idB> com o destino. "
                    "Use para avisos que não precisam bloquear esperando resposta."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "texto": {"type": "string"},
                        "para": {"type": "string", "default": "orquestrador"},
                        "tipo": {"type": "string", "default": "aviso"},
                        "responde_a": {"type": ["integer", "null"]},
                        "conversa": {"type": ["string", "null"]},
                    },
                    "required": ["texto"],
                    "additionalProperties": False,
                },
                "annotations": ANNOT_ESCRITA,
            },
            {
                "name": "perguntar",
                "title": "Perguntar e esperar",
                "description": (
                    "Faz pergunta e espera resposta. O padrão é o dono da conversa com agentes; "
                    "com para (id ou nome), pergunta a outra sessão Claude na conversa direta (dm). "
                    "Use em dúvida de decisão; não chute."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "texto": {"type": "string"},
                        "para": {"type": ["string", "null"]},
                        "segundos": {"type": "integer", "default": 600},
                        "conversa": {"type": ["string", "null"]},
                    },
                    "required": ["texto"],
                    "additionalProperties": False,
                },
                "annotations": ANNOT_ESCRITA,
            },
            {
                "name": "ler",
                "title": "Ler mensagens novas",
                "description": (
                    "Lê mensagens novas endereçadas a você (sem conversa: em todas as conversas). "
                    "Chame a cada etapa importante; o orquestrador pode ter mandado correção."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "conversa": {"type": ["string", "null"]},
                    },
                    "additionalProperties": False,
                },
                "outputSchema": {
                    "type": "object",
                    "properties": {
                        "mensagens": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "id": {"type": "integer"},
                                    "conversa": {"type": "string"},
                                    "de": {"type": "string"},
                                    "de_nome": {"type": ["string", "null"]},
                                    "para": {"type": "string"},
                                    "tipo": {"type": "string"},
                                    "texto": {"type": "string"},
                                    "quando": {"type": "string"},
                                },
                                "required": [
                                    "id",
                                    "conversa",
                                    "de",
                                    "para",
                                    "tipo",
                                    "texto",
                                    "quando",
                                ],
                            },
                        }
                    },
                    "required": ["mensagens"],
                },
                "annotations": ANNOT_LEITURA,
            },
            {
                "name": "andamento",
                "title": "Informar andamento",
                "description": (
                    "Atalho para informar progresso ao orquestrador dono da conversa. "
                    "Use ao concluir cada etapa relevante da tarefa."
                ),
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "texto": {"type": "string"},
                        "conversa": {"type": ["string", "null"]},
                    },
                    "required": ["texto"],
                    "additionalProperties": False,
                },
                "annotations": ANNOT_ESCRITA,
            },
        ]

    def _coletar_mensagens_ler(self, conversa: str | None, eu: str | None = None, todas: bool | None = None) -> list[dict[str, Any]]:
        eu = eu or self.como
        todas = self.ler_todos_broadcast if todas is None else todas
        alvos = [conversa] if conversa else listar_conversas()
        saida: list[dict[str, Any]] = []
        for c in alvos:
            for m in filtrar_novas(
                c, eu, todas_broadcast=todas
            ):
                saida.append(
                    {
                        "id": m.get("id"),
                        "conversa": c,
                        "de": m.get("de"),
                        "de_nome": nome_do_remetente(m),
                        "para": m.get("para"),
                        "tipo": m.get("tipo"),
                        "texto": m.get("texto"),
                        "quando": m.get("quando"),
                    }
                )
        sincronizar_marca_caixa(eu, todas_broadcast=todas)
        return saida

    def chamar(
        self,
        nome: str,
        argumentos: dict[str, Any],
        ctx: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        ctx = ctx or {}
        todas = self.ler_todos_broadcast or bool(argumentos.get("como"))
        try:
            # `como` pode vir com o nome (apresentação) da sessão: vale o id dela, que é quem tem caixa e presença.
            eu = resolver_id(str(argumentos.get("como") or "").strip()) or self.como
            if nome == "quem_sou":
                canal = str(resolver_canal_dir())
                vigia = f"python {AQUI / 'canal.py'} vigiar --como {eu}"
                ap = ler_apresentacao(eu) or {}
                estruturado = {
                    "id": eu,
                    "nome": ap.get("nome"),
                    "descricao": ap.get("descricao"),
                    "conversa": self._conversa_explicita(argumentos.get("conversa")),
                    "projeto": self.projeto,
                    "pasta": self.pasta,
                    "ambiente": self.ambiente,
                    "canal_dir": canal,
                    "vigiar": vigia,
                }
                texto = "\n".join(f"{k}: {v}" for k, v in estruturado.items())
                if not ap:
                    texto += (
                        "\nsem nome: apresente-se com `apresentar` (nome curto e uma linha sobre o que esta sessão faz), "
                        "para as outras sessões saberem quem é quem"
                    )
                return _texto_resultado(texto, estruturado=estruturado)
            if nome == "apresentar":
                dados = apresentar(eu, argumentos.get("nome") or "", argumentos.get("descricao") or "")
                return _texto_resultado(
                    f"apresentada: {dados['nome']} ({eu}): {dados['descricao']}. "
                    f"Outras sessões podem mandar mensagem para {dados['nome']!r} ou para {eu!r}.",
                    estruturado=dados,
                )
            if nome == "sessoes":
                lista = listar_sessoes_ativas(eu)
                linhas = [formatar_linha_sessao(s) for s in lista]
                texto = "\n".join(linhas) if linhas else "(nenhuma sessão ativa)"
                return _texto_resultado(texto, estruturado={"sessoes": lista})
            if nome == "enviar":
                conv, dest = self._resolver_conversa_e_para(
                    argumentos.get("conversa"),
                    argumentos.get("para"),
                    eu,
                )
                mid = enviar(
                    conv,
                    eu,
                    dest,
                    argumentos["texto"],
                    tipo=argumentos.get("tipo") or "aviso",
                    responde_a=argumentos.get("responde_a"),
                )
                return _texto_resultado(f"mensagem enviada na conversa {conv}, id {mid}")
            if nome == "perguntar":
                para_arg = argumentos.get("para")
                conv, dest = self._resolver_conversa_e_para(
                    argumentos.get("conversa"),
                    para_arg or "orquestrador",
                    eu,
                )
                bruto_seg = argumentos.get("segundos")
                segundos = 600 if bruto_seg is None else int(bruto_seg)
                mid = enviar(
                    conv,
                    eu,
                    dest,
                    argumentos["texto"],
                    tipo="pergunta",
                )
                if segundos <= 0:
                    return _texto_resultado(
                        f"pergunta enviada, id {mid} (sem espera de resposta)"
                    )
                cancelar = ctx.get("cancelar")
                progress_token = ctx.get("progress_token")
                intervalo_prog = float(
                    os.environ.get("CANAL_PROGRESSO_INTERVALO", "15")
                )
                progresso_cont = [0]

                def on_prog(seg: int, destino: str) -> None:
                    progresso_cont[0] += 1
                    self._notificar_progresso(
                        progress_token,
                        progresso_cont[0],
                        max(1, segundos // int(intervalo_prog) + 1),
                        f"esperando resposta de {destino} há {seg} s",
                    )

                resp = aguardar_resposta_pergunta(
                    conv,
                    eu,
                    mid,
                    segundos,
                    esperado_de=dest,
                    cancelar=cancelar,
                    on_progresso=on_prog if progress_token is not None else None,
                    intervalo_progresso=intervalo_prog,
                )
                if resp == CANCELADO_ESPERA:
                    return {"__cancelado__": True}
                if resp is None:
                    return _texto_resultado(
                        f"sem resposta em {segundos} s: siga com a opção mais conservadora "
                        "e registre a decisão",
                        erro=False,
                    )
                pendentes = resp.pop("_pendentes", [])
                partes: list[str] = []
                for m in pendentes:
                    partes.append(
                        f"[pendente #{m.get('id')}] {m.get('de')} → {m.get('para')} "
                        f"({m.get('tipo')}): {m.get('texto')}"
                    )
                partes.append(str(resp.get("texto", "")))
                sincronizar_marca_caixa(eu, todas_broadcast=todas)
                return _texto_resultado("\n".join(partes))
            if nome == "ler":
                conv = self._conversa_explicita(argumentos.get("conversa"))
                mensagens = self._coletar_mensagens_ler(conv, eu, todas)
                linhas = [
                    formatar_mensagem_legivel(m["conversa"], m) for m in mensagens
                ]
                texto = "\n".join(linhas) if linhas else "(nenhuma mensagem nova)"
                return _texto_resultado(texto, estruturado={"mensagens": mensagens})
            if nome == "andamento":
                conv = self._conversa_explicita(argumentos.get("conversa"))
                if not conv:
                    raise ValueError("informe conversa ou defina CANAL_CONVERSA")
                dono = resolver_destino_orquestrador(conv)
                mid = enviar(
                    conv,
                    eu,
                    dono,
                    argumentos["texto"],
                    tipo="andamento",
                )
                return _texto_resultado(f"andamento registrado, id {mid}")
            return _texto_resultado(f"ferramenta desconhecida: {nome}", erro=True)
        except (ValueError, TimeoutError, OSError) as e:
            return _texto_resultado(str(e), erro=True)

    def _validar_versao_metodo(
        self,
        method: str,
        params: dict[str, Any],
        req_id: Any,
    ) -> tuple[str | None, dict[str, Any] | None]:
        if method == "initialize":
            return None, None
        versao = versao_da_requisicao(params, self.versao_negociada)
        if versao is None:
            if self.versao_negociada:
                versao = self.versao_negociada
            else:
                return None, erro_rpc(
                    req_id,
                    -32602,
                    "requisição sem versão: use initialize ou params._meta do protocolo",
                )
        if versao not in VERSOES_SUPORTADAS:
            return None, erro_versao(req_id, versao)
        if eh_versao_nova(versao) and method not in (
            "notifications/cancelled",
            "notifications/initialized",
        ):
            if method != "initialize":
                err = validar_meta_obrigatorio(params, req_id)
                if err is not None:
                    return None, err
        return versao, None

    def processar_requisicao(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        metodo = msg.get("method")
        req_id = msg.get("id")
        params = msg.get("params") or {}
        if metodo is None:
            if req_id is not None:
                return erro_rpc(req_id, -32600, "requisição inválida: falta method")
            return None

        if metodo == "notifications/initialized":
            return None

        if metodo == "notifications/cancelled":
            pid = params.get("requestId")
            if pid is not None:
                self.cancelar_requisicao(pid)
            return None

        if req_id is None and metodo.startswith("notifications/"):
            return None

        versao, err = self._validar_versao_metodo(metodo, params, req_id)
        if err is not None:
            return err

        if metodo == "initialize":
            pedida = str(params.get("protocolVersion", ""))
            neg = negociar_versao_legada(pedida if pedida else None)
            self.versao_negociada = neg
            resultado = {
                "protocolVersion": neg,
                "capabilities": {"tools": {}},
                "serverInfo": server_info(),
                "instructions": INSTRUCTIONS,
            }
            return ok_rpc(req_id, resultado)

        if metodo == "server/discover":
            return ok_rpc(req_id, discover_resultado())

        if metodo == "ping":
            res = {}
            if versao and eh_versao_nova(versao):
                res = resultado_com_meta({"resultType": "complete"}, versao)
            return ok_rpc(req_id, res)

        if metodo == "tools/list":
            # Especificação 2026-07-28: resultado de lista leva a política de cache (o opencode recusa a lista sem ela).
            # A lista é fixa e igual para todos; clientes antigos ignoram os dois campos.
            res: dict[str, Any] = {"tools": self.ferramentas(), "ttlMs": 3_600_000, "cacheScope": "public"}
            if versao and eh_versao_nova(versao):
                res = resultado_com_meta(res, versao)
            return ok_rpc(req_id, res)

        if metodo == "tools/call":
            return {"__tools_call_thread__": True, "msg": msg, "versao": versao}

        return erro_rpc(req_id, -32601, f"método não encontrado: {metodo}")

    def executar_tools_call(self, msg: dict[str, Any], versao: str | None) -> dict[str, Any] | None:
        req_id = msg.get("id")
        params = msg.get("params") or {}
        nome = params.get("name")
        argumentos = params.get("arguments") or {}
        if not nome:
            return erro_rpc(req_id, -32602, "params.name ausente")

        cancelar = self._registrar_cancelamento(req_id)
        try:
            meta = meta_de(params)
            progress_token = meta.get("progressToken")
            ctx = {"cancelar": cancelar, "progress_token": progress_token}
            resultado = self.chamar(str(nome), argumentos, ctx)
            if cancelar.is_set() or resultado.get("__cancelado__"):
                return None
            if versao and eh_versao_nova(versao):
                resultado = resultado_com_meta(resultado, versao)
            return ok_rpc(req_id, resultado)
        finally:
            self._remover_cancelamento(req_id)


def main() -> None:
    for fluxo in (sys.stdin, sys.stdout, sys.stderr):
        fluxo.reconfigure(encoding="utf-8", errors="strict" if fluxo is not sys.stderr else "replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--como", help="identidade (ou CANAL_COMO; senão id automático)")
    ap.add_argument("--conversa", help="conversa padrão (ou CANAL_CONVERSA)")
    args = ap.parse_args()
    como_fixo = args.como or os.environ.get("CANAL_COMO", "").strip()
    conversa = args.conversa or os.environ.get("CANAL_CONVERSA", "").strip() or None
    pasta = os.getcwd()
    projeto = projeto_do_cwd()
    ambiente = detectar_ambiente()
    from sessao_id import id_da_sessao

    if como_fixo:
        como = como_fixo
    else:
        from sessao_id import agente_da_pasta

        agente = None if os.environ.get("CLAUDE_CODE_SESSION_ID") else agente_da_pasta(pasta)
        if agente:
            como_fixo = como = str(agente["como"])
            conversa = conversa or agente.get("conversa")
            _stderr(f"canal: agente registrado pelo delegar.py nesta pasta: {como} (conversa {conversa})")
        else:
            como = id_da_sessao(pasta)
            _stderr(f"canal: id automático desta sessão: {como}")

    servidor = ServidorCanalMcp(
        como,
        conversa,
        projeto,
        pasta,
        ambiente,
        ler_todos_broadcast=bool(como_fixo),
    )
    stdout_lock = threading.Lock()

    def escrever_stdout(obj: dict[str, Any]) -> None:
        with stdout_lock:
            sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
            sys.stdout.flush()

    servidor.configurar_saida(escrever_stdout)

    presenca = GerenciadorPresenca(como, projeto, pasta, ambiente)
    presenca.iniciar()

    def despachar_tools_call(msg: dict[str, Any], versao: str | None) -> None:
        try:
            resp = servidor.executar_tools_call(msg, versao)
            if resp is not None:
                escrever_stdout(resp)
        except Exception as e:
            req_id = msg.get("id")
            with servidor._cancel_lock:
                ev = servidor._cancelamentos.get(req_id)
            if ev is None or not ev.is_set():
                escrever_stdout(erro_rpc(req_id, -32603, f"erro interno: {e}"))

    def _sinal(_sig: int, _frame: object) -> None:
        presenca.parar()
        sys.exit(0)

    for sig in (getattr(signal, "SIGTERM", None), getattr(signal, "SIGINT", None)):
        if sig is not None:
            try:
                signal.signal(sig, _sinal)
            except (ValueError, OSError):
                pass

    try:
        for linha in sys.stdin:
            linha = linha.strip()
            if not linha:
                continue
            try:
                msg = json.loads(linha)
            except json.JSONDecodeError as e:
                _stderr(f"erro JSON na entrada: {e}")
                continue
            if not isinstance(msg, dict):
                _stderr("entrada ignorada: não é objeto JSON")
                continue
            try:
                resp = servidor.processar_requisicao(msg)
            except Exception as e:
                req_id = msg.get("id")
                resp = erro_rpc(req_id, -32603, f"erro interno: {e}")
            if isinstance(resp, dict) and resp.get("__tools_call_thread__"):
                info = resp
                th = threading.Thread(
                    target=despachar_tools_call,
                    args=(info["msg"], info.get("versao")),
                    daemon=True,
                )
                th.start()
            elif resp is not None:
                escrever_stdout(resp)
    finally:
        presenca.parar()


if __name__ == "__main__":
    main()