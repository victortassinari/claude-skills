# Método de modelagem e animação de uma boca falante

Astra, 13 de dezembro de 2026. Caso de referência: homem cartoon barbado, malha triangulada e texturizada, rig J_Bip, exportação GLB do Blender e animação no Three.js. A técnica usa uma abertura real na pele, um interior articulado e poses completas misturadas pelo relógio da fala.

## A ordem em que fizemos

1. **Medir em repouso.** Importamos `public/avatar-v2.glb` no Blender 5.2.3 em segundo plano (`blender -b`). O GLB trazia a animação `walk`. Colocamos a armature em `REST` para trabalhar no mesmo espaço da malha de referência. No Blender, +X aponta para a frente, +Y para o lado e +Z para cima. No GLB usado pelo Three.js, +Y é para cima. Conferimos a linha escura entre os lábios na textura, o perfil da superfície e a conectividade das bordas no script de diagnóstico.
2. **Construir antes de animar.** Subdividimos a região local, cortamos a pele, identificamos as duas bordas e montamos as paredes internas, arcadas e língua. Lemos o diagnóstico da topologia antes de confiar na aparência: o corte anterior listava 42 entradas de um lado, 50 do outro e cinco candidatos a canto. O novo produziu 57 posições correspondentes por lado, com exatamente duas pontas compartilhadas.
3. **Renderizar e olhar.** A folha do protótipo já mostrava triângulos claros, dentes separados demais e uma língua difícil de ver. Com o novo modelo, renderizamos o repouso e cada forma isolada com peso 1, luz de estúdio em Workbench e textura visível. Usamos câmera ortográfica de escala 0,086, centrada em torno de (0,078; −0,002; 0,832), com ângulos de 0 e 0,72 radianos, a 360 × 360 por quadro. Comparamos boca, bigode, barba e silhueta do queixo entre colunas.
4. **Corrigir o defeito observado e renderizar outra vez.** O olhar de frente detectou dentes atravessando a pele no O/U. O de três quartos mostrou profundidade, exposição da língua e quão forte ficava a dobra perto dos cantos. A comparação numérica do GLB revelou uma alteração de iluminação até em regiões que pareciam aceitáveis nas folhas.
5. **Reimportar e conferir uma fala.** Carregamos a versão exportada no Three.js a partir do servidor local da página. Simulamos `Audio.currentTime` a 60 Hz para os cinco alinhamentos existentes. Reimportamos o GLB no Blender, em `REST`, e olhamos 48 quadros amostrados da primeira fala: 32 próximos da boca e 16 de rosto inteiro, com linhas de frente e oblíquas (−0,47 radiano). A última folha aproximou também o escurecimento dinâmico do esmalte.

### Quantas rodadas

Houve **quatro rodadas de correção após a primeira versão da nova malha**. Contando a reconstrução inicial, foram **cinco versões visuais** da boca 3D refeita. A folha do protótipo recebido é a referência anterior. Tentativas que pararam por erro antes de renderizar fazem parte da rodada correspondente.

| Versão | O que mudou e por quê |
| --- | --- |
| Reconstrução inicial | Passamos a classificar o corte pelas arestas abertas e suas faces incidentes. Criamos anéis de cavidade, rampas de cor, dentes em arcadas e língua com sulco. Copiamos os pesos de skinning da borda. A primeira folha mostrou os cantos limpos em A/E/I, mas revelou dentes vazando pela pele em O/U, brilho cinza na cavidade e uma borda interna que ainda precisava de volume. |
| Correção 1 | Recuamos as laterais da boca ao comprimir O/U e baixamos a região lateral para cobrir os dentes. Acrescentamos rolagem no lábio, levantamos o dorso visível da língua e reduzimos o brilho da cavidade. Desligamos o brilho especular na folha para inspecionar a textura. Limitamos a exportação à cena ativa, pois a primeira incluía o cubo da cena padrão. |
| Correção 2 | Suavizamos a passagem entre o bico e a bochecha, alargamos a área de influência abaixo da boca e reduzimos a amplitude máxima do queixo. Concentramos o recuo do lábio inferior no F/V. Corrigimos a orientação das faces da arcada e acrescentamos a pose `lingual`. |
| Correção 3 | Restauramos as normais originais por canto de face. A remoção geral das normais mudava o sombreamento longe da boca. Também igualamos o avanço das duas bordas em `selada`, retirando um deslocamento adicional do lábio inferior que deixava uma marca no fechamento. |
| Correção 4 | Refinamos o raio e o contorno de O/U e passamos a dosar a rolagem do lábio pela abertura local, para evitar que a borda vire perto de um canto fechado. Na conferência de fala, o esmalte claro ainda se destacava em frestas pequenas. Adicionamos sombra de esmalte dependente da pose e renderizamos a sequência novamente. |

