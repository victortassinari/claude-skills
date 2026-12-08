"""Lista de presença das sessões Claude Code e do vigia no canal."""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from nucleo import _em_wsl, _agora_iso, resolver_canal_dir

SEGUNDOS_INATIVO = 90
INTERVALO_RENOVACAO_PADRAO = 20


def detectar_ambiente() -> str:
    if _em_wsl():
        return "wsl"
    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def projeto_do_cwd() -> str:
    nome = Path.cwd().name.lower()
    nome = re.sub(r"[^a-z0-9-]", "-", nome)
    nome = re.sub(r"-+", "-", nome).strip("-")
    return (nome[:24] or "projeto")


def pasta_presenca() -> Path:
    d = resolver_canal_dir() / "presenca"
    d.mkdir(parents=True, exist_ok=True)
    return d


def caminho_presenca(identidade: str) -> Path:
    seguro = re.sub(r"[^a-zA-Z0-9._-]", "_", identidade)
    return pasta_presenca() / f"{seguro}.json"


def _gravar_json_atomico(caminho: Path, dados: dict[str, Any]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_name(f"{caminho.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8", newline="\n")
    os.replace(tmp, caminho)


def _parse_iso(s: str | None) -> float | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s).timestamp()
    except ValueError:
        return None


def limpar_presencas_expiradas() -> list[str]:
    """Apaga entradas com visto_em mais velho que SEGUNDOS_INATIVO."""
    removidos: list[str] = []
    limite = time.time() - SEGUNDOS_INATIVO
    for arq in pasta_presenca().glob("*.json"):
        try:
            dados = json.loads(arq.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            try:
                arq.unlink(missing_ok=True)
                removidos.append(arq.stem)
            except OSError:
                pass
            continue
        visto = _parse_iso(dados.get("visto_em"))
        if visto is None or visto < limite:
            try:
                arq.unlink(missing_ok=True)
                removidos.append(str(dados.get("id") or arq.stem))
            except OSError:
                pass
    return removidos


def _ler_presenca(caminho: Path) -> dict[str, Any] | None:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    visto = _parse_iso(dados.get("visto_em"))
    if visto is None or time.time() - visto > SEGUNDOS_INATIVO:
        return None
    return dados


def presencas_ativas() -> list[dict[str, Any]]:
    """As entradas de presença ainda válidas, como gravadas (sem nome nem descrição)."""
    saida: list[dict[str, Any]] = []
    for arq in sorted(pasta_presenca().glob("*.json")):
        dados = _ler_presenca(arq)
        if dados is not None:
            saida.append(dados)
    return saida


def listar_sessoes_ativas(eu_id: str | None = None) -> list[dict[str, Any]]:
    from apresentacao import todas_apresentacoes

    limpar_presencas_expiradas()
    apresentacoes = todas_apresentacoes()
    saida: list[dict[str, Any]] = []
    for dados in presencas_ativas():
        ap = apresentacoes.get(str(dados.get("id"))) or {}
        dados = {**dados, "nome": ap.get("nome"), "descricao": ap.get("descricao")}
        visto = _parse_iso(dados.get("visto_em")) or time.time()
        desde = _parse_iso(dados.get("desde"))
        ha = int(time.time() - visto)
        dados = {**dados, "visto_ha_segundos": ha}
        if desde is not None:
            dados["ativo_ha_segundos"] = int(time.time() - desde)
        if eu_id and dados.get("id") == eu_id:
            dados["marca"] = "(você)"
        saida.append(dados)
    saida.sort(key=lambda d: str(d.get("id", "")))
    return saida


def formatar_linha_sessao(d: dict[str, Any]) -> str:
    marca = d.get("marca") or ""
    ha = d.get("visto_ha_segundos", 0)
    nome = d.get("nome") or "(sem nome)"
    descricao = d.get("descricao") or "-"
    return (
        f"{d.get('id')}\t{nome}\t{descricao}\t{d.get('projeto')}\t{d.get('pasta')}\t"
        f"{d.get('ambiente')}\tvisto há {ha}s\t{marca}".strip()
    )


class GerenciadorPresenca:
    def __init__(
        self,
        identidade: str,
        projeto: str | None = None,
        pasta: str | None = None,
        ambiente: str | None = None,
        intervalo: float = INTERVALO_RENOVACAO_PADRAO,
    ) -> None:
        self.identidade = identidade
        self.projeto = projeto or projeto_do_cwd()
        self.pasta = pasta or os.getcwd()
        self.ambiente = ambiente or detectar_ambiente()
        self.intervalo = intervalo
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None
        self._caminho = caminho_presenca(identidade)
        self.desde = _agora_iso()

    def _corpo(self) -> dict[str, Any]:
        agora = _agora_iso()
        return {
            "id": self.identidade,
            "projeto": self.projeto,
            "pasta": self.pasta,
            "ambiente": self.ambiente,
            "pid": os.getpid(),
            "desde": self.desde,
            "visto_em": agora,
        }

    def renovar(self) -> None:
        _gravar_json_atomico(self._caminho, self._corpo())

    def _loop(self) -> None:
        while not self._parar.wait(self.intervalo):
            try:
                self.renovar()
            except OSError:
                pass

    def iniciar(self) -> None:
        self.renovar()
        self._parar.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="presenca-canal")
        self._thread.start()

    def parar(self) -> None:
        self._parar.set()
        if self._thread is not None:
            self._thread.join(timeout=self.intervalo + 2)
            self._thread = None
        try:
            self._caminho.unlink(missing_ok=True)
        except OSError:
            pass

    def __enter__(self) -> GerenciadorPresenca:
        self.iniciar()
        return self

    def __exit__(self, *args: object) -> None:
        self.parar()