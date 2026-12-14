import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS, EXTMeshoptCompression } from '@gltf-transform/extensions';
import { prune } from '@gltf-transform/functions';
import { MeshoptEncoder, MeshoptDecoder } from 'meshoptimizer';
import sharp from 'sharp';
await MeshoptEncoder.ready;
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.encoder': MeshoptEncoder, 'meshopt.decoder': MeshoptDecoder });
const P = process.env.PASTA ?? 'public/'; // ajuste os nomes de entrada e saída abaixo
const doc = await io.read(P + 'avatar-v5.glb');
for (const m of doc.getRoot().listMaterials()) m.setMetallicRoughnessTexture(null);
await doc.transform(prune({ keepAttributes: true, keepLeaves: true }));
for (const t of doc.getRoot().listTextures()) {
  const img = sharp(t.getImage()), { width, height } = await img.metadata();
  console.log(width, height, t.getImage().byteLength);
  if (Math.max(width, height) > 2048) t.setImage(await img.resize(2048, 2048, { fit: 'inside', kernel: 'lanczos3' }).jpeg({ quality: 92, chromaSubsampling: '4:4:4' }).toBuffer()).setMimeType('image/jpeg');
}
// compressão sem quantizar: as posições e normais ficam iguais
doc.createExtension(EXTMeshoptCompression).setRequired(true).setEncoderOptions({ method: EXTMeshoptCompression.EncoderMethod.QUANTIZE });
await io.write(P + 'avatar-v6.glb', doc);
