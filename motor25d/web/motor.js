// Motor 2,5D do "E Se Fosse?": personagens 2D (recortes do elenco) em cenários 3D com contorno de tinta.
// Lê /job/<id>/pacote.json (montado pelo estúdio: app/servicos/motor25d.py) e desenha quadro a quadro.
// Determinístico: window.quadro(n) devolve o quadro n como JPEG. Formato do pacote: motor25d/README.md.
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { BokehPass } from 'three/addons/postprocessing/BokehPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

const JOB = new URLSearchParams(location.search).get('t');
const BASE = `/job/${JOB}/`;
const P = await (await fetch(BASE + 'pacote.json')).json();
const L = P.formato?.largura || 1080, A = P.formato?.altura || 1920, FPS = P.formato?.fps || 30;
const TOTAL_Q = Math.round(P.total * FPS);

const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setSize(L, A);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;

const cena = new THREE.Scene();
cena.background = new THREE.Color('#2f6db3');
const camera = new THREE.PerspectiveCamera(42, L / A, 0.05, 120);

// ------------------------------------------------------------------ utilidades
const suave = (x) => x * x * (3 - 2 * x);
const entre = (t, a, b) => (b <= a ? 1 : Math.min(1, Math.max(0, (t - a) / (b - a))));
const mix = (a, b, k) => a + (b - a) * k;
const V = (x, y, z) => new THREE.Vector3(x, y, z);
const carregador = new THREE.TextureLoader();
function textura(arq) {
  const t = carregador.load(BASE + arq);
  t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  return t;
}

// ------------------------------------------------------------------ luz "de desenho" e tinta
const rampa = new THREE.DataTexture(new Uint8Array([95, 95, 95, 255, 178, 178, 178, 255, 255, 255, 255, 255]), 3, 1);
rampa.minFilter = rampa.magFilter = THREE.NearestFilter;
rampa.needsUpdate = true;
cena.add(new THREE.HemisphereLight('#fff6e0', '#7a5a3a', 1.6));
const toon = (cor) => new THREE.MeshToonMaterial({ color: cor, gradientMap: rampa });
const tinta = new THREE.MeshBasicMaterial({ color: '#141414', side: THREE.BackSide });

function caixa(grupo, w, h, d, cor, x, y, z, traco = 0.025) {   // caixa + casca invertida = traço de tinta
  const g = new THREE.Group();
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), toon(cor));
  m.castShadow = m.receiveShadow = true;
  g.add(m, new THREE.Mesh(new THREE.BoxGeometry(w + traco * 2, h + traco * 2, d + traco * 2), tinta));
  g.position.set(x, y, z);
  grupo.add(g);
  return g;
}
function texturaCanvas(w, h, desenhar) {
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  desenhar(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  return t;
}
function plano(grupo, w, h, tex, x, y, z, ry = 0, iluminado = true) {
  const mat = iluminado ? new THREE.MeshToonMaterial({ map: tex, gradientMap: rampa, transparent: true })
    : new THREE.MeshBasicMaterial({ map: tex });
  const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat);
  m.position.set(x, y, z); m.rotation.y = ry; m.receiveShadow = iluminado;
  grupo.add(m);
  return m;
}
function textoLousa(g, w, linhas) {
  g.fillStyle = 'rgba(255,255,255,.92)'; g.textAlign = 'center';
  g.font = 'bold 110px "DejaVu Sans", sans-serif';
  g.fillText((linhas[0] || '').slice(0, 20), w / 2, 210);
  g.fillRect(w / 2 - 420, 240, 840, 8);
  g.font = '60px "DejaVu Sans", sans-serif';
  (linhas.slice(1, 3)).forEach((l, i) => g.fillText(l.slice(0, 30), w / 2, 400 + i * 120));
}

