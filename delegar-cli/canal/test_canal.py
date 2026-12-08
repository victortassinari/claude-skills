#!/usr/bin/env python3
"""Testes do canal de mensagens."""
from __future__ import annotations

import json
import multiprocessing
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import nucleo  # noqa: E402
from nucleo import (  # noqa: E402
    CANCELADO_ESPERA,
    abrir_conversa,
    aguardar_mensagem,
    aguardar_resposta_pergunta,
    enviar,
    filtrar_novas,
    ler_mensagens,
    limpar_conversas_inativas,
    resolver_canal_dir,
)


def _dir_teste() -> tempfile.TemporaryDirectory:
    return tempfile.TemporaryDirectory(prefix="canal-test-")


def _encerrar_proc(proc: subprocess.Popen) -> None:
    for stream in (proc.stdin, proc.stdout, proc.stderr):
        if stream is not None:
            try:
                stream.close()
            except OSError:
                pass
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except (subprocess.TimeoutExpired, OSError):
        try:
            proc.kill()
        except OSError:
            pass
        proc.wait(timeout=5)


class TestEnvioLeitura(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = _dir_teste()
        os.environ["CANAL_DIR"] = self._tmp.name

    def tearDown(self) -> None:
        os.environ.pop("CANAL_DIR", None)
        self._tmp.cleanup()

    def test_cursor_e_leitura(self) -> None:
        nome = abrir_conversa("orc-a", "proj", "teste cursor")
        enviar(nome, "orc-a", "agente-x", "olá", tipo="ordem")
        novas = filtrar_novas(nome, "agente-x")
        self.assertEqual(len(novas), 1)
        self.assertEqual(novas[0]["texto"], "olá")
        novas2 = filtrar_novas(nome, "agente-x")
        self.assertEqual(novas2, [])

    def test_id_da_sessao_registrado_vale_em_qualquer_pasta(self) -> None:
        from sessao_id import id_da_sessao

        primeiro = id_da_sessao("C:/repos/meu-projeto", "sessao-abc")
        self.assertTrue(primeiro.startswith("claude-meu-projeto-"))
        self.assertEqual(id_da_sessao("C:/outra/pasta", "sessao-abc"), primeiro)

    def test_id_da_sessao_prefere_a_presenca_do_mcp(self) -> None:
        import hashlib
        from sessao_id import id_da_sessao

        suf = hashlib.sha256(b"sessao:sessao-xyz").hexdigest()[:4]
        pasta = nucleo.resolver_canal_dir() / "presenca"
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / f"claude-projeto-certo-{suf}.json").write_text("{}", encoding="utf-8")
        self.assertEqual(id_da_sessao("C:/pasta/errada", "sessao-xyz"), f"claude-projeto-certo-{suf}")

    def test_cli_ler_sem_conversa_le_todas(self) -> None:
        a = abrir_conversa("agente-1", "proj", "um")
        b = abrir_conversa("agente-2", "proj", "dois")
        enviar(a, "agente-1", "sessao-q", "primeira")
        enviar(b, "agente-2", "sessao-q", "segunda")
        r = subprocess.run([sys.executable, str(Path(__file__).parent / "canal.py"), "ler", "--como", "sessao-q"],
                           capture_output=True, text=True, encoding="utf-8", env={**os.environ})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("primeira", r.stdout)
        self.assertIn("segunda", r.stdout)
        self.assertNotIn("abertura", r.stdout.lower().replace("(aviso)", ""))

    def test_agente_registrado_na_pasta_vira_o_id_sem_variavel(self) -> None:
        import sessao_id

        pasta = tempfile.mkdtemp()
        arq = sessao_id.registrar_agente(pasta, "grok-tarefa-x", "orq--tarefa-x")
        try:
            antes = os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
            try:
                self.assertEqual(sessao_id.id_da_sessao(pasta), "grok-tarefa-x")
                self.assertEqual(sessao_id.agente_da_pasta(pasta)["conversa"], "orq--tarefa-x")
            finally:
                if antes is not None:
                    os.environ["CLAUDE_CODE_SESSION_ID"] = antes
        finally:
            arq.unlink()
        self.assertIsNone(sessao_id.agente_da_pasta(pasta))

    def test_abertura_nao_conta_como_mensagem_nova(self) -> None:
        nome = abrir_conversa("agente-y", "proj", "abertura")
        enviar(nome, "agente-y", "sessao-z", "oi", tipo="aviso")
        pend = nucleo.pendencias_para_avisar("sessao-z", todas_broadcast=True)
        self.assertEqual([m["texto"] for _, m in pend], ["oi"])
        self.assertIn("1 mensagem(ns)", nucleo.formatar_linha_aviso("sessao-z", pend))