## Como construímos a geometria

### Linha de corte e cantos

As sete amostras da linha, em milímetros do modelo, foram (−23,67; 842,13), (−17,33; 840,33), (−10; 839,47), (−3,33; 839,20), (4,67; 839,87), (11,33; 840,53) e (19,33; 842,00), na ordem (Y, Z). Ajustamos um polinômio cúbico. Os limites do corte foram Y = −23,2 e 18,8 mm, centro −2,2 mm e meia largura 21 mm. A região de subdivisão partiu de X > 50 mm, Z entre 821 e 853 mm e 10 mm de margem lateral, com mais 4 mm de folga. Usamos cinco cortes por aresta da região.

Para fazer o corte curvo com uma operação plana, descontamos de cada ponto local o desvio entre o polinômio e Z = 840 mm. Cortamos os planos laterais primeiro e depois o plano central. Separamos apenas as arestas retornadas pelo corte entre os limites. Para classificar um lado, usamos a altura da face incidente na aresta aberta enquanto a linha ainda estava plana. As duas bordas ordenadas precisavam ter os mesmos Y e compartilhar só os vértices de ponta. Por fim, repusemos a curvatura. Essa verificação evitou repetir o erro da seleção por proximidade, que incluía vértices estranhos à abertura.

### Volume dos lábios e cavidade

A primeira volta interna coincide com a borda da pele, com os mesmos pesos de osso e o mesmo deslocamento em cada pose. É uma faixa separada de material, ajustada para não se abrir na junção. As próximas voltas se curvam para dentro e dão espessura ao lábio. Construímos um contorno único, com o lábio de cima em ordem inversa e o de baixo sem repetir as duas pontas. Assim os anéis passam pelas comissuras sem deixar um triângulo solto da pele aparecer. Na lateral, a altura interna cai com `sqrt(max(0, 1 − u²))`, em que `u` é a distância lateral dividida pela meia largura. Nas duas pontas esse fator vale zero.

| Recuo (mm) | Altura base (mm) | Posição na rampa de cor | Fração do deslocamento da borda |
| ---: | ---: | ---: | ---: |
| 0 | 0 | 0,80 | 1 |
| 0,35 | 0,08 | 0,92 | 1 |
| 0,85 | 0,27 | 0,96 | 1 |
| 1,45 | 0,74 | 0,85 | 0,99 |
| 2,3 | 1,65 | 0,31 | 0,95 |
| 4 | 5 | 0,08 | 0,77 |
| 10 | 8 | 0,01 | 0,32 |
| 18 | 7 | 0,02 | 0 |

A face inferior usa 1,45 vezes a altura base. A parede alarga lateralmente em `0,16 × recuo × u` mm. Fechamos no fundo com um leque para X = 56 mm, Y = −2,2 mm e Z = 837 mm. O rolo da borda tem amplitude base de 1,35 mm, ponderada pelo perfil lateral e por duas transições de profundidade, uma de 0 a 1,5 mm e outra de 1,5 a 4 mm. O multiplicador vertical é −0,64 no lábio superior e +1,45 no inferior. O ajuste final multiplica o rolo por uma curva suave entre 0 e 6 mm de abertura local. Os vértices internos usam os pesos da borda correspondente ou da amostra superior mais próxima em Y. A influência de mandíbula cresce nas partes internas à medida que se afastam da borda, onde a união precisa acompanhá-la exatamente.

