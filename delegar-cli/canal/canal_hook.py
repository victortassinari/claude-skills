#!/usr/bin/env python3
"""Hooks do Claude Code para o canal.

  python canal_hook.py inicio     (SessionStart)      contexto JSON com id da sessão e vigia
  python canal_hook.py entrada    (UserPromptSubmit)  avisa mensagens novas (sem texto; use `ler`)
  python canal_hook.py ferramenta (PostToolUse)       igual ao entrada, caminho rápido sem marca
  python canal_hook.py parada     (Stop)              bloqueia se ainda houver não lida

O Claude Code manda um JSON no stdin com `session_id` e `cwd`. O id sai de `sessao_id.id_da_sessao`.

Hook nunca bloqueia o usuário em erro: falha vai para o stderr e sai 0 (exceto `parada`, que imprime decision block).
"""
from __future__ import annotations

import os
import sys

# O Python põe a pasta do script na frente do sys.path. No WSL essa pasta fica em /mnt/c, onde cada consulta custa uns
# 20 ms, e todo import da biblioteca padrão passaria por ela antes (4 a 11 s por hook, acima do prazo do Claude Code).
# A pasta vai para o fim: os módulos do canal continuam achados, e a biblioteca padrão sai do disco do Linux.
_PASTA = os.path.dirname(os.path.abspath(__file__))
sys.path[:] = [p for p in sys.path if not p or os.path.abspath(p) != _PASTA] + [_PASTA]

import json  # noqa: E402
from pathlib import Path  # noqa: E402

MAX_BLOQUEIOS_PARADA_SEGUIDOS = 5


def _entrada() -> dict:
    try:
        bruto = sys.stdin.read()
        return json.loads(bruto) if bruto.strip() else {}
    except (OSError, json.JSONDecodeError) as erro:
        print(f"canal_hook: entrada do hook ilegível: {erro}", file=sys.stderr)
        return {}


def _contexto(evento: str, texto: str) -> None:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": evento, "additionalContext": texto}}, ensure_ascii=False))


def _id_sessao(dados: dict) -> str:
    from sessao_id import id_da_sessao

    return id_da_sessao(dados.get("cwd"), dados.get("session_id"))


def _avisar_se_marca(evento: str, eu: str) -> bool:
    from nucleo import (
        caixa_marcada,
        formatar_linha_aviso,
        pendencias_para_avisar,
        registrar_avisado,
    )

    if not caixa_marcada(eu):
        return False
    pendentes = pendencias_para_avisar(eu, todas_broadcast=True)
    if not pendentes:
        return False
    linha = formatar_linha_aviso(eu, pendentes)
    registrar_avisado(eu, pendentes)
    _contexto(evento, linha)
    return True


def _frase_apresentacao(eu: str) -> str:
    from apresentacao import ler_apresentacao

    ap = ler_apresentacao(eu)
    if ap and ap.get("nome"):
        return (
            f"Você já se apresentou como `{ap['nome']}` ({ap.get('descricao') or 'sem descrição'}); se a tarefa mudou, "
            "chame `apresentar` de novo. "
        )
    return (
        "Ao começar a usar o canal, apresente-se com `apresentar` (nome curto e único, ex.: `editor-videos-acervo`, e uma "
        "linha sobre o que esta sessão faz), para as outras sessões saberem quem é quem. "
    )


def inicio(dados: dict) -> None:
    eu = _id_sessao(dados)
    pasta = Path(__file__).resolve().parent
    try:
        apresentacao = _frase_apresentacao(eu)
    except OSError as erro:
        print(f"canal_hook inicio: não li a apresentação de {eu}: {erro}", file=sys.stderr)
        apresentacao = "Apresente-se com `apresentar` (nome e descrição). "
    _contexto(
        "SessionStart",
        f"Canal de mensagens entre agentes e sessões: o seu id é `{eu}`. {apresentacao}Ferramentas do MCP `canal`: "
        "`apresentar` (nome e descrição), `sessoes` (quem está ativo, com nome e descrição), `enviar`/`perguntar` (para "
        "o id ou o nome de outra sessão ou agente), `ler`, `quem_sou`. Os hooks do canal só avisam que há "
        "mensagem nova; o texto você lê com a ferramenta `ler`. Enquanto orquestra agentes ou espera outra sessão, ligue o "
        f"vigia num Monitor: `python \"{pasta / 'canal.py'}\" vigiar --como {eu}`.",
    )


def entrada(dados: dict) -> None:
    _avisar_se_marca("UserPromptSubmit", _id_sessao(dados))


def ferramenta(dados: dict) -> None:
    _avisar_se_marca("PostToolUse", _id_sessao(dados))


def parada(dados: dict) -> None:
    from nucleo import (
        caixa_marcada,
        formatar_linha_aviso,
        gravar_contador_paradas,
        ler_contador_paradas,
        listar_pendencias_nao_lidas,
        zerar_contador_paradas,
    )

    eu = _id_sessao(dados)
    if not caixa_marcada(eu):
        zerar_contador_paradas(eu)
        return
    pendentes = listar_pendencias_nao_lidas(eu, todas_broadcast=True)
    if not pendentes:
        zerar_contador_paradas(eu)
        return
    contador = ler_contador_paradas(eu)
    if contador >= MAX_BLOQUEIOS_PARADA_SEGUIDOS:
        zerar_contador_paradas(eu)
        return
    gravar_contador_paradas(eu, contador + 1)
    linha = formatar_linha_aviso(eu, pendentes) + " Leia antes de encerrar."
    print(json.dumps({"decision": "block", "reason": linha}, ensure_ascii=False))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    modo = sys.argv[1] if len(sys.argv) > 1 else ""
    dados = _entrada()
    try:
        if modo == "inicio":
            inicio(dados)
        elif modo == "entrada":
            entrada(dados)
        elif modo == "ferramenta":
            ferramenta(dados)
        elif modo == "parada":
            parada(dados)
        else:
            print("uso: canal_hook.py inicio|entrada|ferramenta|parada", file=sys.stderr)
    except Exception as erro:
        print(f"canal_hook {modo}: {type(erro).__name__}: {erro}", file=sys.stderr)


if __name__ == "__main__":
    main()