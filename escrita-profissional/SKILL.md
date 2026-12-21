---
name: escrita-profissional
description: Escreve e revisa textos em português do Brasil com linguagem profissional, sem cara de texto de IA, no registro certo para cada setor (governo, jurídico, saúde, finanças, tecnologia, indústria, varejo, educação, terceiro setor). Use ao criar ou revisar apresentação, pitch, proposta, relatório, site, e-mail, roteiro de vídeo, texto de interface ou post, e sempre que alguém disser "está com cara de IA", "muito artificial", "deixa mais profissional", "humaniza esse texto", "melhora a escrita" ou "tira o tom de propaganda".
---

# Escrita profissional

Texto profissional informa quem lê e some. Quando a pessoa repara na frase, e não no que ela diz, a frase falhou. O
objetivo é escrever bem para um leitor concreto; enganar detector de IA não é objetivo, e nada aqui garante isso.

## 1. Antes de escrever

Responda em silêncio, pelo contexto, e só pergunte se a resposta mudar o texto:

- **Quem lê e o que decide com isso?** Um diretor que aprova verba e uma técnica que opera a tela pedem textos diferentes.
- **Qual o setor e o registro?** Veja `references/registros.md` e use as palavras que o leitor usa no trabalho.
- **Qual a peça?** Slide, proposta, e-mail e tela têm tamanhos e hábitos próprios (mesmo arquivo).
- **Há texto aprovado da mesma pessoa ou empresa?** Ele vale mais que qualquer regra daqui: copie o ritmo e o vocabulário,
  nunca os fatos.

## 2. Trava dos fatos

Vale acima de todo o resto. Reescrever nunca muda:

- número, data, nome, fonte, citação, preço, prazo;
- condição, limite, exceção e obrigação ("pode" não vira "deve"; "previsto" não vira "disponível");
- grau de certeza e a conclusão do autor.

Citação literal fica como está, com a pontuação dela. Faltou um dado que daria concretude? Peça, ou deixe geral. Não
invente exemplo, cliente, percentual nem benefício. Texto que promete mais do que o material sustenta é apontado a quem
pediu, em vez de suavizado sem aviso.

## 3. Como escrever

1. **Comece pelo que importa ao leitor.** Conclusão ou ação primeiro, contexto depois.
2. **Título nomeia o assunto** ("Gestão de contratos", "Resultados do trimestre") ou, em relatório executivo, traz a
   conclusão com o dado ("Inadimplência caiu de 4,1% para 3,2%"). Escolha um dos dois padrões e siga até o fim.
3. **Sujeito claro e verbo concreto.** "A equipe aprova o pedido em até dois dias", e não "a aprovação é realizada de forma
   ágil". A voz passiva serve quando o agente é irrelevante ou desconhecido.
4. **Troque adjetivo por fato.** "Seguro" vira "exige senha e código no celular". Sem o fato, corte o adjetivo.
5. **Um termo para cada coisa.** Se é "pedido" no começo, é "pedido" no fim. Sinônimo por elegância confunde.
6. **Tamanho natural.** Misture frases curtas e médias porque o conteúdo pede, sem metrônomo. Duas razões são duas; não
   complete a terceira para soar bem.
7. **Corte o que o leitor já sabe,** a frase que anuncia a próxima e o fecho que repete o começo.

## 4. O que denuncia texto artificial

Um sinal isolado não prova nada; o problema é o acúmulo. Lista completa, com exemplos, em `references/sinais.md`. Os que
mais aparecem em português:

- contraste de efeito: "não é só X, é Y", "a máquina aponta, a pessoa decide";
- frase de efeito no título ou no fim do parágrafo: "Porque cada minuto conta.";
- metáfora e personificação: "a segurança mora no detalhe", "o painel conversa com a equipe";
- rótulo criativo onde cabia o nome da coisa: "LGPD no desenho" em vez de "Conformidade com a LGPD";
- trio automático: "simples, rápido e seguro";
- palavra inflada: robusto, inovador, revolucionário, jornada, potencializar, transformar, essencial;
- travessão como aparte, pergunta retórica, emoji e negrito de enfeite;
- gerúndio pendurado: "garantindo mais eficiência", "promovendo a integração".

## 5. Revisar

1. Rode o conferidor. Ele aponta candidatos, com a linha; quem decide é você.

   ```bash
   python scripts/conferir.py texto.md
   python scripts/conferir.py novo.pptx --original antigo.pptx   # avisa também número, data ou link que mudou
   ```

   Lê `.md`, `.txt`, `.html`, `.docx` e `.pptx` (com as notas do apresentador), só com a biblioteca padrão do Python.
2. Leia em voz alta, no lugar do leitor. Alguém dessa área diria isso numa reunião? Se não, reescreva a frase inteira em vez
   de trocar uma palavra.
3. Compare com o original, linha a linha, pela trava dos fatos.
4. Não troque um vício por outro: tirar todos os conectivos deixa o texto telegráfico, e encurtar tudo cria a frase dramática.
5. Em peça visual, olhe o resultado renderizado: texto novo muda quebra de linha.

**Segunda opinião.** Peça importante ganha com um revisor de outra família de modelo. Mande o texto, o público e as seções 2 a 4
desta skill, e peça uma tabela "texto atual, proposta, motivo" só com o que deve mudar. Aceite caso a caso: revisor também
erra fato e também tem vícios. Confira se o conteúdo pode sair para aquele serviço.

## 6. Entregar

Entregue o texto pronto, sem comentário sobre o processo dentro dele. Fora dele, em poucas linhas, diga o que ficou
pendente de dado e qualquer afirmação que o autor precise confirmar. Se a pessoa corrigir uma frase, procure o mesmo
padrão no texto inteiro e corrija todos.

## Fontes

Método próprio, escrito a partir de uso real e da leitura de
[blader/humanizer](https://github.com/blader/humanizer) (MIT), [hardikpandya/stop-slop](https://github.com/hardikpandya/stop-slop)
(MIT), [fabricioctelles/humanizar](https://www.skills.sh/fabricioctelles/skills/humanizar) e do guia
[Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing), da Wikipédia.