class TestAguardar(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = _dir_teste()
        os.environ["CANAL_DIR"] = self._tmp.name

    def tearDown(self) -> None:
        os.environ.pop("CANAL_DIR", None)
        self._tmp.cleanup()

    def test_aguardar_com_prazo(self) -> None:
        nome = abrir_conversa("orc-b", "proj", "aguardar")
        resultado = aguardar_mensagem(nome, "destino-z", segundos=2)
        self.assertIsNone(resultado)

        def envia_depois() -> None:
            time.sleep(0.5)
            enviar(nome, "x", "destino-z", "chegou")

        t = threading.Thread(target=envia_depois)
        t.start()
        msg = aguardar_mensagem(nome, "destino-z", segundos=5)
        t.join()
        self.assertIsNotNone(msg)
        self.assertEqual(msg["texto"], "chegou")


def _worker_envios(nome: str, de: str, inicio: int, contagem: int) -> None:
    os.environ["CANAL_DIR"] = os.environ.get("CANAL_DIR", "")
    for i in range(contagem):
        enviar(nome, de, "coletor", f"{de}-{inicio + i}", tipo="aviso")


class TestConcorrencia(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = _dir_teste()
        os.environ["CANAL_DIR"] = self._tmp.name

    def tearDown(self) -> None:
        os.environ.pop("CANAL_DIR", None)
        self._tmp.cleanup()

    def test_dois_processos_sem_id_duplicado(self) -> None:
        nome = abrir_conversa("orc-c", "proj", "concorrencia")
        p1 = multiprocessing.Process(
            target=_worker_envios, args=(nome, "w1", 0, 100)
        )
        p2 = multiprocessing.Process(
            target=_worker_envios, args=(nome, "w2", 100, 100)
        )
        p1.start()
        p2.start()
        p1.join(timeout=120)
        p2.join(timeout=120)
        self.assertEqual(p1.exitcode, 0)
        self.assertEqual(p2.exitcode, 0)
        msgs = ler_mensagens(nome)
        ids = [m["id"] for m in msgs if m.get("tipo") != "abertura"]
        self.assertEqual(len(ids), 200)
        self.assertEqual(len(set(ids)), 200)


class TestLinhaCorrompida(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = _dir_teste()
        os.environ["CANAL_DIR"] = self._tmp.name

    def tearDown(self) -> None:
        os.environ.pop("CANAL_DIR", None)
        self._tmp.cleanup()

    def test_ignora_linha_ruim(self) -> None:
        nome = abrir_conversa("orc-d", "proj", "corrupt")
        path = nucleo.caminho_conversa(nome)
        with path.open("a", encoding="utf-8", newline="\n") as f:
            f.write("{ isto não é json válido\n")
        enviar(nome, "a", "b", "ok")
        msgs = ler_mensagens(nome)
        textos = [m["texto"] for m in msgs if m.get("tipo") != "abertura"]
        self.assertIn("ok", textos)


class TestDoisOrquestradores(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = _dir_teste()
        os.environ["CANAL_DIR"] = self._tmp.name
        self.orc1 = "claude-gaia-aaaa"
        self.orc2 = "claude-vault-bbbb"
        self.ag1 = "grok-agente-1"
        self.ag2 = "agy-agente-2"
        self.conv1 = abrir_conversa(self.orc1, "gaia", "merge")
        self.conv2 = abrir_conversa(self.orc2, "vault", "backend")

    def tearDown(self) -> None:
        os.environ.pop("CANAL_DIR", None)
        self._tmp.cleanup()

    def test_perguntas_cruzadas_só_ao_dono(self) -> None:
        id_p1 = enviar(self.conv1, self.ag1, self.orc1, "p1?", tipo="pergunta")
        id_p2 = enviar(self.conv2, self.ag2, self.orc2, "p2?", tipo="pergunta")
        enviar(self.conv1, self.ag1, self.orc1, "extra1", tipo="aviso")
        enviar(self.conv2, self.ag2, self.orc2, "extra2", tipo="aviso")

        v1 = filtrar_novas(self.conv1, self.orc1)
        v2 = filtrar_novas(self.conv2, self.orc2)
        v1_outro = filtrar_novas(self.conv1, self.orc2)
        v2_outro = filtrar_novas(self.conv2, self.orc1)

        self.assertTrue(any(m["id"] == id_p1 for m in v1))
        self.assertTrue(any(m["id"] == id_p2 for m in v2))
        self.assertEqual(v1_outro, [])
        self.assertEqual(v2_outro, [])

        enviar(self.conv1, self.orc1, self.ag1, "r1", tipo="resposta", responde_a=id_p1)
        enviar(self.conv2, self.orc2, self.ag2, "r2", tipo="resposta", responde_a=id_p2)

        r_ag1 = aguardar_resposta_pergunta(self.conv1, self.ag1, id_p1, 3)
        r_ag2 = aguardar_resposta_pergunta(self.conv2, self.ag2, id_p2, 3)
        self.assertEqual(r_ag1["texto"], "r1")
        self.assertEqual(r_ag2["texto"], "r2")


class TestMcpSubprocesso(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = _dir_teste()
        os.environ["CANAL_DIR"] = self._tmp.name
        self.orc = "claude-mcp-cccc"
        self.agente = "grok-mcp-R"
        self.conversa = abrir_conversa(self.orc, "mcp", "servidor")

    def tearDown(self) -> None:
        os.environ.pop("CANAL_DIR", None)
        self._tmp.cleanup()

    def _rpc(self, proc: subprocess.Popen, payload: dict) -> dict:
        assert proc.stdin and proc.stdout
        proc.stdin.write(json.dumps(payload) + "\n")
        proc.stdin.flush()
        linha = proc.stdout.readline()
        self.assertTrue(linha.strip(), "resposta vazia do MCP")
        return json.loads(linha)

    def test_initialize_tools_enviar(self) -> None:
        env = os.environ.copy()
        proc = subprocess.Popen(
            [sys.executable, str(AQUI / "canal_mcp.py")],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env={**env, "CANAL_COMO": self.agente, "CANAL_CONVERSA": self.conversa},
        )
        try:
            r = self._rpc(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2025-06-18",
                        "capabilities": {},
                        "clientInfo": {"name": "test", "version": "0"},
                    },
                },
            )
            self.assertEqual(r["result"]["protocolVersion"], "2025-06-18")
            r2 = self._rpc(proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            nomes = {t["name"] for t in r2["result"]["tools"]}
            self.assertIn("enviar", nomes)
            self.assertIsInstance(r2["result"]["ttlMs"], int)
            for f in r2["result"]["tools"]:
                self.assertIn("como", f["inputSchema"]["properties"], f["name"])
                self.assertIn("conversa", f["inputSchema"]["properties"], f["name"])
            rq = self._rpc(proc, {"jsonrpc": "2.0", "id": 9, "method": "tools/call",
                                  "params": {"name": "quem_sou", "arguments": {"como": "opencode-x", "conversa": "c-1"}}})
            self.assertEqual(rq["result"]["structuredContent"]["id"], "opencode-x")
            self.assertEqual(rq["result"]["structuredContent"]["conversa"], "c-1")
            self.assertIn(r2["result"]["cacheScope"], ("public", "private"))
            r3 = self._rpc(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "enviar",
                        "arguments": {"texto": "via mcp", "tipo": "aviso"},
                    },
                },
            )
            texto = r3["result"]["content"][0]["text"]
            self.assertIn("id", texto)
        finally:
            _encerrar_proc(proc)

    def test_perguntar_com_resposta_externa(self) -> None:
        env = os.environ.copy()

        def respondente() -> None:
            time.sleep(0.8)
            msgs = filtrar_novas(self.conversa, self.orc)
            pergunta = next(m for m in msgs if m.get("tipo") == "pergunta")
            enviar(
                self.conversa,
                self.orc,
                self.agente,
                "resposta mcp",
                tipo="resposta",
                responde_a=pergunta["id"],
            )

        t = threading.Thread(target=respondente)
        t.start()
        proc = subprocess.Popen(
            [sys.executable, str(AQUI / "canal_mcp.py")],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env={**env, "CANAL_COMO": self.agente, "CANAL_CONVERSA": self.conversa},
        )
        try:
            self._rpc(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {},
                },
            )
            r = self._rpc(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "perguntar",
                        "arguments": {"texto": "posso?", "segundos": 15},
                    },
                },
            )
            t.join(timeout=20)
            self.assertIn("resposta mcp", r["result"]["content"][0]["text"])
        finally:
            _encerrar_proc(proc)


