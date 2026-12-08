#!/usr/bin/env python3
"""Placar dos modelos a partir do histórico de delegações (~/.delegar-cli/historico.jsonl, gravado pelo delegar.py).

Uso: python placar.py                 (todos os modelos)
     python placar.py --dias 14       (só as delegações dos últimos 14 dias)
     python placar.py --cli opencode  (só um CLI)

Para cada modelo: rodadas, taxa de acerto, quedas (travou, passou do limite, erro), e as MEDIANAS de tempo total e de
tokens por segundo. Mediana, e não média nem a última rodada, porque uma execução isolada varia muito com a fila do
provedor e com o caminho que o modelo escolheu. Com menos de 3 rodadas o modelo aparece marcado como "pouco dado".
"""
import argparse
import json
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

HISTORICO = Path.home() / ".delegar-cli" / "historico.jsonl"


def mediana(valores):
    valores = [v for v in valores if isinstance(v, (int, float))]
    return statistics.median(valores) if valores else None


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dias", type=float, help="considerar só os últimos N dias")
    p.add_argument("--cli", choices=["grok", "agy", "opencode", "qwen", "claude-qwen"])
    a = p.parse_args()
    if not HISTORICO.exists():
        print(f"Sem histórico ainda ({HISTORICO}). Ele nasce na primeira delegação feita pelo delegar.py.")
        return
    corte = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - a.dias * 86400)) if a.dias else ""
    por_modelo = defaultdict(list)
    for n, linha in enumerate(HISTORICO.read_text(encoding="utf-8").splitlines(), 1):
        if not linha.strip():
            continue
        try:
            r = json.loads(linha)
        except json.JSONDecodeError:
            print(f"aviso: linha {n} do histórico não é JSON; ignorada", file=sys.stderr)
            continue
        if (a.cli and r.get("cli") != a.cli) or (corte and r.get("quando", "") < corte):
            continue
        por_modelo[f"{r.get('cli')}:{r.get('modelo')}"].append(r)

    linhas = []
    for modelo, rs in por_modelo.items():
        oks = [r for r in rs if r.get("ok")]
        quedas = [r for r in rs if not r.get("ok")]
        linhas.append((len(oks) / len(rs), -(mediana([r.get("tok_s") for r in oks]) or 0), modelo, rs, oks, quedas))

    print(f"{'modelo':45} {'rodadas':>7} {'acerto':>7} {'quedas':>6} {'tempo (med.)':>13} {'tok/s (med.)':>13}")
    for taxa, _, modelo, rs, oks, quedas in sorted(linhas, key=lambda x: (-x[0], x[1])):
        t = mediana([r.get("segundos") for r in oks])
        v = mediana([r.get("tok_s") for r in oks])
        nota = "  pouco dado" if len(rs) < 3 else ""
        print(f"{modelo:45} {len(rs):>7} {taxa:>6.0%} {len(quedas):>6} "
              f"{(f'{t:.0f}s' if t is not None else '-'):>13} {(f'{v:.0f}' if v is not None else '-'):>13}{nota}")
        ent = sum(r.get("entrada") or 0 for r in rs)
        sai = sum(r.get("saida") or 0 for r in rs)
        if ent or sai:
            print(f"{'':47}tokens no total: {f'{ent:,}'.replace(',', '.')} de entrada e {f'{sai:,}'.replace(',', '.')} de saída")
        for r in quedas[-2:]:
            print(f"{'':47}queda {r.get('quando')}: {r.get('falha') or 'código ' + str(r.get('rc'))}")
    tudo = [r for rs in por_modelo.values() for r in rs]
    ent, sai = economia(tudo)
    milhar = lambda n: f"{n:,}".replace(",", ".")
    print(f"\nTotal: {len(tudo)} delegações; {milhar(ent)} tokens de entrada e {milhar(sai)} de saída gastos nas cotas "
          "dos CLIs, e não na do Claude (o Claude leu só o resumo e o resultado).")


def economia(linhas_sel):
    ent = sum(r.get("entrada") or 0 for r in linhas_sel)
    sai = sum(r.get("saida") or 0 for r in linhas_sel)
    return ent, sai


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
