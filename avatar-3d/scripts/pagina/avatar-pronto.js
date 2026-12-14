// Avatar para a página: o modelo com boca e os movimentos já gravados (ferramentas/assar.js).
// avatar-vrm.js é quem os monta; depois de mudar um movimento, é preciso assar de novo.
import * as THREE from 'three';

export async function carregarAvatar(loader, base) {
  const [gltf, dados] = await Promise.all([
    loader.loadAsync(base + 'avatar-v4.glb'),
    fetch(base + 'animacoes.json').then((r) => { if (!r.ok) throw new Error('movimentos indisponíveis'); return r.json(); }),
  ]);
  const cena = new THREE.Group();
  gltf.scene.rotation.y = dados.giro;
  cena.add(gltf.scene);
  cena.scale.setScalar(dados.escala);
  cena.position.y = dados.y;
  cena.traverse((o) => {
    if (!o.isMesh) return;
    o.castShadow = true;
    o.receiveShadow = false;
    o.frustumCulled = false;
    const m = o.material;
    if (m.map) { m.map.anisotropy = 16; m.map.colorSpace = THREE.SRGBColorSpace; }
    m.metalness = 0;
    m.envMapIntensity = 0.45;
    // tecido e pele foscos; o acabamento da boca vem do próprio arquivo
    if (!/^(boca_|Relógio|Pulso)/.test(m.name)) Object.assign(m, { metalnessMap: null, roughnessMap: null, roughness: 0.88, envMapIntensity: 0.5 });
  });
  const clipes = Object.fromEntries(dados.clipes.map(({ nome, clip }) => [nome, THREE.AnimationClip.parse(clip)]));
  return { modelo: cena, clipes, PASSO: dados.PASSO };
}