// ------------------------------------------------------------------ cenários
// Cada cenário fica num canto do mundo (x = índice * 60): o corte de cena é um corte de câmera.
const CENARIOS = {};
const MONTAR = {
  // sala de aula em 3D de verdade (carteiras, lousa, relógio, janelas)
  'sala-de-aula'(grupo, c) {
    const piso = texturaCanvas(1024, 1024, (g, w, h) => {
      g.fillStyle = c.chao || '#c99a6c'; g.fillRect(0, 0, w, h);
      g.strokeStyle = 'rgba(80,45,20,.35)'; g.lineWidth = 4;
      for (let i = 0; i <= 8; i++) { g.beginPath(); g.moveTo(0, i * h / 8); g.lineTo(w, i * h / 8); g.stroke(); }
      for (let r = 0; r < 8; r++) for (let k = 0; k < 3; k++) {
        const x = ((r % 2) * 0.5 + k) * w / 3 + 40;
        g.beginPath(); g.moveTo(x, r * h / 8); g.lineTo(x, (r + 1) * h / 8); g.stroke();
      }
    });
    piso.wrapS = piso.wrapT = THREE.RepeatWrapping; piso.repeat.set(3, 3);
    const chao = new THREE.Mesh(new THREE.PlaneGeometry(14, 14), new THREE.MeshToonMaterial({ map: piso, gradientMap: rampa }));
    chao.rotation.x = -Math.PI / 2; chao.receiveShadow = true; grupo.add(chao);
    const parede = c.parede || '#3b78c4';
    caixa(grupo, 14, 6, 0.2, parede, 0, 3, -5.1, 0.03);
    caixa(grupo, 0.2, 6, 14, '#336cb2', -5.1, 3, 0, 0.03);
    caixa(grupo, 0.2, 6, 14, '#336cb2', 5.1, 3, 0, 0.03);
    caixa(grupo, 14, 6, 0.2, '#336cb2', 0, 3, 7.1, 0.03);
    caixa(grupo, 14, 0.18, 0.12, '#2a5d9c', 0, 0.09, -4.95, 0.02);
    const lousa = texturaCanvas(1400, 700, (g, w, h) => {
      g.fillStyle = '#7a4a26'; g.fillRect(0, 0, w, h);
      g.fillStyle = '#1f6b3e'; g.fillRect(30, 30, w - 60, h - 60);
      g.strokeStyle = '#111'; g.lineWidth = 10; g.strokeRect(30, 30, w - 60, h - 60);
      textoLousa(g, w, c.lousa || ['E SE FOSSE?']);
    });
    plano(grupo, 4.2, 2.1, lousa, -0.6, 2.35, -4.98);
    const relogio = texturaCanvas(256, 256, (g) => {
      g.fillStyle = '#e8743b'; g.beginPath(); g.arc(128, 128, 120, 0, 7); g.fill();
      g.fillStyle = '#fbe3c4'; g.beginPath(); g.arc(128, 128, 98, 0, 7); g.fill();
      g.strokeStyle = '#111'; g.lineWidth = 8; g.beginPath(); g.arc(128, 128, 120, 0, 7); g.stroke();
      g.lineWidth = 10; g.beginPath(); g.moveTo(128, 128); g.lineTo(128, 60); g.moveTo(128, 128); g.lineTo(175, 150); g.stroke();
    });
    plano(grupo, 0.8, 0.8, relogio, -0.6, 4.1, -4.97);
    const janela = texturaCanvas(512, 640, (g, w, h) => {
      g.fillStyle = '#f2c94c'; g.fillRect(0, 0, w, h);
      g.fillStyle = c.ceu || '#8fd3f4'; g.fillRect(30, 30, w - 60, h - 60);
      g.fillStyle = '#ffe14d'; g.beginPath(); g.arc(w * 0.68, h * 0.3, 55, 0, 7); g.fill();
      g.strokeStyle = '#111'; g.lineWidth = 10; g.strokeRect(30, 30, w - 60, h - 60);
      g.beginPath(); g.moveTo(w / 2, 30); g.lineTo(w / 2, h - 30); g.stroke();
    });
    plano(grupo, 2.0, 2.5, janela, 4.98, 2.4, -1.5, -Math.PI / 2);
    plano(grupo, 2.0, 2.5, janela, 4.98, 2.4, 2.0, -Math.PI / 2);
    const carteira = (x, z) => {
      caixa(grupo, 1.3, 0.08, 0.7, '#9b6a3f', x, 0.78, z);
      for (const [dx, dz] of [[-0.58, -0.28], [0.58, -0.28], [-0.58, 0.28], [0.58, 0.28]]) caixa(grupo, 0.07, 0.76, 0.07, '#7d5230', x + dx, 0.38, z + dz, 0.02);
      caixa(grupo, 1.2, 0.07, 0.32, '#9b6a3f', x, 0.45, z + 0.65);
      for (const dx of [-0.52, 0.52]) caixa(grupo, 0.06, 0.44, 0.06, '#7d5230', x + dx, 0.22, z + 0.65, 0.02);
    };
    for (const z of [-2.4, -0.8, 0.8, 2.4]) for (const x of [-2.6, 2.6]) carteira(x, z);
    caixa(grupo, 1.8, 0.9, 0.8, '#8a5a34', 2.0, 0.45, -3.6);
    caixa(grupo, 0.5, 0.35, 0.35, '#e05252', 2.4, 1.08, -3.6, 0.02);
    caixa(grupo, 0.3, 0.3, 0.3, '#f2c94c', 1.5, 1.05, -3.5, 0.02);
    return { entrada: V(1.4, 3.1, 6.6), giroMax: Math.PI, zMin: -4.6, zMax: 6.8, xMax: 4.6 };
  },
  // palco: a pintura da biblioteca vira um "fundo dobrado" (como o pano de estúdio de foto): a parte de
  // cima é a parede, a de baixo deita e vira o chão em perspectiva real. Os atores pisam no chão desenhado.
  palco(grupo, c) {
    const fundo = textura(c.imagem);
    const h0 = c.horizonte ?? 0.6;                       // onde a parede encontra o chão (fração do topo)
    const larg = 13.5, altParede = larg / (c.proporcao || 16 / 9) * h0 * 1.35, fundoZ = -4.2, prof = 9.5;
    const pedaco = (w, h, v0, v1) => {                   // plano com só uma faixa da pintura (v de baixo p/ cima)
      const g = new THREE.PlaneGeometry(w, h);
      const uv = g.attributes.uv;
      for (let i = 0; i < uv.count; i++) uv.setY(i, uv.getY(i) ? v1 : v0);
      return g;
    };
    const parede = new THREE.Mesh(pedaco(larg, altParede, 1 - h0, 1), new THREE.MeshBasicMaterial({ map: fundo }));
    parede.position.set(0, altParede / 2, fundoZ);
    const chao = new THREE.Mesh(pedaco(larg, prof, 0, 1 - h0), new THREE.MeshToonMaterial({ map: fundo, gradientMap: rampa }));
    chao.rotation.x = -Math.PI / 2; chao.position.set(0, 0, fundoZ + prof / 2); chao.receiveShadow = true;
    const resto = new THREE.Mesh(new THREE.PlaneGeometry(larg * 3, 20), toon(c.chao || '#c99a6c'));
    resto.rotation.x = -Math.PI / 2; resto.position.set(0, -0.005, fundoZ + prof + 10); resto.receiveShadow = true;
    grupo.add(parede, chao, resto);
    return { entrada: V(0.6, 2.0, 6.0), giroMax: 0.55, zMin: -1.8, zMax: 7.0, xMax: larg / 2 - 1.2 };
  },
};
Object.entries(P.cenarios || {}).forEach(([id, c], i) => {
  const grupo = new THREE.Group();
  grupo.position.set(i * 60, 0, 0);
  const tipo = MONTAR[c.tipo] ? c.tipo : 'palco';
  const limites = MONTAR[tipo](grupo, c);
  cena.add(grupo);
  // um sol por cenário (sombras dentro do cenário)
  const sol = new THREE.DirectionalLight('#fff1d0', 2.2);
  sol.position.set(i * 60 + 4, 7, 3); sol.target.position.set(i * 60, 0, 0);
  sol.castShadow = true; sol.shadow.mapSize.set(2048, 2048);
  Object.assign(sol.shadow.camera, { left: -7, right: 7, top: 7, bottom: -7, near: 1, far: 25 });
  sol.shadow.bias = -0.0008;
  cena.add(sol, sol.target);
  CENARIOS[id] = { grupo, sol, origem: grupo.position.clone(), ...limites, tipo };
});
cena.fog = new THREE.Fog('#4a86c9', 10, 26);