class TestLimpar(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = _dir_teste()
        os.environ["CANAL_DIR"] = self._tmp.name

    def tearDown(self) -> None:
        os.environ.pop("CANAL_DIR", None)
        self._tmp.cleanup()

    def test_limpar_move_arquivo(self) -> None:
        nome = abrir_conversa("orc-old", "p", "velha")
        path = nucleo.caminho_conversa(nome)
        antigo_iso = "2020-01-01T12:00:00+00:00"
        novas_linhas: list[str] = []
        for linha in path.read_text(encoding="utf-8").splitlines():
            obj = json.loads(linha)
            obj["quando"] = antigo_iso
            novas_linhas.append(json.dumps(obj, ensure_ascii=False))
        path.write_text("\n".join(novas_linhas) + "\n", encoding="utf-8")
        antigo = time.time() - 40 * 86400
        os.utime(path, (antigo, antigo))
        movidas = limpar_conversas_inativas(30)
        self.assertIn(nome, movidas)
        self.assertFalse(path.exists())


class TestPresenca(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = _dir_teste()
        os.environ["CANAL_DIR"] = self._tmp.name

    def tearDown(self) -> None:
        os.environ.pop("CANAL_DIR", None)
        self._tmp.cleanup()

    def test_cria_renova_e_apaga(self) -> None:
        from presenca import GerenciadorPresenca, caminho_presenca

        g = GerenciadorPresenca("claude-t-pres-1", "tp", "/tmp/x", "linux", intervalo=0.4)
        g.iniciar()
        path = caminho_presenca("claude-t-pres-1")
        self.assertTrue(path.is_file())
        v1 = json.loads(path.read_text(encoding="utf-8"))["visto_em"]
        v2 = v1
        for _ in range(30):
            time.sleep(0.45)
            v2 = json.loads(path.read_text(encoding="utf-8"))["visto_em"]
            if v2 != v1:
                break
        self.assertNotEqual(v1, v2)
        g.parar()
        self.assertFalse(path.is_file())

    def test_entrada_velha_ignorada(self) -> None:
        from presenca import caminho_presenca, listar_sessoes_ativas, pasta_presenca

        pasta_presenca()
        antigo = "2020-01-01T08:00:00+00:00"
        dados = {
            "id": "claude-fantasma-zz",
            "projeto": "x",
            "pasta": "/x",
            "ambiente": "linux",
            "pid": 1,
            "desde": antigo,
            "visto_em": antigo,
        }
        caminho_presenca("claude-fantasma-zz").write_text(
            json.dumps(dados), encoding="utf-8"
        )
        ids = [s["id"] for s in listar_sessoes_ativas()]
        self.assertNotIn("claude-fantasma-zz", ids)


class TestIdAutomatico(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = _dir_teste()
        os.environ["CANAL_DIR"] = self._tmp.name
        self._cwd_antigo = os.getcwd()
        self._subdir = Path(self._tmp.name) / "MeuRepo_2026"
        self._subdir.mkdir()
        os.chdir(self._subdir)

    def tearDown(self) -> None:
        os.chdir(self._cwd_antigo)
        os.environ.pop("CANAL_DIR", None)
        os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
        self._tmp.cleanup()

    def test_projeto_normalizado_do_cwd(self) -> None:
        from presenca import projeto_do_cwd
        from sessao_id import id_da_sessao

        self.assertEqual(projeto_do_cwd(), "meurepo-2026")
        os.environ["CLAUDE_CODE_SESSION_ID"] = "sessao-teste-abc"
        ident = id_da_sessao(self._subdir)
        self.assertTrue(ident.startswith("claude-meurepo-2026-"))
        self.assertEqual(len(ident.split("-")[-1]), 4)
        self.assertEqual(id_da_sessao(self._subdir), ident)


class TestDmMcp(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = _dir_teste()
        os.environ["CANAL_DIR"] = self._tmp.name
        self.id_a = "claude-a-test-1111"
        self.id_b = "claude-b-test-2222"

    def tearDown(self) -> None:
        os.environ.pop("CANAL_DIR", None)
        self._tmp.cleanup()

    def _iniciar_mcp(self, como: str) -> subprocess.Popen:
        env = {**os.environ, "CANAL_DIR": self._tmp.name, "CANAL_COMO": como}
        return subprocess.Popen(
            [sys.executable, str(AQUI / "canal_mcp.py")],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env=env,
        )

    def _rpc(self, proc: subprocess.Popen, payload: dict) -> dict:
        assert proc.stdin and proc.stdout
        proc.stdin.write(json.dumps(payload) + "\n")
        proc.stdin.flush()
        return json.loads(proc.stdout.readline())

    def test_dm_entre_dois_subprocessos(self) -> None:
        from nucleo import nome_conversa_dm

        conv = nome_conversa_dm(self.id_a, self.id_b)
        pa = self._iniciar_mcp(self.id_a)
        pb = self._iniciar_mcp(self.id_b)
        try:
            for p in (pa, pb):
                self._rpc(
                    p,
                    {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
                )
            r = self._rpc(
                pa,
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "enviar",
                        "arguments": {
                            "texto": "oi da sessão A",
                            "para": self.id_b,
                            "tipo": "aviso",
                        },
                    },
                },
            )
            self.assertIn("dm--", r["result"]["content"][0]["text"])
            rb = self._rpc(
                pb,
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "ler",
                        "arguments": {"conversa": conv},
                    },
                },
            )
            self.assertIn("oi da sessão A", rb["result"]["content"][0]["text"])
        finally:
            _encerrar_proc(pa)
            _encerrar_proc(pb)

    def test_perguntar_para_outra_sessao(self) -> None:
        from nucleo import filtrar_novas, nome_conversa_dm, enviar

        conv = nome_conversa_dm(self.id_a, self.id_b)

        def responder() -> None:
            for _ in range(30):
                msgs = filtrar_novas(conv, self.id_b)
                for m in msgs:
                    if m.get("tipo") == "pergunta":
                        enviar(
                            conv,
                            self.id_b,
                            self.id_a,
                            "resposta da B",
                            tipo="resposta",
                            responde_a=m["id"],
                        )
                        return
                time.sleep(0.2)

        tr = threading.Thread(target=responder)
        tr.start()
        pa = self._iniciar_mcp(self.id_a)
        try:
            self._rpc(
                pa,
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            )
            r = self._rpc(
                pa,
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {
                        "name": "perguntar",
                        "arguments": {
                            "texto": "pode?",
                            "para": self.id_b,
                            "segundos": 10,
                        },
                    },
                },
            )
            tr.join(timeout=15)
            self.assertIn("resposta da B", r["result"]["content"][0]["text"])
        finally:
            _encerrar_proc(pa)


