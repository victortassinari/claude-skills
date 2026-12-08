"""Id de uma sessão no canal, igual para o hook e para o MCP da mesma sessão do Claude Code.

Ordem:
1. `CANAL_COMO` (agentes disparados pelo delegar.py recebem o nome por variável);
2. o id da sessão do Claude Code (`CLAUDE_CODE_SESSION_ID` no ambiente dos processos que ele inicia; o hook recebe o
   mesmo valor como `session_id` no JSON de entrada): `claude-<projeto>-<4 primeiros hex da sessão>`;
3. `CLAUDE_PID` (o processo do Claude Code), com o mesmo formato;
4. sorteio (vale enquanto o processo viver).

Assim o hook (que avisa das mensagens novas a cada pedido do usuário) e o MCP (que envia e lê) falam pelo mesmo id
sem combinar nada, no Windows e no WSL.
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
from pathlib import Path


def projeto_da_pasta(pasta: str | os.PathLike[str] | None) -> str:
    nome = Path(pasta or os.getcwd()).name.lower()
    nome = re.sub(r"[^a-z0-9-]+", "-", nome).strip("-")
    return (nome or "sessao")[:24].strip("-") or "sessao"


def _sufixo(semente: str) -> str:
    return hashlib.sha256(semente.encode("utf-8")).hexdigest()[:4]


def id_da_sessao(pasta: str | os.PathLike[str] | None = None, session_id: str | None = None) -> str:
    """Id desta sessão no canal. `session_id` vem do JSON do hook; o MCP usa o ambiente."""
    fixo = os.environ.get("CANAL_COMO", "").strip()
    if fixo:
        return fixo
    projeto = projeto_da_pasta(pasta)
    sessao = (session_id or os.environ.get("CLAUDE_CODE_SESSION_ID", "")).strip()
    if sessao:
        return f"claude-{projeto}-{_sufixo('sessao:' + sessao)}"
    pid = os.environ.get("CLAUDE_PID", "").strip()
    if pid:
        return f"claude-{projeto}-{_sufixo('pid:' + pid)}"
    return f"claude-{projeto}-{secrets.token_hex(2)}"