### Dentes e língua

- **Dentes.** Fizemos duas meias arcadas por fileira, sem vãos entre dentes de uma mesma metade. Os limites a partir do centro foram 0, 4,45, 8,15, 11,55, 15 e 18 mm no alto, e 0, 3,5, 6,9, 10,3, 13,7 e 17 mm embaixo. No alto, X parte de 78,4 mm e recua `12,8 × u²` mm. O relevo das divisões usa até 0,19 mm extras de recuo e 0,18 mm de elevação. A seção usa sete pontos, vai de 0 a 5 mm em altura e recua até 1,45 mm na volta da borda. A arcada inferior fica outros 1,45 mm para trás, usa 59% da intensidade da arcada de cima e acompanha 92% do deslocamento interno de mandíbula. A de cima fica fixa em relação à cabeça.
- **Língua.** A largura total é de 27 mm, com 41 amostras transversais em cada uma de sete seções. As coordenadas centrais (X, Z), em mm, são (75; 830), (75; 834), (73,5; 836,1), (71; 836,8), (68; 836,4), (63; 834) e (59; 829). Nas laterais, o perfil recua até 6 mm e desce até 3,7 mm. O sulco gaussiano tem 0,35 mm de profundidade e largura relativa de 0,14 no expoente. Os fatores de mandíbula por seção são 0,75, 0,65, 0,44, 0,37, 0,38, 0,36 e 0,30. Na pose lingual, a parte central próxima à ponta sobe até 3,6 mm, ponderados pela posição.

### Cor e iluminação

O atlas tem 128 × 96 pixels, três faixas de 32 linhas e três cores por rampa. Cada canal interpola entre as posições 0, 0,5 e 1. O U da textura é `0,02 + 0,96 × intensidade`. Na mucosa, a intensidade de cada anel ainda cai nas comissuras por um fator de `0,24 + 0,76 × perfil`.

| Material | RGB da sombra, meio e luz | Rugosidade |
| --- | --- | ---: |
| Mucosa | (31, 9, 15), (85, 27, 29), (146, 65, 56) | 0,91 |
| Esmalte | (68, 40, 34), (179, 155, 135), (246, 235, 214) | 0,55 |
| Língua | (61, 13, 24), (142, 46, 56), (215, 101, 100) | 0,72 |

O especular da mucosa ficou em zero. Salvamos as normais originais como atributo vetorial por canto de face antes da edição. O BMesh interpola esse atributo nos cortes. Restauramos as direções normalizadas na pele e usamos a normal da geometria onde o vetor vale zero, nas faces novas. No Three.js, preservamos as rugosidades da boca e deixamos o tratamento fosco de 0,88 no material original do personagem.

A sombra dinâmica dos dentes é um ganho na cor do material. Com os pesos das poses, calculamos `luz = A + E + 0,84×I + 0,62×O + 0,33×U + 0,72×FV + 0,84×lingual`. O ganho é `0,12 + 0,88 × suave(luz / 0,82)`, com `suave(s) = s²(3 − 2s)` e `s` limitado de 0 a 1. A pose selada fica de fora. O U bloqueia mais luz que o A pela projeção e pelo estreitamento dos lábios. Na folha de sequência aproximamos o ganho multiplicando a faixa RGB do esmalte por `ganho^(1/2,2)`. O render da folha e a iluminação do site são verificações distintas.

## Como definimos as formas

Cada shape key é uma pose completa da malha. O repouso é a `Basis`, com todos os pesos em zero. A boca animada mistura pesos não negativos cuja soma é no máximo 1. O restante da mistura vem da `Basis`. A ideia é impedir que duas poses somem deslocamentos de mandíbula e barba além da abertura prevista.

