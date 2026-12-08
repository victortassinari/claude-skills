"""Id de uma sessão no canal, igual para o hook e para o MCP da mesma sessão do Claude Code.

Ordem:
1. `CANAL_COMO` (agentes disparados pelo delegar.py recebem o nome por variável);
2. o id da sessão do Claude Code (`CLAUDE_CODE_SESSION_ID` no ambiente dos processos que ele inicia; o hook recebe o
   mesmo valor como `session_id` no JSON de entrada): `claude-<projeto>-<4 primeiros hex da sessão>`;
3. o agente que o delegar.py registrou para a pasta (CLI que não repassa variáveis ao MCP, como o grok);
4. `CLAUDE_PID` (o processo do Claude Code), com o mesmo formato;
5. sorteio (vale enquanto o processo viver).

Assim o hook (que avisa das mensagens novas a cada pedido do usuário) e o MCP (que envia e lê) falam pelo mesmo id
sem combinar nada, no Windows e no WSL. O primeiro a calcular grava o id em `<canal>/ids/`; depois todos (o CLI no
terminal da sessão, o delegar.py) leem de lá, em qualquer pasta.
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import sys
from pathlib import Path


def projeto_da_pasta(pasta: str | os.PathLike[str] | None) -> str:
    nome = Path(pasta or os.getcwd()).name.lower()
    nome = re.sub(r"[^a-z0-9-]+", "-", nome).strip("-")
    return (nome or "sessao")[:24].strip("-") or "sessao"


def _sufixo(semente: str) -> str:
    return hashlib.sha256(semente.encode("utf-8")).hexdigest()[:4]


def _arquivo_registro(sessao: str) -> Path:
    from nucleo import resolver_canal_dir

    return resolver_canal_dir() / "ids" / f"{hashlib.sha256(('sessao:' + sessao).encode('utf-8')).hexdigest()[:16]}.txt"


def _ler_registro(sessao: str) -> str | None:
    """O id que a sessão recebeu na primeira vez (hook de início ou MCP, os dois na pasta do projeto). Assim o terminal da
    sessão, que pode estar em outra pasta, e o delegar.py chegam ao mesmo id."""
    try:
        arq = _arquivo_registro(sessao)
        return arq.read_text(encoding="utf-8").strip() or None if arq.is_file() else None
    except OSError as erro:
        print(f"canal: não li o registro do id da sessão: {erro}", file=sys.stderr)
        return None


def _gravar_registro(sessao: str, identidade: str) -> None:
    try:
        arq = _arquivo_registro(sessao)
        arq.parent.mkdir(parents=True, exist_ok=True)
        if not arq.exists():
            arq.write_text(identidade, encoding="utf-8")
    except OSError as erro:
        print(f"canal: não gravei o registro do id da sessão: {erro}", file=sys.stderr)


def _id_na_presenca(sufixo: str) -> str | None:
    """Sessão que nasceu antes do registro: o MCP dela já está na lista de presença com o id certo."""
    try:
        from nucleo import resolver_canal_dir

        for arq in (resolver_canal_dir() / "presenca").glob(f"claude-*-{sufixo}.json"):
            return arq.stem
    except OSError as erro:
        print(f"canal: não li a lista de presença: {erro}", file=sys.stderr)
    return None


def _chave_pasta(pasta: str | os.PathLike[str]) -> str:
    alvo = os.path.normcase(os.path.realpath(str(pasta)))
    return hashlib.sha256(alvo.encode("utf-8")).hexdigest()[:16]


def registrar_agente(pasta: str | os.PathLike[str], como: str, conversa: str) -> Path:
    """O delegar.py grava quem é o agente que roda nesta pasta. CLI que não repassa as variáveis ao MCP (o grok) inicia o
    MCP na pasta de trabalho do agente, e o MCP acha a identidade por aqui. Apague com `remover_agente` ao terminar."""
    from nucleo import resolver_canal_dir
    import json
    import time

    arq = resolver_canal_dir() / "agentes" / f"{_chave_pasta(pasta)}--{como}.json"
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps({"como": como, "conversa": conversa, "pasta": str(pasta), "desde": time.time()}), encoding="utf-8")
    return arq


def agente_da_pasta(pasta: str | os.PathLike[str]) -> dict | None:
    """O agente registrado pelo delegar.py para esta pasta. Dois na mesma pasta: vale o mais recente, com aviso."""
    import json
    from nucleo import resolver_canal_dir

    try:
        achados = []
        for arq in (resolver_canal_dir() / "agentes").glob(f"{_chave_pasta(pasta)}--*.json"):
            try:
                achados.append(json.loads(arq.read_text(encoding="utf-8")))
            except (OSError, json.JSONDecodeError) as erro:
                print(f"canal: registro de agente ilegível {arq.name}: {erro}", file=sys.stderr)
    except OSError as erro:
        print(f"canal: não li os registros de agentes: {erro}", file=sys.stderr)
        return None
    if not achados:
        return None
    achados.sort(key=lambda d: d.get("desde", 0))
    if len(achados) > 1:
        print(f"canal: {len(achados)} agentes registrados nesta pasta; uso o mais recente ({achados[-1].get('como')}). "
              "Dê pastas diferentes a agentes simultâneos.", file=sys.stderr)
    return achados[-1]


def id_da_sessao(pasta: str | os.PathLike[str] | None = None, session_id: str | None = None) -> str:
    """Id desta sessão no canal. `session_id` vem do JSON do hook; o MCP usa o ambiente."""
    fixo = os.environ.get("CANAL_COMO", "").strip()
    if fixo:
        return fixo
    sessao = (session_id or os.environ.get("CLAUDE_CODE_SESSION_ID", "")).strip()
    if sessao:
        registrado = _ler_registro(sessao)
        if registrado:
            return registrado
        sufixo = _sufixo('sessao:' + sessao)
        novo = _id_na_presenca(sufixo) or f"claude-{projeto_da_pasta(pasta)}-{sufixo}"
        _gravar_registro(sessao, novo)
        return novo
    projeto = projeto_da_pasta(pasta)
    agente = agente_da_pasta(pasta or os.getcwd())
    if agente and agente.get("como"):
        return str(agente["como"])
    pid = os.environ.get("CLAUDE_PID", "").strip()
    if pid:
        return f"claude-{projeto}-{_sufixo('pid:' + pid)}"
    return f"claude-{projeto}-{secrets.token_hex(2)}"
