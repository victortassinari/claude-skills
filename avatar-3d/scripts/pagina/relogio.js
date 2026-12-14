// Tela do relógio desenhada pela página: trocar a arte é mexer só aqui, sem abrir o modelo 3D.
// Para criar um mostrador, acrescente uma entrada em MOSTRADORES com nome e desenho(g, largura, altura, agora).
import * as THREE from 'three';

const L = 320, A = 380; // mesma proporção do vidro
const dois = (n) => String(n).padStart(2, '0');

function texto(g, t, x, y, tamanho, cor = '#fff', peso = 700) {
  g.fillStyle = cor;
  g.font = `${peso} ${tamanho}px system-ui, "Segoe UI", sans-serif`;
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText(t, x, y, L - 30);
}

function arco(g, x, y, raio, fracao, cor, espessura) {
  g.lineCap = 'round';
  g.lineWidth = espessura;
  g.strokeStyle = cor + '33';
  g.beginPath(); g.arc(x, y, raio, 0, Math.PI * 2); g.stroke();
  g.strokeStyle = cor;
  g.beginPath(); g.arc(x, y, raio, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * fracao); g.stroke();
}

export const MOSTRADORES = {
  aneis: {
    nome: 'Anéis',
    desenho(g, l, a, d) {
      texto(g, `${dois(d.getHours())}:${dois(d.getMinutes())}`, l / 2, 75, 92);
      [['#fa2d55', 0.82], ['#a6e22e', 0.66], ['#1ee0e8', 0.9]].forEach(([cor, f], i) => arco(g, l / 2, 248, 100 - i * 30, f, cor, 25));
    },
  },
  digital: {
    nome: 'Digital',
    desenho(g, l, a, d) {
      texto(g, d.toLocaleDateString('pt-BR', { weekday: 'long' }), l / 2, 55, 34, '#ff8a4c', 600);
      texto(g, dois(d.getHours()), l / 2, 145, 130);
      texto(g, dois(d.getMinutes()), l / 2, 265, 130, '#ff8a4c');
      texto(g, d.toLocaleDateString('pt-BR', { day: '2-digit', month: 'long' }), l / 2, 345, 30, '#9ca3af', 500);
    },
  },
  ponteiros: {
    nome: 'Ponteiros',
    desenho(g, l, a, d) {
      const x = l / 2, y = a / 2;
      for (let i = 0; i < 12; i++) {
        const t = (i / 12) * Math.PI * 2;
        texto(g, String(i || 12), x + Math.sin(t) * 130, y - Math.cos(t) * 150, 34, '#e5e7eb', 600);
      }
      const ponteiro = (volta, comprimento, espessura, cor) => {
        const t = volta * Math.PI * 2;
        g.strokeStyle = cor; g.lineWidth = espessura; g.lineCap = 'round';
        g.beginPath(); g.moveTo(x, y); g.lineTo(x + Math.sin(t) * comprimento, y - Math.cos(t) * comprimento); g.stroke();
      };
      ponteiro((d.getHours() % 12 + d.getMinutes() / 60) / 12, 68, 14, '#fff');
      ponteiro((d.getMinutes() + d.getSeconds() / 60) / 60, 108, 10, '#fff');
      ponteiro(d.getSeconds() / 60, 118, 4, '#ff8a4c');
    },
  },
  imagem: {
    nome: 'Imagem…',
    foto: null,
    desenho(g, l, a) {
      const f = this.foto;
      if (!f) return texto(g, 'escolha uma imagem', l / 2, a / 2, 28, '#9ca3af', 500);
      const escala = Math.max(l / f.width, a / f.height); // cobre o vidro inteiro
      g.drawImage(f, (l - f.width * escala) / 2, (a - f.height * escala) / 2, f.width * escala, f.height * escala);
    },
  },
  apagado: { nome: 'Apagar', desenho() {} },
};

export function criarRelogio(modelo) {
  let vidro = null;
  modelo.traverse((o) => { if (o.isMesh && o.material.name.endsWith('Cristal')) vidro = o.material; });
  if (!vidro) return null;

  const tela = document.createElement('canvas');
  tela.width = L; tela.height = A;
  const g = tela.getContext('2d');
  const textura = new THREE.CanvasTexture(tela);
  textura.flipY = false; // mesma convenção das texturas do GLB
  textura.colorSpace = THREE.SRGBColorSpace;
  textura.anisotropy = 8;
  vidro.map = vidro.emissiveMap = textura;
  vidro.needsUpdate = true;

  let atual = localStorage.getItem('relogio');
  if (!MOSTRADORES[atual] || atual === 'imagem') atual = 'aneis';

  function desenhar() {
    g.fillStyle = '#05070a';
    g.fillRect(0, 0, L, A);
    MOSTRADORES[atual].desenho(g, L, A, new Date());
    textura.needsUpdate = true;
  }
  desenhar();
  setInterval(desenhar, 1000);

  return {
    get atual() { return atual; },
    mostrar(id) { atual = id; localStorage.setItem('relogio', id); desenhar(); },
    /** Usa uma imagem escolhida no aparelho; ela não é enviada a lugar nenhum. */
    async usarImagem(arquivo) {
      MOSTRADORES.imagem.foto = await createImageBitmap(arquivo);
      this.mostrar('imagem');
    },
  };
}
