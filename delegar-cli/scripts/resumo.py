#!/usr/bin/env python3
"""Resume o log de um agente delegado (agy em stream-json ou opencode em --format json) sem gastar tokens do Claude.

Uso:
  python resumo.py <log.jsonl>             passos (ferramenta + alvo), tokens e resposta final
  python resumo.py <log.jsonl> --curto     só o estado, a contagem e as últimas linhas da resposta
  python resumo.py <log.jsonl> --json      métricas numa linha JSON (usado pelo histórico do delegar.py)
  python resumo.py <log.jsonl> --vivo      mostra o andamento de um log que ainda está sendo escrito (último passo)

Reconhece sozinho o formato: agy (`{"event": ...}`), opencode (`{"type": ..., "part": ...}`), grok
(`{"type": "system"|"assistant"|"tool_call"|"result", "session_id": ...}`) ou o stream-json do Claude Code, que o Qwen
Code também usa (qwen e claude-qwen: `tool_use` dentro de `assistant` e `usage.input_tokens` no `result`).
Linhas que não são JSON (erros do CLI, avisos) aparecem como "AVISO", porque costumam explicar falhas.
"""
import json
import sys
from pathlib import Path

LIMITE_ALVO = 110
LIMITE_RESPOSTA = 2500


def curto(txt, n=LIMITE_ALVO):
    txt = " ".join(str(txt).split())
    return txt if len(txt) <= n else txt[: n - 3] + "..."


def alvo_de(params):
    """Extrai o argumento mais informativo de uma chamada de ferramenta."""
    if not isinstance(params, dict):
        return curto(params)
    for chave in ("CommandLine", "command", "Path", "path", "filePath", "file_path", "pattern", "Query", "query", "url"):
        if chave in params:
            return curto(params[chave])
    return curto(json.dumps(params, ensure_ascii=False))


def ler(caminho):
    eventos, avisos = [], []
    for linha in Path(caminho).read_text(encoding="utf-8", errors="replace").splitlines():
        linha = linha.strip()
        if not linha:
            continue
        try:
            eventos.append(json.loads(linha))
        except json.JSONDecodeError:
            avisos.append(curto(linha, 200))
    return eventos, avisos


def resumir_agy(eventos):
    r = {"cli": "agy", "sessao": None, "modelo": None, "passos": [], "tokens": {"entrada": 0, "saida": 0}, "resposta": "", "estado": "em andamento"}
    texto = []
    for e in eventos:
        if e.get("event") == "init":
            r["sessao"] = e.get("conversation_id")
            r["modelo"] = (e.get("init") or {}).get("model")
        s = e.get("step_update") or {}
        if s.get("step_type") == "tool" and s.get("state") == "DONE":
            info = s.get("tool_info") or {}
            r["passos"].append((s.get("tool_name") or info.get("name"), alvo_de(info.get("parameters"))))
        if s.get("text_delta"):
            texto.append(s["text_delta"])
        u = s.get("usage") or {}
        r["tokens"]["entrada"] += u.get("input_tokens", 0)
        r["tokens"]["saida"] += u.get("output_tokens", 0)
        if e.get("event") == "result":
            res = e.get("result") or {}
            r["estado"] = res.get("status", "fim")
            r["resposta"] = res.get("response") or ""
    if not r["resposta"]:
        r["resposta"] = "".join(texto)
    return r


