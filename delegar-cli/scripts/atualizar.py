#!/usr/bin/env python3
"""Confere se há versão nova dos CLIs da delegação e, com --instalar, atualiza.

Uso: python atualizar.py                   (só confere: versão instalada e a mais nova, quando dá para saber)
     python atualizar.py --instalar        (atualiza os que têm versão nova, e os que não dá para conferir antes)
     python atualizar.py --instalar qwen   (só os citados: grok, agy, opencode, qwen, claude)

Nunca atualize com um agente delegado rodando: o executável é trocado no meio do trabalho dele. O script recusa
--instalar de um CLI com delegação em andamento (registro em <canal>/agentes/), a menos que venha --forcar.
O `claude` entra porque o `claude-qwen` é o próprio Claude Code apontado para o Token Plan.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "canal"))

# versao: comando que imprime a versão instalada. ultima: como saber a mais nova sem instalar (None: não há jeito
# confiável, o comando de atualizar é que confere). instalar: o comando oficial de atualização de cada CLI.
CLIS = {
    "grok": {"versao": ["grok", "--version"], "ultima": "grok", "instalar": ["grok", "update"]},
    "agy": {"versao": ["agy", "--version"], "ultima": None, "instalar": ["agy", "update"]},
    # O pacote npm `opencode-ai` está numa versão antiga; o `opencode upgrade` confere sozinho e não faz nada se já está na última.
    "opencode": {"versao": ["opencode", "--version"], "ultima": None, "instalar": ["opencode", "upgrade"]},
    # `qwen update` só imprime o comando do npm; quem instala é o gerenciador de onde o qwen veio (pnpm ou npm).
    "qwen": {"versao": ["qwen", "--version"], "ultima": ["npm", "view", "@qwen-code/qwen-code", "version"], "instalar": "pacote-node",
             "pacote": "@qwen-code/qwen-code"},
    # Instalação nativa (~/.local/bin): o canal dela pode estar à frente do npm, por isso só "mais nova" conta.
    "claude": {"versao": ["claude", "--version"], "ultima": ["npm", "view", "@anthropic-ai/claude-code", "version"], "instalar": ["claude", "update"]},
}


def rodar(cmd, tempo=120):
    exe = shutil.which(cmd[0])
    if not exe:
        return None, f"não instalado: {cmd[0]}"
    try:
        r = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=tempo)
    except subprocess.TimeoutExpired:
        return None, "tempo esgotado"
    return r.returncode, ((r.stdout or "") + "\n" + (r.stderr or "")).strip()


def versao_de(texto):
    m = re.search(r"\d+\.\d+\.\d+(?:[-.][0-9A-Za-z.]+)?", texto or "")
    return m.group(0) if m else None


def numeros(v):
    return tuple(int(x) for x in re.findall(r"\d+", v.split("-")[0])[:3]) if v else ()


def comando_instalar(nome):
    cfg = CLIS[nome]
    if cfg["instalar"] != "pacote-node":
        return cfg["instalar"]
    exe = (shutil.which(nome) or "").lower()
    if "pnpm" in exe:
        return ["pnpm", "add", "-g", cfg["pacote"] + "@latest"]
    return ["npm", "install", "-g", cfg["pacote"] + "@latest"]


def ultima(nome):
    fonte = CLIS[nome]["ultima"]
    if fonte == "grok":
        rc, saida = rodar(["grok", "update", "--check", "--json"])
        try:
            return json.loads(saida[saida.index("{"): saida.rindex("}") + 1]).get("latestVersion")
        except ValueError as erro:
            print(f"aviso: não li a resposta de `grok update --check` ({erro})", file=sys.stderr)
            return None
    if not fonte:
        return None
    rc, saida = rodar(fonte)
    return versao_de(saida) if rc == 0 else None


def delegacoes_ativas():
    try:
        from nucleo import resolver_canal_dir
    except ImportError:
        return []
    return sorted(p.stem.split("--", 1)[-1] for p in (resolver_canal_dir() / "agentes").glob("*.json"))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("clis", nargs="*", help="grok, agy, opencode, qwen, claude (padrão: todos)")
    p.add_argument("--instalar", action="store_true", help="atualiza o que tiver versão nova")
    p.add_argument("--forcar", action="store_true", help="instala mesmo com delegação em andamento")
    a = p.parse_args()
    alvos = a.clis or list(CLIS)
    desconhecidos = [c for c in alvos if c not in CLIS]
    if desconhecidos:
        p.error(f"CLI desconhecido: {', '.join(desconhecidos)} (use {', '.join(CLIS)})")
    # Só barra o CLI que tem agente rodando (id `<cli>-<rótulo>`; o claude-qwen roda o executável do claude).
    prefixo = {"claude": "claude-qwen-"}
    ativos = [c for c in delegacoes_ativas() if any(c.startswith(prefixo.get(n, n + "-")) for n in alvos)]
    if a.instalar and ativos and not a.forcar:
        sys.exit(f"há delegação em andamento com esses CLIs ({', '.join(ativos)}): espere terminar ou use --forcar")
    falhas = 0
    for nome in alvos:
        rc, saida = rodar(CLIS[nome]["versao"])
        if rc is None:
            print(f"{nome:9} {saida}")
            continue
        atual = versao_de(saida)
        nova = ultima(nome)
        if nova and numeros(nova) > numeros(atual):
            situacao = f"NOVA VERSÃO {nova}"
        elif nova:
            situacao = "em dia"
        else:
            situacao = "sem como conferir antes (o comando de atualizar confere)"
        print(f"{nome:9} instalado {atual or '?':12} {situacao}")
        if a.instalar and (situacao.startswith("NOVA") or not nova):
            cmd = comando_instalar(nome)
            rc, saida = rodar(cmd, tempo=600)
            ultimas = "\n".join(f"{'':10}{l.strip()}" for l in saida.splitlines()[-4:] if l.strip() and "Node.js" not in l)
            print(f"{'':10}{' '.join(cmd)}: código {rc}\n{ultimas}")
            _, depois = rodar(CLIS[nome]["versao"])
            agora = versao_de(depois)
            print(f"{'':10}agora: {agora}")
            if not rc and cmd[0] == "pnpm" and nova and numeros(agora) < numeros(nova):
                # O pnpm 11 segura versão publicada há menos de um dia (minimumReleaseAge), por segurança: não é falha.
                print(f"{'':10}ADIADA: o pnpm só instala versão publicada há mais de um dia (minimumReleaseAge); rode de novo amanhã")
            elif rc or (nova and numeros(agora) < numeros(nova)):
                print(f"{'':10}FALHOU: continua em {agora}", file=sys.stderr)
                falhas += 1
    if not a.instalar:
        print("\nPara atualizar: python atualizar.py --instalar [cli ...]")
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    main()
