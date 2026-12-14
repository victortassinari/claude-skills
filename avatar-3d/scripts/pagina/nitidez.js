// Saída mais nítida: a cena é desenhada acima da resolução da tela (superamostragem) numa imagem à parte,
// reduzida para a tela com média de área (sem o borrão do redimensionamento do navegador) e, por fim,
// passa por um realce de contraste adaptativo (CAS, a ideia do FidelityFX): reforça contorno de olho, barba
// e costura sem criar halo nem granulado nas áreas lisas.
import * as THREE from 'three';
import { FullScreenQuad } from 'three/addons/postprocessing/Pass.js';

const FRAG = /* glsl */ `
uniform sampler2D imagem;
uniform vec2 pixel;     // tamanho de 1 pixel da tela, em uv
uniform float realce;   // 0 = sem realce, 1 = máximo
varying vec2 vUv;

// média de área: 4 leituras bilineares em volta do centro do pixel cobrem os texels da imagem grande
vec3 amostra(vec2 uv) {
  vec2 q = pixel * 0.25;
  vec3 c = texture2D(imagem, uv + vec2(-q.x, -q.y)).rgb + texture2D(imagem, uv + vec2(q.x, -q.y)).rgb
         + texture2D(imagem, uv + vec2(-q.x, q.y)).rgb + texture2D(imagem, uv + vec2(q.x, q.y)).rgb;
  c *= 0.25;
  #ifdef TONE_MAPPING
    c = toneMapping(c);
  #endif
  return clamp(c, 0.0, 1.0);
}

void main() {
  vec3 c = amostra(vUv);
  vec3 n = amostra(vUv + vec2(0.0, pixel.y));
  vec3 s = amostra(vUv - vec2(0.0, pixel.y));
  vec3 l = amostra(vUv + vec2(pixel.x, 0.0));
  vec3 o = amostra(vUv - vec2(pixel.x, 0.0));
  // CAS: o peso do realce cai onde já há muito contraste (evita halo) e onde está tudo escuro
  vec3 mn = min(c, min(min(n, s), min(l, o)));
  vec3 mx = max(c, max(max(n, s), max(l, o)));
  vec3 amp = sqrt(clamp(min(mn, 1.0 - mx) / max(mx, 1e-4), 0.0, 1.0));
  vec3 peso = amp * (-1.0 / mix(8.0, 5.0, realce));
  vec3 r = (c + (n + s + l + o) * peso) / (1.0 + 4.0 * peso);
  gl_FragColor = linearToOutputTexel(vec4(clamp(r, 0.0, 1.0), 1.0));
}`;

const VERT = /* glsl */ `
varying vec2 vUv;
void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;

export function criarSaida(renderer, { total = 2, realce = 0.45 } = {}) {
  const alvo = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: 4 });
  const material = new THREE.ShaderMaterial({
    uniforms: { imagem: { value: alvo.texture }, pixel: { value: new THREE.Vector2() }, realce: { value: realce } },
    vertexShader: VERT,
    fragmentShader: FRAG,
    depthTest: false,
    depthWrite: false,
  });
  const quadro = new FullScreenQuad(material);

  function redimensionar(largura, altura) {
    // a tela na resolução real do monitor; a imagem de trabalho `total` vezes o tamanho em CSS
    const telaPR = Math.min(devicePixelRatio || 1, 2);
    renderer.setPixelRatio(telaPR);
    renderer.setSize(largura, altura, false);
    const fator = Math.max(1, total / telaPR);
    // com 2× ou mais em cada eixo a média de área já suaviza as bordas: dispensa o MSAA (memória)
    const amostras = fator >= 1.75 ? 0 : 4;
    if (alvo.samples !== amostras) { alvo.samples = amostras; alvo.dispose(); }
    alvo.setSize(Math.round(largura * telaPR * fator), Math.round(altura * telaPR * fator));
    material.uniforms.pixel.value.set(1 / (largura * telaPR), 1 / (altura * telaPR));
  }

  function desenhar(cena, camera) {
    renderer.setRenderTarget(alvo);
    renderer.render(cena, camera);
    renderer.setRenderTarget(null);
    quadro.render(renderer);
  }

  return { redimensionar, desenhar, material };
}