// ------------------------------------------------------------------ atores (recortes do elenco)
const S = 1.65;                                         // lado do recorte: personagem com ~1,45 m
const ATORES = {};
for (const [id, a] of Object.entries(P.atores || {})) {
  const esc = a.escala || 1;
  const tex = Object.fromEntries(Object.entries(a.artes || {}).map(([k, arq]) => [k, textura(arq)]));
  const primeira = tex['neutro-A'] || Object.values(tex)[0];
  const mat = new THREE.MeshBasicMaterial({ map: primeira, transparent: true, alphaTest: 0.35, side: THREE.DoubleSide });
  const carta = new THREE.Mesh(new THREE.PlaneGeometry(S * esc, S * esc), mat);
  carta.castShadow = true;
  carta.customDepthMaterial = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, map: primeira, alphaTest: 0.35 });
  carta.position.y = (S * esc) / 2 - (a.pe_px ?? 49) / 1024 * S * esc;
  const pivo = new THREE.Group(); pivo.add(carta);
  const sombra = new THREE.Mesh(new THREE.CircleGeometry(0.38 * esc, 32), new THREE.MeshBasicMaterial({ color: '#000', transparent: true, opacity: 0.28, depthWrite: false }));
  sombra.rotation.x = -Math.PI / 2; sombra.scale.set(1, 0.45, 1); sombra.position.y = 0.006;
  const raiz = new THREE.Group(); raiz.add(pivo, sombra); raiz.visible = false; cena.add(raiz);
  ATORES[id] = { id, esc, tex, mat, carta, pivo, sombra, raiz, boca: 'A', segura: 0 };
}

