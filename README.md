# claude-skills

Skills para o Claude Code (e outros agentes compatíveis com o formato de skills).

| Skill | Para quê |
|---|---|
| real-browser | O agente usa o seu Chrome de verdade |
| vetorizar-logo | Logo em PNG para SVG fiel |
| manual-de-marca | Identidade visual completa, PDF, peças, Word e ZIP |
| motion-de-logo | Animações do logo feitas por vários modelos |
| video-demo-narrado | Vídeo narrado de demonstração de app |
| avatar-3d | Avatar 3D a partir de imagem: rig, gestos, boca que fala, acessórios e página |
| delegar-cli | Delega código, revisão, ideias e pesquisa ao grok (Composer 2.5), ao agy (Gemini), ao opencode (DeepSeek) e ao Qwen (Qwen Code e claude-qwen), gastando poucos tokens do Claude |
| escrita-profissional | Escreve e revisa textos em português com linguagem profissional, sem cara de texto de IA, no registro de cada setor |

## real-browser

O agente usa o **seu Chrome de verdade**, visível e com perfil próprio: você faz o login à mão (senha, 2FA) e ele navega, lê, preenche e clica, conferindo um print a cada passo. Serve para painéis sem API (Meta for Developers, consoles de nuvem, áreas administrativas), formulários e fóruns.

- Windows (inclusive chamado do WSL), macOS e Linux.
- Instala sozinho o que falta: `puppeteer-core` numa pasta própria (`~/.real-browser`) e, se não houver Chrome, Edge nem Chromium, o Chrome for Testing oficial do Google. Único requisito: Node.js.
- Nunca digita senha, pede confirmação antes de ações públicas ou irreversíveis e não tenta esconder a automação.

### Instalar

```bash
npx skills add victortassinari/claude-skills@real-browser -g
```

Ou copie a pasta `real-browser/` para `~/.claude/skills/` (Windows: `%USERPROFILE%\.claude\skills\`) e reinicie o Claude Code.

### Usar

Peça ao agente algo como "abre o painel da Meta e configura o app pra mim". Ele chama `real-browser`, abre o Chrome e pede que você faça o login. Os comandos estão no `SKILL.md`.

### Atualizar

```bash
npx skills update
```

## Marca: vetorizar-logo, manual-de-marca e motion-de-logo

Três skills que funcionam em sequência (ou sozinhas) para montar a identidade visual de uma marca a partir de quase nada: um PNG do logo e o site.

- **vetorizar-logo**: reconstrói em SVG um logo que só existe em PNG, encaixando os glifos reais da fonte (escala, posição de cada letra, espessura do traço) e verificando pixel a pixel. Gera variantes de cor, curvas cúbicas lisas e `logo-data.js` com cada letra separada para animação. Script: `scripts/vetorizar.py` (Python).
- **manual-de-marca**: manual em HTML interativo e PDF A4 com sumário, cores, tipografia, construção do logo, área de proteção, usos incorretos, grafismos, fundos para reunião, LinkedIn, slides, assinaturas de e-mail, folder, papel timbrado em Word (.docx e .dotx com fontes embutidas), crachá, pacote ZIP organizado e publicação como site fechado para robôs.
- **motion-de-logo**: várias propostas de animação do logo (vídeo, web, loading, splash, transições, lower thirds) feitas em paralelo por modelos diferentes (subagentes Claude, Codex, Gemini via agy, Grok, opencode), com galeria que se atualiza sozinha, validação por quadros e revisão de qualidade.

Requisitos principais: Python 3 com `numpy scipy pillow matplotlib fonttools skia-python skia-pathops playwright pymupdf`, e Node.js (`docx`) para o Word. O papel timbrado em Word usa o Microsoft Word no Windows para embutir as fontes.

## avatar-3d

Avatar ou personagem 3D a partir de uma imagem: geração e esqueleto (Tripo), movimentos, boca que fala com coarticulação em português, troca de acessórios (Blender) e página em three.js, com o ciclo de renderizar, olhar e comparar. Precisa de Blender e Node.js; Tripo e ElevenLabs são opcionais.

## video-demo-narrado

Vídeo de demonstração narrado de um app web, como código: tela gravada por roteiro (Playwright, desktop e celular), voz por IA (ElevenLabs), legendas e trilha, montado no Remotion. Inclui versões verticais para redes e soluções para render travado, celular borrado e narração fora de sincronia. Precisa de Node.js e de uma chave da ElevenLabs.

## delegar-cli

O Claude passa trabalho (inclusive escrever código) a agentes de outros CLIs, que rodam sem tela em segundo plano: **grok** (Grok Build, com o **Composer 2.5** como padrão), **agy** (Antigravity, Gemini Neon como padrão, e outros) **opencode** (DeepSeek V4.1 Flash pelo OpenCode Go como padrão, e outros), e, no Token Plan da Alibaba Cloud Model Studio, **qwen** (Qwen Code) e **claude-qwen** (o Claude Code apontado para o Model Studio), os dois com Qwen 3.8 Flash como padrão. Serve para implementar código, revisar um diff, gerar ideias com modelos diferentes, pesquisar e escrever documentação e testes.

- **Economia de tokens:** o agente lê e tenta por conta dele. O Claude escreve a tarefa num arquivo, acompanha por um resumo de poucas linhas (`scripts/resumo.py`, que entende o log dos três CLIs) e confere só o resultado.
- **Controle:** `scripts/delegar.py` monta o comando certo de cada CLI, grava o log em JSON e retoma a mesma sessão para corrigir o rumo (`--continuar`).
- **Modelos de tarefa** por tipo (código, revisão, ideias, pesquisa, texto, testes) em `references/modelos-de-tarefa.md`, com escopo, proibições e formato de resposta.
- **Canal de mensagens** (`canal/`): os agentes mandam andamento, fazem perguntas e recebem correções enquanto rodam.
- **Cotas, placar e atualização:** `scripts/cotas.py` (quanto resta de cada plano), `scripts/placar.py` (acerto, tempo e tokens por modelo) e `scripts/atualizar.py` (confere e instala versão nova dos CLIs).
- **Conferência obrigatória:** diff contra um commit de partida, alvo intocado nas revisões, cada achado checado no código.

Requisitos: Python 3 e pelo menos um dos CLIs instalado e logado (`grok`, `agy`, `opencode`, `qwen`, ou o `claude` com a chave do Token Plan em `QWEN_TOKEN_PLAN_KEY` ou `~/.claude/qwen-token-plan.key`).

## escrita-profissional

Para apresentação, proposta, relatório, site, e-mail, roteiro e texto de interface em português do Brasil. Serve a qualquer setor: a skill traz o registro que cada público espera (governo, jurídico, saúde, finanças, tecnologia, indústria, varejo, educação, terceiro setor, RH).

- **Trava dos fatos:** reescrever não muda número, prazo, condição nem grau de certeza.
- **Sinais de texto artificial** em português, com exemplos de antes e depois, em `references/sinais.md`.
- **Conferidor** (`scripts/conferir.py`): lê `.md`, `.txt`, `.html`, `.docx` e `.pptx`, aponta os trechos suspeitos e, com `--original`, avisa se algum número, data ou link mudou. Só precisa de Python 3.10 ou mais novo.

## Instalar qualquer uma

```bash
npx skills add victortassinari/claude-skills@<nome-da-skill> -g
```

Ou copie a pasta da skill para `~/.claude/skills/` (Windows: `%USERPROFILE%\.claude\skills\`) e reinicie o Claude Code.
