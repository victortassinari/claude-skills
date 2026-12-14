// Texto em português -> sequência de formas de boca (aproximação por letra, sem áudio).
// Cada chave: { t: segundos, abre: 0..1, larg: 0.5..1.08, forte: sílaba tônica marcada }
const VOGAIS = {
  a: [0.6, 0.98], á: [0.72, 1.0], à: [0.7, 1.0], â: [0.55, 0.95], ã: [0.45, 0.92],
  e: [0.36, 1.06], é: [0.52, 1.08], ê: [0.34, 1.04], i: [0.22, 1.08], í: [0.26, 1.08], y: [0.22, 1.08],
  o: [0.42, 0.7], ó: [0.6, 0.74], ô: [0.38, 0.62], õ: [0.34, 0.6], u: [0.24, 0.52], ú: [0.28, 0.52], w: [0.24, 0.52],
};

// Com `tempos` (os da ElevenLabs, um por letra), a boca segue o áudio em vez de estimar a duração.
export function chavesDoTexto(texto, tempos) {
  const s = texto.toLowerCase(), chaves = [{ t: 0, abre: 0, larg: 1 }];
  let t = 0, i = 0;
  const juntar = (dur, abre, larg, forte = false) => {
    if (tempos) { t = tempos.inicio[i]; dur = tempos.fim[i] - t; }
    chaves.push({
      t: Math.max(t + dur * 0.5, chaves.at(-1).t + 0.001), abre, larg, forte,
      letra: s[i], inicio: t, fim: t + dur, proxima: s[i + 1] || '',
    });
    t += dur;
  };
  const proximaLargura = (i) => {
    for (let j = i + 1; j < s.length && j < i + 4; j++) if (VOGAIS[s[j]]) return VOGAIS[s[j]][1];
    return 0.95;
  };
  for (; i < s.length; i++) {
    const c = s[i], fim = !s[i + 1] || /[^a-záàâãéêíóôõúç]/.test(s[i + 1]);
    if (c === 'u' && /[qg]/.test(s[i - 1] || '') && /[eéêií]/.test(s[i + 1] || '')) continue; // que, gui: u mudo
    if (VOGAIS[c]) {
      let [abre, larg] = VOGAIS[c];
      const tonica = /[áàâãéêíóôõú]/.test(c);
      if (fim && c === 'o') { abre = 0.18; larg = 0.6; }  // "o" final soa "u"
      if (fim && c === 'e') { abre = 0.18; larg = 1.04; } // "e" final soa "i"
      juntar(tonica ? 0.17 : fim ? 0.085 : 0.115, abre, larg, tonica);
    } else if (/[mbp]/.test(c)) juntar(0.085, 0, 0.92);                 // lábios fechados
    else if (/[fv]/.test(c)) juntar(0.075, 0.07, 0.96);                 // dente no lábio
    else if (/[a-zç]/.test(c) && c !== 'h') juntar(0.055, /[lrtdn]/.test(c) ? 0.2 : 0.13, proximaLargura(i));
    else if (tempos && /[,;:.!?]/.test(c)) juntar(0, 0, 1); // um só intervalo por sinal no áudio
    else if (/[,;:]/.test(c)) { juntar(0.12, 0.03, 0.95); juntar(0.2, 0, 1); }
    else if (/[.!?]/.test(c)) { juntar(0.14, 0.02, 0.98); juntar(0.5, 0, 1); }
    else if (c === ' ') {
      if (tempos && tempos.fim[i] - tempos.inicio[i] > 0.14) juntar(0, 0, 1); // pausa de verdade fecha a boca
      else t += 0.012;
    }
  }
  chaves.push({ t: Math.max(t, chaves.at(-1).t) + 0.15, abre: 0, larg: 1 });
  return chaves;
}

export const FRASES = [
  'Olá! Tudo bem com você? Que bom te ver por aqui.',
  'Essa é a nossa sala, onde a gente cria, testa e entrega produtos.',
  'Hoje o time está animado, porque o aplicativo novo vai para o ar.',
  'Se você quiser, eu posso mostrar como tudo funciona, passo a passo.',
  'Primeiro a gente escuta o problema. Depois, desenha a solução.',
];