function cenaEm(t) {
  return (P.cenas || []).find((c) => t >= c.ini && t < c.fim) || (P.cenas || [])[P.cenas.length - 1];
}
function posicionar(t) {
  const c = cenaEm(t);
  const cen = CENARIOS[c?.cenario] || Object.values(CENARIOS)[0];
  // só o sol do cenário na tela acende (cada cenário tem o seu; todos juntos estouravam a imagem)
  for (const outro of Object.values(CENARIOS)) outro.sol.visible = outro === cen;
  for (const at of Object.values(ATORES)) {
    const p = c?.posicoes?.[at.id];
    at.raiz.visible = !!p;
    if (p) at.raiz.position.set(cen.origem.x + p[0], 0, cen.origem.z + p[1]);
  }
  return cen;
}
const cabeca = (id, alt = 1.05) => {
  const at = ATORES[id];
  if (!at || !at.raiz.visible) return null;
  return V(at.raiz.position.x, alt * at.esc, at.raiz.position.z);
};

const rostoEm = (id, t) => ((P.rostos || {})[id] || []).find((r) => t >= r.ini && t < r.fim)?.rosto || 'neutro';
const bocaEm = (id, t) => ((P.boca || {})[id] || [])[Math.round(t * FPS)] || 0;
const acaoEm = (id, t) => (P.acoes || []).filter((a) => a.ator === id && t >= a.ini && t < a.fim);