| Pose | Sobe (mm) | Desce (mm) | Mandíbula (mm) | Largura (mm) | Avanço (mm) | Cantos (mm) | Raio lateral relativo |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `aberta`, A | 1,85 | 11,30 | 9,0 | −1,30 | 0,55 | −1,55 | 1 |
| `media`, E | 2,10 | 5,80 | 4,6 | 1,55 | −0,18 | 0,30 | 1 |
| `larga`, I | 1,75 | 2,60 | 2,4 | 2,85 | −0,55 | 1,15 | 1 |
| `redonda`, O | 0,25 | 10,50 | 7,5 | −5,60 | 3,60 | −0,85 | 0,72 |
| `bico`, U | −1,10 | 6,70 | 4,6 | −6,80 | 4,50 | −0,70 | 0,56 |
| `selada`, M/B/P | 0,50 | −0,50 | 0,5 | −0,95 | 0,85 | −0,25 | 1 |
| `labiodental`, F/V | 1,10 | 1,40 | 2,3 | −1,10 | 0,20 | −0,40 | 0,80 |
| `lingual`, L e apoio em T/D/N | 0,90 | 4,60 | 3,2 | 0,30 | 0,05 | −0,20 | 1 |

São amplitudes dos campos de deformação, ponderadas localmente. Com `r = abs(u)/raio`, o perfil vertical usual é `max(0, 1 − r²)^0,84`. Para O/U usamos 72% de `max(0, 1 − r²)^0,72` e 28% de uma transição suave decrescente entre 0 e 1,08, mais uma descida lateral de até 3,65 mm. O gesto F/V recua até 3,9 mm a borda inferior e perde esse recuo entre 0,5 e 6 mm abaixo da linha. A deformação labial decai até 23 mm abaixo da linha e 11 mm acima. O campo da mandíbula se espalha pelo queixo e pela barba, suavizando na direção do pescoço, e recua proporcionalmente à descida. O interior móvel usa o vetor proporcional (−0,19; 0; −1). Esse gradiente permite que a barba acompanhe o queixo sem aplicar a abertura inteira a uma faixa estreita de textura.

## Coarticulação e áudio

1. **Alinhamento.** Em `src/fonemas.js`, lemos `letras`, `inicio` e `fim` da ElevenLabs em segundos. Cada chave leva abertura, largura, o caractere e o seguinte, além do intervalo. A chave cai no meio do intervalo, com pelo menos 1 ms depois da anterior. Pontuação com áudio consome um intervalo do arquivo. Nas pausas acima de 140 ms, a curva de repouso é marcada no início +65 ms e no fim −60 ms.
2. **Mapeamento.** Os valores base (abertura, largura) de A/E/I/O/U são (0,60; 0,98), (0,36; 1,06), (0,22; 1,08), (0,42; 0,70) e (0,24; 0,52), com variantes acentuadas. Largura menor que 0,85 mistura U e O, com transição suave a partir de abertura 0,19 ao longo de 0,30. Acima de 1,01, misturamos I e E com transição iniciada em 0,20 ao longo de 0,19, e acrescentamos até 42% de A para aberturas maiores. Na faixa intermediária usamos A com peso `abertura / 0,76`, limitado de 0 a 1. Nas outras consoantes a próxima vogal influencia os lábios. L usa 86% da pose lingual e T/D/N usam 48%. Há heurísticas para `e` e `o` finais, o `u` mudo e o `m` que nasaliza em palavras como “bem” e “com”.
3. **Antecipação.** Interpolamos as chaves com a curva cúbica suave. Para o instante `t`, usamos 54% do valor em `t + 20 ms`, 23% em `t − 18 ms` e 23% em `t + 58 ms`. São 76 ms entre as pontas da janela, com centro adiantado 20 ms. Como amostramos no tempo absoluto do áudio, o cálculo do mesmo instante independe da cadência do render.
4. **Contatos.** M/B/P pedem `selada`, F/V pedem `labiodental`. Aplicamos cada contato sobre a curva de vogais e transições. Ele entra desde 77 ms antes do início, com rampa de 67 ms. A saída tem rampa de 59 ms e termina 49 ms depois do fim. O peso é o produto das rampas suaves. Isso dá peso cheio aproximadamente do início menos 10 ms ao fim menos 10 ms, inclusive para intervalos gravados de cerca de 23 ms. O `m` sem vogal seguinte pula esse contato pela heurística de nasalização.
5. **Execução.** Com áudio real o controlador lê `audio.currentTime`. O modo sem voz estima tempos: vogal tônica 170 ms, final 85 ms, demais 115 ms, M/B/P 85 ms, F/V 75 ms, outras consoantes articuladas 55 ms e espaço curto 12 ms. Cada frase encerra com uma chave neutra e o ciclo aguarda mais 350 ms depois da última chave. Ao parar, o retorno ao repouso usa `1 − exp(−27 × dt)` e zera abaixo de 0,001. A fala reaplica os mesmos pesos às quatro primitivas por nome de pose. A cabeça e o pescoço reaproveitam `boca.js` por uma visão que só visita ossos. Na versão feita aqui, a cabeça em áudio entra no modo de fala do controlador legado, enquanto a boca segue o relógio da gravação.

