#!/usr/bin/env python3
"""CLI do canal de mensagens entre orquestrador e agentes delegados."""
from __future__ import annotations

import argparse
import os
import sys

from nucleo import (
    abrir_conversa,
    abrir_dm_se_necessario,
    listar_conversas,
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


def _eu(como: str | None) -> str:
    """O id informado, ou o desta sessão (a mesma regra do MCP e dos hooks; vale no terminal de uma sessão do Claude Code
    mesmo sem o MCP carregado)."""
    if como:
        return como
    from sessao_id import id_da_sessao

    return id_da_sessao()


def cmd_quem_sou(args: argparse.Namespace) -> None:
    from apresentacao import ler_apresentacao

    eu = _eu(None)
    ap = ler_apresentacao(eu)
    if ap:
        print(f"{eu}	{ap.get('nome')}	{ap.get('descricao')}")
    else:
        print(eu)


def cmd_apresentar(args: argparse.Namespace) -> None:
    from apresentacao import apresentar

    dados = apresentar(_eu(args.como), args.nome, args.descricao)
    print(f"{dados['id']}	{dados['nome']}	{dados['descricao']}")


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
    from apresentacao import resolver_id

    de = resolver_id(_eu(args.de)) or _eu(None)
    if not args.para:
        _erro("informe --para")
    args.para = resolver_id(args.para)  # aceita o nome (apresentação) da outra sessão
    if args.texto is None:
        _erro("informe o TEXTO da mensagem")
    conversa = args.conversa or abrir_dm_se_necessario(de, args.para, de)
    try:
        validar_nome_conversa(conversa)
    except ValueError as e:
        _erro(str(e))
    mid = enviar(
        conversa,
        de,
        args.para,
        args.texto,
        tipo=args.tipo or "aviso",
        responde_a=args.responde_a,
    )
    print(mid)


def cmd_ler(args: argparse.Namespace) -> None:
    como = _eu(args.como)
    # Sem conversa: todas, como a ferramenta `ler` do MCP (e então os avisos para "todos" também contam).
    todas = bool(args.todas) or not args.conversa
    for conversa in [args.conversa] if args.conversa else listar_conversas():
        for msg in filtrar_novas(conversa, como, todas_broadcast=todas):
            print(formatar_mensagem_legivel(conversa, msg))
    sincronizar_marca_caixa(como, todas_broadcast=todas)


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
    for d in listar_sessoes_ativas(_eu(args.como)):
        print(formatar_linha_sessao(d))


def cmd_conversas(args: argparse.Namespace) -> None:
    for info in listar_conversas_info(args.como):
        titulo = info.get("titulo") or ""
        print(
            f"{info['nome']}\t{info['mensagens']} msgs\t"
            f"última: {info.get('ultima_atividade') or '-'}\t{titulo}"
        )


def cmd_limpar(args: argparse.Namespace) -> None:
    from apresentacao import limpar_apresentacoes_antigas

    movidas = limpar_conversas_inativas(int(args.dias))
    for nome in movidas:
        print(f"arquivada: {nome}")
    for ident in limpar_apresentacoes_antigas(int(args.dias)):
        print(f"apresentação apagada: {ident}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Canal de mensagens delegar-cli")
    sub = p.add_subparsers(dest="comando", required=True)

    pq = sub.add_parser("quem_sou", help="mostra o id desta sessão no canal (o mesmo do MCP e dos hooks), com nome e descrição")
    pq.set_defaults(func=cmd_quem_sou)

    pap = sub.add_parser("apresentar", help="dá nome (único entre as ativas) e descrição a esta sessão")
    pap.add_argument("--nome", required=True)
    pap.add_argument("--descricao", required=True)
    pap.add_argument("--como", help="padrão: o id desta sessão")
    pap.set_defaults(func=cmd_apresentar)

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
    pv.add_argument("--conversa", help="padrão: a conversa direta com o destino")
    pv.add_argument("--de", help="padrão: o id desta sessão")
    pv.add_argument("--para", required=True, help="id ou nome do destino")
    pv.add_argument("--tipo", default="aviso")
    pv.add_argument("--responde-a", type=int, default=None)
    pv.add_argument("texto")
    pv.set_defaults(func=cmd_enviar)

    pl = sub.add_parser("ler", help="lê mensagens novas")
    pl.add_argument("--conversa", help="padrão: todas as conversas")
    pl.add_argument("--como", help="padrão: o id desta sessão")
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