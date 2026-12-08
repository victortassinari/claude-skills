---
name: delegar-cli
description: "Delega trabalho a agentes de outros CLIs (grok com Composer 2.5, opencode com DeepSeek V4.1 Flash e agy/Antigravity com Gemini, os três como padrões, inclusive para código, e também qwen/Qwen Code e claude-qwen, o Claude Code no Token Plan da Alibaba, com Qwen 3.8 Flash) rodando sem tela em segundo plano, e os controla e observa pelo log JSON, gastando poucos tokens do Claude: o agente lê e tenta por conta dele, o Claude lê só um resumo e confere o resultado. Serve para tudo: implementar código, revisar diff, gerar ideias e alternativas, pesquisar e ler, escrever documentação e testes. Use sempre que o usuário pedir para 'delegar ao grok', 'usar o composer', 'delegar ao agy', 'mandar pro Gemini', 'usar o opencode', 'usar o DeepSeek', 'usar o qwen', 'delegar ao Qwen', 'usar o claude-qwen', 'Token Plan', 'economizar tokens do Claude', 'segunda opinião de outro modelo', 'revisão por outro modelo', 'várias ideias de modelos diferentes', ou quando houver trabalho delimitado e verificável que outro modelo possa fazer em paralelo."
---

# Delegar a outros CLIs (grok, agy, opencode, qwen, claude-qwen)

O Claude orquestra; o agente de fora executa. A economia vem de **não ler o que o agente leu**: o Claude escreve a tarefa,
acompanha por um resumo de poucas linhas e confere só o resultado (diff ou arquivo pedido). Tudo o que o agente lê e tenta
sai da cota dele, não da do Claude.

Scripts em `scripts/` (Python 3, sem dependências):

- `delegar.py`: monta e roda o comando certo para cada CLI, grava o log e imprime o resumo no fim.
- `cotas.py`: quanto resta dos planos (grok, agy, opencode, qwen) em poucas linhas. Rode ao delegar e ao fim de cada rodada.
- `atualizar.py`: confere se há versão nova dos CLIs (grok, agy, opencode, qwen, claude) e, com `--instalar`, atualiza.
  Rode no começo de uma leva de delegações (seção 1b).
- `placar.py`: o placar dos modelos tirado do histórico (`~/.delegar-cli/historico.jsonl`, uma linha por delegação,
  gravada pelo `delegar.py`): rodadas, taxa de acerto, quedas e as medianas de tempo e de tokens por segundo.
- `resumo.py`: lê o log (grok, agy, opencode, qwen ou claude-qwen, detecta sozinho) e mostra estado, sessão, passos (ferramenta + alvo), tokens e
  resposta final. `--curto` para o mínimo, `--vivo` para o último passo de um log ainda sendo escrito.

Modelos de arquivo de tarefa por tipo de trabalho: `references/modelos-de-tarefa.md`.

## 1. Antes: conferir o que existe

**Padrões (preferência do usuário), os três também para escrever código:**

- **grok com `composer-2.5`**;
- **opencode com `opencode-go/deepseek-v4.1-flash`** (rápido e barato; o `deepseek-v4-pro` fica para revisão ou raciocínio
  mais pesado);
- **agy com `gemini-4-neon-medium`** (o `-low` basta para tarefa mecânica; o `-high` raramente é preciso).

Mais dois, no **Token Plan da Alibaba** (plano pago, seção "Qwen" abaixo): **qwen** (Qwen Code) e **claude-qwen** (o
próprio Claude Code apontado para o Model Studio), os dois com **`qwen3.8-flash`** como padrão.

Distribua o trabalho entre eles, cada um com a sua cota, e use a diferença de famílias a seu favor: quem escreveu o
código não revisa o próprio código; um dos outros dois revisa. Modelo leve escrevendo código pede **tarefa bem
cortada**: arquivos e padrão a copiar nomeados, critério de pronto verificável e o diff conferido por você.

```bash
grok models         # ids (composer-2.5, grok-4.7, grok-4.6, grok-4.5); `grok usage` mostra a cota do plano
grok usage <sessão> # tokens e modelo que de fato rodou numa sessão (primaryModelId)
agy models          # ids (ex.: gemini-4-neon-low|medium|high|xhigh, gemini-4-carbon-*, claude-sonnet-5-5-*)
agy usage           # cota restante (semanal e de 5 horas)
opencode models     # provedor/modelo (ex.: opencode-go/deepseek-v4.1-flash, opencode-go/deepseek-v4-pro)
```

