#!/usr/bin/env python3
"""CLI do canal de mensagens entre orquestrador e agentes delegados."""
from __future__ import annotations

import argparse
import os
import sys

from nucleo import (
    abrir_conversa,
    aguardar_mensagem,
    enviar,
    filtrar_novas,
    sincronizar_marca_caixa,
    formatar_mensagem_legivel,
    gerar_id_orquestrador,
    iterar_vigiar,
    limpar_conversas_inativas,
    listar_conversas_info,
    validar_nome_conversa,
)
from presenca import (
    GerenciadorPresenca,
    detectar_ambiente,
    formatar_linha_sessao,
    listar_sessoes_ativas,
    projeto_do_cwd,
)


def _erro(msg: str, codigo: int = 1) -> None:
    print(msg, file=sys.stderr)
    sys.exit(codigo)


def cmd_eu(args: argparse.Namespace) -> None:
    if not args.projeto:
        _erro("informe --projeto")
    print(gerar_id_orquestrador(args.projeto))


def cmd_abrir(args: argparse.Namespace) -> None:
    if not args.como or not args.projeto:
        _erro("informe --como e --projeto")
    nome = abrir_conversa(args.como, args.projeto, args.titulo, args.pasta)
    print(nome)


def cmd_enviar(args: argparse.Namespace) -> None:
    if not args.conversa or not args.de or not args.para:
        _erro("informe --conversa, --de e --para")
    if args.texto is None:
        _erro("informe o TEXTO da mensagem")
    try:
        validar_nome_conversa(args.conversa)
    except ValueError as e:
        _erro(str(e))
    mid = enviar(
        args.conversa,
        args.de,
        args.para,
        args.texto,
        tipo=args.tipo or "aviso",
        responde_a=args.responde_a,
    )
    print(mid)


def cmd_ler(args: argparse.Namespace) -> None:
    if not args.conversa or not args.como:
        _erro("informe --conversa e --como")
    novas = filtrar_novas(args.conversa, args.como, todas_broadcast=bool(args.todas))
    for msg in novas:
        print(formatar_mensagem_legivel(args.conversa, msg))
    sincronizar_marca_caixa(args.como, todas_broadcast=bool(args.todas))


def cmd_aguardar(args: argparse.Namespace) -> None:
    if not args.conversa or not args.como:
        _erro("informe --conversa e --como")
    msg = aguardar_mensagem(args.conversa, args.como, segundos=int(args.segundos))
    if msg is None:
        sys.exit(2)
    print(formatar_mensagem_legivel(args.conversa, msg))


def cmd_vigiar(args: argparse.Namespace) -> None:
    if not args.como:
        _erro("informe --como")
    if args.conversa:
        try:
            validar_nome_conversa(args.conversa)
        except ValueError as e:
            _erro(str(e))
    presenca = GerenciadorPresenca(
        args.como,
        projeto_do_cwd(),
        os.getcwd(),
        detectar_ambiente(),
    )
    presenca.iniciar()
    try:
        for nome, msg in iterar_vigiar(args.como, args.conversa):
            linha = formatar_mensagem_legivel(nome, msg)
            print(linha, flush=True)
    finally:
        presenca.parar()


def cmd_sessoes(args: argparse.Namespace) -> None:
    for d in listar_sessoes_ativas(args.como):
        print(formatar_linha_sessao(d))


def cmd_conversas(args: argparse.Namespace) -> None:
    for info in listar_conversas_info(args.como):
        titulo = info.get("titulo") or ""
        print(
            f"{info['nome']}\t{info['mensagens']} msgs\t"
            f"última: {info.get('ultima_atividade') or '-'}\t{titulo}"
        )


def cmd_limpar(args: argparse.Namespace) -> None:
    movidas = limpar_conversas_inativas(int(args.dias))
    for nome in movidas:
        print(f"arquivada: {nome}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Canal de mensagens delegar-cli")
    sub = p.add_subparsers(dest="comando", required=True)

    pe = sub.add_parser("eu", help="gera id do orquestrador")
    pe.add_argument("--projeto", required=True)
    pe.set_defaults(func=cmd_eu)

    pa = sub.add_parser("abrir", help="abre conversa")
    pa.add_argument("--como", required=True)
    pa.add_argument("--projeto", required=True)
    pa.add_argument("--titulo")
    pa.add_argument("--pasta")
    pa.set_defaults(func=cmd_abrir)

    pv = sub.add_parser("enviar", help="envia mensagem")
    pv.add_argument("--conversa", required=True)
    pv.add_argument("--de", required=True)
    pv.add_argument("--para", required=True)
    pv.add_argument("--tipo", default="aviso")
    pv.add_argument("--responde-a", type=int, default=None)
    pv.add_argument("texto")
    pv.set_defaults(func=cmd_enviar)

    pl = sub.add_parser("ler", help="lê mensagens novas")
    pl.add_argument("--conversa", required=True)
    pl.add_argument("--como", required=True)
    pl.add_argument("--todas", action="store_true")
    pl.set_defaults(func=cmd_ler)

    pag = sub.add_parser("aguardar", help="espera mensagem nova")
    pag.add_argument("--conversa", required=True)
    pag.add_argument("--como", required=True)
    pag.add_argument("--segundos", type=int, default=600)
    pag.set_defaults(func=cmd_aguardar)

    pvg = sub.add_parser("vigiar", help="monitor contínuo")
    pvg.add_argument("--como", required=True)
    pvg.add_argument("--conversa")
    pvg.set_defaults(func=cmd_vigiar)

    pc = sub.add_parser("conversas", help="lista conversas")
    pc.add_argument("--como")
    pc.set_defaults(func=cmd_conversas)

    ps = sub.add_parser("sessoes", help="lista sessões ativas (presença)")
    ps.add_argument("--como", help="marca (você) nesta listagem")
    ps.set_defaults(func=cmd_sessoes)

    plm = sub.add_parser("limpar", help="arquiva conversas antigas")
    plm.add_argument("--dias", type=int, required=True)
    plm.set_defaults(func=cmd_limpar)

    args = p.parse_args(argv)
    try:
        args.func(args)
    except (ValueError, TimeoutError, OSError) as e:
        _erro(str(e))


if __name__ == "__main__":
    # Saída por pipe (Monitor, scripts) no Windows sairia em cp1252 e trocaria os acentos.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    main()