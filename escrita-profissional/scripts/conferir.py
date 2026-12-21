#!/usr/bin/env python3
"""Aponta sinais de texto artificial em português e compara os fatos de duas versões.

Uso: python conferir.py ARQUIVO [--original ARQUIVO] [--json]
Lê .md, .txt, .html, .docx e .pptx. Só a biblioteca padrão. Os sinais são candidatos: quem decide é quem revisa.
Sai com 1 quando número, data ou link do original sumiu ou apareceu; os sinais, sozinhos, não mudam o código de saída.
"""
import argparse
import html
import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path

SINAIS = [
    ("contraste de efeito", r"\bnão (?:é|são|se trata de|foi) (?:só|apenas|somente|mais)?\b[^.!?\n]{1,70}?(?:, (?:é|são|mas)\b|; (?:é|são)\b)|\bmais (?:do )?que (?:um|uma) [^.,\n]{2,40}, (?:é|são)\b"),
    ("travessão", r"\s—\s|\s–\s(?!\d)"),
    ("pergunta retórica", r"^(?:e se |o resultado|quer saber|já imaginou|sabe o que|por que isso importa)[^\n]{0,80}\?"),
    ("rodeio", r"\b(?:é (?:importante|fundamental|válido|essencial) (?:ressaltar|destacar|lembrar|notar|frisar)|vale (?:ressaltar|destacar|lembrar)|cabe (?:ressaltar|destacar)|no mundo (?:de hoje|atual|acelerado)|nos dias de hoje|em um cenário (?:cada vez|em constante))"),
    ("palavra inflada", r"\b(?:robust[oa]s?|inovador(?:a|as|es)?|revolucion\w+|disruptiv\w+|de ponta|potencializ\w+|alavanc\w+|imersiv[oa]s?|incríve(?:l|is)|inigualáve(?:l|is)|crucia(?:l|is)|sinergia|empoder\w+|desbloque(?:ar|ie) (?:o )?potencial|entregar valor|mergulh(?:ar|e) (?:em|no|na)|jornada d[eoa]|verdadeir[oa] (?:divisor|parceir)\w*)"),
    ("papel inflado", r"\b(?:desempenha|exerce|tem) (?:um )?papel (?:fundamental|crucial|essencial|central|vital)"),
    ("gerúndio pendurado", r", (?:garantindo|promovendo|proporcionando|possibilitando|permitindo|assegurando|contribuindo|reforçando|destacando|facilitando|otimizando)\b"),
    ("autoridade sem nome", r"\b(?:especialistas (?:apontam|afirmam|dizem)|estudos (?:mostram|indicam|comprovam)|pesquisas (?:mostram|indicam))\b"),
    ("sobra de conversa", r"(?:^|\n)\s*(?:claro!|com certeza!|ótima pergunta|aqui está|espero que (?:isso )?ajude|fico à disposição para aprofundar)"),
    ("fragmentos em sequência", r"(?:(?<=[.!?] )|^)(?:[A-ZÀ-Ú][\wÀ-ú]+(?: [\wÀ-ú]+)?\. ){2,}[A-ZÀ-Ú][\wÀ-ú]+(?: [\wÀ-ú]+)?\."),
    ("emoji", r"[\U0001F300-\U0001FAFF\u2600-\u27BF]"),
    ("coisa agindo como gente", r"\b(?:sistema|painel|plataforma|aplicativo|app|dados|segurança|tecnologia|ferramenta) (?:que )?(?:entende|conversa|abraça|cuida|sabe|sente|conta uma história|contam uma história|pensa|acolhe|mora)\b"),
]
FATOS = re.compile(r"https?://[^\s)>\]\"']+|\d+(?:[./,:-]\d+)*\s?%?")


def _paragrafos_ooxml(xml: str, prefixo: str) -> list[str]:
    linhas = []
    for p in re.findall(rf"<{prefixo}:p[ >].*?</{prefixo}:p>", xml, re.S):
        texto = html.unescape("".join(re.findall(rf"<{prefixo}:t(?: [^>]*)?>([^<]*)</{prefixo}:t>", p))).strip()
        if texto:
            linhas.append(texto)
    return linhas


def ler(caminho: Path) -> list[tuple[str, str]]:
    """Devolve [(lugar, texto)], uma entrada por linha ou parágrafo."""
    fim = caminho.suffix.lower()
    if fim == ".pptx":
        saida = []
        with zipfile.ZipFile(caminho) as z:
            nomes = z.namelist()
            for pasta, rotulo in (("slides/slide", "slide"), ("notesSlides/notesSlide", "nota")):
                achados = [(int(m[1]), n) for n in nomes if (m := re.fullmatch(rf"ppt/{pasta}(\d+)\.xml", n))]
                for i, nome in sorted(achados):
                    for t in _paragrafos_ooxml(z.read(nome).decode("utf-8"), "a"):
                        if not t.isdigit():  # número da página
                            saida.append((f"{rotulo} {i}", t))
        return saida
    if fim == ".docx":
        with zipfile.ZipFile(caminho) as z:
            ps = _paragrafos_ooxml(z.read("word/document.xml").decode("utf-8"), "w")
        return [(f"parágrafo {i}", t) for i, t in enumerate(ps, 1)]
    if fim not in {".md", ".txt", ".html", ".htm"}:
        raise SystemExit(f"formato não lido: {fim or 'sem extensão'}")
    texto = caminho.read_text(encoding="utf-8-sig")
    if fim in {".html", ".htm"}:
        vazio = lambda m: "\n" * m[0].count("\n")
        texto = re.sub(r"<(script|style)\b.*?</\1>", vazio, texto, flags=re.S | re.I)
        texto = html.unescape(re.sub(r"<[^>]+>", lambda m: " " + vazio(m), texto))
    return [(f"linha {i}", t.strip()) for i, t in enumerate(texto.splitlines(), 1) if t.strip()]


def sinais(linhas: list[tuple[str, str]]) -> list[dict]:
    achados = []
    for lugar, texto in linhas:
        for nome, padrao in SINAIS:
            for m in re.finditer(padrao, texto, re.I if nome != "fragmentos em sequência" else 0):
                achados.append({"lugar": lugar, "sinal": nome, "trecho": m[0].strip()[:90]})
    return achados


def fatos(linhas: list[tuple[str, str]]) -> Counter:
    return Counter(m.rstrip(".,;:").replace(" ", "") for _, t in linhas for m in FATOS.findall(t))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("arquivo", type=Path)
    p.add_argument("--original", type=Path, help="versão anterior, para comparar números, datas e links")
    p.add_argument("--json", action="store_true")
    a = p.parse_args()
    linhas = ler(a.arquivo)
    r = {"sinais": sinais(linhas), "sumiram": {}, "apareceram": {}}
    if a.original:
        antes, depois = fatos(ler(a.original)), fatos(linhas)
        r["sumiram"], r["apareceram"] = dict(antes - depois), dict(depois - antes)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        for s in r["sinais"]:
            print(f"{s['lugar']}: {s['sinal']}: {s['trecho']}")
        print(f"{len(r['sinais'])} sinais em {len(linhas)} trechos.")
        if a.original:
            for chave, rotulo in (("sumiram", "Sumiram"), ("apareceram", "Apareceram")):
                itens = ", ".join(f"{k} (x{v})" if v > 1 else k for k, v in r[chave].items())
                print(f"{rotulo}: {itens or 'nada'}")
    return 1 if r["sumiram"] or r["apareceram"] else 0


if __name__ == "__main__":
    sys.exit(main())
