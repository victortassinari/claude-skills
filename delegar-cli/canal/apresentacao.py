"""Nome e descrição de cada sessão no canal (a "apresentação").

O id de uma sessão (`claude-<pasta>-<4 hex>`) nasce sozinho e não diz quem é quem: duas sessões na mesma pasta ficam
iguais na lista de `sessoes`. A apresentação dá a cada uma um apelido curto (`nome`) e uma linha sobre o que ela faz
(`descricao`). O id continua valendo; o nome é um apelido que também serve de destino em `enviar`/`perguntar`.

Gravação: `<canal>/apresentacoes/<id>.json` com `{id, nome, descricao, quando}`. Fica fora da presença porque a
presença é reescrita a cada 20 s pelo processo do MCP; assim o CLI também pode apresentar a sessão, e o nome sobrevive
a reabrir o MCP (o id da sessão é estável).

Regras:
- nome: só `[a-z0-9._-]`, de 2 a 40 caracteres, começa por letra ou número (maiúsculas viram minúsculas e espaços viram
  hífen). Único entre as sessões ATIVAS (presença renovada há menos de 90 s): repetido é recusado com erro. Também não
  pode ser o id de outra sessão ativa, nem `todos` ou `orquestrador`.
- descricao: uma linha (quebras viram espaço), de 1 a 200 caracteres.
- Sessão sem apresentação funciona como antes.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

from nucleo import _agora_iso, resolver_canal_dir, trava_arquivo

NOME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,39}$")
NOMES_RESERVADOS = {"todos", "orquestrador"}
MAX_DESCRICAO = 200


def _stderr(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def pasta_apresentacoes() -> Path:
    d = resolver_canal_dir() / "apresentacoes"
    d.mkdir(parents=True, exist_ok=True)
    return d


def caminho_apresentacao(identidade: str) -> Path:
    seguro = re.sub(r"[^a-zA-Z0-9._-]", "_", identidade)
    return pasta_apresentacoes() / f"{seguro}.json"


def normalizar_nome(nome: str) -> str:
    """Valida e normaliza o nome. Erro explicativo (ValueError) quando não serve."""
    bruto = str(nome or "").strip()
    n = re.sub(r"\s+", "-", bruto.lower())
    if not n:
        raise ValueError("informe um nome (ex.: editor-videos-acervo)")
    if not NOME_RE.match(n):
        raise ValueError(
            f"nome inválido: {bruto!r}. Use de 2 a 40 caracteres entre a-z, 0-9, ponto, hífen e sublinhado, "
            "começando por letra ou número, sem acento (ex.: editor-videos-acervo)"
        )
    if n in NOMES_RESERVADOS:
        raise ValueError(f"o nome {n!r} é reservado do canal; escolha outro")
    return n


def normalizar_descricao(descricao: str) -> str:
    d = re.sub(r"\s+", " ", str(descricao or "")).strip()
    if not d:
        raise ValueError("informe a descrição: uma linha sobre o que esta sessão está fazendo")
    if len(d) > MAX_DESCRICAO:
        raise ValueError(f"descrição com {len(d)} caracteres; o limite é {MAX_DESCRICAO} (uma linha curta)")
    return d


def ler_apresentacao(identidade: str) -> dict[str, Any] | None:
    caminho = caminho_apresentacao(identidade)
    if not caminho.is_file():
        return None
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as erro:
        _stderr(f"canal: apresentação ilegível {caminho.name}: {erro}")
        return None
    return dados if isinstance(dados, dict) else None


def todas_apresentacoes() -> dict[str, dict[str, Any]]:
    """id -> apresentação, de todas as sessões que já se apresentaram (ativas ou não)."""
    saida: dict[str, dict[str, Any]] = {}
    try:
        arquivos = sorted(pasta_apresentacoes().glob("*.json"))
    except OSError as erro:
        _stderr(f"canal: não li as apresentações: {erro}")
        return saida
    for arq in arquivos:
        try:
            dados = json.loads(arq.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as erro:
            _stderr(f"canal: apresentação ilegível {arq.name}: {erro}")
            continue
        if isinstance(dados, dict) and dados.get("id") and dados.get("nome"):
            saida[str(dados["id"])] = dados
    return saida


def _ids_ativos() -> set[str]:
    from presenca import presencas_ativas

    return {str(d.get("id")) for d in presencas_ativas() if d.get("id")}


def apresentar(identidade: str, nome: str, descricao: str) -> dict[str, Any]:
    """Grava nome e descrição da sessão. Recusa (ValueError) nome inválido ou em uso por outra sessão ativa; erro de
    gravação sobe como OSError com o caminho."""
    if not identidade:
        raise ValueError("sessão sem id: não dá para apresentar")
    n = normalizar_nome(nome)
    d = normalizar_descricao(descricao)
    with trava_arquivo(pasta_apresentacoes() / ".trava", "das apresentações"):
        ativos = _ids_ativos()
        if n in ativos and n != identidade:
            raise ValueError(f"o nome {n!r} é o id de outra sessão ativa; escolha outro")
        for outro_id, ap in todas_apresentacoes().items():
            if outro_id == identidade or outro_id not in ativos:
                continue
            if str(ap.get("nome", "")).lower() == n:
                raise ValueError(
                    f"o nome {n!r} já está em uso pela sessão ativa {outro_id} "
                    f"({ap.get('descricao') or 'sem descrição'}); escolha outro"
                )
        dados = {"id": identidade, "nome": n, "descricao": d, "quando": _agora_iso()}
        caminho = caminho_apresentacao(identidade)
        tmp = caminho.with_name(f"{caminho.name}.{os.getpid()}.tmp")
        try:
            tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8", newline="\n")
            os.replace(tmp, caminho)
        except OSError as erro:
            raise OSError(f"não gravei a apresentação de {identidade} em {caminho}: {erro}") from erro
    return dados


def nome_de(identidade: str | None) -> str | None:
    if not identidade:
        return None
    ap = ler_apresentacao(identidade)
    return str(ap["nome"]) if ap and ap.get("nome") else None


def rotulo(identidade: str | None, nome: str | None = None) -> str:
    """`nome (id)` quando a sessão tem nome; senão o id."""
    nome = nome or nome_de(identidade)
    if nome and nome != identidade:
        return f"{nome} ({identidade})"
    return str(identidade or "?")


def resolver_id(alvo: str | None) -> str | None:
    """Troca um nome pelo id da sessão. Id, `todos`, `orquestrador` ou texto desconhecido voltam como vieram (agente
    sem apresentação continua sendo endereçado pelo id). Nome ambíguo entre sessões ativas é erro."""
    if alvo is None:
        return None
    a = str(alvo).strip()
    if not a or a in NOMES_RESERVADOS:
        return a
    ativos = _ids_ativos()
    if a in ativos:
        return a
    chave = a.lower()
    donos = [i for i, ap in todas_apresentacoes().items() if str(ap.get("nome", "")).lower() == chave]
    if not donos:
        return a
    donos_ativos = [i for i in donos if i in ativos]
    if len(donos_ativos) > 1:
        raise ValueError(f"o nome {a!r} está em mais de uma sessão ativa ({', '.join(donos_ativos)}); use o id")
    if donos_ativos:
        return donos_ativos[0]
    if len(donos) == 1:
        return donos[0]
    # Só sessões inativas com esse nome: vale a última que se apresentou.
    aps = todas_apresentacoes()
    return max(donos, key=lambda i: str(aps[i].get("quando") or ""))


def limpar_apresentacoes_antigas(dias: int) -> list[str]:
    """Apaga apresentações de sessões inativas sem mudança há `dias` dias."""
    limite = time.time() - dias * 86400
    ativos = _ids_ativos()
    removidas: list[str] = []
    for arq in pasta_apresentacoes().glob("*.json"):
        try:
            if arq.stat().st_mtime >= limite:
                continue
            dados = ler_apresentacao(arq.stem) or {}
            if str(dados.get("id") or arq.stem) in ativos:
                continue
            arq.unlink()
            removidas.append(str(dados.get("id") or arq.stem))
        except OSError as erro:
            _stderr(f"canal: não apaguei a apresentação {arq.name}: {erro}")
    return removidas