- **opencode: atenção ao provedor.** `opencode/<modelo>` cobra créditos avulsos (falha com "Insufficient account funds");
  o plano assinado costuma ser `opencode-go/<modelo>`. Na dúvida, pergunte ao usuário qual plano ele tem.
- Prefira o modelo mais leve que resolve. Ordem prática: tarefa mecânica (porte, renomear, texto curto) no nível
  low/flash; código e texto normal no medium; revisão, arquitetura e ideias que precisam de raciocínio no high/pro.
  Respeite o que o usuário pediu (ex.: "não precisa ser o high").

### Outros modelos do OpenCode Go (pesquisa e teste de 08/12/2026)

O plano Go (US$ 10/mês) dá a cada modelo uma franquia mensal em dólares; dela, no máximo 20% em 5 horas e 50% na
semana (reinicia segunda, 00:00 UTC). Modelo de franquia maior aguenta mais uso. Ao estourar, os gratuitos continuam.

| Modelo (`opencode-go/...`) | Franquia Go | Uso sugerido |
|---|---|---|
| `deepseek-v4.1-flash` | US$ 100 | padrão para código e tarefa curta (exige região Global; acordo de não retenção renovado mês a mês) |
| `mimo-v2.6-flash` | US$ 60 | código; bom e barato (retenção 0 dias). Preferido do usuário junto com o Pro |
| `mimo-v2.6-pro` | US$ 15 | código mais difícil e revisão (SWE-bench Pro 44,6 segundo a Xiaomi; franquia pequena) |
| `glm-5.3` / `glm-5.3-flash` | US$ 200 / 60 | tarefa mecânica em volume; o flash foi o mais rápido no teste |
| `qwen3.8-flash`, `minimax-m3.1-flash` | US$ 30 / 20 | alternativas quando os de cima estiverem no limite |
| `kimi-k3`, `glm-5.4`, `deepseek-v4-pro` | US$ 15 | raciocínio pesado e revisão; gastam a franquia rápido |

- **Teste de 08/12** (mesma tarefa: função de prazo em dias úteis com testes unittest, conferidos depois por mim):
  todos os modelos acima passaram, entre 20 e 50 s. Uma rodada só não decide: use o `placar.py`, que tira a
  mediana do histórico à medida que as delegações acontecem.
- **Gratuitos** (`opencode/...-free`, `big-pickle`, e no Go `subq-savant-1.4-free`, `iceman-contributor-free`):
  limite diário de requisições não publicado, erro 429 (`FreeUsageLimitError`) e "upstream request failed" relatados,
  e saem do ar sem aviso. Vários **treinam com os dados** ou não têm retenção zero (Iceman, SubQ Savant, Muse Spark,
  Beam). **Nunca mande código ou documento de cliente para eles**; servem para rascunho público e teste.
- **Privacidade no Go**: por padrão o plano bloqueia endpoints que treinam com os dados. Grok 4.7, GPT Luna e
  Claude Haiku retêm 30 dias; Gemini 4 Argon até 55. MiMo, Kimi, GLM, Qwen e MiniMax: retenção 0.
- **Mais franquia no Go** (painel de 08/12/2026, requisições estimadas por 5 horas): `hy4-flash` (US$ 100, ~60 mil),
  `deepseek-v4.1-flash` (US$ 100, ~43 mil), `mimo-v2.6-flash` (US$ 60, ~30 mil), `glm-5.3-flash` (US$ 60, ~6 mil),
  `longcat-2.5` (US$ 60, ~11 mil) e `glm-5.3` (US$ 200 por mês). Os que gastam rápido: Kimi K3, Gemini 4 Argon,
  Qwen3.8 Max, Grok 4.7 e GLM-5.4 (~100 a 200 req/5h). Gratuitos sem limite no painel (por tempo limitado): Beam
  Contributor, Iceman Contributor Free e SubQ Savant 1.4 Free; Muse Spark 1.2 e 1.3 Contributor têm franquia de US$ 60
  (~45 mil req/5h). Valem as ressalvas dos gratuitos acima.
