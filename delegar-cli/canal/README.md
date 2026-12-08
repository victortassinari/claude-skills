# Canal de mensagens (delegar-cli)

Canal em arquivos JSONL para o orquestrador (Claude Code) conversar com agentes delegados (grok, agy, opencode, qwen, claude-qwen) enquanto rodam sem tela. Só biblioteca padrão do Python 3.10+.

## Sessões do Claude Code conversando

Registre o MCP **uma vez** no Claude Code (Windows e WSL), apontando para o **mesmo** arquivo `canal_mcp.py`:

```bash
# Windows (caminho nativo)
claude mcp add -s user canal -- python C:\Users\...\claude-skills\delegar-cli\canal\canal_mcp.py

# WSL (mesmo arquivo via /mnt/c)
claude mcp add -s user canal -- python /mnt/c/Users/.../claude-skills/delegar-cli/canal/canal_mcp.py
```

Cada aba que sobe o MCP ganha id **estável** via `sessao_id.id_da_sessao`: usa `CLAUDE_CODE_SESSION_ID` (o mesmo do hook), senão `CLAUDE_PID`, senão sorteio. Formato: `claude-<pasta>-<4 hex>`. Não precisa `CANAL_COMO` nas sessões Claude. Agentes do `delegar.py` continuam com `CANAL_COMO` na variável.

Ferramentas úteis entre sessões:

| Ferramenta   | Uso |
|-------------|-----|
| `apresentar` | dá a esta aba um nome curto e uma descrição de uma linha (faça ao começar) |
| `quem_sou`  | id, nome e descrição desta aba e comando de `vigiar` para o Monitor |
| `sessoes`   | quem está ativo agora, com id, nome e descrição (presença renovada a cada 20 s) |
| `enviar`    | sem `conversa`, manda dm para outra sessão; `para` aceita o id ou o nome |
| `perguntar` | com `para` = id ou nome de outra sessão, espera resposta dela |

### Toda sessão se apresenta ao começar

O id (`claude-acervo-58a9`) nasce sozinho da pasta e não diz quem é quem: duas abas na mesma pasta ficam iguais na
lista. Por isso, **ao começar a usar o canal, cada sessão chama `apresentar`** com um nome curto e uma linha sobre o
que está fazendo (e chama de novo quando mudar de tarefa):

```text
apresentar(nome="editor-videos-acervo", descricao="edita os vídeos narrados do manual da Be Active")
```

Depois disso:

- `sessoes` mostra `claude-acervo-58a9  editor-videos-acervo  edita os vídeos narrados...  acervo ...`; quem não se
  apresentou aparece como `(sem nome)` e continua funcionando como antes.
- As outras mandam mensagem pelo nome: `enviar(para="editor-videos-acervo", texto="...")`. O canal troca o nome pelo
  id, que é quem tem a caixa de entrada; a conversa direta continua sendo `dm--<id>--<id>`.
- Mensagens recebidas mostram o remetente como `editor-videos-acervo (claude-acervo-58a9)` (campo `de_nome` em `ler`).
- Passar o nome em `como` vale como o id da sessão: não cria outra identidade nem outra caixa.

Regras do nome: de 2 a 40 caracteres entre `a-z`, `0-9`, ponto, hífen e sublinhado, começando por letra ou número
(maiúsculas viram minúsculas e espaços viram hífen). É único entre as sessões **ativas**: nome em uso por outra aba
ativa, igual ao id de outra aba ativa, `todos` ou `orquestrador` volta como erro explicativo, e nada é gravado. O nome
de uma sessão que fechou fica livre. A descrição é uma linha de até 200 caracteres. Erro ao gravar também volta como
erro, com o caminho do arquivo.

Gravação: `apresentacoes/<id>.json` no canal (fora da presença, que o MCP reescreve a cada 20 s). Como o id da sessão é
estável, o nome sobrevive a reabrir o MCP. `canal.py limpar --dias N` apaga apresentações de sessões inativas há N dias.
Pelo CLI: `python canal.py apresentar --nome editor-videos-acervo --descricao "edita os vídeos"`.

Lista de presença: `presenca/<id>.json` no canal. Entrada sem atividade há 90 s some da listagem; `canal.py limpar` apaga presenças expiradas também.

**Vigia no Monitor:** em cada aba que deve receber mensagens ao vivo, rode:

```bash
python canal.py vigiar --como <id desta aba>
```

(`quem_sou` imprime o id e a linha exata.) O `vigiar` também registra presença.

**Limite:** sessão ociosa (sem goal, sem ferramenta, sem usuário) não acorda sozinha; para isso, use o vigia num Monitor.

## Identidade e isolamento (agentes delegados)

Para gerar id manualmente (scripts):

```bash
python canal.py eu --projeto gaia
# imprime algo como: claude-gaia-7bb8
```

Agentes grok/agy/opencode usam `CANAL_COMO` (ex.: `grok-merge-R`) no ambiente do MCP.

Abrir conversa (dono = orquestrador):

```bash
python canal.py abrir --como claude-gaia-7bb8 --projeto gaia --titulo "merge feature X"
```

O nome impresso fica `claude-gaia-7bb8--merge-feature-x`. Outra aba nunca colide, porque o dono tem sufixo aleatório.

Pasta de dados: `CANAL_DIR` ou `~/.delegar-cli/canal`. No WSL, sem `CANAL_DIR`, tenta `/mnt/c/Users/<usuário Windows>/.delegar-cli/canal` para compartilhar com o Windows.

