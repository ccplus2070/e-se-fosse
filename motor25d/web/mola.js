// Como um objeto entra na cena (mola, pulo, giro, queda com "boing").
// CÓPIA das fórmulas de app/servicos/mola.py: o 2D e o 2,5D têm que mexer igual. Mudou lá, muda aqui.
const clamp01 = (p) => Math.min(1, Math.max(0, p));
export function suavizar(nome, p) {
  p = clamp01(p);
  if (nome === 'in') return p ** 3;
  if (nome === 'out') return 1 - (1 - p) ** 3;
  if (nome === 'back') { const c1 = 1.70158, c3 = 2.70158; return 1 + c3 * (p - 1) ** 3 + c1 * (p - 1) ** 2; }
  return p < 0.5 ? 4 * p ** 3 : 1 - (-2 * p + 2) ** 3 / 2;   // inOut
}
const ACOES = ['surge', 'pulo', 'gira', 'cai', 'desliza'];
const ARCOS = [[0.5, 0.14], [0.8, 0.06], [1.0, 0.02]];
export const normalizar = (a) => { a = String(a || '').trim().toLowerCase(); return ACOES.includes(a) ? a : 'surge'; };
const boing = (k, forca) => forca * Math.exp(-3 * k) * Math.cos(k * 2 * Math.PI);

export function objeto(acao, p) {
  acao = normalizar(acao);
  if (p >= 1) return { p: 1, escala_x: 1, escala_y: 1, giro: 0, dy: 0 };
  p = Math.max(0, p);
  const r = { p: suavizar('inOut', p), escala_x: 1, escala_y: 1, giro: 0, dy: 0 };
  if (acao === 'surge') {
    const e = Math.max(0.01, suavizar('back', p));
    Object.assign(r, { p: suavizar('out', p), escala_x: e, escala_y: e });
  } else if (acao === 'gira') {
    const e = Math.max(0.05, suavizar('back', Math.min(1, p * 1.4)));
    Object.assign(r, { p: suavizar('out', p), escala_x: e, escala_y: e, giro: 360 * (1 - suavizar('out', p)) });
  } else if (acao === 'pulo') {
    let ini = 0;
    for (const [fim, altura] of ARCOS) {
      if (p < fim) {
        const k = (p - ini) / (fim - ini);
        r.dy = -altura * Math.sin(Math.PI * k);
        if (k < 0.15 && ini > 0) { const a = 0.18 * (1 - k / 0.15); r.escala_y = 1 - a; r.escala_x = 1 + a * 0.6; }
        break;
      }
      ini = fim;
    }
    r.p = p;
  } else if (acao === 'cai') {
    const batida = 0.7;
    if (p < batida) {
      const k = suavizar('in', p / batida);
      Object.assign(r, { p: 1, dy: -(0.6 * (1 - k)), escala_y: 1 + 0.12 * k, escala_x: 1 - 0.06 * k });
    } else {
      const a = boing((p - batida) / (1 - batida), 0.32);
      Object.assign(r, { p: 1, escala_y: 1 - a, escala_x: 1 + a * 0.7 });
    }
  }
  return r;
}
