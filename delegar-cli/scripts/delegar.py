#!/usr/bin/env python3
"""Dispara uma tarefa num agente de outro CLI (grok, agy, opencode, qwen ou claude-qwen), sem tela, gravando o log em JSON.

Uso:
  python delegar.py --cli grok     --modelo composer-2.5              --dir <pasta> --tarefa <tarefa.md> --log <log.jsonl>
  python delegar.py --cli agy      --modelo gemini-4-neon-medium      --dir <pasta> --tarefa <tarefa.md> --log <log.jsonl>
  python delegar.py --cli opencode --modelo opencode-go/deepseek-v4.1-flash --dir <pasta> --tarefa <tarefa.md> --log <log.jsonl>
  python delegar.py --cli qwen        --modelo qwen3.8-flash            --dir <pasta> --tarefa <tarefa.md> --log <log.jsonl>
  python delegar.py --cli claude-qwen --modelo qwen3.8-flash            --dir <pasta> --tarefa <tarefa.md> --log <log.jsonl>
  python delegar.py ... --continuar <id-da-sessão> --mensagem "ajuste: ..."    retoma a mesma sessão com uma correção
  python delegar.py ... --imprimir                                            só mostra o comando, sem rodar

O agente recebe só a instrução de ler o arquivo de tarefa (o texto longo fica no arquivo, não na linha de comando).
--modo leitura (padrão para revisão e ideias) ou escrita: muda o texto de abertura que reforça o que ele pode tocar.
Rode em segundo plano pelo seu terminal (o processo termina quando o agente termina). Ao fim, imprime o resumo.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent

# Alibaba Cloud Model Studio, plano "Token Plan" (qwen e claude-qwen). O modelo padrão fica SÓ aqui: troque para
# "qwen4-flash" quando ele sair.
QWEN_PADRAO = "qwen3.8-flash"
# claude-qwen: o Claude Code apontado para o endpoint compatível com a API da Anthropic (igual à função `claude-qwen` do
# $PROFILE). A chave vem da variável QWEN_TOKEN_PLAN_KEY ou do arquivo abaixo; nunca vai para a linha de comando nem
# para o log.
QWEN_ANTHROPIC_URL = "https://token-plan.ap-southeast-1.maas.aliyuncs.com/apps/anthropic"
QWEN_CHAVE_ARQUIVO = Path.home() / ".claude" / "qwen-token-plan.key"
# Servidores MCP de projeto que o claude-qwen também recebe fora da pasta do projeto (o login OAuth é o mesmo do Claude Code).
CLAUDE_QWEN_MCP = {"acervo-sparta": {"type": "http", "url": "https://acervodigital.ai/mcp/sparta"}}
sys.path.insert(0, str(AQUI.parent / "canal"))

ABERTURA = {
    "leitura": "Você está em modo SÓ LEITURA: não altere, crie nem apague arquivos, exceto o arquivo de resultado que a tarefa manda gravar.",
    "escrita": "Você pode alterar arquivos SOMENTE dentro do escopo que a tarefa define. Nada fora dele.",
}


def preparar_canal(a):
    """Identidade do agente no canal (CANAL_COMO) e a conversa com quem delegou (CANAL_CONVERSA).

    Quem delega é a sessão do Claude Code que roda este script (o id sai de CLAUDE_CODE_SESSION_ID, igual ao do MCP e dos
    hooks dela). A conversa é aberta em nome dela e gravada ao lado do log, para a retomada (--continuar) usar a mesma.
    """
    a.canal = None
    if a.sem_canal:
        return
    try:
        from nucleo import abrir_conversa
        from sessao_id import id_da_sessao, projeto_da_pasta
    except ImportError as erro:
        print(f"[delegar] aviso: canal indisponível ({erro}); o agente roda sem canal.", flush=True)
        return
    lado = Path(str(a.log) + ".canal.json")
    salvo = {}
    if a.continuar and lado.exists():
        try:
            salvo = json.loads(lado.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as erro:
            print(f"[delegar] aviso: não li {lado} ({erro}); abro conversa nova.", flush=True)
    orquestrador = salvo.get("orquestrador") or os.environ.get("CANAL_COMO", "").strip() or id_da_sessao()
    rotulo = re.sub(r"[^a-z0-9-]+", "-", (a.titulo or Path(a.tarefa or "tarefa").stem).lower()).strip("-")[:30] or "tarefa"
    como = a.canal_como or salvo.get("como") or f"{a.cli}-{rotulo}"
    conversa = a.canal_conversa or salvo.get("conversa")
    if not conversa and not a.imprimir:
        conversa = abrir_conversa(orquestrador, projeto_da_pasta(a.dir), rotulo, str(Path(a.dir).resolve()))
    a.canal = {"orquestrador": orquestrador, "como": como, "conversa": conversa or "(aberta ao rodar)"}
    if not a.imprimir:
        lado.parent.mkdir(parents=True, exist_ok=True)
        lado.write_text(json.dumps(a.canal, ensure_ascii=False), encoding="utf-8")


def instrucao_canal(a):
    if not a.canal:
        return ""
    c = a.canal
    return (f" Canal de mensagens: você é `{c['como']}` na conversa `{c['conversa']}` com quem delegou (`{c['orquestrador']}`). "
            "Se as ferramentas do MCP `canal` estiverem disponíveis, passe SEMPRE "
            f"`como: \"{c['como']}\"` e `conversa: \"{c['conversa']}\"` em toda chamada a elas; mande `andamento` a cada etapa, "
            "chame `ler` entre etapas (pode haver correção) e use `perguntar` numa dúvida de escopo ou decisão em vez de chutar.")


def montar(a):
    tarefa = Path(a.tarefa).resolve() if a.tarefa else None
    if a.continuar:
        msg = (a.mensagem or "Continue a tarefa.") + instrucao_canal(a)
    else:
        if not tarefa or not tarefa.exists():
            sys.exit(f"arquivo de tarefa não encontrado: {a.tarefa}")
        msg = f"{ABERTURA[a.modo]}{instrucao_canal(a)} Leia o arquivo {tarefa} inteiro e execute a tarefa descrita nele. Ao terminar, responda no formato pedido no fim do arquivo."
    exe = shutil.which(a.cli) or a.cli
    if a.cli == "grok":
        cmd = [exe, "-p", msg, "-m", a.modelo or "composer-2.5", "--output-format", "stream-json", "--always-approve",
               "--cwd", str(Path(a.dir).resolve()), "--no-memory"]
        if tarefa and tarefa.parent != Path(a.dir).resolve():
            # O grok recusa --add-dir de pasta que ele não marcou como confiável ("not trusted"), e a confiança só se dá
            # na tela dele. Então a tarefa vai no próprio texto da mensagem (limite do Windows: ~32 mil caracteres).
            texto = tarefa.read_text(encoding="utf-8")
            if len(texto) > 25000:
                sys.exit("tarefa grande demais para ir na mensagem do grok: ponha o arquivo dentro de --dir")
            cmd[2] = (f"{ABERTURA[a.modo]}{instrucao_canal(a)} Execute a tarefa abaixo. Arquivos fora da pasta de trabalho que ela mandar gravar "
                      f"você não consegue gravar: ponha esse conteúdo na resposta final.\n\n{texto}")
        if a.esforco:
            cmd += ["--reasoning-effort", a.esforco]
        if a.continuar:
            cmd += ["--resume", a.continuar]
    elif a.cli == "agy":
        cmd = [exe, "-p", msg, "--model", a.modelo, "--output-format", "stream-json", "--dangerously-skip-permissions"]
        if a.sandbox:
            cmd.append("--sandbox")
        if a.esforco:
            cmd += ["--effort", a.esforco]
        if tarefa and tarefa.parent != Path(a.dir).resolve():
            cmd += ["--add-dir", str(tarefa.parent)]
        if a.continuar:
            cmd += ["--conversation", a.continuar]
    elif a.cli == "qwen":
        # O prompt vai como posicional (o -p ficou obsoleto no Qwen Code 0.29) e LOGO depois do executável: opções de lista,
        # como --include-directories, engolem o que vem depois delas. --yolo: sem tela não há quem aprove.
        cmd = [exe, msg, "-m", a.modelo or QWEN_PADRAO, "-o", "stream-json", "--yolo"]
        if a.continuar:
            cmd += ["--resume", a.continuar]
        if tarefa and tarefa.parent != Path(a.dir).resolve():
            cmd += ["--include-directories", str(tarefa.parent)]
    elif a.cli == "claude-qwen":
        exe = shutil.which("claude") or "claude"
        cmd = [exe, "-p", msg, "--model", a.modelo or QWEN_PADRAO, "--output-format", "stream-json", "--verbose",
               "--dangerously-skip-permissions", "--mcp-config", json.dumps({"mcpServers": CLAUDE_QWEN_MCP})]
        if a.esforco:
            cmd += ["--effort", a.esforco]
        if tarefa and tarefa.parent != Path(a.dir).resolve():
            cmd += ["--add-dir", str(tarefa.parent)]
        if a.continuar:
            cmd += ["--resume", a.continuar]
    else:
        cmd = [exe, "run", "-m", a.modelo or "opencode-go/deepseek-v4.1-flash", "--format", "json", "--auto"]  # sem --dir: o opencode usa a pasta do processo (cwd)
        if a.titulo:
            cmd += ["--title", a.titulo]
        if a.continuar:
            cmd += ["-s", a.continuar]
        else:
            cmd.append("--archived")
        cmd.append(msg)
    return cmd


def encerrar(proc):
    """Encerra o agente e os filhos dele (no Windows, a árvore inteira pelo PID; nunca por nome)."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        proc.terminate()
        try:
            proc.wait(15)
        except subprocess.TimeoutExpired:
            proc.kill()


