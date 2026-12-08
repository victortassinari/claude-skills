# Modelos de arquivo de tarefa

Copie o modelo do tipo certo para um `.md` fora do escopo que o agente vai alterar (ou na raiz dele, quando for leitura) e
preencha. O agente lê este arquivo; a linha de comando só manda lê-lo. Quanto mais concreto o critério de pronto, menos você
precisa ler depois.

Bloco comum a todos (cole no topo):

```markdown
## Regras
- Escopo: <pasta ou arquivos>. Fora disso, nada.
- Proibido: <build pesado, testes de navegador, Docker, git push, commit, instalar pacote...>. Pode: <node --check, git diff, ...>.
- Idioma: português, com acentos. <Regras de estilo do usuário, por exemplo: sem travessão.>
- Arquivos em UTF-8 sem BOM.
- Não invente: se faltar informação, escreva "não encontrei" em vez de supor.
```

## Código

```markdown
# Tarefa: <verbo + resultado>
Pasta: <worktree ou cópia; com git e um commit de partida>
Contexto: <o que existe, o que ler primeiro (AGENTS.md, README da feature, arquivos-modelo para copiar o padrão)>
Faça:
1. <mudança concreta, arquivo a arquivo quando der>
2. ...
Decisões já tomadas: <o que fazer nos pontos difíceis: dado sensível, o que fica de fora, quem vence quando regras batem>.
Também conta como entrega: <contratos, documentação, changelog (um arquivo só), traduções que mudam junto>.
Pronto quando: <critério verificável: comando que passa, comportamento observável>.
Verifique com: <só os checks leves permitidos>.
Ao terminar, responda: lista de arquivos alterados, um resumo de cada mudança, saída dos checks, o que ficou em dúvida.
```

## Revisão (só leitura)

```markdown
# Revisão: <o quê> (SÓ LEITURA)
Alvo: <commit, branch, diff, pasta>. Como ver: <git -C ... show <sha> --stat>
Critérios: <documentos de regra a ler antes>
Procure, com evidência arquivo:linha: <lista de classes de problema relevantes>
Grave em <arquivo de resultado> (o único arquivo que pode criar): tabela com gravidade, arquivo:linha, problema, cenário
concreto que falha, correção sugerida. Só o que confirmou lendo o código.
Separe defeito (Bloqueante, Grave) de sugestão (Ajuste). Regra nova que você sugerir vem com o impacto: o que ela passa a
recusar ou mudar além do caso que a motivou. Os testes pesados (build, navegador) rodam depois, por quem orquestra: não
reprove por eles ainda não terem rodado.
Responda: quantos achados por gravidade e o caminho do arquivo.
```

## Ideias e alternativas (só leitura)

```markdown
# Ideias: <pergunta ou problema>
Contexto: <o objetivo, as restrições (prazo, custo, tecnologia, público), o que já foi tentado ou descartado e por quê>
Material para ler: <arquivos, páginas>
Gere <N> propostas diferentes entre si (não variações da mesma). Para cada uma: nome curto, como funciona, por que serve a
este caso, custo/esforço, riscos, e o primeiro passo concreto. No fim, a sua recomendação e o porquê.
Grave em <arquivo de resultado>. Responda só: os nomes das propostas e a recomendada.
```

Para diversidade de verdade, mande a MESMA tarefa a 2 ou 3 modelos de famílias diferentes (Gemini, DeepSeek, Claude via agy)
em paralelo, cada um gravando seu arquivo, e você consolida.

## Pesquisa e leitura (só leitura)

```markdown
# Pesquisa: <pergunta>
Fontes permitidas: <pastas, documentação, web se o CLI tiver>
Responda a pergunta com citação de cada afirmação (arquivo:linha ou URL). Separe o que é fato do que é inferência.
Grave em <arquivo de resultado>, no máximo <N> linhas. Responda: a resposta em até 5 linhas.
```

## Texto e documentação

```markdown
# Texto: <documento>
Público: <quem lê e o que precisa saber>
Fonte da verdade: <código, decisões, prints> (nada além disso)
Modelo de estilo: <arquivo existente para imitar tom e estrutura>
Escreva em <arquivo>. Tamanho: <limite>. Responda: o sumário das seções.
```

## Testes (escrever, não rodar o pesado)

```markdown
# Testes: <o que cobrir>
Código alvo: <arquivos>. Padrão a copiar: <teste existente parecido>
Casos obrigatórios: <lista, incluindo recusas e bordas>
Pode rodar: <o teste filtrado e leve, se a máquina permitir>; proibido: <suíte inteira, e2e, Docker>.
Responda: casos escritos, quais rodaram e o resultado real.
```
