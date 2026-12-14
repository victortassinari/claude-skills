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
const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
async function read(file) {
 let map=new Map();
 (await loader.loadAsync(base+file)).scene.traverse(o=>{
 if(!o.isMesh||!o.material.name.startsWith("tripo"))return;
 const pos=o.geometry.attributes.position,norm=o.geometry.attributes.normal;
 for(let i=0;i<pos.count;i++){
 const p=new THREE.Vector3().fromBufferAttribute(pos,i),n=new THREE.Vector3().fromBufferAttribute(norm,i);
 map.set(p.toArray().map(x=>x.toFixed(5)).join(' '),n.toArray());
 }
 });
 return map
}
const orig=await read("avatar-v2.glb"), novo=await read("avatar-v3.glb");
const d=[];
for(const [k,n] of orig){const m=novo.get(k);if(!m)continue;const [x,y,z]=k.split(' ').map(Number);d.push([Math.hypot(...n.map((v,i)=>m[i]-v)),x,y,z]);}
console.log(orig.size,novo.size,d.length)
for (const list of [d,d.filter(([,x,y,z])=>x>.04&&y>.8&&y<.97),d.filter(([,x,y,z])=>x>.04&&y>.87&&y<.97)]){
 list.sort((a,b)=>b[0]-a[0]);console.log(list.length,list.slice(0,2),list.filter(x=>x[0]>.1).length,list[Math.floor(list.length/2)]);
}