def resumir_opencode(eventos):
    r = {"cli": "opencode", "sessao": None, "modelo": None, "passos": [], "tokens": {"entrada": 0, "saida": 0}, "resposta": "", "estado": "em andamento", "custo": 0.0}
    ultimo_texto = ""
    inicio_etapa, gerados, segundos = None, 0, 0.0
    for e in eventos:
        r["sessao"] = r["sessao"] or e.get("sessionID")
        if e.get("type") == "step_start":
            inicio_etapa = e.get("timestamp")
        p = e.get("part") or {}
        t = e.get("type")
        if t == "tool_use":
            st = p.get("state") or {}
            marca = "" if st.get("status") in (None, "completed") else f" [{st.get('status')}]"
            r["passos"].append((p.get("tool"), alvo_de(st.get("input")) + marca))
        elif t == "text" and p.get("text"):
            ultimo_texto = p["text"]
        elif t == "step_finish":
            tk = p.get("tokens") or {}
            r["tokens"]["entrada"] += tk.get("input", 0)
            r["tokens"]["saida"] += tk.get("output", 0)
            if inicio_etapa and e.get("timestamp"):
                gerados += tk.get("output", 0) + tk.get("reasoning", 0)
                segundos += (e["timestamp"] - inicio_etapa) / 1000
                inicio_etapa = None
            r["custo"] += p.get("cost") or 0
            if p.get("reason") == "stop":
                r["estado"] = "fim"
        elif t == "error":
            r["estado"] = "ERRO: " + curto(json.dumps(p or e, ensure_ascii=False), 300)
    r["resposta"] = ultimo_texto
    if segundos > 0:
        # Aproximado: o tempo da etapa inclui a espera do primeiro token e a ferramenta que rodou nela.
        r["tok_s"] = round(gerados / segundos, 1)
        r["ritmo"] = f"{gerados / segundos:.0f} tok/s em {segundos:.0f}s de etapas"
    return r


def resumir_grok(eventos):
    r = {"cli": "grok", "sessao": None, "modelo": None, "passos": [], "tokens": {"entrada": 0, "saida": 0}, "resposta": "", "estado": "em andamento"}
    textos = []
    for e in eventos:
        r["sessao"] = r["sessao"] or e.get("session_id")
        t = e.get("type")
        if t == "system" and e.get("subtype") == "init":
            r["modelo"] = e.get("model")
        elif t == "tool_call" and e.get("subtype") == "completed":
            tc = e.get("tool_call") or {}
            for chave, val in tc.items():
                if not isinstance(val, dict):
                    continue
                if chave == "function":
                    try:
                        args = json.loads(val.get("arguments") or "{}")
                    except json.JSONDecodeError:
                        args = val.get("arguments")
                    nome = val.get("name")
                else:
                    args = (val or {}).get("args")
                    nome = chave.replace("ToolCall", "")
                falhou = "error" in ((val or {}).get("result") or {})
                r["passos"].append((nome, alvo_de(args) + (" [erro]" if falhou else "")))
        elif t == "assistant":
            for bloco in (e.get("message") or {}).get("content") or []:
                if bloco.get("type") == "text":
                    textos.append(bloco.get("text", ""))
        elif t == "result":
            u = e.get("usage") or {}
            r["tokens"]["entrada"] += u.get("inputTokens", 0)
            r["tokens"]["saida"] += u.get("outputTokens", 0)
            r["estado"] = "ERRO" if e.get("is_error") else e.get("subtype", "fim")
    r["resposta"] = textos[-1] if textos else ""
    return r


def eh_formato_claude(eventos):
    """qwen e claude-qwen: o init traz a versão do CLI, ou o resultado traz usage em snake_case (o grok usa camelCase)."""
    for e in eventos:
        if e.get("type") == "system" and e.get("subtype") == "init" and ("qwen_code_version" in e or "claude_code_version" in e):
            return True
        if e.get("type") == "result" and "input_tokens" in (e.get("usage") or {}):
            return True
    return False