## O que reaproveitar em outro personagem

| Levar para outro modelo | Medir ou decidir de novo |
| --- | --- |
| Trabalhar em repouso, preservar o rig, capturar as normais da pele antes de cortar e comparar o GLB reimportado. | Eixos, escala, malha facial, convenções de pose, nomes e pesos dos ossos, UVs e acabamento do personagem. |
| Conferir correspondência das bordas e as duas comissuras, criar espessura antes do fundo e manter a primeira volta presa à borda. | Curva real da linha de encontro, frente do rosto, espaço entre nariz e boca, contorno mandibular, ponto de mordida, posição das arcadas e da língua. |
| Trabalhar com poses completas, misturas de soma limitada e contato separado da curva de vogais. | Amplitudes e áreas de influência. Começar em proporção à meia largura local da boca e ajustar em frente, três quartos e perfil. Um rig com mandíbula e visemas existentes pode oferecer controles melhores que cortar uma pele já fechada. |
| Usar o tempo real da reprodução, inspecionar pausas e contatos curtos, e renderizar os mesmos pesos que a aplicação calcula. | Alinhamento disponível, idioma, sotaque, intensidade de fala, limiares de coarticulação e material sob a iluminação de destino. |

### O que ficou pelo caminho e o que falta

O shader pintado era o ponto de partida rejeitado pelo dono. O primeiro protótipo de malha usava tiras internas desconectadas nas bordas e dentes separados em pequenas placas. Também prendia os vértices novos só ao osso de cabeça, enquanto a pele tinha pesos mistos. Trocamos essas escolhas por contorno correspondente, arcadas contínuas e pesos copiados. Descartamos a remoção global das normais e o brilho especular da cavidade. A tentativa de ler as normais do GLB original como floats soltos também ficou pelo caminho, porque o original usa compressão Meshopt. A comparação útil passou pelo GLTFLoader com decodificação.

O arredondamento extremo ainda marca uma dobra perto da comissura em close. A boca recebe alinhamento de letras e heurísticas de português, com limitações para pronúncias e sotaques. A sombra do esmalte depende da pose e aproxima o efeito da oclusão. A conferência na página ficou sem imagem e áudio reais: o ambiente bloqueou a abertura do navegador. O teste no Three.js validou carga, pesos coerentes entre primitivas, modos e encerramento com relógio simulado. O comparador de esqueleto encontrou os 55 ossos, zero ausentes e diferença máxima de 0,00000816, com `walk` presente. O diagnóstico de normais por posição arredondada, uma amostragem que pode colapsar costuras coincidentes, encontrou 9.836 posições em comum e diferença máxima de aproximadamente 0,00594 após a restauração.

## Auxiliares guardados

Execute a partir da raiz do repositório. Os scripts são registros executáveis deste avatar. Para repetir as renderizações em uma área temporária, copie `folha.py` e `seq-render.py` para ela, pois ambos gravam ao lado do próprio script.

