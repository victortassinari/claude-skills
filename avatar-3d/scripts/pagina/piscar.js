const fechar = 0.055;
const pausa = 0.02;
const abrir = 0.095;
const duracao = fechar + pausa + abrir;
const suave = (t) => t * t * (3 - 2 * t);
const intervalo = () => 2 + 4 * Math.random();

export function criarPiscar(modelo) {
  const alvos = [];
  modelo.traverse((objeto) => {
    const indice = objeto.morphTargetDictionary?.piscar;
    if (Number.isInteger(indice) && objeto.morphTargetInfluences) {
      alvos.push({ pesos: objeto.morphTargetInfluences, indice });
    }
  });

  // Tempo em segundos relativo ao início da piscada. Negativo enquanto espera.
  let tempo = -intervalo();
  let segunda = false;

  function atualizar(dt) {
    if (!Number.isFinite(dt) || dt < 0) return;
    tempo += dt;
    while (tempo >= duracao) {
      segunda = !segunda && Math.random() < 0.07;
      tempo -= segunda ? duracao + 0.09 + Math.random() * 0.09 : intervalo();
    }

    let peso = 0;
    if (tempo >= 0) {
      if (tempo < fechar) peso = suave(tempo / fechar);
      else if (tempo < fechar + pausa) peso = 1;
      else peso = suave((duracao - tempo) / abrir);
    }
    for (const { pesos, indice } of alvos) pesos[indice] = peso;
  }

  return { atualizar };
}