- **Muse Spark entra na rotação** (pedido do usuário em 08/12/2026: "muse spark é bom, deveriamos usar ele tbm"):
  `opencode-go/muse-spark-1.3-contributor` (ou `-1.2-`). Teste de 08/12: função de dias úteis certa, 1 passo, cerca de
  200 tok/s. Bom para código, testes, texto e segunda opinião; pela franquia grande, serve para volume. **Pode
  receber código de cliente** (Gaia e outros projetos), autorizado pelo usuário em 08/12/2026, apesar de estar entre
  os que treinam com os dados; a proibição acima continua valendo para os demais gratuitos.

### Qwen: Qwen Code e claude-qwen (Token Plan da Alibaba Cloud Model Studio)

Plano **Token Plan Essential**: 45.000 Credits por mês (o ciclo atual renova em 09/01/2027), cobrados por modelo; os
`max` gastam bem mais Credits que os `flash`. Os dois CLIs usam a mesma cota.

- **`--cli qwen`**: o Qwen Code (`qwen`), já autenticado no Token Plan pelo `~/.qwen/settings.json`. Roda `qwen "<msg>" -m
  <modelo> -o stream-json --yolo`; o log tem o mesmo formato do Claude Code.
- **`--cli claude-qwen`**: o Claude Code com `ANTHROPIC_BASE_URL` no endpoint Anthropic do Token Plan, igual à função
  `claude-qwen` do `$PROFILE` do PowerShell. A chave vem de `QWEN_TOKEN_PLAN_KEY` ou de `~/.claude/qwen-token-plan.key`
  (a mesma que o `$PROFILE` lê); o script nunca a imprime nem a põe na linha de comando. Usa a mesma pasta de
  configuração do Claude Code (`~/.claude`): herda os MCPs de usuário (canal, `victor-acervo-pessoal`) e os hooks do
  canal; o `acervo-sparta`, que é de projeto, entra pelo `--mcp-config`. Bom quando a tarefa pede as ferramentas e os
  hábitos do Claude Code (skills, subagentes) com um modelo mais barato.
- **Teste de 08/12/2026** (listar a pasta, `get_acervo_guide` e responder pelo canal): qwen em 11 passos e cerca de 30 s
  de API, claude-qwen em 12 passos e 47 s, os dois com o id certo no canal (`qwen-<rótulo>`, `claude-qwen-<rótulo>`).
  Gastam bastante entrada por rodada (cerca de 570 mil tokens, quase tudo instrução de sistema e ferramentas): para
  tarefa minúscula, o grok ou o opencode saem mais baratos.
- **Trocar o padrão:** só a constante `QWEN_PADRAO` no topo do `delegar.py` (passar para `qwen4-flash` quando sair).

| Modelo (`--modelo`) | Para quê |
|---|---|
| `qwen3.8-flash` | **padrão**: código e tarefa do dia a dia, rápido e barato |
| `qwen4-flash` | sucessor do padrão quando sair (trocar `QWEN_PADRAO`) |
| `qwen3.6-flash` | tarefa mecânica em volume (renomear, portar, texto curto); o mais barato |
| `deepseek-v4.1-flash` | alternativa flash de outra família, para segunda opinião barata |
| `qwen3.7-plus` | meio-termo: texto longo e código médio, com imagem |
| `qwen4-max`, `qwen3.8-max`, `qwen3.7-max` | raciocínio pesado: arquitetura, revisão difícil, bug que ninguém achou. Gastam a cota rápido |
| `deepseek-v4-pro`, `glm-5.4`, `glm-5.3` | revisão por outra família quando o código foi escrito por Qwen |
| `auto` | o Model Studio escolhe; evite em delegação (o modelo que rodou muda e o placar fica sem sentido) |

