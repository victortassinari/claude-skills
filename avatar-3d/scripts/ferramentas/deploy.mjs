// Publica no CapRover. Uso:  CAPROVER_SENHA=... node ferramentas/deploy.mjs [--atualizar] [--escritorio=arquivo.js]
// Monta um pacote só com o que a página usa (sem os modelos de origem) e envia. A senha não é gravada.
import { cpSync, mkdirSync, rmSync, readFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import path from 'node:path';

const PAINEL = process.env.CAPROVER_URL; // ex.: https://captain.seu-dominio
const APP = process.env.CAPROVER_APP;
const senha = process.env.CAPROVER_SENHA;
if (!senha || !PAINEL || !APP) throw new Error('Defina CAPROVER_URL, CAPROVER_APP e CAPROVER_SENHA no ambiente.');
const atualizar = process.argv.includes('--atualizar');
const escritorio = process.argv.find((a) => a.startsWith('--escritorio='))?.split('=').slice(1).join('=');

// pacote
const pasta = '.deploy/pacote';
rmSync('.deploy', { recursive: true, force: true });
mkdirSync(pasta + '/public', { recursive: true });
for (const item of ['Dockerfile', 'captain-definition', 'nginx.conf', '.dockerignore', 'package.json', 'package-lock.json', 'vite.config.js', 'index.html', 'src']) {
  cpSync(item, path.join(pasta, item), { recursive: true });
}
for (const item of ['avatar-v4.glb', 'animacoes.json', 'audios']) cpSync('public/' + item, `${pasta}/public/${item}`, { recursive: true });
for (const item of ['src/avatar-vrm.js', 'src/palco', 'src/main-mixamo.js', 'src/comparar.js', 'src/ajustes.js', 'src/parado.js']) rmSync(path.join(pasta, item), { recursive: true, force: true });
if (escritorio) {
  cpSync(escritorio, pasta + '/src/escritorio.js');
  rmSync(pasta + '/src/cenario', { recursive: true, force: true });
}
execFileSync('tar', ['-cf', '../pacote.tar', '.'], { cwd: pasta });
if (process.argv.includes('--so-empacotar')) process.exit(0);

// painel
async function api(rota, { corpo, formulario, token } = {}) {
  const r = await fetch(PAINEL + '/api/v2' + rota, {
    method: corpo || formulario ? 'POST' : 'GET',
    headers: { 'x-namespace': 'captain', ...(token && { 'x-captain-auth': token }), ...(corpo && { 'content-type': 'application/json' }) },
    body: formulario ?? (corpo && JSON.stringify(corpo)),
  });
  const d = await r.json();
  if (d.status !== 100 && d.status !== 101) throw new Error(`${rota}: ${d.status} ${d.description}`);
  return d.data;
}
const { token } = await api('/login', { corpo: { password: senha } });
const listar = async () => (await api('/user/apps/appDefinitions', { token })).appDefinitions;
let apps = await listar();
const existe = apps.some((a) => a.appName === APP);
if (existe && !atualizar) throw new Error(`A app ${APP} já existe. Para publicar nela de novo, use --atualizar.`);
if (!existe) {
  await api('/user/apps/appDefinitions/register', { token, corpo: { appName: APP, hasPersistentData: false } });
  console.log('app criada:', APP);
}

const formulario = new FormData();
formulario.append('sourceFile', new Blob([readFileSync('.deploy/pacote.tar')]), 'pacote.tar');
await api(`/user/apps/appData/${APP}?detached=1`, { token, formulario });
console.log('pacote enviado; construindo no servidor');

for (let i = 0; ; i++) {
  await new Promise((r) => setTimeout(r, 5000));
  const s = await api(`/user/apps/appData/${APP}`, { token });
  if (!s.isAppBuilding) {
    if (s.isBuildFailed) throw new Error('A construção falhou:\n' + s.logs.lines.slice(-40).join(''));
    break;
  }
  if (i > 120) throw new Error('A construção passou de 10 minutos.');
}
console.log('construção concluída');

// HTTPS no endereço padrão e redirecionamento
apps = await listar();
let app = apps.find((a) => a.appName === APP);
if (!app.hasDefaultSubDomainSsl) await api('/user/apps/appDefinitions/enablebasedomainssl', { token, corpo: { appName: APP } });
app = (await listar()).find((a) => a.appName === APP);
await api('/user/apps/appDefinitions/update', { token, corpo: { ...app, forceSsl: true } });
const { rootDomain } = await api('/user/system/info', { token });
console.log(`no ar: https://${APP}.${rootDomain}/`);
