// Compara o esqueleto do avatar original com o da versão com boca (posição e rotação de repouso).
import { readFileSync } from 'node:fs';
const ler = (f) => { const b = readFileSync(f); return JSON.parse(b.subarray(20, 20 + b.readUInt32LE(12)).toString()); };
const a = ler('public/avatar-v2.glb'), b = ler('public/avatar-v3.glb');
const porNome = new Map(b.nodes.map((n) => [n.name, n]));
let pior = 0, faltam = [], n = 0;
const juntas = new Set(a.skins[0].joints);
for (const [i, x] of a.nodes.entries()) {
  if (!juntas.has(i)) continue;
  n++;
  const y = porNome.get(x.name);
  if (!y) { faltam.push(x.name); continue; }
  for (const [k, padrao] of [['translation', [0, 0, 0]], ['rotation', [0, 0, 0, 1]], ['scale', [1, 1, 1]]]) {
    const u = x[k] ?? padrao, v = y[k] ?? padrao;
    const direto = Math.max(...u.map((q, j) => Math.abs(q - v[j])));
    const oposto = k === 'rotation' ? Math.max(...u.map((q, j) => Math.abs(q + v[j]))) : Infinity;
    pior = Math.max(pior, Math.min(direto, oposto));
  }
}
console.log({ ossos: n, faltam, maiorDiferenca: pior, animacoes: b.animations?.map((x) => x.name), formatos: b.meshes[0].extras?.targetNames });