HISTORICO = Path.home() / ".delegar-cli" / "historico.jsonl"
PADRAO = {"grok": "composer-2.5", "opencode": "opencode-go/deepseek-v4.1-flash", "qwen": QWEN_PADRAO, "claude-qwen": QWEN_PADRAO}


def chave_qwen():
    """A chave do Token Plan, sem nunca imprimi-la."""
    chave = os.environ.get("QWEN_TOKEN_PLAN_KEY", "").strip()
    if not chave and QWEN_CHAVE_ARQUIVO.is_file():
        chave = QWEN_CHAVE_ARQUIVO.read_text(encoding="utf-8").strip()
    if not chave:
        sys.exit(f"claude-qwen: defina QWEN_TOKEN_PLAN_KEY ou grave a chave em {QWEN_CHAVE_ARQUIVO} (a mesma da função claude-qwen do $PROFILE)")
    return chave


def ambiente_do_cli(a, env):
    """Variáveis próprias de cada CLI (além das do canal)."""
    if a.cli == "qwen":
        env["QWEN_CODE_SUPPRESS_YOLO_WARNING"] = "1"
    elif a.cli == "claude-qwen":
        modelo = a.modelo or QWEN_PADRAO
        # O filho é outro Claude Code, com sessão própria: não herda a identidade nem a autenticação desta sessão.
        for var in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SESSION_ID", "ANTHROPIC_API_KEY"):
            env.pop(var, None)
        env.update({
            "ANTHROPIC_BASE_URL": QWEN_ANTHROPIC_URL,
            "ANTHROPIC_AUTH_TOKEN": chave_qwen(),
            "ANTHROPIC_MODEL": modelo,
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": "qwen3.6-flash",
            "ANTHROPIC_DEFAULT_SONNET_MODEL": modelo,
            "ANTHROPIC_DEFAULT_OPUS_MODEL": "qwen4-max",
            "CLAUDE_CODE_SUBAGENT_MODEL": modelo,
            "CLAUDE_CODE_MAX_OUTPUT_TOKENS": "131072",
        })
    return env


