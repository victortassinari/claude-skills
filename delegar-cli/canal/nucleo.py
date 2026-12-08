"""Núcleo do canal de mensagens entre agentes (stdlib, multiplataforma)."""
from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

CANCELADO_ESPERA = "cancelado"

NOME_CONVERSA_RE = re.compile(r"^[a-z0-9._-]+$")
SEGUNDOS_TRAVA_VELHA = 30
INTERVALO_TRAVA_MS = 0.05


def _agora_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _stderr(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _usuario_windows_para_wsl() -> str | None:
    perfil = os.environ.get("USERPROFILE", "")
    if perfil.startswith("/mnt/c/Users/"):
        partes = perfil.strip("/").split("/")
        if len(partes) >= 4 and partes[0] == "mnt" and partes[1] == "c" and partes[2] == "Users":
            return partes[3]
    # A skill instalada no perfil do Windows (/mnt/c/Users/<usuário>/...) já diz o usuário, sem abrir o cmd.exe, que
    # custa quase 1 s e roda a cada hook.
    partes = Path(os.path.abspath(__file__)).parts  # sem resolve(): cada lstat em /mnt/c custa uns 20 ms
    if len(partes) > 4 and partes[1:4] == ("mnt", "c", "Users"):
        return partes[4]
    wslenv = os.environ.get("WSLENV", "")
    if "USERNAME" in wslenv.upper():
        try:
            r = subprocess.run(
                ["cmd.exe", "/c", "echo", "%USERNAME%"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            nome = (r.stdout or "").strip().splitlines()[-1].strip() if r.returncode == 0 else ""
            if nome and nome != "%USERNAME%":
                return nome
        except (OSError, subprocess.TimeoutExpired):
            pass
    try:
        r = subprocess.run(
            ["cmd.exe", "/c", "echo", "%USERNAME%"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        nome = (r.stdout or "").strip()
        if "\n" in nome:
            nome = nome.splitlines()[-1].strip()
        if nome and nome != "%USERNAME%":
            return nome
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None


def _em_wsl() -> bool:
    if os.environ.get("WSL_DISTRO_NAME") or os.environ.get("WSL_INTEROP"):
        return True
    try:
        with open("/proc/version", "r", encoding="utf-8", errors="ignore") as f:
            return "microsoft" in f.read().lower()
    except OSError:
        return False


def resolver_canal_dir() -> Path:
    """Pasta raiz do canal (CANAL_DIR ou ~/.delegar-cli/canal; WSL compartilha com Windows)."""
    env = os.environ.get("CANAL_DIR", "").strip()
    if env:
        p = Path(env).expanduser()
        p.mkdir(parents=True, exist_ok=True)
        return p.resolve()
    if _em_wsl():
        usuario = _usuario_windows_para_wsl()
        if usuario:
            candidato = Path(f"/mnt/c/Users/{usuario}/.delegar-cli/canal")
            if candidato.parent.parent.exists():
                candidato.mkdir(parents=True, exist_ok=True)
                return candidato.resolve()
    base = Path.home() / ".delegar-cli" / "canal"
    base.mkdir(parents=True, exist_ok=True)
    return base.resolve()


def pasta_arquivo() -> Path:
    d = resolver_canal_dir() / "arquivo"
    d.mkdir(parents=True, exist_ok=True)
    return d


def validar_nome_conversa(nome: str) -> None:
    if not NOME_CONVERSA_RE.match(nome):
        raise ValueError(
            f"nome de conversa inválido: {nome!r} (use só [a-z0-9._-])"
        )


def caminho_conversa(nome: str) -> Path:
    validar_nome_conversa(nome)
    return resolver_canal_dir() / f"{nome}.jsonl"


def caminho_trava(nome: str) -> Path:
    return caminho_conversa(nome).with_suffix(".lock")


def caminho_cursor(nome: str, participante: str) -> Path:
    seg = re.sub(r"[^a-zA-Z0-9._-]", "_", participante)
    return resolver_canal_dir() / f"{nome}.{seg}.cursor"


def pasta_caixas() -> Path:
    d = resolver_canal_dir() / "caixas"
    d.mkdir(parents=True, exist_ok=True)
    return d


def caminho_caixa(identidade: str) -> Path:
    seguro = re.sub(r"[^a-zA-Z0-9._-]", "_", identidade)
    return pasta_caixas() / seguro


def caminho_contador_paradas(identidade: str) -> Path:
    return caminho_caixa(identidade).with_name(f"{caminho_caixa(identidade).name}.paradas")


def caminho_avisado(identidade: str) -> Path:
    return caminho_caixa(identidade).with_name(f"{caminho_caixa(identidade).name}.avisado")


def caixa_marcada(identidade: str) -> bool:
    return caminho_caixa(identidade).is_file()


def apagar_marca_caixa(identidade: str) -> None:
    p = caminho_caixa(identidade)
    if not p.is_file():
        return
    try:
        p.unlink()
    except OSError as e:
        _stderr(f"erro ao apagar marca de caixa {identidade!r}: {e}")


def _tocar_arquivo_atomico(caminho: Path) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_name(f"{caminho.name}.{os.getpid()}.tmp")
    tmp.write_text("", encoding="utf-8")
    os.replace(tmp, caminho)


def marcar_caixa(identidade: str) -> None:
    if not identidade or identidade == "todos":
        return
    try:
        _tocar_arquivo_atomico(caminho_caixa(identidade))
    except OSError as e:
        _stderr(f"erro ao marcar caixa para {identidade!r}: {e}")


def destinatarios_caixa(nome: str, para: str) -> list[str]:
    if para != "todos":
        return [para]
    ids: list[str] = []
    dono = dono_da_conversa(nome)
    if dono:
        ids.append(dono)
    ab = ler_abertura(nome)
    if ab is not None:
        try:
            meta = json.loads(str(ab.get("texto") or "{}"))
        except json.JSONDecodeError:
            meta = {}
        participantes = meta.get("participantes")
        if isinstance(participantes, list):
            for pid in participantes:
                if isinstance(pid, str) and pid and pid not in ids:
                    ids.append(pid)
    return ids


def ler_contador_paradas(identidade: str) -> int:
    p = caminho_contador_paradas(identidade)
    if not p.is_file():
        return 0
    try:
        return int(p.read_text(encoding="utf-8").strip() or "0")
    except (OSError, ValueError):
        return 0


def gravar_contador_paradas(identidade: str, valor: int) -> None:
    p = caminho_contador_paradas(identidade)
    try:
        if valor <= 0:
            if p.is_file():
                p.unlink()
            return
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f"{p.name}.{os.getpid()}.tmp")
        tmp.write_text(str(valor), encoding="utf-8")
        os.replace(tmp, p)
    except OSError as e:
        _stderr(f"erro ao gravar contador de paradas para {identidade!r}: {e}")


def zerar_contador_paradas(identidade: str) -> None:
    gravar_contador_paradas(identidade, 0)


def _gravar_json_atomico(caminho: Path, dados: dict[str, Any]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_name(f"{caminho.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8", newline="\n")
    os.replace(tmp, caminho)


def ler_mapa_avisado(identidade: str) -> dict[str, int]:
    p = caminho_avisado(identidade)
    if not p.is_file():
        return {}
    try:
        bruto = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(bruto, dict):
        return {}
    saida: dict[str, int] = {}
    for chave, valor in bruto.items():
        if not isinstance(chave, str):
            continue
        try:
            saida[chave] = int(valor)
        except (TypeError, ValueError):
            continue
    return saida


def gravar_mapa_avisado(identidade: str, dados: dict[str, int]) -> None:
    try:
        _gravar_json_atomico(caminho_avisado(identidade), dados)
    except OSError as e:
        _stderr(f"erro ao gravar avisado para {identidade!r}: {e}")


def registrar_avisado(identidade: str, itens: list[tuple[str, dict[str, Any]]]) -> None:
    if not itens:
        return
    mapa = ler_mapa_avisado(identidade)
    for conversa, msg in itens:
        try:
            mid = int(msg.get("id", 0))
        except (TypeError, ValueError):
            continue
        mapa[conversa] = max(mapa.get(conversa, 0), mid)
    gravar_mapa_avisado(identidade, mapa)


def slug_titulo(titulo: str) -> str:
    t = titulo.strip().lower()
    t = re.sub(r"\s+", "-", t)
    t = re.sub(r"[^a-z0-9._-]", "", t)
    return t or "conversa"


def gerar_id_orquestrador(projeto: str) -> str:
    p = slug_titulo(projeto) or "projeto"
    sufixo = secrets.token_hex(2)
    return f"claude-{p}-{sufixo}"


def nome_conversa_dm(id_a: str, id_b: str) -> str:
    a, b = sorted([id_a, id_b])
    nome = f"dm--{a}--{b}"
    validar_nome_conversa(nome)
    return nome


def abrir_dm_se_necessario(id_a: str, id_b: str, dono: str) -> str:
    """Conversa direta entre dois participantes (criada na primeira mensagem)."""
    nome = nome_conversa_dm(id_a, id_b)
    if caminho_conversa(nome).is_file():
        return nome
    pasta_trabalho = os.getcwd()
    texto_abertura = json.dumps(
        {
            "projeto": "dm",
            "pasta": pasta_trabalho,
            "titulo": "mensagem direta",
            "participantes": sorted([id_a, id_b]),
        },
        ensure_ascii=False,
    )
    enviar(nome, dono, "todos", texto_abertura, tipo="abertura")
    return nome


def _token_trava() -> str:
    return f"{uuid.uuid4().hex}:{os.getpid()}"


def _ler_conteudo_trava(caminho: Path) -> str | None:
    try:
        return caminho.read_text(encoding="utf-8").strip()
    except OSError as erro:
        _stderr(f"aviso: não foi possível ler trava {caminho.name}: {erro}")
        return None


def apagar_trava_se_mesmo_token(caminho: Path, token: str) -> None:
    """Só remove a trava se o token ainda for o nosso (evita apagar trava de outro processo)."""
    atual = _ler_conteudo_trava(caminho)
    if atual is None:
        return
    if atual != token:
        _stderr(
            f"aviso: trava {caminho.name} já pertence a outro processo ({atual!r}); "
            "não foi apagada"
        )
        return
    try:
        caminho.unlink(missing_ok=True)
    except OSError as erro:
        _stderr(f"aviso: não foi possível apagar trava {caminho.name}: {erro}")


@contextmanager
def trava_conversa(nome: str) -> Iterator[None]:
    """Trava por arquivo com token único. Seção crítica curta (só o append na conversa)."""
    with trava_arquivo(caminho_trava(nome), f"da conversa {nome!r}"):
        yield


@contextmanager
def trava_arquivo(caminho: Path, rotulo: str) -> Iterator[None]:
    """Trava por arquivo (O_EXCL) com token único; trava velha (> 30 s) é tomada. `rotulo` só entra na mensagem de erro."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    token = _token_trava()
    inicio = time.monotonic()
    fd: int | None = None
    while True:
        try:
            fd = os.open(str(caminho), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, token.encode("ascii"))
            except OSError as erro:
                _stderr(f"aviso: falha ao gravar token na trava {caminho.name}: {erro}")
            break
        except FileExistsError:
            try:
                idade = time.time() - caminho.stat().st_mtime
                if idade > SEGUNDOS_TRAVA_VELHA:
                    try:
                        caminho.unlink(missing_ok=True)
                    except OSError as erro:
                        _stderr(
                            f"aviso: não foi possível remover trava expirada "
                            f"{caminho.name}: {erro}"
                        )
                    continue
            except OSError as erro:
                _stderr(f"aviso: não foi possível inspecionar trava {caminho.name}: {erro}")
            if time.monotonic() - inicio > 120:
                raise TimeoutError(f"não foi possível obter a trava {rotulo}")
            time.sleep(INTERVALO_TRAVA_MS)
    try:
        yield
        try:
            os.utime(caminho, None)
        except OSError as erro:
            _stderr(f"aviso: não foi possível renovar mtime da trava {caminho.name}: {erro}")
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError as erro:
                _stderr(f"aviso: falha ao fechar descritor da trava {caminho.name}: {erro}")
        apagar_trava_se_mesmo_token(caminho, token)


def _parse_linha(linha: str, arquivo: str, num: int) -> dict[str, Any] | None:
    linha = linha.strip()
    if not linha:
        return None
    try:
        obj = json.loads(linha)
        if not isinstance(obj, dict):
            raise ValueError("não é objeto JSON")
        return obj
    except (json.JSONDecodeError, ValueError) as e:
        _stderr(f"aviso: linha {num} ignorada em {arquivo}: {e}")
        return None


def ler_mensagens(nome: str) -> list[dict[str, Any]]:
    caminho = caminho_conversa(nome)
    if not caminho.is_file():
        return []
    saida: list[dict[str, Any]] = []
    with caminho.open("r", encoding="utf-8") as f:
        for i, linha in enumerate(f, 1):
            msg = _parse_linha(linha, caminho.name, i)
            if msg is not None:
                saida.append(msg)
    return saida


def ler_abertura(nome: str) -> dict[str, Any] | None:
    for msg in ler_mensagens(nome):
        if msg.get("tipo") == "abertura":
            return msg
    return None


def dono_da_conversa(nome: str) -> str | None:
    ab = ler_abertura(nome)
    if ab is None:
        return None
    return str(ab.get("de") or "")


def listar_conversas() -> list[str]:
    raiz = resolver_canal_dir()
    nomes: list[str] = []
    for p in raiz.glob("*.jsonl"):
        nomes.append(p.stem)
    return sorted(nomes)


def _proximo_id(mensagens: list[dict[str, Any]]) -> int:
    mx = 0
    for m in mensagens:
        try:
            mx = max(mx, int(m.get("id", 0)))
        except (TypeError, ValueError):
            continue
    return mx + 1


def enviar(
    nome: str,
    de: str,
    para: str,
    texto: str,
    tipo: str = "aviso",
    responde_a: int | None = None,
) -> int:
    validar_nome_conversa(nome)
    caminho = caminho_conversa(nome)
    with trava_conversa(nome):
        mensagens = ler_mensagens(nome) if caminho.is_file() else []
        novo_id = _proximo_id(mensagens)
        registro = {
            "id": novo_id,
            "quando": _agora_iso(),
            "de": de,
            "para": para,
            "tipo": tipo,
            "texto": texto,
            "responde_a": responde_a,
        }
        de_nome = _nome_da_sessao(de)
        if de_nome:
            registro["de_nome"] = de_nome
        caminho.parent.mkdir(parents=True, exist_ok=True)
        with caminho.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")
        for dest in destinatarios_caixa(nome, para):
            marcar_caixa(dest)
        return novo_id


def ler_cursor(nome: str, participante: str) -> int:
    p = caminho_cursor(nome, participante)
    if not p.is_file():
        return 0
    try:
        return int(p.read_text(encoding="utf-8").strip() or "0")
    except (OSError, ValueError):
        return 0


def gravar_cursor(nome: str, participante: str, ultimo_id: int) -> None:
    p = caminho_cursor(nome, participante)
    p.write_text(str(ultimo_id), encoding="utf-8")


def mensagem_enderecada_a(
    msg: dict[str, Any],
    como: str,
    dono: str | None,
    todas_broadcast: bool = False,
) -> bool:
    if msg.get("tipo") == "abertura":
        # A abertura é metadado da conversa (dono, título, pasta): lida por ler_abertura, nunca conta como mensagem nova.
        return False
    para = msg.get("para")
    if para == como:
        return True
    if para == "todos":
        if todas_broadcast:
            return True
        if dono is not None and como == dono:
            return True
    return False


def peek_nao_lidas(
    nome: str,
    como: str,
    todas_broadcast: bool = False,
) -> list[dict[str, Any]]:
    dono = dono_da_conversa(nome)
    cursor = ler_cursor(nome, como)
    novas: list[dict[str, Any]] = []
    for msg in ler_mensagens(nome):
        try:
            mid = int(msg.get("id", 0))
        except (TypeError, ValueError):
            continue
        if mid <= cursor:
            continue
        if mensagem_enderecada_a(msg, como, dono, todas_broadcast=todas_broadcast):
            novas.append(msg)
    return novas


def listar_pendencias_nao_lidas(
    como: str,
    todas_broadcast: bool = True,
) -> list[tuple[str, dict[str, Any]]]:
    saida: list[tuple[str, dict[str, Any]]] = []
    for conversa in listar_conversas():
        for msg in peek_nao_lidas(conversa, como, todas_broadcast=todas_broadcast):
            saida.append((conversa, msg))
    return saida


def pendencias_para_avisar(
    como: str,
    todas_broadcast: bool = True,
) -> list[tuple[str, dict[str, Any]]]:
    avisado = ler_mapa_avisado(como)
    novos: list[tuple[str, dict[str, Any]]] = []
    for conversa, msg in listar_pendencias_nao_lidas(como, todas_broadcast=todas_broadcast):
        try:
            mid = int(msg.get("id", 0))
        except (TypeError, ValueError):
            continue
        if mid > avisado.get(conversa, 0):
            novos.append((conversa, msg))
    return novos


def formatar_linha_aviso(
    como: str,
    itens: list[tuple[str, dict[str, Any]]],
) -> str:
    n = len(itens)
    remetentes: list[str] = []
    vistos_de: set[str] = set()
    conversas: list[str] = []
    vistos_conv: set[str] = set()
    total_de = 0
    total_conv = 0
    for conversa, msg in itens:
        if conversa not in vistos_conv:
            vistos_conv.add(conversa)
            total_conv += 1
            if len(conversas) < 3:
                conversas.append(conversa)
        de = rotulo_remetente(msg)
        if de not in vistos_de:
            vistos_de.add(de)
            total_de += 1
            if len(remetentes) < 5:
                remetentes.append(de)
    rem_str = ", ".join(remetentes)
    if total_de > len(remetentes):
        rem_str = f"{rem_str}, ..." if rem_str else "..."
    conv_str = ", ".join(conversas)
    if total_conv > len(conversas):
        conv_str = f"{conv_str}, ..." if conv_str else "..."
    return (
        f"Canal: {n} mensagem(ns) nova(s) para {como}, de {rem_str} (conversas: {conv_str}). "
        "Leia com a ferramenta `ler` do MCP `canal` e responda com `enviar`."
    )


def sincronizar_marca_caixa(como: str, todas_broadcast: bool = True) -> None:
    if listar_pendencias_nao_lidas(como, todas_broadcast=todas_broadcast):
        return
    apagar_marca_caixa(como)


def filtrar_novas(
    nome: str,
    como: str,
    todas_broadcast: bool = False,
) -> list[dict[str, Any]]:
    novas = peek_nao_lidas(nome, como, todas_broadcast=todas_broadcast)
    if novas:
        max_id = max(int(m.get("id", 0)) for m in novas)
        gravar_cursor(nome, como, max_id)
    return novas


def abrir_conversa(
    dono: str,
    projeto: str,
    titulo: str | None = None,
    pasta: str | None = None,
) -> str:
    tit = (titulo or "conversa").strip()
    slug = slug_titulo(tit)
    base = f"{dono}--{slug}"
    nome = base
    n = 1
    while caminho_conversa(nome).exists():
        n += 1
        nome = f"{base}-{n}"
    validar_nome_conversa(nome)
    pasta_trabalho = pasta or os.getcwd()
    texto_abertura = json.dumps(
        {
            "projeto": projeto,
            "pasta": pasta_trabalho,
            "titulo": tit,
        },
        ensure_ascii=False,
    )
    enviar(nome, dono, "todos", texto_abertura, tipo="abertura")
    return nome


def resolver_destino_orquestrador(nome: str) -> str:
    dono = dono_da_conversa(nome)
    if not dono:
        raise ValueError(f"conversa {nome!r} sem linha de abertura com dono")
    return dono


def _nome_da_sessao(identidade: str | None) -> str | None:
    """Nome (apresentação) da sessão, ou None. Falha de leitura vai para o stderr e não impede a mensagem."""
    if not identidade or identidade == "todos":
        return None
    try:
        from apresentacao import nome_de

        return nome_de(identidade)
    except OSError as erro:
        _stderr(f"canal: não li o nome de {identidade!r}: {erro}")
        return None


def nome_do_remetente(msg: dict[str, Any]) -> str | None:
    """O nome gravado na mensagem (de quando foi enviada) ou, nas antigas, o nome atual do remetente."""
    return msg.get("de_nome") or _nome_da_sessao(msg.get("de"))


def rotulo_remetente(msg: dict[str, Any]) -> str:
    de = str(msg.get("de", "?"))
    nome = nome_do_remetente(msg)
    return f"{nome} ({de})" if nome and nome != de else de


def formatar_mensagem_legivel(nome: str, msg: dict[str, Any]) -> str:
    mid = msg.get("id", "?")
    de = rotulo_remetente(msg)
    para = msg.get("para", "?")
    tipo = msg.get("tipo", "?")
    texto = str(msg.get("texto", "")).replace("\n", " ")
    return f"[{nome} #{mid}] {de} → {para} ({tipo}): {texto}"


def info_conversa(nome: str) -> dict[str, Any]:
    msgs = ler_mensagens(nome)
    ultima = msgs[-1].get("quando") if msgs else None
    ab = ler_abertura(nome)
    return {
        "nome": nome,
        "mensagens": len(msgs),
        "ultima_atividade": ultima,
        "dono": ab.get("de") if ab else None,
        "titulo": None,
    }


def _titulo_da_abertura(ab: dict[str, Any] | None) -> str | None:
    if not ab:
        return None
    try:
        meta = json.loads(ab.get("texto") or "{}")
        return meta.get("titulo")
    except json.JSONDecodeError:
        return None


def listar_conversas_info(como: str | None = None) -> list[dict[str, Any]]:
    resultado: list[dict[str, Any]] = []
    for nome in listar_conversas():
        ab = ler_abertura(nome)
        dono = ab.get("de") if ab else None
        if como and dono != como:
            continue
        info = info_conversa(nome)
        info["titulo"] = _titulo_da_abertura(ab)
        resultado.append(info)
    return resultado


def _parse_quando(s: str | None) -> float | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s).timestamp()
    except ValueError:
        return None


def limpar_conversas_inativas(dias: int) -> list[str]:
    from presenca import limpar_presencas_expiradas

    limpar_presencas_expiradas()
    limite = time.time() - dias * 86400
    movidas: list[str] = []
    dest = pasta_arquivo()
    for nome in listar_conversas():
        info = info_conversa(nome)
        ts = _parse_quando(info.get("ultima_atividade"))
        src = caminho_conversa(nome)
        if ts is None and src.is_file():
            ts = src.stat().st_mtime
        if ts is not None and ts < limite:
            alvo = dest / src.name
            if alvo.exists():
                alvo = dest / f"{nome}.{int(time.time())}.jsonl"
            src.rename(alvo)
            for extra in resolver_canal_dir().glob(f"{nome}.*"):
                if extra.suffix in (".lock",) or ".cursor" in extra.name:
                    try:
                        extra.unlink()
                    except OSError:
                        pass
            movidas.append(nome)
    return movidas


def aguardar_mensagem(
    nome: str,
    como: str,
    segundos: int = 600,
) -> dict[str, Any] | None:
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        novas = filtrar_novas(nome, como, todas_broadcast=False)
        if novas:
            return novas[0]
        time.sleep(1.0)
    return None


def _escolher_resposta_pergunta(
    candidatas: list[dict[str, Any]],
    id_pergunta: int,
) -> dict[str, Any] | None:
    com_responde = [
        m
        for m in candidatas
        if m.get("responde_a") == id_pergunta
    ]
    if com_responde:
        return min(com_responde, key=lambda m: int(m.get("id", 0)))
    fallback = [
        m
        for m in candidatas
        if m.get("tipo") not in ("ordem", "andamento")
    ]
    if fallback:
        return min(fallback, key=lambda m: int(m.get("id", 0)))
    return None


def aguardar_resposta_pergunta(
    nome: str,
    como_agente: str,
    id_pergunta: int,
    segundos: int,
    esperado_de: str | None = None,
    cancelar: Any | None = None,
    intervalo_sono: float = 1.0,
    on_progresso: Callable[[int, str], None] | None = None,
    intervalo_progresso: float = 15.0,
    todas_broadcast: bool = True,
) -> dict[str, Any] | str | None:
    """Espera resposta. Devolve CANCELADO_ESPERA se cancelar disparar."""
    if segundos <= 0:
        return None
    fim = time.monotonic() + segundos
    inicio = time.monotonic()
    ultimo_progresso = -1
    destino = esperado_de or ""
    cursor_ini = ler_cursor(nome, como_agente)
    dono = dono_da_conversa(nome)
    while time.monotonic() < fim:
        if cancelar is not None and getattr(cancelar, "is_set", lambda: False)():
            return CANCELADO_ESPERA
        decorrido = int(time.monotonic() - inicio)
        if on_progresso and decorrido >= intervalo_progresso:
            tick = decorrido // int(intervalo_progresso)
            if tick > ultimo_progresso:
                ultimo_progresso = tick
                if not destino:
                    try:
                        destino = esperado_de or resolver_destino_orquestrador(nome)
                    except ValueError:
                        destino = "?"
                on_progresso(decorrido, destino)
        remetente_esperado = esperado_de
        if remetente_esperado is None:
            remetente_esperado = resolver_destino_orquestrador(nome)
        pendentes: list[dict[str, Any]] = []
        candidatas: list[dict[str, Any]] = []
        for msg in ler_mensagens(nome):
            try:
                mid = int(msg.get("id", 0))
            except (TypeError, ValueError):
                continue
            if mid <= cursor_ini:
                continue
            if not mensagem_enderecada_a(
                msg, como_agente, dono, todas_broadcast=todas_broadcast
            ):
                continue
            if mid <= id_pergunta:
                if msg.get("tipo") not in ("ordem", "andamento"):
                    pendentes.append(msg)
                continue
            if msg.get("de") == remetente_esperado:
                candidatas.append(msg)
        encontrada = _escolher_resposta_pergunta(candidatas, id_pergunta)
        if encontrada is not None:
            rid = int(encontrada.get("id", 0))
            vistos: set[int] = set()
            todos_pendentes: list[dict[str, Any]] = []
            for m in pendentes + [
                c
                for c in candidatas
                if int(c.get("id", 0)) < rid and c is not encontrada
            ]:
                mid_p = int(m.get("id", 0))
                if mid_p >= rid or mid_p in vistos:
                    continue
                vistos.add(mid_p)
                todos_pendentes.append(m)
            todos_pendentes.sort(key=lambda m: int(m.get("id", 0)))
            gravar_cursor(nome, como_agente, rid)
            saida = dict(encontrada)
            if todos_pendentes:
                saida["_pendentes"] = todos_pendentes
            return saida
        resto = min(intervalo_sono, max(0.05, fim - time.monotonic()))
        if cancelar is not None and getattr(cancelar, "wait", None):
            if cancelar.wait(timeout=resto):
                return CANCELADO_ESPERA
        else:
            time.sleep(resto)
    if cancelar is not None and getattr(cancelar, "is_set", lambda: False)():
        return CANCELADO_ESPERA
    return None


def iterar_vigiar(
    como: str,
    conversa: str | None = None,
) -> Iterator[tuple[str, dict[str, Any]]]:
    """Gera (nome_conversa, mensagem) novas para o participante."""
    vistos: dict[str, int] = {}

    def processar(nome: str) -> Iterator[tuple[str, dict[str, Any]]]:
        dono = dono_da_conversa(nome)
        if nome not in vistos:
            vistos[nome] = ler_cursor(nome, como)
        cursor = vistos[nome]
        max_id = cursor
        for msg in ler_mensagens(nome):
            try:
                mid = int(msg.get("id", 0))
            except (TypeError, ValueError):
                continue
            if mid <= cursor:
                continue
            if mensagem_enderecada_a(msg, como, dono, todas_broadcast=False):
                max_id = max(max_id, mid)
                yield nome, msg
        if max_id > cursor:
            vistos[nome] = max_id
            gravar_cursor(nome, como, max_id)

    while True:
        if conversa:
            if caminho_conversa(conversa).is_file():
                yield from processar(conversa)
        else:
            for nome in listar_conversas():
                if caminho_conversa(nome).is_file():
                    yield from processar(nome)
        time.sleep(1.0)