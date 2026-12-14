# Lições do primeiro avatar

## Geração e esqueleto (Tripo)

- Imagem para 3D a partir do personagem em T-pose. Confira a pose antes: braço colado no corpo gera malha grudada.
- Rig **VRM** (ossos `J_Bip_*`) ficou melhor que Mixamo e permite reaproveitar animações entre avatares.
- Animações prontas da Tripo nem sempre servem: aplauso em que as mãos não se tocavam, pulo estranho. Gere por código.
- A Tripo não entrega lábios separados, expressões nem sincronia de fala (zero morph targets).

## Postura e movimento (foi onde mais houve reclamação)

- **Parado:** braços soltos perto do corpo, cotovelo levemente dobrado, polegar afastado da calça, sem abrir o cotovelo.
  Confira de frente e de 3/4; é o estado que a pessoa mais vê.
- **Aceno:** o braço precisa subir de verdade, com o movimento no antebraço.
- **Pulo:** braços abrem um pouco para o lado e sobem pouco. Muito à frente fica de zumbi.
- **Conversa:** gestos discretos durante a fala; sem gesto nenhum a fala parece gravação.
- Cotovelo é dobradiça: não torça o antebraço, e divida a torção do punho com ele.
- Andar no chão: meça a velocidade do pé de apoio do clipe e mova o corpo nela, para o pé não escorregar.
- Nunca aprovar movimento só pelo código: folha de quadros, e olhar.
- Tecido e pele foscos: o mapa de rugosidade gerado deixa a roupa com cara de plástico.

## Página

- Entrada em cena: entrar andando, virar, acenar e falar. Qualquer clique interrompe o roteiro.
- Som só toca depois de um gesto: ofereça um botão de entrada.
- Cenário: delegue a outro modelo com a interface fixada (função, obstáculos, área livre) e compare antes e depois.

## Erros que custaram tempo

| Erro | Causa | Como evitar |
|---|---|---|
| Corte 9 mm fora dos lábios | GLB importa com a animação aplicada | medir em repouso |
| Marcas nos cantos da boca | vértices do corte não voltaram à curva | guardar o desvio como atributo do vértice |
| Cabeça virando para trás ao falar | dois giros no mesmo osso, um só desfeito | acumular por osso e desfazer antes do mixer |
| Aceno que não levantava | `slerpQuaternions` sobrescrevendo a origem | origem em quaternion novo |
| Capturas enganosas | o laço de render mudava a câmera | posicionar, desenhar e capturar na mesma chamada |
| Metal e vidro foscos | a página aplicava rugosidade a tudo | filtrar pelo nome do material |

## Pedir a outro agente

Objetivo nas palavras de quem pediu, arquivos permitidos, armadilhas conhecidas e o que conferir. Agentes em paralelo só
em arquivos separados, com cópia de segurança se não houver git.