| Script em `ferramentas/boca-metodo/` | Uso |
| --- | --- |
| `measure.py` | Diagnóstico histórico do corte inicial e dos perfis de superfície. Usa o caminho absoluto do caso original. Rode no Blender em segundo plano e use a saída para comparar a topologia. |
| `folha.py` | Render isolado de repouso e poses. Execute após `ferramentas/boca_blender.py` no mesmo processo Blender, passando outro `--python` para a cópia de `folha.py`. |
| `preview.mjs` | Simula os alinhamentos da lista atual e gera `seq.json` com oito pesos mais o ganho de esmalte. Execute com `Get-Content ferramentas/boca-metodo/preview.mjs -Raw \| node --input-type=module`, com o servidor local em 5190. A cópia consolida o nono valor da execução final e adapta o evento de fim ao controlador que reutiliza o mesmo objeto de áudio. `BOCA_SAIDA` aponta para o diretório temporário existente e, se ausente, usa `TEMP`. |
| `seq-render.py` | Reimporta o GLB e lê `seq.json` ao lado do script. Execute no Blender em segundo plano, com o diretório de trabalho na raiz do projeto. Gera `fala.png` e `rosto.png`. |
| `compare.mjs` | Usa o mesmo servidor e decodifica os GLBs com Meshopt. Execute via entrada padrão como `preview.mjs`. Compara normais por posição entre o original e a versão editada. |

## Proposta de estrutura para a skill

- **`SKILL.md`** com a finalidade e o ciclo curto. Identificar se o modelo já tem rig facial, medir em repouso, gerar protótipo, renderizar, olhar, corrigir, integrar e verificar o artefato exportado. Cada rodada registra o sintoma, a mudança e a imagem comparável.
- **`references/metodo.md`** com este caso e um esquema de configuração. Incluir seleção de cena, malha e armature, base de coordenadas locais e escala, pontos da linha dos lábios, comissuras, limites da subdivisão, perfil mandibular, paleta, poses e câmeras. A parte de fala recebe mapeamento de visemas, origem e unidade dos tempos, e idioma.
- **`scripts/medir.py` e `scripts/construir.py`** derivados do diagnóstico e de `ferramentas/boca_blender.py`. Parametrizar entradas, saídas, malha e geometria oral. A medição deve listar pesos, adjacência e amostras e ajudar a localizar a abertura antes que o construtor a faça. O construtor deve verificar correspondência da borda, gerar a malha e exportar apenas cena e rig pretendidos.
- **`scripts/folhas.py`** a partir de `folha.py` e `seq-render.py`. Aceitar GLB ou cena, câmeras configuráveis, poses isoladas e sequência de pesos com nomes. Gerar uma folha com ângulo, pose ou tempo identificados, em duas escalas quando necessário. Usar condições iguais quando o objetivo for comparar rodadas.
- **`scripts/amostrar-fala.mjs` e `scripts/comparar-glb.mjs`** derivados de `preview.mjs`, `compare.mjs` e `ferramentas/comparar-esqueleto.mjs`. Receber arquivos e adaptador de reprodução por parâmetro. Conferir os pesos por nome, as juntas e transformações de repouso, as normais e a presença de clipes esperados. Separar a captura de pesos do render para poder comparar a fala no motor de destino e em Blender.

**Critérios de aceite para a skill.** Em repouso a expressão, a silhueta e a iluminação fora da área editada batem com a referência. Em todas as poses e nas misturas representativas, as comissuras continuam fechadas, lábios têm espessura, dentes e língua ficam dentro da cavidade e barba e pescoço acompanham o queixo sem dobras abruptas. A, E, I, O e U são distinguíveis e os contatos de M/B/P e F/V aparecem nos tempos previstos. A soma dos pesos é no máximo 1 e os pesos convergem para zero nas pausas e no encerramento. O rig, os vínculos de pele e os clipes sobreviveram à reimportação, com tolerância definida para o formato e a quantização. A conferência final cobre o personagem de perto e no enquadramento normal, com uma fala real no ambiente de destino quando disponível.