class TestMcpProtocolo(unittest.TestCase):
    def setUp(self) -> None:
        import queue

        self._queue = queue
        self._tmp = _dir_teste()
        os.environ["CANAL_DIR"] = self._tmp.name
        self.agente = "grok-proto-R"
        self.conversa = abrir_conversa("orc-proto", "proto", "mcp-proto")

    def tearDown(self) -> None:
        os.environ.pop("CANAL_DIR", None)
        os.environ.pop("CANAL_PROGRESSO_INTERVALO", None)
        self._tmp.cleanup()

    def _proc(self) -> subprocess.Popen:
        env = {
            **os.environ,
            "CANAL_DIR": self._tmp.name,
            "CANAL_COMO": self.agente,
            "CANAL_CONVERSA": self.conversa,
        }
        return subprocess.Popen(
            [sys.executable, str(AQUI / "canal_mcp.py")],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env=env,
        )

    def _enviar(self, proc: subprocess.Popen, payload: dict) -> None:
        assert proc.stdin
        proc.stdin.write(json.dumps(payload) + "\n")
        proc.stdin.flush()

    def _iniciar_leitor(self, proc: subprocess.Popen) -> Any:
        fila: Any = self._queue.Queue()

        def _pump() -> None:
            assert proc.stdout
            for linha in proc.stdout:
                linha = linha.strip()
                if linha:
                    fila.put(json.loads(linha))

        threading.Thread(target=_pump, daemon=True).start()
        return fila

    def _ler_json(self, fila: Any, timeout: float = 8.0) -> dict:
        try:
            return fila.get(timeout=timeout)
        except self._queue.Empty:
            self.fail("timeout aguardando JSON do MCP")

    def _ler_ate_id(self, fila: Any, req_id: int, timeout: float = 12.0) -> dict:
        fim = time.time() + timeout
        while time.time() < fim:
            try:
                msg = fila.get(timeout=0.3)
            except self._queue.Empty:
                continue
            if msg.get("id") == req_id:
                return msg
        self.fail(f"timeout aguardando resposta id={req_id}")

    def _meta_nova(self, versao: str = "2026-07-28") -> dict:
        return {
            "_meta": {
                "io.modelcontextprotocol/protocolVersion": versao,
                "io.modelcontextprotocol/clientCapabilities": {},
            }
        }

    def test_server_discover(self) -> None:
        proc = self._proc()
        fila = self._iniciar_leitor(proc)
        try:
            self._enviar(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "server/discover",
                    "params": self._meta_nova(),
                },
            )
            r = self._ler_json(fila)
            self.assertEqual(r["result"]["resultType"], "complete")
            self.assertIn("2026-07-28", r["result"]["supportedVersions"])
            self.assertIn("instructions", r["result"])
        finally:
            _encerrar_proc(proc)

    def test_tools_call_sem_estado_com_meta(self) -> None:
        proc = self._proc()
        fila = self._iniciar_leitor(proc)
        try:
            params = {
                "name": "enviar",
                "arguments": {"texto": "nova era", "tipo": "aviso"},
                **self._meta_nova(),
            }
            self._enviar(
                proc,
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": params},
            )
            r = self._ler_json(fila)
            self.assertEqual(r["id"], 2)
            self.assertIn("id", r["result"]["content"][0]["text"])
            self.assertEqual(r["result"].get("resultType"), "complete")
        finally:
            _encerrar_proc(proc)

    def test_erro_32602_sem_meta_obrigatorio(self) -> None:
        proc = self._proc()
        fila = self._iniciar_leitor(proc)
        try:
            self._enviar(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "quem_sou", "arguments": {}},
                },
            )
            r = self._ler_json(fila)
            self.assertEqual(r["error"]["code"], -32602)
        finally:
            _encerrar_proc(proc)

    def test_erro_32022_versao_invalida(self) -> None:
        proc = self._proc()
        fila = self._iniciar_leitor(proc)
        try:
            self._enviar(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "server/discover",
                    "params": self._meta_nova("2099-01-01"),
                },
            )
            r = self._ler_json(fila)
            self.assertEqual(r["error"]["code"], -32022)
            self.assertIn("supported", r["error"]["data"])
        finally:
            _encerrar_proc(proc)

    def test_initialize_negocia_legado(self) -> None:
        for vid, esperado in (("2025-11-25", "2025-11-25"), ("2025-06-18", "2025-06-18")):
            proc = self._proc()
            fila = self._iniciar_leitor(proc)
            try:
                self._enviar(
                    proc,
                    {
                        "jsonrpc": "2.0",
                        "id": 10,
                        "method": "initialize",
                        "params": {
                            "protocolVersion": vid,
                            "capabilities": {},
                            "clientInfo": {"name": "t", "version": "0"},
                        },
                    },
                )
                r = self._ler_json(fila)
                self.assertEqual(r["result"]["protocolVersion"], esperado)
                self.assertIn("instructions", r["result"])
            finally:
                _encerrar_proc(proc)

    def test_ping_durante_perguntar(self) -> None:
        proc = self._proc()
        fila = self._iniciar_leitor(proc)
        try:
            self._enviar(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 20,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-06-18", "capabilities": {}},
                },
            )
            self._ler_json(fila)
            self._enviar(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 21,
                    "method": "tools/call",
                    "params": {
                        "name": "perguntar",
                        "arguments": {"texto": "demora?", "segundos": 30},
                    },
                },
            )
            time.sleep(0.3)
            self._enviar(proc, {"jsonrpc": "2.0", "id": 22, "method": "ping"})
            self._ler_ate_id(fila, 22)
            self._enviar(
                proc,
                {
                    "jsonrpc": "2.0",
                    "method": "notifications/cancelled",
                    "params": {"requestId": 21},
                },
            )
        finally:
            _encerrar_proc(proc)

    def test_cancelled_sem_resposta_perguntar(self) -> None:
        proc = self._proc()
        fila = self._iniciar_leitor(proc)
        try:
            self._enviar(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 30,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-06-18", "capabilities": {}},
                },
            )
            self._ler_json(fila)
            self._enviar(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 31,
                    "method": "tools/call",
                    "params": {
                        "name": "perguntar",
                        "arguments": {"texto": "vai cancelar", "segundos": 60},
                    },
                },
            )
            time.sleep(0.4)
            self._enviar(
                proc,
                {
                    "jsonrpc": "2.0",
                    "method": "notifications/cancelled",
                    "params": {"requestId": 31},
                },
            )
            time.sleep(1.0)
            self._enviar(proc, {"jsonrpc": "2.0", "id": 32, "method": "ping"})
            self._ler_ate_id(fila, 32)
            fim = time.time() + 2.0
            while time.time() < fim:
                try:
                    msg = fila.get(timeout=0.2)
                except self._queue.Empty:
                    break
                self.assertNotEqual(msg.get("id"), 31)
        finally:
            _encerrar_proc(proc)

    def test_progress_durante_perguntar(self) -> None:
        os.environ["CANAL_PROGRESSO_INTERVALO"] = "1"
        proc = self._proc()
        fila = self._iniciar_leitor(proc)
        try:
            self._enviar(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 40,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-06-18", "capabilities": {}},
                },
            )
            self._ler_json(fila)
            self._enviar(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 41,
                    "method": "tools/call",
                    "params": {
                        "name": "perguntar",
                        "arguments": {"texto": "prog?", "segundos": 8},
                        "_meta": {"progressToken": "tok-1"},
                    },
                },
            )
            viu = False
            fim = time.time() + 10
            while time.time() < fim and not viu:
                try:
                    msg = fila.get(timeout=0.4)
                except self._queue.Empty:
                    continue
                if msg.get("method") == "notifications/progress":
                    viu = True
                    self.assertEqual(msg["params"]["progressToken"], "tok-1")
            self.assertTrue(viu)
            self._enviar(
                proc,
                {
                    "jsonrpc": "2.0",
                    "method": "notifications/cancelled",
                    "params": {"requestId": 41},
                },
            )
        finally:
            _encerrar_proc(proc)

    def test_ler_structured_content(self) -> None:
        enviar(self.conversa, "orc-proto", self.agente, "struct", tipo="ordem")
        proc = self._proc()
        fila = self._iniciar_leitor(proc)
        try:
            self._enviar(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 50,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-06-18", "capabilities": {}},
                },
            )
            self._ler_json(fila)
            self._enviar(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 51,
                    "method": "tools/call",
                    "params": {
                        "name": "ler",
                        "arguments": {"conversa": self.conversa},
                    },
                },
            )
            r = self._ler_json(fila)
            sc = r["result"].get("structuredContent", {})
            textos = [m["texto"] for m in sc.get("mensagens", [])]
            self.assertIn("struct", textos)
        finally:
            _encerrar_proc(proc)


