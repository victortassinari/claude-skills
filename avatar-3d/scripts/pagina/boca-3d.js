// As poses do GLB já incluem o queixo e os lábios. A soma dos pesos
// fica em 0..1. O que sobra corresponde ao rosto original em repouso.
import { criarBoca as criarMovimento } from './boca.js';
import { chavesDoTexto, FRASES } from './fonemas.js';

const nomes = ['aberta', 'media', 'larga', 'redonda', 'bico', 'selada', 'labiodental', 'lingual'];
const repouso = nomes.map(() => 0);
const limitar = (x) => Math.max(0, Math.min(1, x));
const suave = (x) => { const t = limitar(x); return t * t * (3 - 2 * t); };
const pose = (nome, peso = 1) => nomes.map((n) => n === nome ? limitar(peso) : 0);
const misturar = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);
const fechar = pose('selada');
const morder = pose('labiodental');

// A largura indica arredondamento ou sorriso. A altura distingue O de U,
// E de I e os diferentes graus de abertura do A.
function vogal(abre, larg) {
  if (larg < .85) {
    const o = suave((abre - .19) / .3);
    return misturar(pose('bico', abre / .245), pose('redonda', abre / .46), o);
  }
  if (larg > 1.01) {
    const e = suave((abre - .20) / .19);
    const frente = misturar(pose('larga', abre / .26), pose('media', abre / .4), e);
    return misturar(frente, pose('aberta'), .42 * suave((abre - .4) / .17));
  }
  return pose('aberta', abre / .76);
}

function preparar(texto, tempos) {
  const chaves = chavesDoTexto(texto, tempos);
  const contatos = [];
  const curva = [];
  for (const { t, letra, proxima, inicio, fim, abre, larg } of chaves) {
    if (!letra || /[ ,;:.!?]/.test(letra)) {
      // Uma pausa longa já deve estar fechada no começo do silêncio.
      if (fim - inicio > .14) {
        curva.push({ t: inicio + .065, pesos: repouso }, { t: fim - .06, pesos: repouso });
      } else {
        curva.push({ t, pesos: repouso });
      }
    } else if (letra === 'm' && !/[aeiouáàâãéêíóôõú]/.test(proxima)) {
      // Em "bem" e "com" o m nasaliza a vogal anterior.
      continue;
    } else if (/[mbpfv]/.test(letra)) {
      // O contato precisa sobreviver mesmo a uma consoante de 23 ms.
      contatos.push({ inicio, fim, pesos: /[fv]/.test(letra) ? morder : fechar });
    } else if (/[aeiouáàâãéêíóôõúyw]/.test(letra)) {
      curva.push({ t, pesos: vogal(abre, larg) });
    } else {
      // A língua articula a consoante enquanto os lábios antecipam a vogal.
      const labios = larg < .85 ? pose('bico', .54) : pose('larga', abre * 2.1);
      const contato = letra === 'l' ? .86 : /[tdn]/.test(letra) ? .48 : 0;
      curva.push({ t, pesos: misturar(labios, pose('lingual'), contato) });
    }
  }
  return { curva, contatos, duracao: chaves.at(-1).t };
}

function amostrar(curva, t) {
  const i = curva.findIndex((p) => p.t >= t);
  if (i <= 0) return repouso;
  const a = curva[i - 1], b = curva[i];
  return misturar(a.pesos, b.pesos, suave((t - a.t) / (b.t - a.t)));
}

function articular({ curva, contatos }, t) {
  // Janela de 76 ms, ligeiramente adiantada em relação ao som. Filtrar no
  // tempo do áudio mantém o mesmo desenho em 30, 60 ou 120 quadros/s.
  const vizinhos = misturar(amostrar(curva, t - .018), amostrar(curva, t + .058), .5);
  let pesos = misturar(amostrar(curva, t + .020), vizinhos, .46);
  for (const c of contatos) {
    if (t < c.inicio - .077 || t > c.fim + .049) continue;
    const entra = suave((t - c.inicio + .077) / .067);
    const sai = suave((c.fim + .049 - t) / .059);
    pesos = misturar(pesos, c.pesos, entra * sai);
  }
  return pesos;
}