def registrar(a, rc, motivo, segundos, log):
    """Uma linha por delegação em ~/.delegar-cli/historico.jsonl. O `placar.py` tira as medianas por modelo:
    uma rodada isolada não diz se um modelo é lento ou cai (a fila do provedor muda de hora em hora)."""
    try:
        r = subprocess.run([sys.executable, str(AQUI / "resumo.py"), str(log), "--json"],
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        m = json.loads(r.stdout or "{}")
    except (subprocess.TimeoutExpired, json.JSONDecodeError) as erro:
        print(f"[delegar] aviso: não consegui ler as métricas do log para o histórico: {erro}", flush=True)
        m = {}
    estado = str(m.get("estado", ""))
    ok = rc == 0 and not motivo and not estado.startswith("ERRO")
    linha = {"quando": time.strftime("%Y-%m-%dT%H:%M:%S"), "cli": a.cli, "modelo": a.modelo or PADRAO.get(a.cli),
             "modo": a.modo, "retomada": bool(a.continuar), "ok": ok, "rc": rc,
             "falha": motivo or (estado if not ok else ""), "segundos": round(segundos),
             "tok_s": m.get("tok_s"), "passos": m.get("passos"), "entrada": m.get("entrada"),
             "saida": m.get("saida"), "rotulo": a.titulo or Path(a.tarefa or "").stem}
    HISTORICO.parent.mkdir(parents=True, exist_ok=True)
    with open(HISTORICO, "a", encoding="utf-8") as h:
        h.write(json.dumps(linha, ensure_ascii=False) + "\n")


def rodar(a, cmd, log, modo_abertura, tamanho_antes, inicio, env):
    motivo = ""
    with open(log, modo_abertura, encoding="utf-8") as saida:
        proc = subprocess.Popen(cmd, cwd=a.dir, stdout=saida, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env)
        # Vigia: já aconteceu de o opencode ficar preso na partida por mais de 1 hora sem escrever nada no log.
        while proc.poll() is None:
            time.sleep(10)
            passou = (time.monotonic() - inicio) / 60
            if passou > a.partida and log.stat().st_size <= tamanho_antes:
                motivo = f"travou na partida: nenhum evento em {a.partida:g} min"
            elif passou > a.limite:
                motivo = f"passou do limite de {a.limite:g} min"
            if motivo:
                encerrar(proc)
                break
        rc = proc.wait()
    return rc, motivo


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cli", choices=["grok", "agy", "opencode", "qwen", "claude-qwen"], required=True)
    p.add_argument("--modelo", help="grok: id de `grok models` (padrão composer-2.5); opencode: provedor/modelo de `opencode models` (padrão opencode-go/deepseek-v4.1-flash); agy: id de `agy models` (obrigatório); qwen e claude-qwen: modelo do Token Plan (padrão " + QWEN_PADRAO + ")")
    p.add_argument("--dir", required=True, help="pasta de trabalho do agente")
    p.add_argument("--tarefa", help="arquivo .md com a tarefa (obrigatório, exceto com --continuar)")
    p.add_argument("--log", required=True, help="arquivo .jsonl de saída")
    p.add_argument("--modo", choices=["leitura", "escrita"], default="leitura")
    p.add_argument("--sandbox", action="store_true", help="agy: restringe o terminal (bom quando a tarefa não precisa de comandos)")
    p.add_argument("--esforco", choices=["low", "medium", "high", "xhigh", "max"], help="agy e claude-qwen: --effort; grok: --reasoning-effort")
    p.add_argument("--titulo", help="opencode: título da sessão")
    p.add_argument("--continuar", help="id da sessão para retomar (agy: conversation_id; opencode: sessionID; grok, qwen e claude-qwen: session_id)")
    p.add_argument("--mensagem", help="mensagem de correção ao retomar")
    p.add_argument("--imprimir", action="store_true")
    p.add_argument("--sem-canal", action="store_true", help="não abre conversa no canal nem passa CANAL_COMO/CANAL_CONVERSA")
    p.add_argument("--canal-como", help="identidade do agente no canal (padrão: <cli>-<rótulo da tarefa>)")
    p.add_argument("--canal-conversa", help="conversa do canal a usar (padrão: abre uma nova em nome desta sessão)")
    p.add_argument("--partida", type=float, default=5, help="minutos sem NENHUM evento no log até considerar travado na partida (padrão 5)")
    p.add_argument("--limite", type=float, default=60, help="minutos no total até encerrar o agente (padrão 60)")
    a = p.parse_args()

    if not a.modelo and a.cli == "agy":
        sys.exit("--modelo é obrigatório para o agy (veja `agy models`)")
    preparar_canal(a)
    cmd = montar(a)
    if a.imprimir:
        print(subprocess.list2cmdline(cmd))
        return
    log = Path(a.log)
    log.parent.mkdir(parents=True, exist_ok=True)
    modo_abertura = "a" if a.continuar else "w"
    tamanho_antes = log.stat().st_size if (a.continuar and log.exists()) else 0
    env = ambiente_do_cli(a, os.environ.copy())
    registro = None
    if a.canal:
        env["CANAL_COMO"] = a.canal["como"]
        env["CANAL_CONVERSA"] = a.canal["conversa"]
        from sessao_id import registrar_agente

        registro = registrar_agente(Path(a.dir).resolve(), a.canal["como"], a.canal["conversa"])
        print(f"[delegar] canal: agente `{a.canal['como']}` na conversa `{a.canal['conversa']}`. Vigie com: "
              f"python {AQUI.parent / 'canal' / 'canal.py'} vigiar --como {a.canal['orquestrador']} --conversa {a.canal['conversa']}", flush=True)
    inicio = time.monotonic()
    try:
        rc, motivo = rodar(a, cmd, log, modo_abertura, tamanho_antes, inicio, env)
    finally:
        if registro:
            registro.unlink(missing_ok=True)
    if motivo:
        print(f"[delegar] {a.cli} ENCERRADO ({motivo}); log em {log}. Dispare de novo ou troque de CLI.", flush=True)
        rc = 3
    else:
        print(f"[delegar] {a.cli} terminou com código {rc}; log em {log}", flush=True)
    registrar(a, rc, motivo, time.monotonic() - inicio, log)
    subprocess.run([sys.executable, str(AQUI / "resumo.py"), str(log), "--curto"])
    sys.exit(rc)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