function atuar(t) {
  for (const at of Object.values(ATORES)) {
    if (!at.raiz.visible) continue;
    const rosto = rostoEm(at.id, t);
    const ab = bocaEm(at.id, t);
    let b = ab < 0.12 ? 'A' : ab < 0.45 ? 'C' : 'D';
    if (b !== at.boca && at.segura > 0) b = at.boca;     // segura 2 quadros: boca sem tremedeira
    else if (b !== at.boca) at.segura = 2;
    at.segura = Math.max(0, at.segura - 1); at.boca = b;
    const tex = at.tex[`${rosto}-${b}`] || at.tex[`${rosto}-A`] || at.tex[`neutro-${b}`] || at.tex['neutro-A'];
    if (tex && at.mat.map !== tex) { at.mat.map = tex; at.carta.customDepthMaterial.map = tex; at.mat.needsUpdate = true; }
    // respiração + sílaba + ações (pulo, susto, tremida de NPC)
    let sy = 1 + Math.sin(t * 2.3 + at.id.length) * 0.012 + ab * 0.05, sx = 1 - ab * 0.025, y = 0, x = 0;
    for (const ac of acaoEm(at.id, t)) {
      const k = entre(t, ac.ini, ac.fim);
      if (ac.tipo === 'pulo') y += Math.sin(k * Math.PI) * 0.5;
      if (ac.tipo === 'susto') { const s = Math.sin(k * Math.PI) * 0.12; sy += s; sx -= s * 0.4; }
      if (ac.tipo === 'tremida') x += Math.floor(t * 30) % 7 === 0 ? 0.06 : 0;
    }
    // andar: desloca o ator dentro da cena (fica onde chegou) com um balanço de passo
    let z = 0;
    const cenaAgora = cenaEm(t);
    for (const ac of (P.acoes || [])) {
      if (ac.ator !== at.id || ac.tipo !== 'andar' || t < ac.ini || cenaEm(ac.ini) !== cenaAgora) continue;
      const k = entre(t, ac.ini, ac.fim);
      x += (ac.dx || 0) * suave(k); z += (ac.dz || 0) * suave(k);
      if (k < 1) { y += Math.abs(Math.sin(t * 11)) * 0.05; sx *= 1 + Math.sin(t * 11) * 0.02; }
    }
    at.pivo.scale.set(sx, sy, 1);
    at.pivo.position.set(x, y, z);
    at.sombra.scale.set(1 - y * 0.8, 0.45 * (1 - y * 0.8), 1);
    // o recorte vira para a câmera só em parte: sobra perspectiva (profundidade)
    const dx = camera.position.x - at.raiz.position.x, dz = camera.position.z - at.raiz.position.z;
    at.carta.rotation.y = Math.atan2(dx, dz) * 0.8;
  }
}

