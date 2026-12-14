# Conferir e editar modelos 3D

Ideias reunidas de skills públicas (licença MIT), reescritas aqui. **Os números vêm de outros personagens e motores:
são ponto de partida, meça no seu.** Ainda não foram todas testadas por nós.

Fontes: [studioigor/3d-animator-skill](https://github.com/studioigor/3d-animator-skill),
[EL4CTEO/blender-skills](https://github.com/EL4CTEO/blender-skills),
[gabros20/3d-skill](https://github.com/gabros20/3d-skill),
[czlonkowski/blender-web-3d-skill](https://github.com/czlonkowski/blender-web-3d-skill).

## Depois de editar a malha

- **Reprovar deformação por contagem:** em cada forma e em combinações, contar triângulos virados e muito finos e
  comparar com o repouso. Se passar do dobro da referência (folga mínima de 2), olhar antes de aceitar.
- **Reabrir o GLB exportado num Blender limpo** e comparar pele, formas, clipes e posição dos vértices quadro a quadro.
- **Pesos:** nenhum vértice sem peso, no máximo 4 influências, soma normalizada. O peso automático pode falhar e ainda
  assim dizer que deu certo.
- **Costuras do glTF:** os vértices vêm duplicados; soldar (distância 1e-6) antes de suavizar ou repesar. Testar em
  cópia, porque isso pode mudar normais preservadas.

## Antes de animar

- **Poses de estresse:** braços para cima, agachamento, torção do tronco e cabeça virada.
- **Vincos em cotovelo, joelho e ombro:** ossos auxiliares com metade da rotação, gravados em todos os clipes.

## Rosto

- **Piscar:** pálpebra como cortina girando sobre o globo, sem esticar a textura; fechar em 45 a 60 ms, abrir em
  75 a 100 ms, a cada 2,8 a 5 s.
- **Fala:** M, B e P com a boca fechada por pelo menos 40 ms; queixo sem tremor.
- **Identidade:** comparar o rosto em repouso com o original (imagem e pontos do rosto). Pode enganar em desenho.

## Antes de publicar

Compressão por último. Juntar hierarquia (`flatten`) quebra pivôs animados por código, e juntar materiais (`palette`)
apaga os nomes pelos quais a página acha as peças.

## O que costuma não compensar

Trocar a cabeça por um modelo pronto ou pelos 52 blendshapes ARKit (muda a identidade), retopologia automática (apaga
as formas), refazer um rig que já funciona.