class TestTravaToken(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = _dir_teste()
        os.environ["CANAL_DIR"] = self._tmp.name

    def tearDown(self) -> None:
        os.environ.pop("CANAL_DIR", None)
        self._tmp.cleanup()

    def test_nao_apaga_trava_de_outro_processo(self) -> None:
        from nucleo import apagar_trava_se_mesmo_token, caminho_trava

        nome = abrir_conversa("orc-trava", "p", "trava")
        path = caminho_trava(nome)
        path.write_text("token-a:111", encoding="utf-8")
        apagar_trava_se_mesmo_token(path, "token-b:222")
        self.assertTrue(path.is_file())
        apagar_trava_se_mesmo_token(path, "token-a:111")
        self.assertFalse(path.is_file())


class TestPerguntarCursorEPendentes(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = _dir_teste()
        os.environ["CANAL_DIR"] = self._tmp.name
        self.orc = "orc-cursor"
        self.ag = "agente-cursor"
        self.conv = abrir_conversa(self.orc, "p", "cursor")

    def tearDown(self) -> None:
        os.environ.pop("CANAL_DIR", None)
        self._tmp.cleanup()

    def test_correcoes_antes_da_resposta(self) -> None:
        enviar(self.conv, self.orc, self.ag, "corrigir A", tipo="aviso")
        enviar(self.conv, self.orc, self.ag, "corrigir B", tipo="ordem")
        id_p = enviar(self.conv, self.ag, self.orc, "posso?", tipo="pergunta")
        enviar(
            self.conv,
            self.orc,
            self.ag,
            "sim",
            tipo="resposta",
            responde_a=id_p,
        )
        resp = aguardar_resposta_pergunta(
            self.conv, self.ag, id_p, 2, esperado_de=self.orc, todas_broadcast=True
        )
        self.assertIsNotNone(resp)
        assert resp is not None and resp is not CANCELADO_ESPERA
        pendentes = resp.get("_pendentes", [])
        textos = [str(p.get("texto")) for p in pendentes]
        self.assertIn("corrigir A", textos)
        self.assertNotIn("corrigir B", textos)


class TestBroadcastTodos(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = _dir_teste()
        os.environ["CANAL_DIR"] = self._tmp.name
        self.orc = "orc-bcast"
        self.ag1 = "agente-b1"
        self.ag2 = "agente-b2"
        self.conv = abrir_conversa(self.orc, "p", "bcast")

    def tearDown(self) -> None:
        os.environ.pop("CANAL_DIR", None)
        self._tmp.cleanup()

    def test_todos_chega_a_agente_nao_dono(self) -> None:
        enviar(self.conv, self.orc, "todos", "aviso geral", tipo="aviso")
        novas = filtrar_novas(self.conv, self.ag1, todas_broadcast=True)
        avisos = [m for m in novas if m.get("tipo") != "abertura"]
        self.assertEqual(len(avisos), 1)
        self.assertEqual(avisos[0]["texto"], "aviso geral")
        vazio = filtrar_novas(self.conv, self.ag2, todas_broadcast=False)
        self.assertEqual(vazio, [])


class TestSessaoIdEHooks(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = _dir_teste()
        os.environ["CANAL_DIR"] = self._tmp.name

    def tearDown(self) -> None:
        os.environ.pop("CANAL_DIR", None)
        os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
        self._tmp.cleanup()

    def test_mcp_e_hook_mesmo_id(self) -> None:
        from sessao_id import id_da_sessao

        sid = "uuid-hook-mcp-99"
        os.environ["CLAUDE_CODE_SESSION_ID"] = sid
        cwd = str(Path(self._tmp.name) / "proj")
        Path(cwd).mkdir()
        esperado = id_da_sessao(cwd)
        proc = subprocess.Popen(
            [sys.executable, str(AQUI / "canal_mcp.py")],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env={**os.environ, "CANAL_DIR": self._tmp.name},
            cwd=cwd,
        )
        fila = self._fila_mcp(proc)
        try:
            self._mcp_enviar(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {"protocolVersion": "2025-06-18", "capabilities": {}},
                },
            )
            fila.get(timeout=5)
            self._mcp_enviar(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "quem_sou", "arguments": {}},
                },
            )
            r = fila.get(timeout=8)
            self.assertIn(esperado, r["result"]["structuredContent"]["id"])
        finally:
            _encerrar_proc(proc)

        hook = subprocess.run(
            [sys.executable, str(AQUI / "canal_hook.py"), "entrada"],
            input=json.dumps({"session_id": sid, "cwd": cwd}),
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "CANAL_DIR": self._tmp.name},
            cwd=cwd,
        )
        self.assertEqual(hook.returncode, 0)
        self.assertEqual(hook.stdout.strip(), "")

        enviar(
            abrir_conversa(esperado, "p", "hook"),
            "outro",
            esperado,
            "do hook",
            tipo="aviso",
        )
        hook2 = subprocess.run(
            [sys.executable, str(AQUI / "canal_hook.py"), "entrada"],
            input=json.dumps({"session_id": sid, "cwd": cwd}),
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "CANAL_DIR": self._tmp.name},
            cwd=cwd,
        )
        self.assertNotIn("do hook", hook2.stdout)
        self.assertIn("hookSpecificOutput", hook2.stdout)
        self.assertIn("Leia com a ferramenta `ler`", hook2.stdout)

        inicio = subprocess.run(
            [sys.executable, str(AQUI / "canal_hook.py"), "inicio"],
            input=json.dumps({"session_id": sid, "cwd": cwd}),
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "CANAL_DIR": self._tmp.name},
            cwd=cwd,
        )
        payload = json.loads(inicio.stdout.strip())
        ctx = payload["hookSpecificOutput"]["additionalContext"]
        self.assertIn(esperado, ctx)
        self.assertEqual(len(inicio.stdout.strip().splitlines()), 1)

    def _fila_mcp(self, proc: subprocess.Popen) -> Any:
        import queue

        fila: Any = queue.Queue()

        def pump() -> None:
            assert proc.stdout
            for linha in proc.stdout:
                linha = linha.strip()
                if linha:
                    fila.put(json.loads(linha))

        threading.Thread(target=pump, daemon=True).start()
        return fila

    def _mcp_enviar(self, proc: subprocess.Popen, payload: dict) -> None:
        assert proc.stdin
        proc.stdin.write(json.dumps(payload) + "\n")
        proc.stdin.flush()


