---
name: avatar-3d
description: Criar, melhorar e publicar avatar ou personagem 3D a partir de imagem (Tripo, Blender, three.js). Use sempre que o pedido envolver avatar 3D, rig, animações, boca que fala ou lip sync, piscar, trocar acessório do personagem (relógio, óculos), deformação na malha, voz no avatar ou pôr o personagem numa página web, mesmo que só peça um ajuste pequeno num modelo já existente.
---

# Avatar 3D

O que decide a qualidade é o laço de verificação: medir, renderizar, olhar, corrigir e comparar com o original. Número
sozinho não pega defeito visual, e olho sozinho não pega mudança de normal ou de esqueleto.

## Caminho

0. **Imagem de partida:** foto para personagem em T-pose com o prompt de `references/prompt-t-pose.md`.
1. **Gerar** (Tripo MCP): `image_to_model`, depois `rig_model` (vrm) e, se servir, `retarget`. Gasta créditos: avise antes.
   A Tripo não entrega blendshapes: boca, piscar e peças rígidas são feitos no Blender.
2. **Animar**: copiar clipes de outro avatar por rotação no mundo  ou criar por código.
   Modelos de terceiros usados como fonte não podem ser publicados: asse os clipes (`scripts/ferramentas/assar.js`).
3. **Editar a malha** (Blender em segundo plano), cada mudança num arquivo novo (v2, v3...), com script que refaz tudo.
4. **Integrar** na página (three.js).
5. **Verificar** no navegador, no computador e em tela de celular.
6. **Publicar** só a pedido (`scripts/ferramentas/deploy.mjs`, CapRover; endereço, app e senha por variável de ambiente, nunca em arquivo).

## Regras que evitaram retrabalho

- Armature em `REST` antes de medir ou renderizar: o GLB chega com uma animação aplicada (erro real de ~9 mm).
- Eixos no Blender: +X frente, +Y lado, +Z cima.
- Shape key em vez de efeito pintado por shader: o pintado foi rejeitado como artificial.
- Depois de exportar: `comparar-esqueleto.mjs` (ossos, clipes, formas) e comparação de normais fora da área editada.
- Folhas de render iguais entre rodadas (mesma câmera e luz), com o peso 0 idêntico ao original.
- Rotação somada por osso: acumule num mapa e desfaça tudo no quadro seguinte, senão a cabeça gira sem parar.
- A página não pode achatar o acabamento das peças novas (fosco só na pele e no tecido; filtre pelo nome do material).
- Piscar em olho pintado: pálpebra em geometria com forma `piscar` (`scripts/blender/piscar_blender.py`, `scripts/pagina/piscar.js`).
  Fechar 55 ms, segurar 20, abrir 95; com 85/35/145 ficou lento. De muito perto a junção com a pele ainda aparece.
- Tela de relógio, TV etc.: peça separada com material próprio e `CanvasTexture` (`scripts/pagina/relogio.js`), para trocar a arte sem Blender.
- Celular: painel em gaveta, `touch-action: none`, um único `Audio` destravado dentro do toque (iPhone), menos superamostragem.
- Peso: tire mapas que a página ignora (rugosidade), limite texturas a 2048 e use meshopt (`scripts/ferramentas/leve.mjs`;
  precisa de `@gltf-transform/*`, `meshoptimizer` e `sharp`). No primeiro avatar: 5,8 MB para 2,3 MB, sem diferença visível.
- Voz: ElevenLabs com tempo por letra (`scripts/ferramentas/narrar.mjs`, chave em `~/.elevenlabs.env`, sem imprimir).

## Delegar

A modelagem fina saiu melhor com o Codex (`codex exec -m gpt-6.3-astra -c model_reasoning_effort="high"
--sandbox workspace-write`). Confira a cota antes (último `rate_limits` em `~/.codex/sessions/**/*.jsonl`). No pedido:
entrada e saída com nomes novos, o que preservar, folhas a renderizar, arquivos proibidos, e "diga o que não ficou bom".
Ele não vê o navegador: a conferência na página e o áudio ficam com você e com a pessoa.

## Arquivos

- `references/conferir-e-editar.md`: testes de deformação, pesos, costuras, piscar e otimização. Leia ao editar malha.
- `references/boca-falante.md`: receita detalhada da boca (medidas, poses, coarticulação, critérios de aceite). Leia antes
  de mexer em rosto.
- `references/licoes.md`: postura, gestos, Tripo, página e erros que custaram tempo. Leia antes de começar.
- `scripts/`: código do primeiro avatar, como ponto de partida. Caminhos, medidas e nomes são daquele personagem: meça de novo no seu.
