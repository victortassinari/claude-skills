#!/usr/bin/env python3
"""Mostra, em poucas linhas, quanto resta das cotas dos planos usados na delegação (grok, agy, opencode, qwen).

Uso: python cotas.py            (todos)
     python cotas.py grok agy   (só os citados)

- grok: `grok usage` (plano e percentual semanal JÁ USADO).
- agy: `agy usage` (percentual RESTANTE, semanal e de 5 horas, por família de modelo).
- opencode: `opencode stats --days 0 --models --cost` (uso de hoje). O limite do plano OpenCode Go não aparece no CLI:
  fica no painel da conta em opencode.ai.
- qwen (Token Plan da Alibaba, usado pelo `qwen` e pelo `claude-qwen`): não há comando nem API de saldo. O script soma o
  que dá para medir aqui no ciclo atual (que vira todo dia QWEN_DIA_RENOVACAO): o `~/.qwen/usage_record.jsonl` do Qwen
  Code e as delegações do `claude-qwen` no histórico do delegar.py. O saldo de Credits fica no console (QWEN_CONSOLE).
"""
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

COMANDOS = {
    "grok": ["grok", "usage"],
    "agy": ["agy", "usage"],
    "opencode": ["opencode", "stats", "--days", "0", "--models", "--cost"],
    "qwen": None,  # sem comando: ver cota_qwen()
}
QWEN_PLANO = "Token Plan Essential: 45.000 Credits por mês"
QWEN_DIA_RENOVACAO = 9  # o ciclo atual renova em 09/01/2027
QWEN_CONSOLE = "https://modelstudio.console.alibabacloud.com/ap-southeast-1/subscription/overview"


def inicio_do_ciclo(agora=None):
    agora = agora or datetime.now()
    if agora.day >= QWEN_DIA_RENOVACAO:
        return agora.replace(day=QWEN_DIA_RENOVACAO, hour=0, minute=0, second=0, microsecond=0)
    ano, mes = (agora.year, agora.month - 1) if agora.month > 1 else (agora.year - 1, 12)
    return datetime(ano, mes, QWEN_DIA_RENOVACAO)


def cota_qwen():
    desde = inicio_do_ciclo()
    linhas = [f"{QWEN_PLANO}; ciclo desde {desde:%d/%m/%Y}. Saldo de Credits só no console: {QWEN_CONSOLE}"]
    por_modelo = {}
    registro = Path.home() / ".qwen" / "usage_record.jsonl"
    if registro.exists():
        for n, linha in enumerate(registro.read_text(encoding="utf-8").splitlines(), 1):
            try:
                r = json.loads(linha)
            except json.JSONDecodeError:
                print(f"aviso: linha {n} de {registro} não é JSON", file=sys.stderr)
                continue
            if r.get("timestamp", 0) / 1000 < desde.timestamp():
                continue
            for modelo, u in (r.get("models") or {}).items():
                m = por_modelo.setdefault(f"qwen:{modelo}", [0, 0, 0])
                m[0] += u.get("requests") or 0
                m[1] += u.get("inputTokens") or 0
                m[2] += u.get("outputTokens") or 0
    historico = Path.home() / ".delegar-cli" / "historico.jsonl"
    if historico.exists():
        corte = desde.strftime("%Y-%m-%dT%H:%M:%S")
        for linha in historico.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(linha)
            except json.JSONDecodeError:
                continue
            if r.get("cli") == "claude-qwen" and r.get("quando", "") >= corte:
                m = por_modelo.setdefault(f"claude-qwen:{r.get('modelo')}", [0, 0, 0])
                m[0] += r.get("passos") or 0
                m[1] += r.get("entrada") or 0
                m[2] += r.get("saida") or 0
    milhar = lambda n: f"{n:,}".replace(",", ".")
    for nome, (req, ent, sai) in sorted(por_modelo.items(), key=lambda x: -x[1][1]):
        rotulo = "passos" if nome.startswith("claude-qwen") else "requisições"
        linhas.append(f"{nome}: {milhar(req)} {rotulo}, {milhar(ent)} tokens de entrada, {milhar(sai)} de saída")
    if not por_modelo:
        linhas.append("nenhum uso registrado neste ciclo")
    return "\n".join(linhas)


def rodar(cmd):
    exe = shutil.which(cmd[0])
    if not exe:
        return f"(não instalado: {cmd[0]})"
    try:
        r = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
        return (r.stdout or r.stderr).strip()
    except subprocess.TimeoutExpired:
        return "(tempo esgotado)"


def main():
    alvos = sys.argv[1:] or list(COMANDOS)
    for nome in alvos:
        if nome == "qwen":
            print("== qwen")
            print(cota_qwen())
            continue
        saida = rodar(COMANDOS[nome])
        linhas = [l.rstrip() for l in saida.splitlines() if l.strip()]
        if nome == "opencode":
            # Só o que interessa: tokens, custo e modelos do dia (o calendário de atividade é ruído).
            linhas = [l for l in linhas if any(p in l.lower() for p in ("token", "cost", "custo", "$", "deepseek", "model", "session", "prompt"))]
            linhas.append("limite do plano Go: só no painel em opencode.ai")
        print(f"== {nome}")
        print("\n".join(linhas[:12]) or "(sem saída)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