class TestCaixasEHooks(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = _dir_teste()
        os.environ["CANAL_DIR"] = self._tmp.name
        from sessao_id import id_da_sessao

        self.cwd = str(Path(self._tmp.name) / "proj")
        Path(self.cwd).mkdir()
        os.environ["CLAUDE_CODE_SESSION_ID"] = "uuid-caixas-hooks"
        self.eu = id_da_sessao(self.cwd)
        self.hook_env = {**os.environ, "CANAL_DIR": self._tmp.name}
        self.hook_in = json.dumps({"session_id": "uuid-caixas-hooks", "cwd": self.cwd})

    def tearDown(self) -> None:
        os.environ.pop("CANAL_DIR", None)
        os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
        self._tmp.cleanup()

    def _hook(self, modo: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(AQUI / "canal_hook.py"), modo],
            input=self.hook_in,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=self.hook_env,
            cwd=self.cwd,
        )

    def test_marca_caixa_ao_enviar(self) -> None:
        from nucleo import abrir_conversa, apagar_marca_caixa, caixa_marcada, enviar

        conv = abrir_conversa(self.eu, "p", "cx")
        apagar_marca_caixa(self.eu)
        self.assertFalse(caixa_marcada(self.eu))
        enviar(conv, "outro", self.eu, "oi")
        self.assertTrue(caixa_marcada(self.eu))

    def test_ferramenta_silencioso_sem_marca(self) -> None:
        r = self._hook("ferramenta")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "")

    def test_ferramenta_avisa_sem_texto_com_marca(self) -> None:
        from nucleo import abrir_conversa, enviar

        conv = abrir_conversa(self.eu, "p", "ft")
        enviar(conv, "x", self.eu, "texto-secreto-posttool")
        r = self._hook("ferramenta")
        self.assertNotIn("texto-secreto-posttool", r.stdout)
        self.assertIn("PostToolUse", r.stdout)
        self.assertIn("Leia com a ferramenta `ler`", r.stdout)
        self.assertIn("mensagem(ns) nova(s)", r.stdout)

    def test_hooks_nao_avancam_cursor(self) -> None:
        from nucleo import abrir_conversa, enviar, ler_cursor

        conv = abrir_conversa(self.eu, "p", "cur")
        enviar(conv, "a", self.eu, "x")
        antes = ler_cursor(conv, self.eu)
        r = self._hook("ferramenta")
        self.assertIn("Canal:", r.stdout)
        self.assertEqual(ler_cursor(conv, self.eu), antes)

    def test_aviso_nao_repete_na_segunda_ferramenta(self) -> None:
        from nucleo import abrir_conversa, enviar

        conv = abrir_conversa(self.eu, "p", "once")
        enviar(conv, "a", self.eu, "so-uma")
        self.assertIn("Canal:", self._hook("ferramenta").stdout)
        self.assertEqual(self._hook("ferramenta").stdout.strip(), "")

    def test_aviso_repete_com_mensagem_nova(self) -> None:
        from nucleo import abrir_conversa, enviar

        conv = abrir_conversa(self.eu, "p", "twice")
        enviar(conv, "a", self.eu, "m1")
        self._hook("ferramenta")
        enviar(conv, "b", self.eu, "m2")
        r = self._hook("ferramenta")
        self.assertIn("Canal:", r.stdout)
        self.assertIn("b", r.stdout)

    def test_ler_apaga_marca_caixa(self) -> None:
        from canal_mcp import ServidorCanalMcp
        from nucleo import abrir_conversa, apagar_marca_caixa, caixa_marcada, enviar

        conv = abrir_conversa(self.eu, "p", "ler-caixa")
        apagar_marca_caixa(self.eu)
        enviar(conv, "a", self.eu, "ler isto")
        self.assertTrue(caixa_marcada(self.eu))
        srv = ServidorCanalMcp(self.eu, conv, "p", self.cwd, "windows", ler_todos_broadcast=True)
        r = srv.chamar("ler", {"conversa": conv})
        self.assertIn("ler isto", r["content"][0]["text"])
        self.assertFalse(caixa_marcada(self.eu))

    def test_parada_bloqueia_ate_ler_e_limita_cinco(self) -> None:
        import canal_hook
        from canal_mcp import ServidorCanalMcp
        from nucleo import abrir_conversa, enviar, ler_contador_paradas

        conv = abrir_conversa(self.eu, "p", "stop")
        dados = {"session_id": "uuid-caixas-hooks", "cwd": self.cwd}
        enviar(conv, "a", self.eu, "secreto-parada")
        import io
        from contextlib import redirect_stdout

        buf = io.StringIO()
        with redirect_stdout(buf):
            canal_hook.parada(dados)
        payload = json.loads(buf.getvalue().strip())
        self.assertEqual(payload["decision"], "block")
        self.assertNotIn("secreto-parada", payload["reason"])
        self.assertIn("Leia antes de encerrar", payload["reason"])
        for _ in range(4):
            buf_loop = io.StringIO()
            with redirect_stdout(buf_loop):
                canal_hook.parada(dados)
            self.assertEqual(json.loads(buf_loop.getvalue().strip())["decision"], "block")
        buf_limite = io.StringIO()
        with redirect_stdout(buf_limite):
            canal_hook.parada(dados)
        self.assertEqual(buf_limite.getvalue().strip(), "")
        self.assertEqual(ler_contador_paradas(self.eu), 0)
        srv = ServidorCanalMcp(self.eu, conv, "p", self.cwd, "windows", ler_todos_broadcast=True)
        srv.chamar("ler", {"conversa": conv})
        buf_livre = io.StringIO()
        with redirect_stdout(buf_livre):
            canal_hook.parada(dados)
        self.assertEqual(buf_livre.getvalue().strip(), "")

    def test_parada_nao_bloqueia_sem_marca(self) -> None:
        r = self._hook("parada")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "")

    def test_caminho_rapido_ferramenta(self) -> None:
        import io
        import time
        from contextlib import redirect_stdout

        import canal_hook
        from nucleo import caminho_conversa

        for i in range(500):
            p = caminho_conversa(f"vazia-{i:03d}")
            p.write_text(
                '{"id":1,"quando":"2020-01-01T00:00:00+00:00","de":"a","para":"b","tipo":"aviso","texto":"x"}\n',
                encoding="utf-8",
            )
        dados = {"session_id": "uuid-caixas-hooks", "cwd": self.cwd}
        inicio = time.perf_counter()
        buf = io.StringIO()
        with redirect_stdout(buf):
            canal_hook.ferramenta(dados)
        elapsed = time.perf_counter() - inicio
        self.assertEqual(buf.getvalue().strip(), "")
        self.assertLess(elapsed, 0.05, f"caminho rápido levou {elapsed:.3f}s")
        TestCaixasEHooks._ultimo_tempo_rapido = elapsed

    def test_inicio_so_json(self) -> None:
        r = self._hook("inicio")
        self.assertEqual(r.returncode, 0)
        payload = json.loads(r.stdout.strip())
        self.assertEqual(payload["hookSpecificOutput"]["hookEventName"], "SessionStart")
        self.assertIn(self.eu, payload["hookSpecificOutput"]["additionalContext"])