// ------------------------------------------------------------------ câmera: tipos de tomada
const PLANOS = { close: [2.3, 38], medio: [3.0, 40], aberto: [4.6, 46] };
const orbita = (c, raio, ang, alt) => V(c.x + Math.sin(ang) * raio, alt, c.z + Math.cos(ang) * raio);
function limitar(cen, pos) {                            // a câmera não atravessa parede nem sai do palco
  const o = cen.origem;
  pos.x = Math.min(o.x + cen.xMax, Math.max(o.x - cen.xMax, pos.x));
  pos.z = Math.min(o.z + cen.zMax, Math.max(o.z + cen.zMin, pos.z));
  pos.y = Math.max(0.6, pos.y);
  return pos;
}
function estado(i, k, prof = 0) {
  const tm = P.tomadas[i];
  const cen = posicionar(mix(tm.ini, tm.fim, Math.min(k, 0.999)));
  const giroMax = cen.giroMax;
  const clampAng = (a) => Math.max(-giroMax, Math.min(giroMax, a));
  const [raio, fov] = PLANOS[tm.plano || 'medio'] || PLANOS.medio;
  const alvoAtor = cabeca(tm.ator) || cabeca(Object.keys(ATORES).find((id) => ATORES[id].raiz.visible)) || V(cen.origem.x, 1, cen.origem.z);
  const altCam = 1.3 * (ATORES[tm.ator]?.esc || 1);
  if (tm.tipo === 'chicote' || (tm.tipo === 'impacto' && prof < 2)) {
    const mesmo = (j, tt) => j >= 0 && j < P.tomadas.length && cenaEm(tt)?.cenario === cenaEm(tm.ini + 0.001)?.cenario;
    const ant = i > 0 && mesmo(i - 1, P.tomadas[i - 1].fim - 0.001) ? estado(i - 1, 1, prof + 1) : null;
    if (tm.tipo === 'chicote') {
      const prox = mesmo(i + 1, P.tomadas[i + 1]?.ini + 0.001) ? estado(i + 1, 0, prof + 1) : ant;
      const a = ant || prox, b = prox || ant, kk = suave(k);
      return { pos: a.pos.clone().lerp(b.pos, kk), alvo: a.alvo.clone().lerp(b.alvo, suave(kk)), fov: mix(a.fov, b.fov, kk), foco: kk < 0.5 ? a.foco : b.foco, rapido: true };
    }
    const fim = { pos: limitar(cen, orbita(alvoAtor, 2.2, clampAng(tm.lado || 0), altCam + 0.15)), alvo: alvoAtor.clone().setY(alvoAtor.y + 0.12), fov: 34, foco: alvoAtor };
    const abertura = { pos: limitar(cen, orbita(alvoAtor, 4.8, clampAng(tm.lado || 0), altCam + 0.5)), alvo: alvoAtor, fov: 46, foco: alvoAtor };
    const ini = ant || abertura, kk = suave(entre(k, 0, 0.55));
    return { pos: ini.pos.clone().lerp(fim.pos, kk), alvo: ini.alvo.clone().lerp(fim.alvo, suave(entre(k, 0, 0.4))), fov: mix(ini.fov, fim.fov, suave(entre(k, 0.3, 0.7))), foco: k < 0.3 ? ini.foco : fim.foco };
  }
  if (tm.tipo === 'voo') {
    const de = cen.origem.clone().add(cen.entrada);
    const para = limitar(cen, orbita(alvoAtor, raio, clampAng(tm.lado ?? 0.2), altCam));
    const kk = suave(k);
    return { pos: de.lerp(para, kk), alvo: V(cen.origem.x - 0.5, 1.7, cen.origem.z - 4).lerp(alvoAtor, kk), fov: mix(48, fov, k), foco: alvoAtor };
  }
  if (tm.tipo === 'dois') {
    const [a, b] = (tm.atores || []).map((id) => cabeca(id, 0.9)).filter(Boolean);
    const meio = a && b ? a.clone().lerp(b, 0.5) : alvoAtor;
    const sep = a && b ? a.distanceTo(b) : 1;
    const d = Math.max(4.4, sep * 2.6 + 2.6);
    const kk = suave(k);
    const pos = limitar(cen, V(meio.x + (tm.lado || 0) * 0.6, mix(1.45, 1.75, kk), meio.z + mix(d, d * 1.22, kk)));
    return { pos, alvo: meio, fov: mix(46, 50, k), foco: meio };
  }
  // fala e orbita: gira em volta de quem fala e aproxima devagar
  const giro = tm.tipo === 'orbita' ? (tm.giro ?? 0.9) : (tm.giro ?? 0.25);
  const ang = clampAng(mix(tm.lado || 0, (tm.lado || 0) + giro, suave(k)));
  const pos = limitar(cen, orbita(alvoAtor, mix(raio * 1.12, raio, suave(k)), ang, mix(altCam + 0.05, altCam - 0.08, k)));
  return { pos, alvo: alvoAtor, fov, foco: alvoAtor };
}
function cameraEm(t) {
  let i = (P.tomadas || []).findIndex((tm) => t >= tm.ini && t < tm.fim);
  if (i < 0) i = P.tomadas.length - 1;
  const tm = P.tomadas[i];
  const r = estado(i, entre(t, tm.ini, tm.fim));
  posicionar(t);
  const tr = 0.01;                                         // câmera na mão (determinística)
  r.pos.x += Math.sin(t * 7.1) * tr; r.pos.y += Math.sin(t * 5.3 + 1) * tr;
  camera.position.copy(r.pos);
  camera.fov = r.fov; camera.updateProjectionMatrix();
  camera.lookAt(r.alvo);
  return r;
}

