---
name: delegar-cli
description: "Delega trabalho a agentes de outros CLIs (grok com Composer 2.5, opencode com DeepSeek V4.1 Flash e agy/Antigravity com Gemini, os três como padrões, inclusive para código) rodando sem tela em segundo plano, e os controla e observa pelo log JSON, gastando poucos tokens do Claude: o agente lê e tenta por conta dele, o Claude lê só um resumo e confere o resultado. Serve para tudo: implementar código, revisar diff, gerar ideias e alternativas, pesquisar e ler, escrever documentação e testes. Use sempre que o usuário pedir para 'delegar ao grok', 'usar o composer', 'delegar ao agy', 'mandar pro Gemini', 'usar o opencode', 'usar o DeepSeek', 'economizar tokens do Claude', 'segunda opinião de outro modelo', 'revisão por outro modelo', 'várias ideias de modelos diferentes', ou quando houver trabalho delimitado e verificável que outro modelo possa fazer em paralelo."
---

# Delegar a outros CLIs (grok, agy, opencode)

O Claude orquestra; o agente de fora executa. A economia vem de **não ler o que o agente leu**: o Claude escreve a tarefa,
acompanha por um resumo de poucas linhas e confere só o resultado (diff ou arquivo pedido). Tudo o que o agente lê e tenta
sai da cota dele, não da do Claude.

Scripts em `scripts/` (Python 3, sem dependências):

- `delegar.py`: monta e roda o comando certo para cada CLI, grava o log e imprime o resumo no fim.
- `cotas.py`: quanto resta dos planos (grok, agy, opencode) em poucas linhas. Rode ao delegar e ao fim de cada rodada.
- `placar.py`: o placar dos modelos tirado do histórico (`~/.delegar-cli/historico.jsonl`, uma linha por delegação,
  gravada pelo `delegar.py`): rodadas, taxa de acerto, quedas e as medianas de tempo e de tokens por segundo.
- `resumo.py`: lê o log (grok, agy ou opencode, detecta sozinho) e mostra estado, sessão, passos (ferramenta + alvo), tokens e
  resposta final. `--curto` para o mínimo, `--vivo` para o último passo de um log ainda sendo escrito.

Modelos de arquivo de tarefa por tipo de trabalho: `references/modelos-de-tarefa.md`.

## 1. Antes: conferir o que existe

**Padrões (preferência do usuário), os três também para escrever código:**

- **grok com `composer-2.5`**;
- **opencode com `opencode-go/deepseek-v4.1-flash`** (rápido e barato; o `deepseek-v4-pro` fica para revisão ou raciocínio
  mais pesado);
- **agy com `gemini-4-neon-medium`** (o `-low` basta para tarefa mecânica; o `-high` raramente é preciso).

Distribua o trabalho entre os três, cada um com a sua cota, e use a diferença de famílias a seu favor: quem escreveu o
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

### Cotas: acompanhar sempre

`python <skill>/scripts/cotas.py` antes de uma leva de delegações e ao fim de cada rodada, e diga ao usuário quanto resta.
Atenção ao sentido de cada número: o grok mostra o percentual **já usado** na semana; o agy mostra o **restante** (semanal e
de 5 horas, por família de modelo); o opencode mostra o uso do dia, e o limite do plano OpenCode Go só aparece no painel do
site. Perto do fim de uma cota, passe as tarefas ao CLI que ainda tem folga.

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
- Nunca passe segredos na tarefa; nunca peça ao agente commit, push ou deploy.
- Cada processo do opencode usa cerca de 1 GB de RAM. Paralelo: até 2 ou 3 agentes de fora ao mesmo tempo.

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

(grok: o `session_id` do resumo, que vira `--resume`; opencode: o `sessionID` que começa com `ses_`.) O log novo é acrescentado ao mesmo arquivo.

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
- **Agentes do `delegar.py` entram no canal sozinhos:** o script abre uma conversa em nome da sessão que delegou, passa
  `CANAL_COMO` (`<cli>-<rótulo>`) e `CANAL_CONVERSA`, põe o protocolo (`quem_sou`, `andamento`, `ler`, `perguntar`) na
  mensagem de abertura e imprime o comando do vigia. O grok não repassa variáveis ao MCP: para ele vale o registro do
  agente pela pasta de trabalho (`<canal>/agentes/`, apagado ao terminar). Agentes simultâneos: pastas diferentes.
  `--sem-canal` desliga; `--canal-como`/`--canal-conversa` escolhem.
- **Sessão sem o MCP carregado** (aberta antes do registro): use o CLI no terminal dela, sem informar id:
  `python canal/canal.py quem_sou`, `... ler` (todas as conversas), `... enviar --para <id> "texto"`, `... sessoes`.
- **Ferramentas:** `quem_sou`, `sessoes` (lista de presença), `enviar`, `perguntar` (espera a resposta até o prazo; sem
  resposta, o agente segue pela opção conservadora e registra), `ler`, `andamento`.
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
- **MCP em Python no Windows**: force UTF-8 em stdin/stdout (`reconfigure`), senão um acento quebra o protocolo.
- **Ao editar estes scripts por heredoc com Python**, um `"\n"` dentro de uma string comum vira quebra de linha
  real no arquivo e quebra a sintaxe. Confira com `python -c "import ast; ast.parse(...)"` antes de publicar.
- **Log vazio por um tempo**: o opencode só escreve ao fechar cada etapa; use `--vivo` de novo em alguns minutos.