def resumir_claude(eventos):
    r = {"cli": "claude", "sessao": None, "modelo": None, "passos": [], "tokens": {"entrada": 0, "saida": 0}, "resposta": "", "estado": "em andamento"}
    textos, erros = [], set()
    for e in eventos:
        if e.get("type") == "user":
            for bloco in (e.get("message") or {}).get("content") or []:
                if isinstance(bloco, dict) and bloco.get("type") == "tool_result" and bloco.get("is_error"):
                    erros.add(bloco.get("tool_use_id"))
    for e in eventos:
        r["sessao"] = r["sessao"] or e.get("session_id")
        t = e.get("type")
        if t == "system" and e.get("subtype") == "init":
            r["cli"] = "qwen" if "qwen_code_version" in e else "claude-qwen"
            r["modelo"] = e.get("model")
        elif t == "assistant":
            for bloco in (e.get("message") or {}).get("content") or []:
                if bloco.get("type") == "tool_use":
                    nome, entrada = bloco.get("name"), bloco.get("input")
                    if nome == "tool_call" and isinstance(entrada, dict) and entrada.get("name"):
                        # Qwen Code: ferramenta carregada por tool_search é chamada pelo invólucro tool_call.
                        nome, entrada = entrada["name"], entrada.get("arguments")
                    r["passos"].append((nome, alvo_de(entrada) + (" [erro]" if bloco.get("id") in erros else "")))
                elif bloco.get("type") == "text" and bloco.get("text"):
                    textos.append(bloco["text"])
        elif t == "result":
            u = e.get("usage") or {}
            r["tokens"]["entrada"] += (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
            r["tokens"]["saida"] += u.get("output_tokens") or 0
            r["estado"] = "ERRO: " + curto(e.get("result") or e.get("subtype"), 300) if e.get("is_error") else e.get("subtype", "fim")
            if e.get("result") and not e.get("is_error"):
                textos.append(e["result"])
            if e.get("duration_api_ms") and u.get("output_tokens"):
                r["tok_s"] = round(u["output_tokens"] / (e["duration_api_ms"] / 1000), 1)
                r["ritmo"] = f"{r['tok_s']:.0f} tok/s de saída em {e['duration_api_ms'] / 1000:.0f}s de API"
    r["resposta"] = textos[-1] if textos else ""
    return r


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    modo = sys.argv[2] if len(sys.argv) > 2 else ""
    eventos, avisos = ler(sys.argv[1])
    if not eventos and modo == "--json":
        print(json.dumps({"estado": "ERRO: nenhum evento no log" + (f" ({avisos[-1]})" if avisos else "")}, ensure_ascii=False))
        return
    if not eventos:
        print("Nenhum evento JSON no log." + (" Avisos:\n" + "\n".join(avisos[-10:]) if avisos else ""))
        sys.exit(2)
    if eh_formato_claude(eventos):  # antes do agy: o qwen também tem eventos com a chave "event" (stream_event)
        r = resumir_claude(eventos)
    elif any("event" in e for e in eventos):
        r = resumir_agy(eventos)
    elif any("part" in e for e in eventos):
        r = resumir_opencode(eventos)
    else:
        r = resumir_grok(eventos)

    if modo == "--json":
        print(json.dumps({"estado": r["estado"], "passos": len(r["passos"]), "entrada": r["tokens"]["entrada"], "saida": r["tokens"]["saida"],
                          "tok_s": r.get("tok_s"), "modelo": r.get("modelo")}, ensure_ascii=False))
        return

    cab = f"[{r['cli']}] estado: {r['estado']} | sessão: {r['sessao']} | passos: {len(r['passos'])} | tokens: {r['tokens']['entrada']} entrada, {r['tokens']['saida']} saída"
    if r.get("modelo"):
        cab += f" | modelo: {r['modelo']}"
    if r.get("ritmo"):
        cab += f" | ritmo: {r['ritmo']}"
    if r.get("custo"):
        cab += f" | custo: {r['custo']:.4f}"
    print(cab)

    if modo == "--vivo":
        if r["passos"]:
            print("último passo:", *r["passos"][-1])
        return
    if modo != "--curto":
        for i, (nome, alvo) in enumerate(r["passos"], 1):
            print(f"{i:3}. {nome}: {alvo}")
    for a in avisos[-5:]:
        print("AVISO:", a)
    resp = r["resposta"].strip()
    if modo == "--curto":
        resp = "\n".join(resp.splitlines()[-12:])
    elif len(resp) > LIMITE_RESPOSTA:
        resp = resp[:LIMITE_RESPOSTA] + f"\n... (+{len(resp) - LIMITE_RESPOSTA} caracteres; leia o arquivo de resultado que a tarefa mandou gravar)"
    print("--- resposta final ---")
    print(resp or "(sem resposta ainda)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
