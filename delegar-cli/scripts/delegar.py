#!/usr/bin/env python3
"""Dispara uma tarefa num agente de outro CLI (grok, agy ou opencode), sem tela, gravando o log em JSON.

Uso:
  python delegar.py --cli grok     --modelo composer-2.5              --dir <pasta> --tarefa <tarefa.md> --log <log.jsonl>
  python delegar.py --cli agy      --modelo gemini-4-neon-medium      --dir <pasta> --tarefa <tarefa.md> --log <log.jsonl>
  python delegar.py --cli opencode --modelo opencode-go/deepseek-v4.1-flash --dir <pasta> --tarefa <tarefa.md> --log <log.jsonl>
  python delegar.py ... --continuar <id-da-sessão> --mensagem "ajuste: ..."    retoma a mesma sessão com uma correção
  python delegar.py ... --imprimir                                            só mostra o comando, sem rodar

O agente recebe só a instrução de ler o arquivo de tarefa (o texto longo fica no arquivo, não na linha de comando).
--modo leitura (padrão para revisão e ideias) ou escrita: muda o texto de abertura que reforça o que ele pode tocar.
Rode em segundo plano pelo seu terminal (o processo termina quando o agente termina). Ao fim, imprime o resumo.
"""
import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent

ABERTURA = {
    "leitura": "Você está em modo SÓ LEITURA: não altere, crie nem apague arquivos, exceto o arquivo de resultado que a tarefa manda gravar.",
    "escrita": "Você pode alterar arquivos SOMENTE dentro do escopo que a tarefa define. Nada fora dele.",
}


def montar(a):
    tarefa = Path(a.tarefa).resolve() if a.tarefa else None
    if a.continuar:
        msg = a.mensagem or "Continue a tarefa."
    else:
        if not tarefa or not tarefa.exists():
            sys.exit(f"arquivo de tarefa não encontrado: {a.tarefa}")
        msg = f"{ABERTURA[a.modo]} Leia o arquivo {tarefa} inteiro e execute a tarefa descrita nele. Ao terminar, responda no formato pedido no fim do arquivo."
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
            cmd[2] = (f"{ABERTURA[a.modo]} Execute a tarefa abaixo. Arquivos fora da pasta de trabalho que ela mandar gravar "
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
PADRAO = {"grok": "composer-2.5", "opencode": "opencode-go/deepseek-v4.1-flash"}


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


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cli", choices=["grok", "agy", "opencode"], required=True)
    p.add_argument("--modelo", help="grok: id de `grok models` (padrão composer-2.5); opencode: provedor/modelo de `opencode models` (padrão opencode-go/deepseek-v4.1-flash); agy: id de `agy models` (obrigatório)")
    p.add_argument("--dir", required=True, help="pasta de trabalho do agente")
    p.add_argument("--tarefa", help="arquivo .md com a tarefa (obrigatório, exceto com --continuar)")
    p.add_argument("--log", required=True, help="arquivo .jsonl de saída")
    p.add_argument("--modo", choices=["leitura", "escrita"], default="leitura")
    p.add_argument("--sandbox", action="store_true", help="agy: restringe o terminal (bom quando a tarefa não precisa de comandos)")
    p.add_argument("--esforco", choices=["low", "medium", "high", "xhigh", "max"], help="agy: --effort; grok: --reasoning-effort")
    p.add_argument("--titulo", help="opencode: título da sessão")
    p.add_argument("--continuar", help="id da sessão para retomar (agy: conversation_id; opencode: sessionID)")
    p.add_argument("--mensagem", help="mensagem de correção ao retomar")
    p.add_argument("--imprimir", action="store_true")
    p.add_argument("--partida", type=float, default=5, help="minutos sem NENHUM evento no log até considerar travado na partida (padrão 5)")
    p.add_argument("--limite", type=float, default=60, help="minutos no total até encerrar o agente (padrão 60)")
    a = p.parse_args()

    if not a.modelo and a.cli == "agy":
        sys.exit("--modelo é obrigatório para o agy (veja `agy models`)")
    cmd = montar(a)
    if a.imprimir:
        print(subprocess.list2cmdline(cmd))
        return
    log = Path(a.log)
    log.parent.mkdir(parents=True, exist_ok=True)
    modo_abertura = "a" if a.continuar else "w"
    tamanho_antes = log.stat().st_size if (a.continuar and log.exists()) else 0
    inicio = time.monotonic()
    motivo = ""
    with open(log, modo_abertura, encoding="utf-8") as saida:
        proc = subprocess.Popen(cmd, cwd=a.dir, stdout=saida, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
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
