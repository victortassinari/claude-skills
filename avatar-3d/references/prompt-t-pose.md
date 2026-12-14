# Passo 0: imagem em T-pose a partir de uma foto

Gerada num modelo de imagem (usamos o Nano Banana) e depois mandada para a Tripo. Anexe a foto da pessoa, com o
consentimento dela.

## Prompt em uso

```text
Using the attached photo as the main reference, transform the person into a stylized digital character suitable for 3D reconstruction. The result should look like a clean digital illustration / stylized 3D cartoon character, not a fully realistic human.

Goal:

Create a full-body T-pose reference image for 3D modeling, preserving the person’s identity but in a more digital, illustrated, and slightly cartoonized style.

Character style:

Stylized digital character
Semi-cartoon / semi-realistic
Cleaner and more simplified than a real human
Keep the person recognizable
Preserve the main facial traits, hairstyle, hair color, skin tone, and overall body type
Avoid excessive realism
Avoid extreme caricature
Pose and body requirements:

Full body visible from head to toe
Perfect symmetrical T-pose
Arms extended straight horizontally
Hands relaxed and open
Exactly five visible fingers on each hand
Fingers slightly separated
Legs straight and slightly apart
Feet pointing forward
Head facing forward
Neutral facial expression
Mouth closed
Eyes open
Rendering and composition:

Front view
Character centered
White or very light plain background
Clean studio lighting
No perspective distortion if possible
Full silhouette clearly visible
No props
No extra objects
No text
No watermark
Important modeling-friendly details:

Keep the hands very clear and readable
Keep the arms, shoulders, elbows, wrists, and fingers well defined
Keep the clothing simple and readable
Avoid complex folds or excessive accessories
Make the image optimized as a base for 3D generation in Tripo
The final result should be a stylized digital human-like character based on the photo, clearly recognizable, clean, simplified, and suitable for 3D model generation.
```

## Acréscimos sugeridos (ainda não testados)

Tirados do que deu trabalho depois. Acrescente ao fim do prompt:

```text
No wristwatch, no glasses, no jewelry.
Flat, even, shadowless lighting: no strong shadows or glossy highlights painted on the skin or clothes.
Lips clearly defined with a clean line between them; mustache and beard must not cover the lips.
Clear gap between the arms and the torso and between the legs.
```

| Acréscimo | Por quê |
|---|---|
| Sem relógio e acessórios | o relógio virou um volume grosso pintado e foi refeito no Blender; peça rígida feita à parte fica melhor e é trocável |
| Luz chapada | sombra e brilho ficam pintados na textura e brigam com a luz da cena |
| Linha dos lábios limpa | é por ela que a boca é cortada |
| Vãos entre braços, tronco e pernas | evita malha grudada |

**Para testar:** gerar também vistas de lado e de costas do mesmo personagem e usar `multiview_to_model` da Tripo, que
tende a errar menos o que a foto de frente não mostra.