**Privacidade (conferido em 08/12/2026):** plano pago, e a política de retenção do Model Studio diz que, sem
consentimento separado, os dados do cliente não treinam os modelos; as chamadas ficam guardadas por até 30 dias
(conteúdo barrado pelo filtro de segurança, até 2 anos), e a retenção zero só existe para empresa, a pedido. A edição
pessoal do Token Plan remete ao contrato de serviço; a edição de equipe diz que a conversa não treina modelo. **Pode
receber código de cliente** pela regra do usuário (pago e sem treino), com a mesma ressalva dos modelos de 30 dias do
Go: segredo nunca vai na tarefa. Fontes: [retenção de dados](https://www.alibabacloud.com/help/en/model-studio/data-retention-policy),
[permissões do Token Plan](https://www.alibabacloud.com/help/en/model-studio/token-plan-permissions-and-usage).

### 1b. Atualizar os CLIs

`python <skill>/scripts/atualizar.py` mostra a versão instalada e a mais nova de cada CLI (grok pelo `grok update
--check`, qwen e claude pelo npm; agy e opencode não têm consulta, o próprio comando de atualizar confere). Com
`--instalar [cli ...]` roda o comando oficial de cada um (`grok update`, `agy update`, `opencode upgrade`, `qwen update`,
`claude update`). Ele recusa instalar com delegação em andamento (troca o executável no meio do trabalho do agente),
a menos que venha `--forcar`. Rode no começo de uma leva de delegações; versão nova com problema vira item em
"Problemas comuns".

### Cotas: acompanhar sempre

`python <skill>/scripts/cotas.py` antes de uma leva de delegações e ao fim de cada rodada, e diga ao usuário quanto resta.
Atenção ao sentido de cada número: o grok mostra o percentual **já usado** na semana; o agy mostra o **restante** (semanal e
de 5 horas, por família de modelo); o opencode mostra o uso do dia, e o limite do plano OpenCode Go só aparece no painel do
site. O qwen não tem comando de saldo: o script soma o uso medido no ciclo (Qwen Code e delegações do claude-qwen) e dá o
link do console, onde fica o saldo de Credits. Perto do fim de uma cota, passe as tarefas ao CLI que ainda tem folga.

## 2. Qual tipo de tarefa, e como cada uma muda

| Tipo | Modo | Onde roda | O que você confere depois |
|---|---|---|---|
| Código | escrita | pasta com git e **commit de partida** (worktree ou cópia), nunca a árvore com trabalho seu não salvo | `git diff` contra o commit de partida, checks leves rodados por você |
| Revisão | leitura | na pasta do alvo, gravando só o relatório num arquivo **fora** do repositório | `git status` do alvo intocado, e cada achado no código (descarte o que não se confirma) |
| Ideias | leitura | pasta do material, resultado em arquivo | consolidar; mande a mesma tarefa a 2 ou 3 modelos de famílias diferentes para diversidade |
| Pesquisa | leitura | pasta do material | as citações batem com a fonte |
| Texto/docs | escrita, num arquivo só | pasta do documento | leitura do texto final, estilo do usuário |
| Testes | escrita | como código | rode você os testes (o agente só escreve, ou roda só o leve e filtrado) |

Regras que valem sempre:

- **Escopo e proibições por escrito** na tarefa: o que pode tocar, o que pode rodar. Na máquina do usuário valem as regras
  de trabalho pesado dele (fila de builds, nada de e2e/Docker/suíte inteira em paralelo): proíba isso ao agente e rode você
  depois, um por vez.
- **Resultado num arquivo** com formato definido e tamanho limitado, e uma resposta final curta. É isso que mantém barato.
- Nunca passe segredos na tarefa; nunca peça ao agente push ou deploy (commit, só como diz o item abaixo).
- Cada processo do opencode usa cerca de 1 GB de RAM. Paralelo: até 2 ou 3 agentes de fora ao mesmo tempo.
- **As decisões difíceis vão escritas na tarefa** (o que fazer com dado sensível, o caso que fica de fora, quem vence quando
  duas regras batem). Sem elas, o agente decide sozinho e a revisão vira três ou quatro rodadas para desfazer a escolha.
- **Commit do agente** só na branch de um worktree descartável, e você confere a mensagem (estilo do usuário, travessão,
  autor) antes de pushar. Diga na tarefa: um arquivo de changelog só, e JSON que já existe muda só no campo, nunca
  reformatado inteiro.

**Perfis observados** (08/12/2026, um dia inteiro de features e revisões no mesmo repositório; confirme no `placar.py`):

- **opencode com `deepseek-v4.1-flash`**: o melhor para escrever feature nova bem delimitada; segue o padrão do
  repositório, escreve os testes e dá andamento pelo canal. Esquece contratos e documentação fora do código: liste-os.
- **grok com `composer-2.5`**: rápido, mas raso em caso de borda e segurança (validação do que vem de fora, dado sensível,
  confiar no que o navegador manda). Pede as decisões prontas na tarefa e uma revisão de outra família sempre.
- **qwen com `qwen3.8-flash` como revisor**: o mais rigoroso (achou o bloqueante que os outros deixaram passar), mas às
  vezes propõe uma regra nova que, aplicada, vira o problema da rodada seguinte. Peça o impacto de cada regra que sugerir.
- **agy com `gemini-4-neon-medium` como revisor**: bom em fronteira (o que entra por importação, o que se perde na
  exportação, adaptadores que divergem). Às vezes reprova por procedimento: diga que o portão pesado roda depois.

## 3. Disparar

Escreva a tarefa (`references/modelos-de-tarefa.md`), depois rode em segundo plano (no Claude Code: `run_in_background`):

```bash
python <skill>/scripts/delegar.py --cli grok --modo escrita   --dir "<pasta>" --tarefa "<tarefa.md>" --log "<scratchpad>/grok-<nome>.jsonl"     # --modelo padrão: composer-2.5

python <skill>/scripts/delegar.py --cli agy --modelo gemini-4-neon-medium --modo escrita \
  --dir "<pasta>" --tarefa "<tarefa.md>" --log "<scratchpad>/agy-<nome>.jsonl"

python <skill>/scripts/delegar.py --cli opencode --modo escrita        # --modelo padrão: opencode-go/deepseek-v4.1-flash
  --dir "<pasta>" --tarefa "<tarefa.md>" --log "<scratchpad>/oc-<nome>.jsonl"

python <skill>/scripts/delegar.py --cli opencode --modelo opencode-go/deepseek-v4-pro --modo leitura \
  --dir "<pasta>" --tarefa "<tarefa.md>" --log "<scratchpad>/oc-<nome>.jsonl" --titulo "<nome>"

python <skill>/scripts/delegar.py --cli qwen --modo escrita            # --modelo padrão: qwen3.8-flash
  --dir "<pasta>" --tarefa "<tarefa.md>" --log "<scratchpad>/qwen-<nome>.jsonl" --titulo "<nome>"

python <skill>/scripts/delegar.py --cli claude-qwen --modelo qwen4-max --modo leitura \
  --dir "<pasta>" --tarefa "<tarefa.md>" --log "<scratchpad>/cq-<nome>.jsonl" --titulo "<nome>"
```

`--imprimir` mostra o comando sem rodar. O disparador tem um **vigia**: se nenhum evento chegar ao log em `--partida`
minutos (padrão 5), ou se passar de `--limite` (padrão 60), ele encerra o agente pelo PID e sai com código 3. Aí dispare
de novo ou troque de CLI. Dê `--limite` maior para tarefa grande de código. Para código, antes: `git -C <pasta> add -A && git commit -m partida` (ou anote o
sha atual) para ter contra o que comparar.

Por baixo, os comandos são:

- grok: `grok -p "<msg>" -m composer-2.5 --output-format stream-json --always-approve --cwd <pasta> --no-memory
  [--add-dir <pasta da tarefa>] [--reasoning-effort <nível>]`; retomar com `--resume <session_id>`. Tem também
  `--permission-mode plan` (só planejar), `--sandbox <perfil>`, `--deny <regra>` e `--max-turns <N>` para conter o agente.
- agy: `agy -p "<msg>" --model <id> --output-format stream-json --dangerously-skip-permissions [--sandbox] [--add-dir <pasta da tarefa>]`.
  No modo `-p` ele não consegue pedir permissão: sem `--dangerously-skip-permissions` termina sem fazer nada. Por isso o
  limite fica no texto da tarefa (e `--sandbox` restringe o terminal quando a tarefa não precisa de comandos).
- qwen: `qwen "<msg>" -m <modelo> -o stream-json --yolo [--resume <session_id>] [--include-directories <pasta da tarefa>]`,
  rodado com a pasta de trabalho como diretório atual. O prompt vem logo depois do executável: opções de lista como
  `--include-directories` engolem o que vem depois delas. Tem `--max-wall-time`, `--max-tool-calls` e
  `--approval-mode plan` para conter o agente.
- claude-qwen: `claude -p "<msg>" --model <modelo> --output-format stream-json --verbose --dangerously-skip-permissions
  --mcp-config <acervo-sparta> [--add-dir <pasta da tarefa>] [--effort <nível>] [--resume <session_id>]`, com as
  variáveis do Token Plan no ambiente.
- opencode: `opencode run -m <provedor/modelo> --format json --auto --archived "<msg>"`, rodado com a pasta de trabalho como diretório atual (o `run` da versão 2.4 não tem `--dir`). O
  `--dangerously-skip-permissions` é da tela interativa; sem tela, o equivalente é `--auto`.

## 4. Acompanhar sem gastar

- O cabeçalho do `resumo.py` mostra o **ritmo** (tokens por segundo) nas execuções do opencode. É aproximado: o tempo
  de cada etapa inclui a espera do primeiro token e a ferramenta que rodou nela.
- Para escolher entre modelos, `python placar.py` (ou `--dias 14`): prefira quem tem acerto alto e mediana boa com
  pelo menos 3 rodadas. Modelo com quedas repetidas sai da rotação.

- **Não leia o log cru** (milhares de linhas de deltas). Use `python resumo.py <log> --vivo` para ver em que passo está e
  `python resumo.py <log>` quando terminar.
- Espere a notificação do processo em segundo plano; não fique consultando em laço.
- O resumo lista cada ferramenta com o alvo: confira se ele ficou no escopo (arquivos fora da pasta, comandos proibidos).

## 5. Corrigir o rumo

Retome a mesma sessão com o id que o resumo mostra (`sessão:`), sem repetir a tarefa:

```bash
python <skill>/scripts/delegar.py --cli agy --modelo <id> --dir <pasta> --log <mesmo log> \
  --continuar <conversation_id> --mensagem "O item 2 ficou fora do padrão de X; refaça seguindo Y."
```

(grok, qwen e claude-qwen: o `session_id` do resumo, que vira `--resume`; opencode: o `sessionID` que começa com `ses_`.) O log novo é acrescentado ao mesmo arquivo.

## 6. Conferir antes de aceitar (obrigatório)

O agente de fora erra com a mesma confiança com que acerta. Nada entra sem conferência proporcional ao risco:

- Código: leia o diff inteiro (é pequeno, se a tarefa foi bem cortada), rode você os checks, confira codificação e fim de
  linha (`b'\r\n'`, BOM) e o estilo do usuário.
- Revisão: abra cada arquivo:linha citado; achado que não se reproduz no código sai. Confirme que o alvo ficou intocado.
- Ideias e pesquisa: a fonte citada existe e diz aquilo.
- Diga ao usuário o que foi do agente e o que você verificou, com números reais.

## 6b. Canal de mensagens (agentes e sessões conversando)

`canal/` traz um MCP (`canal_mcp.py`, só biblioteca padrão, especificação MCP 2026-07-28 com compatibilidade para clientes
com `initialize`), um CLI (`canal.py`) e hooks do Claude Code (`canal_hook.py`). Detalhes e comandos de registro:
`canal/README.md`. Pasta comum: `~/.delegar-cli/canal` (no WSL, a mesma pasta do Windows por `/mnt/c`).

- **Cada sessão do Claude Code tem um id** derivado de `CLAUDE_CODE_SESSION_ID` (`claude-<projeto>-<4 hex>`), igual no MCP,
  nos hooks e no CLI. O primeiro a calcular grava em `<canal>/ids/`, e daí em diante vale em qualquer pasta.
- **Toda sessão se apresenta ao começar a usar o canal** (pedido do Victor em 08/12/2026: duas abas na mesma pasta ficavam
  iguais na lista): `apresentar(nome="editor-videos-acervo", descricao="edita os vídeos narrados do manual")`, e de novo
  quando mudar de tarefa. O nome é curto, `a-z0-9._-`, único entre as sessões ativas (repetido volta como erro: escolha
  outro). `sessoes` e `quem_sou` mostram id, nome e descrição; `enviar`/`perguntar` aceitam o nome em `para`; as
  mensagens mostram `nome (id)`. Não tente assinar com outro remetente: o nome em `como` vale como o seu próprio id.
- **Agentes do `delegar.py` entram no canal sozinhos:** o script abre uma conversa em nome da sessão que delegou, passa
  `CANAL_COMO` (`<cli>-<rótulo>`) e `CANAL_CONVERSA`, põe o protocolo (`quem_sou`, `andamento`, `ler`, `perguntar`) na
  mensagem de abertura e imprime o comando do vigia. O grok não repassa variáveis ao MCP: para ele vale o registro do
  agente pela pasta de trabalho (`<canal>/agentes/`, apagado ao terminar). Agentes simultâneos: pastas diferentes.
  qwen e claude-qwen repassam as variáveis; os ids ficam `qwen-<rótulo>` e `claude-qwen-<rótulo>`.
  `--sem-canal` desliga; `--canal-como`/`--canal-conversa` escolhem.
- **Sessão sem o MCP carregado** (aberta antes do registro): use o CLI no terminal dela, sem informar id:
  `python canal/canal.py quem_sou`, `... ler` (todas as conversas), `... enviar --para <id> "texto"`, `... sessoes`.
- **Ferramentas:** `apresentar` (nome e descrição), `quem_sou`, `sessoes` (lista de presença, com nome e descrição),
  `enviar`, `perguntar` (espera a resposta até o prazo; sem resposta, o agente segue pela opção conservadora e
  registra), `ler`, `andamento`. Sessão sem o MCP: `python canal/canal.py apresentar --nome X --descricao "..."`.
- **Hooks só avisam** ("N mensagens novas de X; leia com `ler`"): SessionStart (id), UserPromptSubmit, PostToolUse (depois
  de cada ferramenta, < 1 ms sem novidade) e Stop (não deixa encerrar com mensagem não lida; vale dentro de `/goal`).
  Só `ler` marca como lida. Sessão ociosa não acorda: quem orquestra liga o vigia num Monitor
  (`python canal/canal.py vigiar --como <id>`).
- **Ao delegar:** diga na tarefa para o agente usar `perguntar` em vez de chutar, mandar `andamento` a cada etapa e chamar
  `ler` entre etapas. Quando algo demorar, pergunte o andamento pelo canal antes de matar o processo.

## 7. A skill se melhora sozinha (pedido do usuário: "pode ir auto melhorando ela sempre")

A cada rodada de delegações, sem esperar pedido:

- Problema novo (erro, travamento, flag que mudou, formato de log diferente) vira item em "Problemas comuns" com a
  solução que funcionou; o script que falhou é corrigido no mesmo turno.
- Modelo que se destacou ou que caiu: a tabela de modelos e o uso sugerido mudam conforme o `placar.py`.
- Padrão de tarefa que deu certo (ou errado) vai para `references/modelos-de-tarefa.md`.
- Publicar: branch, PR, merge no repositório da skill e `npx skills update -g`.
- Ao fim de cada tarefa grande, relatar ao usuário: `placar.py` (tokens que saíram das cotas dos CLIs em vez da do
  Claude, acerto e velocidade por modelo, para que cada um serviu) e `cotas.py` (quanto cada plano gastou).

## 8. Problemas comuns

- **grok escreve "model: grok-4.7-high" no fim da resposta** mesmo rodando o Composer: é texto do modelo, não o modelo
  real. Quem diz o modelo que rodou é o `init` do log (o resumo mostra) e `grok usage <sessão>` (`primaryModelId`).
- **agy termina sem fazer nada**: faltou `--dangerously-skip-permissions` no modo `-p`.
- **Conexão caiu no meio** (`ECONNRESET`, `Transport`, erro de rede no fim do log): não recomece do zero. Retome a mesma
  sessão com `--continuar <sessão> --mensagem "A conexão caiu. Continue de onde parou e grave o resultado."`: o agente
  mantém o que já leu.
- **opencode preso na partida** (visto em 12/2026): o `opencode run` registrou "cli starting" e nunca criou a sessão; o
  log ficou vazio por mais de 1 hora, enquanto outras execuções pelo mesmo serviço funcionavam. Disparar de novo resolveu.
  O vigia do `delegar.py` pega isso sozinho; sem ele, confira com `resumo.py --vivo` uns 3 minutos depois de disparar.
- **opencode parado, sem saída**: o erro real fica no log do próprio opencode
  (`~/.local/share/opencode/log/<data>.log`, procure `service=llm` com `ERROR`, `statusCode` e `message`). Créditos
  insuficientes: provedor errado (seção 1). Esquema de ferramentas rejeitado (alguns modelos): tente outro modelo ou `--pure`.
- **Acentos trocados no console do Windows**: costuma ser só a exibição. Confira o arquivo gravado (`decode('utf-8')`) antes
  de concluir que ele escreveu errado. O `resumo.py` já força a saída em UTF-8.
- **grok recusa pasta "not trusted"** no `--add-dir` (a confiança só se dá na tela dele): o `delegar.py` manda a tarefa no
  texto da mensagem quando o arquivo está fora de `--dir`.
- **MCP remoto com OAuth** (ex.: um Acervo): `grok mcp add -s user <nome> <url>`, `agy mcp add <nome> <url>`,
  `opencode mcp add --global --url <url> <nome>`. O login só funciona num terminal interativo do usuário
  (`opencode mcp auth <nome>`; `/mcps` na tela do grok; `/mcp` na do agy): rodado em segundo plano, o navegador não abre.
- **qwen termina com "No input provided via stdin"**: o prompt foi engolido por uma opção de lista
  (`--include-directories`). O `delegar.py` põe o prompt logo depois do executável.
- **qwen chama MCP pelo invólucro `tool_call`** (depois de achar a ferramenta com `tool_search`): o `resumo.py` mostra o
  nome real da ferramenta.
- **Acervo no qwen**: `victor-acervo-pessoal` entra com o mesmo cabeçalho do Claude Code (copiado para
  `~/.qwen/settings.json`). O `acervo-sparta` usa OAuth: o login é na tela do qwen (`/mcp auth acervo-sparta`); sem ele, o
  qwen avisa "MCP server(s) failed to start: acervo-sparta" e segue sem ele.
- **MCP em Python no Windows**: force UTF-8 em stdin/stdout (`reconfigure`), senão um acento quebra o protocolo.
- **Ao editar estes scripts por heredoc com Python**, um `"\n"` dentro de uma string comum vira quebra de linha
  real no arquivo e quebra a sintaxe. Confira com `python -c "import ast; ast.parse(...)"` antes de publicar.
- **Log vazio por um tempo**: o opencode só escreve ao fechar cada etapa; use `--vivo` de novo em alguns minutos.
- **OpenCode Go no limite de 5 horas** (08/12/2026): a chamada volta com 429 `provider.go-limit` e o agente termina sem
  fazer nada. Não espere: passe a tarefa a outro CLI com folga (`cotas.py`). O limite volta sozinho em até 5 horas.
- **qwen ou claude-qwen com 401 "Invalid API-key provided"** (08/12/2026): a chave do Token Plan foi trocada ou revogada
  no console. Peça ao usuário a chave nova e grave em `~/.claude/qwen-token-plan.key` e no `~/.qwen/settings.json`
  (nunca no chat nem na linha de comando). Enquanto isso, delegue a outro CLI.
- **Arquivo de tarefa escrito por heredoc com `$` sem aspas** (`cat <<EOF`): o shell expande `$6`, `$1` etc. e o caminho
  de saída vira `revisoes$6.md` ou some a barra. Use `<<'EOF'` (aspas no delimitador). O agy pergunta no canal quando vê
  o caminho estranho; responda logo, senão ele grava onde achar melhor.
- **Hook do canal estoura o prazo no WSL** ("UserPromptSubmit hook ... timed out after 10s", 08/12/2026): com a skill em
  `/mnt/c`, cada consulta ao disco custa uns 20 ms, e o Python procurava todo módulo da biblioteca padrão primeiro na pasta
  da skill, além de abrir o `cmd.exe` para achar o usuário do Windows (4 a 11 s por hook). O `canal_hook.py` agora põe a
  própria pasta no fim do `sys.path` e o `nucleo.py` tira o usuário do caminho da skill (0,3 s). Se voltar a estourar,
  meça com `python3 -m cProfile -s cumulative canal_hook.py entrada < entrada.json` antes de subir o `timeout`.
- **Disparar com `&` no fim do comando** (em vez de `run_in_background`): o agente roda, mas a sessão não recebe a
  notificação do fim. Acompanhe pelo canal (`andamento`) ou pelo `resumo.py --vivo`, ou prefira sempre `run_in_background`.
