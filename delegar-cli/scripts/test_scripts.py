"""Testes dos scripts de delegação (sem rodar nenhum CLI de verdade). Rode: python -m unittest test_scripts -v"""
import argparse
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import atualizar  # noqa: E402
import cotas  # noqa: E402
import delegar  # noqa: E402
import resumo  # noqa: E402


def args(**kw):
    base = dict(cli="qwen", modelo=None, dir=".", tarefa=None, log="x.jsonl", modo="leitura", sandbox=False, esforco=None,
                titulo=None, continuar=None, mensagem=None, imprimir=True, sem_canal=True, canal_como=None,
                canal_conversa=None, partida=5, limite=60, canal=None)
    base.update(kw)
    return argparse.Namespace(**base)


class TestMontarQwen(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.tmp.name) / "trabalho"
        self.pasta.mkdir()
        self.tarefa = Path(self.tmp.name) / "tarefa.md"
        self.tarefa.write_text("faça X", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_qwen_prompt_logo_depois_do_executavel(self):
        cmd = delegar.montar(args(dir=str(self.pasta), tarefa=str(self.tarefa)))
        self.assertIn("Leia o arquivo", cmd[1])
        self.assertEqual(cmd[cmd.index("-m") + 1], delegar.QWEN_PADRAO)
        self.assertIn("--yolo", cmd)
        # a lista do --include-directories fica no fim, para não engolir o prompt
        self.assertEqual(cmd[-2:], ["--include-directories", str(self.tarefa.parent)])

    def test_qwen_retomar(self):
        cmd = delegar.montar(args(dir=str(self.pasta), continuar="abc-123", mensagem="corrija"))
        self.assertEqual(cmd[cmd.index("--resume") + 1], "abc-123")
        self.assertTrue(cmd[1].startswith("corrija"))

    def test_claude_qwen_comando_sem_chave(self):
        cmd = delegar.montar(args(cli="claude-qwen", modelo="qwen4-max", dir=str(self.pasta), tarefa=str(self.tarefa)))
        self.assertEqual(cmd[cmd.index("--model") + 1], "qwen4-max")
        self.assertIn("stream-json", cmd)
        self.assertIn("--verbose", cmd)
        cfg = json.loads(cmd[cmd.index("--mcp-config") + 1])
        self.assertIn("acervo-sparta", cfg["mcpServers"])
        self.assertNotIn("ANTHROPIC", " ".join(cmd))

    def test_claude_qwen_ambiente(self):
        with mock.patch.dict(os.environ, {"QWEN_TOKEN_PLAN_KEY": "chave-de-teste"}):
            env = delegar.ambiente_do_cli(args(cli="claude-qwen"), {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "s", "ANTHROPIC_API_KEY": "outra"})
        self.assertEqual(env["ANTHROPIC_AUTH_TOKEN"], "chave-de-teste")
        self.assertEqual(env["ANTHROPIC_BASE_URL"], delegar.QWEN_ANTHROPIC_URL)
        self.assertEqual(env["ANTHROPIC_MODEL"], delegar.QWEN_PADRAO)
        for var in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "ANTHROPIC_API_KEY"):
            self.assertNotIn(var, env)

    def test_claude_qwen_sem_chave_para(self):
        with mock.patch.dict(os.environ, {"QWEN_TOKEN_PLAN_KEY": ""}), \
                mock.patch.object(delegar, "QWEN_CHAVE_ARQUIVO", Path(self.tmp.name) / "nao-existe.key"):
            with self.assertRaises(SystemExit):
                delegar.chave_qwen()


def gravar(linhas):
    tmp = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8")
    tmp.write("\n".join(json.dumps(l) for l in linhas) + "\nWarning: aviso do node\n")
    tmp.close()
    return tmp.name


class TestResumoFormatoClaude(unittest.TestCase):
    def test_qwen(self):
        log = gravar([
            {"type": "system", "subtype": "init", "session_id": "s1", "model": "qwen3.8-flash", "qwen_code_version": "0.29.5"},
            {"type": "stream_event", "session_id": "s1", "event": {"type": "goal_state"}},
            {"type": "assistant", "session_id": "s1", "message": {"content": [
                {"type": "tool_use", "id": "t1", "name": "tool_call", "input": {"name": "mcp__canal__andamento", "arguments": {"texto": "oi"}}},
                {"type": "tool_use", "id": "t2", "name": "glob", "input": {"path": "C:/x"}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t2", "is_error": True}]}},
            {"type": "assistant", "session_id": "s1", "message": {"content": [{"type": "text", "text": "pronto"}]}},
            {"type": "result", "subtype": "success", "session_id": "s1", "is_error": False, "result": "pronto",
             "duration_api_ms": 2000, "usage": {"input_tokens": 100, "output_tokens": 40, "cache_read_input_tokens": 50}},
        ])
        try:
            eventos, avisos = resumo.ler(log)
            self.assertTrue(resumo.eh_formato_claude(eventos))
            r = resumo.resumir_claude(eventos)
        finally:
            os.unlink(log)
        self.assertEqual(r["cli"], "qwen")
        self.assertEqual(r["sessao"], "s1")
        self.assertEqual(r["passos"][0][0], "mcp__canal__andamento")
        self.assertTrue(r["passos"][1][1].endswith("[erro]"))
        self.assertEqual(r["tokens"], {"entrada": 150, "saida": 40})
        self.assertEqual(r["estado"], "success")
        self.assertEqual(r["resposta"], "pronto")
        self.assertEqual(r["tok_s"], 20.0)
        self.assertEqual(len(avisos), 1)

    def test_grok_continua_grok(self):
        eventos = [{"type": "system", "subtype": "init", "session_id": "g", "model": "composer-2.5"},
                   {"type": "result", "usage": {"inputTokens": 1, "outputTokens": 2}}]
        self.assertFalse(resumo.eh_formato_claude(eventos))

    def test_claude_qwen_erro(self):
        eventos = [{"type": "system", "subtype": "init", "session_id": "c", "claude_code_version": "2.1"},
                   {"type": "result", "is_error": True, "result": "API Error: 401", "usage": {"input_tokens": 0, "output_tokens": 0}}]
        r = resumo.resumir_claude(eventos)
        self.assertEqual(r["cli"], "claude-qwen")
        self.assertTrue(r["estado"].startswith("ERRO"))


class TestCotasQwen(unittest.TestCase):
    def test_ciclo(self):
        self.assertEqual(cotas.inicio_do_ciclo(datetime(2026, 12, 8, 10)), datetime(2026, 11, 9))
        self.assertEqual(cotas.inicio_do_ciclo(datetime(2026, 12, 9, 0, 5)), datetime(2026, 12, 9))
        self.assertEqual(cotas.inicio_do_ciclo(datetime(2027, 1, 3)), datetime(2026, 12, 9))


class TestAtualizar(unittest.TestCase):
    def test_versoes(self):
        self.assertEqual(atualizar.versao_de("grok 2.0.15 (f5c6f2a85b5a, public 1.0.106)"), "2.0.15")
        self.assertEqual(atualizar.versao_de("opencode v2.4.5"), "2.4.5")
        self.assertGreater(atualizar.numeros("0.29.6"), atualizar.numeros("0.29.5"))
        self.assertLess(atualizar.numeros("2.1.337"), atualizar.numeros("2.1.339"))


if __name__ == "__main__":
    unittest.main()