// ------------------------------------------------------------------ pós: profundidade, granulado, vinheta
const composer = new EffectComposer(renderer);
composer.setPixelRatio(1); composer.setSize(L, A);
composer.addPass(new RenderPass(cena, camera));
const bokeh = new BokehPass(cena, camera, { focus: 3, aperture: 0.0035, maxblur: 0.008 });
composer.addPass(bokeh);
const acabamento = new ShaderPass({
  uniforms: { tDiffuse: { value: null }, semente: { value: 0 } },
  vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
  fragmentShader: `uniform sampler2D tDiffuse; uniform float semente; varying vec2 vUv;
    float r(vec2 p){ return fract(sin(dot(p, vec2(12.9898,78.233)) + semente) * 43758.5453); }
    void main(){
      vec4 c = texture2D(tDiffuse, vUv);
      c.rgb = mix(c.rgb, c.rgb * vec3(1.04, 1.0, 0.95), 0.6);
      c.rgb = (c.rgb - 0.5) * 1.06 + 0.5;
      float v = smoothstep(0.95, 0.35, distance(vUv, vec2(0.5)));
      c.rgb *= mix(0.82, 1.0, v);
      c.rgb += (r(vUv * 1000.0) - 0.5) * 0.03;
      gl_FragColor = c;
    }`,
});
composer.addPass(acabamento);
composer.addPass(new OutputPass());

// ------------------------------------------------------------------ legenda e título
const tela = document.createElement('canvas'); tela.width = L; tela.height = A;
document.body.appendChild(tela);
const g2 = tela.getContext('2d');
function textoGrosso(txt, x, y, tam, cor, borda = 20) {
  g2.font = `900 ${tam}px "DejaVu Sans", sans-serif`;
  const largura = g2.measureText(txt).width + borda;          // encolhe para caber (nunca corta palavra)
  if (largura > L * 0.9) { tam = Math.floor(tam * (L * 0.9) / largura); borda = Math.max(10, borda * tam / 104); g2.font = `900 ${tam}px "DejaVu Sans", sans-serif`; }
  g2.textAlign = 'center'; g2.lineJoin = 'round';
  g2.lineWidth = borda; g2.strokeStyle = '#111'; g2.strokeText(txt, x, y);
  g2.fillStyle = cor; g2.fillText(txt, x, y);
}
function hud(t) {
  const p = (P.legendas || []).find((w) => t >= w.ini && t < w.fim + 0.06);
  if (p) {
    const pop = 1 + Math.max(0, 0.12 - (t - p.ini)) * 1.6;
    g2.save(); g2.translate(L / 2, A * 0.8); g2.scale(pop, pop);
    textoGrosso(String(p.texto).toUpperCase(), 0, 0, 104, p.cor || '#ffffff');
    g2.restore();
  }
  const ti = P.titulo;
  if (ti && t < ti.ate) {
    g2.globalAlpha = Math.min(1, t * 4) * (1 - entre(t, ti.ate - 0.35, ti.ate));
    (ti.linhas || []).forEach((l, i) => textoGrosso(l, L / 2, 250 + i * 100, i ? 92 : 76, i ? '#ffd23f' : '#ffffff', 16));
    g2.globalAlpha = 1;
  }
}

// ------------------------------------------------------------------ um quadro
window.quadro = (n) => {
  const t = n / FPS;
  const r = cameraEm(t);
  const sub = r.rapido ? 6 : 1;                            // desfoque de movimento nos chicotes
  g2.clearRect(0, 0, L, A);
  for (let i = 0; i < sub; i++) {
    const ti = t + (i / sub) * (0.5 / FPS);
    const ri = i ? cameraEm(ti) : r;
    atuar(ti);
    bokeh.uniforms.focus.value = camera.position.distanceTo(ri.foco || camera.position.clone().add(V(0, 0, -3)));
    acabamento.uniforms.semente.value = (n % 97) * 1.37;
    composer.render();
    g2.globalAlpha = 1 / (i + 1);
    g2.drawImage(renderer.domElement, 0, 0);
  }
  g2.globalAlpha = 1;
  hud(t);
  return tela.toDataURL('image/jpeg', 0.93);
};
window.TOTAL = TOTAL_Q;
THREE.DefaultLoadingManager.onLoad = () => { window.PRONTO = true; };
if (!Object.keys(ATORES).length && !Object.values(P.cenarios || {}).some((c) => c.imagem)) window.PRONTO = true;
