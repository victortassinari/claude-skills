import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';
import {MeshoptDecoder} from 'three/addons/libs/meshopt_decoder.module.js';
import * as THREE from 'three';
import {carregarAvatar} from './src/avatar-vrm.js';
import {criarBoca} from './src/boca-3d.js';
import {writeFileSync} from 'node:fs';
const base='http://127.0.0.1:5190/';
globalThis.self=globalThis;
globalThis.ProgressEvent=class {};
globalThis.createImageBitmap=async blob=>({width:1,height:1});
const original=fetch;
globalThis.fetch=(u,...args)=>original(typeof u==='string'?new URL(u,base):u,...args);
let som;
globalThis.Audio=class extends EventTarget{ constructor(url){super();som=this;this.currentTime=0} pause(){} async play(){} };
const {modelo,clipes,PASSO}=await carregarAvatar(new GLTFLoader().setMeshoptDecoder(MeshoptDecoder),base);
console.log('escala',modelo.scale.x,PASSO);
const meshes=[];
modelo.traverse(o=>{if(o.isSkinnedMesh)meshes.push(o)});
const boca=criarBoca(modelo);
console.log(meshes.map(o=>[o.material.name,o.material.roughness,o.geometry.attributes.position.count,o.material.customProgramCacheKey()]));
const mixer=new THREE.AnimationMixer(modelo);
mixer.clipAction(clipes.conversa).play();
function frame(dt){
 boca.antes();mixer.update(dt);boca.atualizar(dt);modelo.updateMatrixWorld();
 const w=meshes[0].morphTargetInfluences;
 if(!meshes.every(o=>o.morphTargetInfluences.every((v,i)=>v===w[i])) || !(w.reduce((a,b)=>a+b,0)<=1.00001))throw Error('pesos inválidos');
 return [...w];
}
const lista=await (await fetch('./audios/lista.json')).json();
const quadros=[];
for(const {id} of lista){
 const a=await(await fetch('./audios/'+id+'.json')).json();
 let acabou=false;
 await boca.ouvir(id,()=>acabou=true);
 let max=Array(8).fill(0);
 for(let i=0;i/60<a.fim.at(-1);i++){
  som.currentTime=i/60;
  const w=frame(1/60);
  if(id===lista[0].id)quadros.push([...w, meshes.find(m => m.material.name === 'boca_dentes').material.color.r]);
  max=max.map((x,i)=>Math.max(x,w[i]));
 }
 const terminou = new Event('ended');
 som.dispatchEvent(terminou);
 som.onended?.(terminou);
 if (!acabou) throw new Error(`A fala ${id} não sinalizou o fim`);
 console.log(id,acabou,max.map(x=>+x.toFixed(2)));
}
writeFileSync((process.env.BOCA_SAIDA || process.env.TEMP)+'/seq.json',JSON.stringify(quadros));
boca.falar(true);for(let i=0;i<500;i++)frame(1/60);
console.log('sem voz',boca.falando,frame(1/60));boca.falar(false);for(let i=0;i<30;i++)frame(1/60);
console.log('parou',boca.falando,frame(1/60));
