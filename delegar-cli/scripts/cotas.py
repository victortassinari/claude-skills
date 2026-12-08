#!/usr/bin/env python3
"""Mostra, em poucas linhas, quanto resta das cotas dos planos usados na delegação (grok, agy, opencode).

Uso: python cotas.py            (os três)
     python cotas.py grok agy   (só os citados)

- grok: `grok usage` (plano e percentual semanal JÁ USADO).
- agy: `agy usage` (percentual RESTANTE, semanal e de 5 horas, por família de modelo).
- opencode: `opencode stats --days 0 --models --cost` (uso de hoje). O limite do plano OpenCode Go não aparece no CLI:
  fica no painel da conta em opencode.ai.
"""
import shutil
import subprocess
import sys

COMANDOS = {
    "grok": ["grok", "usage"],
    "agy": ["agy", "usage"],
    "opencode": ["opencode", "stats", "--days", "0", "--models", "--cost"],
}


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