export function criarBoca(modelo) {
  const partes = [];
  let esmalte;
  modelo.traverse((o) => {
    if (!o.morphTargetDictionary || !o.morphTargetInfluences) return;
    if (o.material?.name === 'boca_dentes') esmalte = o.material;
    const indices = nomes.map((nome) => o.morphTargetDictionary[nome]);
    if (indices.every(Number.isInteger)) partes.push({ indices, valores: o.morphTargetInfluences });
  });
  if (!partes.length) throw new Error('O avatar não contém as poses de fala do avatar-v3.');

  // A implementação compartilhada recebe apenas os ossos. Assim ela gira
  // cabeça e pescoço sem subdividir a malha nem instalar o shader antigo.
  const cabeca = criarMovimento({
    traverse: (visitar) => modelo.traverse((o) => { if (o.isBone) visitar(o); }),
    getWorldQuaternion: (q) => modelo.getWorldQuaternion(q),
  });

  let audio = null, fala = null, frase = 0, tempo = 0, pedido = 0;
  let atual = repouso;
  // um único elemento de áudio: liberado no primeiro toque, o iPhone deixa tocar depois
  const som = new Audio();
  som.preload = 'auto';
  function aplicar(pesos) {
    atual = pesos;
    for (const { indices, valores } of partes) {
      for (let i = 0; i < indices.length; i++) valores[indices[i]] = pesos[i];
    }
    // Sem sombras projetadas sobre o rosto, os dentes apareceriam brancos
    // até por uma fresta. O lábio projetado de O/U também bloqueia a luz.
    if (esmalte) {
      const [a, e, i, o, u, , fv, l] = pesos;
      const luz = a + e + .84*i + .62*o + .33*u + .72*fv + .84*l;
      esmalte.color.setScalar(.12 + .88 * suave(luz / .82));
    }
  }
  aplicar(repouso);

  function parar() {
    pedido++;
    som.onended = som.onerror = null;
    audio?.pause();
    audio = fala = null;
    cabeca.falar(false);
  }

  function proximaFrase() {
    fala = preparar(FRASES[frase++ % FRASES.length]);
    tempo = 0;
  }

  return {
    get falando() { return !!fala; },
    falar(sim) {
      parar();
      if (sim) {
        proximaFrase();
        cabeca.falar(true);
      }
    },
    async ouvir(id, aoAcabar) {
      parar();
      const vez = pedido;
      const finalizar = () => {
        if (vez !== pedido) return;
        parar();
        aoAcabar?.();
      };
      try {
        const resposta = await fetch(`./audios/${id}.json`);
        if (!resposta.ok) throw new Error(`Tempos indisponíveis para ${id}`);
        const tempos = await resposta.json();
        if (vez !== pedido) return;
        fala = preparar(tempos.letras.join(''), tempos);
        som.muted = false;
        som.src = `./audios/${id}.mp3`;
        som.onended = som.onerror = finalizar;
        audio = som;
        await audio.play();
        if (vez === pedido) cabeca.falar(true);
      } catch (erro) {
        if (vez === pedido) {
          finalizar();
          console.error('Falha ao tocar a fala', erro);
        }
      }
    },
    /** Chamar dentro de um toque ou clique: libera o som para tocar mais tarde. */
    destravar() {
      if (audio) return;
      som.muted = true;
      som.src = './audios/01-apresentacao.mp3';
      som.play().then(() => { if (!audio) som.pause(); }).catch(() => {});
    },
    definir(abertura, largura = 1) { aplicar(vogal(abertura, largura)); },
    antes() { cabeca.antes(); },
    atualizar(dt) {
      cabeca.atualizar(dt);
      if (!dt) return;
      if (fala) {
        tempo = audio ? audio.currentTime : tempo + dt;
        if (!audio && tempo > fala.duracao + .35) proximaFrase();
        aplicar(articular(fala, tempo));
      } else if (atual !== repouso) {
        const pesos = misturar(atual, repouso, 1 - Math.exp(-dt * 27));
        aplicar(pesos.some((p) => p > .001) ? pesos : repouso);
      }
    },
  };
}