## CLI (orquestrador)

```bash
# monitor contínuo (uma linha por mensagem nova para este id)
python canal.py vigiar --como claude-gaia-7bb8

# dar nome e descrição a esta sessão (único entre as ativas)
python canal.py apresentar --nome editor-videos-acervo --descricao "edita os vídeos do manual"

# enviar ordem ou resposta (--para aceita id ou nome)
python canal.py enviar --conversa NOME --de claude-gaia-7bb8 --para grok-merge-R --tipo ordem "refaça o teste"

# responder pergunta
python canal.py enviar --conversa NOME --de claude-gaia-7bb8 --para grok-merge-R --tipo resposta --responde-a 3 "pode seguir assim"

# listar só suas conversas
python canal.py conversas --como claude-gaia-7bb8

# sessões ativas (presença)
python canal.py sessoes

# arquivar conversas sem atividade há N dias (e presenças expiradas)
python canal.py limpar --dias 30
```

`vigiar` mostra mensagens endereçadas ao seu id e broadcast `todos` apenas nas conversas em que você é dono. Com `ler --todas`, qualquer participante lê mensagens `para=todos`.

## Hooks do Claude Code

Cada envio grava uma marca em `caixas/<id>` para a sessão acordar nos hooks sem varrer todas as conversas quando não há novidade.

No `settings.json` do usuário (trecho; ajuste `<caminho>`):

**Windows:**

```json
{
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python \"C:\\Users\\...\\claude-skills\\delegar-cli\\canal\\canal_hook.py\" inicio"
          }
        ]
      }
    ],
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python \"C:\\Users\\...\\claude-skills\\delegar-cli\\canal\\canal_hook.py\" entrada"
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "*",
        "hooks": [
          {
            "type": "command",
            "command": "python \"C:\\Users\\...\\claude-skills\\delegar-cli\\canal\\canal_hook.py\" ferramenta"
          }
        ]
      }
    ],
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python \"C:\\Users\\...\\claude-skills\\delegar-cli\\canal\\canal_hook.py\" parada"
          }
        ]
      }
    ]
  }
}
```

**WSL:**

```json
{
  "hooks": {
    "SessionStart": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 /mnt/c/Users/.../claude-skills/delegar-cli/canal/canal_hook.py inicio"
          }
        ]
      }
    ],
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 /mnt/c/Users/.../claude-skills/delegar-cli/canal/canal_hook.py entrada"
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "*",
        "hooks": [
          {
            "type": "command",
            "command": "python3 /mnt/c/Users/.../claude-skills/delegar-cli/canal/canal_hook.py ferramenta"
          }
        ]
      }
    ],
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 /mnt/c/Users/.../claude-skills/delegar-cli/canal/canal_hook.py parada"
          }
        ]
      }
    ]
  }
}
```

`inicio` imprime só JSON com o id no `additionalContext` e lembra a sessão de se apresentar (ou mostra o nome que ela
já tem). `entrada` e `ferramenta` **só avisam** que há mensagem nova (contagem, remetentes e conversas), sem texto e sem marcar como lida; o modelo lê o conteúdo com a ferramenta `ler` do MCP. Cada mensagem é avisada uma vez até ser lida (`caixas/<id>.avisado`). A marca `caixas/<id>` some quando `ler` deixa a caixa sem pendência. `parada` bloqueia o encerramento enquanto houver não lida (até cinco vezes seguidas na mesma sessão), com o mesmo aviso.

Sessão ociosa (sem goal, sem ferramenta, sem usuário) não passa por esses hooks: use `vigiar` num Monitor para não perder mensagens.

## Registrar o MCP no agente

Substitua `<caminho>` pelo diretório deste repositório, pasta `delegar-cli/canal`.

### Claude Code

```bash
claude mcp add -s user canal -- python <caminho>/canal_mcp.py
```

Nas abas Claude o id vem do `CLAUDE_CODE_SESSION_ID` (não precisa `-e`). Para agente delegado com conversa fixa, use variáveis no registro quando o CLI suportar (confira `claude mcp add --help`).

### grok, agy, opencode e qwen (registro único, sem id fixo)

```bash
grok mcp add -s user canal python -- <caminho>/canal_mcp.py
agy mcp add canal python <caminho>/canal_mcp.py
opencode mcp add --global canal -- python <caminho>/canal_mcp.py
qwen mcp add -s user --trust canal python <caminho>/canal_mcp.py
```

O **claude-qwen** é o próprio Claude Code (mesma pasta `~/.claude`, só com as variáveis do Token Plan): usa o registro
`claude mcp add -s user canal ...` e os quatro hooks acima, sem nada a mais. Se um dia ele ganhar um
`CLAUDE_CONFIG_DIR` próprio, registre o MCP e os hooks lá também.

O id e a conversa de cada agente vêm do `delegar.py`: `CANAL_COMO`/`CANAL_CONVERSA` no ambiente (agy e opencode
repassam ao MCP; qwen e claude-qwen também) e o registro por pasta em `<canal>/agentes/` (o grok não repassa variáveis; o MCP dele inicia na pasta
de trabalho do agente e acha a identidade por ali). O opencode segue a especificação 2026-07-28 à risca e recusa
`tools/list` sem `ttlMs` e `cacheScope`.

### Sem variáveis no MCP

Passe identidade na linha de comando:

```bash
python <caminho>/canal_mcp.py --como grok-merge-R --conversa claude-gaia-7bb8--merge-feature-x
```