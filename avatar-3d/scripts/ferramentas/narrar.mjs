// Gera os áudios de teste com a ElevenLabs, com o tempo de cada letra (para a boca).
// Uso: node ferramentas/narrar.mjs   (chave em ~/.elevenlabs.env; não é impressa)
import { readFileSync, writeFileSync, existsSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const env = readFileSync(path.join(os.homedir(), '.elevenlabs.env'), 'utf8');
const chave = env.match(/^ELEVENLABS_API_KEY=(.+)$/m)[1].trim().replace(/^["']|["']$/g, '');

const VOZES = JSON.parse(process.env.ELEVENLABS_VOZES ?? '{}'); // {"Nome":"voice_id"}
const FALAS = [
  ['01-apresentacao', 'Caio', 'Olá! Tudo bem com você? Que bom te ver por aqui.'],
  ['02-sala', 'Caio', 'Essa é a nossa sala, onde a gente cria, testa e entrega produtos.'],
  ['03-lancamento', 'Caio', 'Hoje o time está animado, porque o aplicativo novo vai para o ar.'],
  ['04-apresentacao-davi', 'Davi', 'Olá! Tudo bem com você? Que bom te ver por aqui.'],
  ['05-apresentacao-samuel', 'Samuel', 'Olá! Tudo bem com você? Que bom te ver por aqui.'],
  ['06-boas-vindas', 'Caio', 'Olá! Que bom te ver por aqui. Deixa eu me apresentar rapidinho: eu sou o avatar da casa, e hoje vou te mostrar o nosso escritório. É aqui que a gente conversa, rabisca ideias no quadro, testa tudo e coloca os produtos no ar. Fica à vontade para olhar em volta. Se quiser, é só pedir: eu também aceno, corro, pulo e, se a música for boa, até danço!'],
];

const lista = [];
for (const [id, voz, texto] of FALAS) {
  const mp3 = `public/audios/${id}.mp3`, json = `public/audios/${id}.json`;
  if (!existsSync(json)) {
    const r = await fetch(`https://api.elevenlabs.io/v1/text-to-speech/${VOZES[voz]}/with-timestamps?output_format=mp3_44100_128`, {
      method: 'POST',
      headers: { 'xi-api-key': chave, 'content-type': 'application/json' },
      body: JSON.stringify({ text: texto, model_id: 'eleven_multilingual_v2' }),
    });
    if (!r.ok) throw new Error(`ElevenLabs ${r.status}: ${await r.text()}`);
    const d = await r.json();
    writeFileSync(mp3, Buffer.from(d.audio_base64, 'base64'));
    const a = d.alignment;
    writeFileSync(json, JSON.stringify({ letras: a.characters, inicio: a.character_start_times_seconds, fim: a.character_end_times_seconds }));
    console.log('gerado', id, voz, a.character_end_times_seconds.at(-1), 's');
  }
  lista.push({ id, voz, texto });
}
writeFileSync('public/audios/lista.json', JSON.stringify(lista, null, 2));
