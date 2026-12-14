// Grava num arquivo os movimentos já adaptados, para a página publicada não precisar levar os
// modelos de outras pessoas (public/fontes) que servem de origem. Roda no navegador, pelo Vite.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { carregarAvatar } from '../src/avatar-vrm.js';

export async function assar() {
  const { modelo, clipes, PASSO } = await carregarAvatar(new GLTFLoader().setMeshoptDecoder(MeshoptDecoder), '/');
  const curto = (chave, v) => (typeof v === 'number' ? Math.round(v * 1e5) / 1e5 : v);
  return JSON.stringify({
    giro: modelo.children[0].rotation.y, escala: modelo.scale.x, y: modelo.position.y, PASSO,
    clipes: Object.entries(clipes).map(([nome, c]) => ({ nome, clip: THREE.AnimationClip.toJSON(c) })),
  }, curto);
}