_ultimo_tempo_rapido: float = 0.0
TestCaixasEHooks._ultimo_tempo_rapido = 0.0


class TestApresentacao(unittest.TestCase):
    """Nome e descrição das sessões (pedido de 08/12/2026: sessões na mesma pasta ficavam indistinguíveis)."""

    def setUp(self) -> None:
        self._tmp = _dir_teste()
        os.environ["CANAL_DIR"] = self._tmp.name
        self._presencas: list[Any] = []

    def tearDown(self) -> None:
        os.environ.pop("CANAL_DIR", None)
        self._tmp.cleanup()

    def _ativa(self, ident: str) -> None:
        from presenca import GerenciadorPresenca

        g = GerenciadorPresenca(ident, "proj", "/x", "windows", intervalo=3600)
        g.renovar()
        self._presencas.append(g)

    def test_apresentar_e_listar(self) -> None:
        from apresentacao import apresentar, ler_apresentacao
        from presenca import formatar_linha_sessao, listar_sessoes_ativas

        self._ativa("claude-acervo-58a9")
        self._ativa("claude-acervo-77bb")
        dados = apresentar("claude-acervo-58a9", "Editor Videos Acervo", "edita os vídeos\ndo manual")
        self.assertEqual(dados["nome"], "editor-videos-acervo")
        self.assertEqual(dados["descricao"], "edita os vídeos do manual")
        self.assertEqual(ler_apresentacao("claude-acervo-58a9")["nome"], "editor-videos-acervo")
        lista = {s["id"]: s for s in listar_sessoes_ativas("claude-acervo-58a9")}
        self.assertEqual(lista["claude-acervo-58a9"]["nome"], "editor-videos-acervo")
        self.assertEqual(lista["claude-acervo-58a9"]["descricao"], "edita os vídeos do manual")
        self.assertIsNone(lista["claude-acervo-77bb"]["nome"])
        linha = formatar_linha_sessao(lista["claude-acervo-58a9"])
        self.assertIn("editor-videos-acervo", linha)
        self.assertIn("edita os vídeos do manual", linha)
        self.assertIn("(sem nome)", formatar_linha_sessao(lista["claude-acervo-77bb"]))

    def test_nome_repetido_entre_ativas_e_recusado(self) -> None:
        from apresentacao import apresentar

        self._ativa("claude-a-1111")
        self._ativa("claude-a-2222")
        apresentar("claude-a-1111", "revisora", "revisa o PR")
        with self.assertRaises(ValueError) as ctx:
            apresentar("claude-a-2222", "Revisora", "outra coisa")
        self.assertIn("já está em uso", str(ctx.exception))
        self.assertIn("claude-a-1111", str(ctx.exception))
        # a própria sessão pode se reapresentar com o mesmo nome (troca a descrição)
        self.assertEqual(apresentar("claude-a-1111", "revisora", "revisa o PR 2")["descricao"], "revisa o PR 2")

    def test_nome_de_sessao_inativa_fica_livre(self) -> None:
        from apresentacao import apresentar, resolver_id

        apresentar("claude-velha-9999", "revisora", "sessão que já fechou")  # sem presença: inativa
        self._ativa("claude-nova-1234")
        apresentar("claude-nova-1234", "revisora", "sessão nova")
        self.assertEqual(resolver_id("revisora"), "claude-nova-1234")

    def test_nomes_invalidos(self) -> None:
        from apresentacao import apresentar

        self._ativa("claude-a-1111")
        self._ativa("claude-a-2222")
        casos = [
            ("", "x", "informe um nome"),
            ("é-acento", "x", "nome inválido"),
            ("a", "x", "nome inválido"),
            ("todos", "x", "reservado"),
            ("claude-a-2222", "x", "id de outra sessão ativa"),
            ("ok-nome", "", "informe a descrição"),
            ("ok-nome", "y" * 201, "limite é 200"),
        ]
        for nome, desc, trecho in casos:
            with self.subTest(nome=nome):
                with self.assertRaises(ValueError) as ctx:
                    apresentar("claude-a-1111", nome, desc)
                self.assertIn(trecho, str(ctx.exception))

    def test_trocar_de_nome_libera_o_antigo(self) -> None:
        from apresentacao import apresentar

        self._ativa("claude-a-1111")
        self._ativa("claude-a-2222")
        apresentar("claude-a-1111", "primeiro", "x")
        apresentar("claude-a-1111", "segundo", "x")
        self.assertEqual(apresentar("claude-a-2222", "primeiro", "y")["nome"], "primeiro")

    def test_erro_de_gravacao_vira_erro_explicativo(self) -> None:
        import apresentacao
        from unittest import mock

        self._ativa("claude-a-1111")
        with mock.patch.object(apresentacao.os, "replace", side_effect=PermissionError("negado")):
            with self.assertRaises(OSError) as ctx:
                apresentacao.apresentar("claude-a-1111", "nome-ok", "desc")
        self.assertIn("não gravei a apresentação", str(ctx.exception))

    def test_resolver_e_mensagem_com_nome(self) -> None:
        from apresentacao import apresentar, resolver_id
        from nucleo import formatar_mensagem_legivel, nome_conversa_dm

        self._ativa("claude-a-1111")
        self._ativa("claude-a-2222")
        apresentar("claude-a-1111", "editor", "edita")
        self.assertEqual(resolver_id("editor"), "claude-a-1111")
        self.assertEqual(resolver_id("Editor"), "claude-a-1111")
        self.assertEqual(resolver_id("claude-a-2222"), "claude-a-2222")
        self.assertEqual(resolver_id("grok-x"), "grok-x")
        self.assertEqual(resolver_id("todos"), "todos")
        conv = nome_conversa_dm("claude-a-1111", "claude-a-2222")
        enviar(conv, "claude-a-1111", "claude-a-2222", "oi")
        msg = filtrar_novas(conv, "claude-a-2222")[0]
        self.assertEqual(msg["de_nome"], "editor")
        self.assertIn("editor (claude-a-1111)", formatar_mensagem_legivel(conv, msg))
        # remetente sem nome continua aparecendo pelo id
        enviar(conv, "claude-a-2222", "claude-a-1111", "oi de volta")
        msg2 = filtrar_novas(conv, "claude-a-1111")[0]
        self.assertNotIn("de_nome", msg2)
        self.assertIn("] claude-a-2222 →", formatar_mensagem_legivel(conv, msg2))

    def test_cli_apresentar_e_enviar_por_nome(self) -> None:
        self._ativa("claude-a-2222")
        env = {**os.environ, "CANAL_DIR": self._tmp.name}
        env.pop("CLAUDE_CODE_SESSION_ID", None)

        def cli(*a: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run([sys.executable, str(AQUI / "canal.py"), *a], capture_output=True, text=True,
                                  encoding="utf-8", env=env)

        r = cli("apresentar", "--como", "claude-a-2222", "--nome", "testadora", "--descricao", "roda os testes")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("testadora", r.stdout)
        r = cli("enviar", "--de", "claude-a-1111", "--para", "testadora", "olá")
        self.assertEqual(r.returncode, 0, r.stderr)
        from nucleo import nome_conversa_dm

        msgs = filtrar_novas(nome_conversa_dm("claude-a-1111", "claude-a-2222"), "claude-a-2222")
        self.assertEqual([m["texto"] for m in msgs], ["olá"])
        self._ativa("claude-a-3333")
        r = cli("apresentar", "--como", "claude-a-3333", "--nome", "testadora", "--descricao", "x")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("já está em uso", r.stderr)

    def test_mcp_apresentar_sessoes_enviar(self) -> None:
        from apresentacao import apresentar
        from nucleo import nome_conversa_dm

        self._ativa("claude-outra-2222")
        apresentar("claude-outra-2222", "revisora", "revisa o diff")
        eu = "claude-acervo-58a9"
        proc = subprocess.Popen(
            [sys.executable, str(AQUI / "canal_mcp.py")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8",
            env={**os.environ, "CANAL_DIR": self._tmp.name, "CANAL_COMO": eu},
        )

        def rpc(i: int, metodo: str, params: dict | None = None) -> dict:
            assert proc.stdin and proc.stdout
            proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": metodo, "params": params or {}}) + "\n")
            proc.stdin.flush()
            return json.loads(proc.stdout.readline())

        def chamar(i: int, nome: str, args: dict) -> dict:
            return rpc(i, "tools/call", {"name": nome, "arguments": args})["result"]

        try:
            rpc(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}})
            nomes = {t["name"] for t in rpc(2, "tools/list")["result"]["tools"]}
            self.assertIn("apresentar", nomes)
            r = chamar(3, "quem_sou", {})
            self.assertIsNone(r["structuredContent"]["nome"])
            self.assertIn("apresente-se", r["content"][0]["text"])
            r = chamar(4, "apresentar", {"nome": "revisora", "descricao": "x"})
            self.assertTrue(r["isError"])
            self.assertIn("já está em uso", r["content"][0]["text"])
            r = chamar(5, "apresentar", {"nome": "editor-videos-acervo", "descricao": "edita os vídeos do manual"})
            self.assertFalse(r["isError"], r)
            r = chamar(6, "quem_sou", {})
            self.assertEqual(r["structuredContent"]["nome"], "editor-videos-acervo")
            self.assertEqual(r["structuredContent"]["descricao"], "edita os vídeos do manual")
            # assinar com o nome (`como`) vale como o id da sessão, não cria outra identidade
            r = chamar(61, "quem_sou", {"como": "revisora"})
            self.assertEqual(r["structuredContent"]["id"], "claude-outra-2222")
            r = chamar(7, "sessoes", {})
            por_id = {s["id"]: s for s in r["structuredContent"]["sessoes"]}
            self.assertEqual(por_id[eu]["nome"], "editor-videos-acervo")
            self.assertEqual(por_id["claude-outra-2222"]["descricao"], "revisa o diff")
            self.assertIn("revisora", r["content"][0]["text"])
            r = chamar(8, "enviar", {"para": "revisora", "texto": "pode revisar?"})
            self.assertFalse(r["isError"], r)
            conv = nome_conversa_dm(eu, "claude-outra-2222")
            self.assertIn(conv, r["content"][0]["text"])
            msg = filtrar_novas(conv, "claude-outra-2222")[0]
            self.assertEqual(msg["de"], eu)
            self.assertEqual(msg["de_nome"], "editor-videos-acervo")
            enviar(conv, "claude-outra-2222", eu, "revisado")
            r = chamar(9, "ler", {})
            m = r["structuredContent"]["mensagens"][0]
            self.assertEqual(m["de_nome"], "revisora")
            self.assertIn("revisora (claude-outra-2222)", r["content"][0]["text"])
        finally:
            _encerrar_proc(proc)

    def test_hook_inicio_pede_apresentacao(self) -> None:
        cwd = Path(self._tmp.name) / "proj"
        cwd.mkdir()
        entrada = json.dumps({"session_id": "uuid-apresenta", "cwd": str(cwd)})
        env = {**os.environ, "CANAL_DIR": self._tmp.name}

        def hook() -> str:
            r = subprocess.run([sys.executable, str(AQUI / "canal_hook.py"), "inicio"], input=entrada,
                               capture_output=True, text=True, encoding="utf-8", env=env, cwd=str(cwd))
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"]

        self.assertIn("apresente-se com `apresentar`", hook())
        from apresentacao import apresentar
        from sessao_id import id_da_sessao

        apresentar(id_da_sessao(str(cwd), "uuid-apresenta"), "minha-sessao", "faz coisas")
        self.assertIn("já se apresentou como `minha-sessao`", hook())


class TestRequisicaoInvalida(unittest.TestCase):
    def test_sem_method_com_id(self) -> None:
        from canal_mcp import ServidorCanalMcp

        srv = ServidorCanalMcp("x", None, "p", "/tmp", "linux")
        r = srv.processar_requisicao({"jsonrpc": "2.0", "id": 9})
        assert r is not None
        self.assertEqual(r["error"]["code"], -32600)


if __name__ == "__main__":
    unittest.main()