// Motor 2,5D do "E Se Fosse?": personagens 2D (recortes do elenco) em cenários 3D com contorno de tinta.
// Lê /job/<id>/pacote.json (montado pelo estúdio: app/servicos/motor25d.py) e desenha quadro a quadro.
// Determinístico: window.quadro(n) devolve o quadro n como JPEG. Formato do pacote: motor25d/README.md.
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { BokehPass } from 'three/addons/postprocessing/BokehPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { objeto as molaObjeto } from './mola.js';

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
function caber(g, txt, maxW, tam, peso = 'bold') {           // a maior fonte em que o texto cabe
  let t2 = tam;
  do { g.font = `${peso} ${t2}px "DejaVu Sans", sans-serif`; t2 -= 4; } while (g.measureText(txt).width > maxW && t2 > 24);
}
function quebrar(g, txt, maxW, tam) {                         // até 2 linhas, cada uma cabendo
  const pal = String(txt || '').split(/\s+/).filter(Boolean);
  caber(g, txt, maxW, tam);
  if (g.measureText(txt).width <= maxW || pal.length < 2) return [txt];
  let melhor = [txt], pior = Infinity;
  for (let i = 1; i < pal.length; i++) {
    const a = pal.slice(0, i).join(' '), b = pal.slice(i).join(' ');
    const d = Math.abs(a.length - b.length);
    if (d < pior) { pior = d; melhor = [a, b]; }
  }
  return melhor;
}
function textoLousa(g, w, linhas) {
  g.fillStyle = 'rgba(255,255,255,.92)'; g.textAlign = 'center';
  const titulo = quebrar(g, linhas[0] || '', w - 160, 110);
  const tamT = titulo.length > 1 ? 82 : 110;
  titulo.forEach((l, i) => { caber(g, l, w - 160, tamT); g.fillText(l, w / 2, 190 + i * (tamT + 12)); });
  const yLinha = 190 + (titulo.length - 1) * (tamT + 12) + 34;
  g.fillRect(w / 2 - 420, yLinha, 840, 8);
  (linhas.slice(1, 3)).forEach((l, i) => { caber(g, l, w - 200, 60, 'normal'); g.fillText(l, w / 2, yLinha + 130 + i * 110); });
}

// ------------------------------------------------------------------ cenário vivo
// Coisas que se mexem sozinhas no cenário (nuvens, pássaros, folhas, poeira na luz, ponteiros).
// Tudo calculado a partir do tempo: o mesmo quadro sai sempre igual.
const ANIMAR = [];
const semente = (i) => { const x = Math.sin(i * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
function spriteCanvas(w, h, desenhar) {
  const tex = texturaCanvas(w, h, desenhar);
  return new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false }));
}
const NUVEM = (g, w, h) => {
  g.fillStyle = '#ffffff'; g.strokeStyle = '#1a1a1a'; g.lineWidth = 7;
  const bolas = [[0.3, 0.6, 0.22], [0.5, 0.45, 0.28], [0.7, 0.6, 0.2], [0.5, 0.66, 0.24]];
  g.beginPath(); bolas.forEach(([x, y, r]) => { g.moveTo(x * w + r * w, y * h); g.arc(x * w, y * h, r * w, 0, 7); }); g.stroke();
  bolas.forEach(([x, y, r]) => { g.beginPath(); g.arc(x * w, y * h, r * w - 3, 0, 7); g.fill(); });
};
const PASSARO = (g, w, h) => {
  g.strokeStyle = '#1a1a1a'; g.lineWidth = 9; g.lineCap = 'round';
  g.beginPath(); g.moveTo(8, h * 0.35); g.quadraticCurveTo(w * 0.28, h * 0.05, w / 2, h * 0.6);
  g.quadraticCurveTo(w * 0.72, h * 0.05, w - 8, h * 0.35); g.stroke();
};
const BOLINHA = (g, w, h) => {
  const gr = g.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, w / 2);
  gr.addColorStop(0, 'rgba(255,255,255,0.9)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = gr; g.fillRect(0, 0, w, h);
};
const FOLHA = (g, w, h) => {
  g.fillStyle = '#e8a23a'; g.strokeStyle = '#1a1a1a'; g.lineWidth = 3;
  g.beginPath(); g.ellipse(w / 2, h / 2, w * 0.42, h * 0.22, 0.6, 0, 7); g.fill(); g.stroke();
};
function particulas(grupo, n, tex, tam, caixa, mover) {
  const geo = new THREE.BufferGeometry();
  const pos = new Float32Array(n * 3);
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const pts = new THREE.Points(geo, new THREE.PointsMaterial({ map: tex, size: tam, transparent: true, depthWrite: false, sizeAttenuation: true }));
  grupo.add(pts);
  ANIMAR.push((t) => {
    for (let i = 0; i < n; i++) {
      const [x, y, z] = mover(i, t, caixa);
      pos[i * 3] = x; pos[i * 3 + 1] = y; pos[i * 3 + 2] = z;
    }
    geo.attributes.position.needsUpdate = true;
  });
}
function vivo(grupo, c, limites) {
  const externo = c.ambiente === 'externo';
  if (externo) {
    // nuvens passando no alto e pássaros cruzando o céu
    for (let i = 0; i < 4; i++) {
      const nuvem = spriteCanvas(512, 300, NUVEM);
      const largura = 1.6 + semente(i) * 1.4;
      nuvem.scale.set(largura, largura * 0.58, 1);
      grupo.add(nuvem);
      ANIMAR.push((t) => {
        const faixa = 16;
        nuvem.position.set(((semente(i + 9) * faixa + t * (0.12 + semente(i) * 0.12)) % faixa) - faixa / 2, 4.3 + semente(i + 3) * 1.3, -3.9 + i * 0.02);
      });
    }
    for (let i = 0; i < 3; i++) {
      const ave = spriteCanvas(128, 64, PASSARO);
      grupo.add(ave);
      ANIMAR.push((t) => {
        const ciclo = 9 + i * 2.3, k = ((t + i * 3.1) % ciclo) / ciclo;
        ave.position.set(mix(-7, 7, k), 4.6 + Math.sin(k * 6 + i) * 0.3 + i * 0.35, -3.6);
        const bate = 0.55 + Math.abs(Math.sin(t * 9 + i)) * 0.45;
        ave.scale.set(0.42, 0.21 * bate, 1);
      });
    }
    // folhas caindo devagar, girando
    particulas(grupo, 26, texturaCanvas(64, 64, FOLHA), 0.16, limites, (i, t) => {
      const queda = (t * (0.35 + semente(i) * 0.25) + semente(i + 7) * 5) % 5;
      return [mix(-5, 5, semente(i + 1)) + Math.sin(t * 1.3 + i) * 0.4, 4.6 - queda, mix(-3, 3, semente(i + 2))];
    });
    if (c.noite) {
      // estrelas no alto do céu
      particulas(grupo, 40, texturaCanvas(64, 64, BOLINHA), 0.09, limites, (i, t) => [
        mix(-7, 7, semente(i + 21)), 5.2 + semente(i + 22) * 2.2 + Math.sin(t * (1.5 + semente(i)) + i) * 0.02, -3.95]);
    }
  } else {
    // poeira flutuando na luz (dá volume ao ar do ambiente)
    particulas(grupo, 70, texturaCanvas(64, 64, BOLINHA), 0.05, limites, (i, t) => [
      mix(-4.5, 4.5, semente(i)) + Math.sin(t * 0.3 + i) * 0.25,
      0.3 + ((semente(i + 4) * 3.2 + t * (0.04 + semente(i + 2) * 0.05)) % 3.2),
      mix(-3.5, 4, semente(i + 8)) + Math.cos(t * 0.25 + i) * 0.2]);
  }
  if (c.fumaca) {
    // fumaça subindo da panela: cresce e some
    for (let i = 0; i < 6; i++) {
      const bolo = spriteCanvas(128, 128, BOLINHA);
      grupo.add(bolo);
      ANIMAR.push((t) => {
        const k = (t * 0.35 + i / 6) % 1;
        bolo.position.set(2.4 + Math.sin(t * 1.1 + i) * 0.15 * (1 + k * 2), 1.3 + k * 2.2, -3.4);
        bolo.scale.setScalar(0.3 + k * 0.9);
        bolo.material.opacity = 0.55 * (1 - k);
      });
    }
  }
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
      g.fillStyle = '#111'; g.beginPath(); g.arc(128, 128, 10, 0, 7); g.fill();
    });
    plano(grupo, 0.8, 0.8, relogio, -0.6, 4.1, -4.97);
    const ponteiro = (comp, larg) => {
      const m = new THREE.Mesh(new THREE.PlaneGeometry(larg, comp), new THREE.MeshBasicMaterial({ color: '#111' }));
      m.geometry.translate(0, comp / 2, 0);
      m.position.set(-0.6, 4.1, -4.95);
      grupo.add(m);
      return m;
    };
    const horas = ponteiro(0.2, 0.035), minutos = ponteiro(0.29, 0.022);
    ANIMAR.push((t) => { minutos.rotation.z = -t * 0.9; horas.rotation.z = -1.1 - t * 0.075; });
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
  vivo(grupo, c, limites);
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

// ------------------------------------------------------------------ céu passando o tempo
// A mesma luz do 2D (app/servicos/ceu.py): multiplica a cor do CENÁRIO (pintura, paredes, chão, neblina)
// pela cor do céu com a força do pacote. Personagens e objetos ficam com a cor deles, como no 2D.
const TINGIR = [];
{
  const vistos = new Set();
  for (const c of Object.values(CENARIOS)) c.grupo.traverse((o) => {
    for (const m of [].concat(o.material || [])) {
      if (m.color && !vistos.has(m)) { vistos.add(m); TINGIR.push({ m, cor: m.color.clone() }); }
    }
  });
}
const NEBLINA = cena.fog.color.clone();
function tomCeu(t) {
  const pts = P.ceu || [];
  if (!pts.length) return null;
  const i = pts.findIndex((p) => p.t > t);
  const hex = (c) => [1, 3, 5].map((j) => parseInt(c.slice(j, j + 2), 16));
  if (i <= 0) { const p = i === 0 ? pts[0] : pts[pts.length - 1]; return { cor: hex(p.cor), forca: p.forca }; }
  const a = pts[i - 1], b = pts[i], k = (t - a.t) / Math.max(0.001, b.t - a.t);
  const ca = hex(a.cor), cb = hex(b.cor);
  return { cor: ca.map((v, j) => mix(v, cb[j], k)), forca: mix(a.forca, b.forca, k) };
}
const _fator = new THREE.Color();
function ceu(t) {
  const c = tomCeu(t);
  if (!c) return;                                        // pacote antigo: nada muda
  // fator em sRGB (como no 2D) levado para o espaço linear das cores do three.js
  const f = c.cor.map((v) => Math.pow(1 - c.forca + c.forca * v / 255, 2.2));
  _fator.setRGB(f[0], f[1], f[2]);
  for (const { m, cor } of TINGIR) m.color.copy(cor).multiply(_fator);
  cena.fog.color.copy(NEBLINA).multiply(_fator);
}

// ------------------------------------------------------------------ objetos de cena (mola, pulo, giro, queda)
// Ficam no chão do cenário: x da tela vira o lado do palco, y vira o fundo. As curvas são as do 2D (mola.js).
const M_POR_TELA = 3.0;                                  // 1 tela de altura no 2D ~ 3 m aqui (personagem ~1,45 m)
for (const o of (P.objetos || [])) {
  const cen = CENARIOS[o.cenario] || Object.values(CENARIOS)[0];
  if (!cen) continue;
  const tex = textura(o.imagem);
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, alphaTest: 0.2 }));
  sprite.center.set(0.5, 0);                             // apoiado pelo pé, como no 2D
  sprite.visible = false;
  cen.grupo.add(sprite);
  const lugar = (x, y) => [(x - 0.5) * 4.4, (y - 0.8) * 5 - (o.palco ? 0.9 : 0)];
  ANIMAR.push((t) => {
    sprite.visible = t >= o.ini && t < o.ate && !!tex.image;
    if (!sprite.visible) return;
    const m = molaObjeto(o.acao, (t - o.ini) / Math.max(0.001, o.fim - o.ini));
    const [x0, z0] = lugar(o.x, o.y), [x1, z1] = lugar(o.x_final, o.y_final);
    const h = o.altura * M_POR_TELA, w = h * tex.image.width / tex.image.height;
    sprite.position.set(mix(x0, x1, m.p), -m.dy * M_POR_TELA, mix(z0, z1, m.p));
    sprite.scale.set(w * m.escala_x, h * m.escala_y, 1);
    sprite.material.rotation = ((o.giro || 0) + m.p * ((o.giro_final || 0) - (o.giro || 0)) + m.giro) * Math.PI / 180;
  });
}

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
// deslocamento de quem anda/corre: o ator chega e fica; a câmera usa o mesmo cálculo (acompanha)
function deslocamento(id, t) {
  const d = { x: 0, z: 0, andando: false };
  const cenaAgora = cenaEm(t);
  for (const ac of (P.acoes || [])) {
    if (ac.ator !== id || ac.tipo !== 'andar' || t < ac.ini || cenaEm(ac.ini) !== cenaAgora) continue;
    const k = entre(t, ac.ini, ac.fim);
    d.x += (ac.dx || 0) * suave(k); d.z += (ac.dz || 0) * suave(k);
    if (k < 1) d.andando = true;
  }
  return d;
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
// ponto do ator na altura pedida (fração da altura do personagem), já com o deslocamento de quem anda
function ponto(id, t, alt = 0.72) {
  const at = ATORES[id];
  if (!at || !at.raiz.visible) return null;
  const d = deslocamento(id, t);
  return V(at.raiz.position.x + d.x, alt * 1.45 * at.esc, at.raiz.position.z + d.z);
}

const rostoEm = (id, t) => ((P.rostos || {})[id] || []).find((r) => t >= r.ini && t < r.fim)?.rosto || 'neutro';
const bocaEm = (id, t) => ((P.boca || {})[id] || [])[Math.round(t * FPS)] || 0;
const acaoEm = (id, t) => (P.acoes || []).filter((a) => a.ator === id && t >= a.ini && t < a.fim);

function atuar(t) {
  for (const at of Object.values(ATORES)) {
    if (!at.raiz.visible) continue;
    // quem fica colado na câmera e não é o foco sai do caminho (senão tapa a tela num giro)
    if (focoAtual && !focoAtual.has(at.id)) {
      const dd = deslocamento(at.id, t);
      const perto = Math.hypot(camera.position.x - (at.raiz.position.x + dd.x), camera.position.z - (at.raiz.position.z + dd.z));
      if (perto < 1.25 * at.esc) { at.raiz.visible = false; continue; }
    }
    const rosto = rostoEm(at.id, t);
    const ab = bocaEm(at.id, t);
    let b = ab < 0.12 ? 'A' : ab < 0.45 ? 'C' : 'D';
    if (b !== at.boca && at.segura > 0) b = at.boca;     // segura 2 quadros: boca sem tremedeira
    else if (b !== at.boca) at.segura = 2;
    at.segura = Math.max(0, at.segura - 1); at.boca = b;
    // troca de expressão dá um "pulinho" (como no desenho animado)
    if (rosto !== at.rostoAtual) { at.rostoAtual = rosto; at.trocouEm = t; }
    const pop = at.trocouEm != null ? Math.sin(entre(t, at.trocouEm, at.trocouEm + 0.18) * Math.PI) * 0.06 : 0;
    // falando, a boca mexer vale mais que a expressão: sem a boca desta expressão, usa a de "falando"
    const bocaAberta = (r) => at.tex[`${r}-${b}`] || (b === 'C' ? at.tex[`${r}-D`] : b === 'D' ? at.tex[`${r}-C`] : null);
    const tex = (b === 'A' ? at.tex[`${rosto}-A`] : (bocaAberta(rosto) || bocaAberta('falando') || bocaAberta('neutro')))
      || at.tex[`${rosto}-A`] || at.tex[`neutro-${b}`] || at.tex['neutro-A'];
    if (tex && at.mat.map !== tex) { at.mat.map = tex; at.carta.customDepthMaterial.map = tex; at.mat.needsUpdate = true; }
    // respiração + sílaba + ações (pulo, susto, tremida de NPC)
    let sy = 1 + Math.sin(t * 2.3 + at.id.length) * 0.012 + ab * 0.05 + pop, sx = 1 - ab * 0.025 + pop * 0.5, y = 0, x = 0;
    for (const ac of acaoEm(at.id, t)) {
      const k = entre(t, ac.ini, ac.fim);
      if (ac.tipo === 'pulo') y += Math.sin(k * Math.PI) * 0.5;
      if (ac.tipo === 'susto') { const s = Math.sin(k * Math.PI) * 0.12; sy += s; sx -= s * 0.4; }
      if (ac.tipo === 'tremida') x += Math.floor(t * 30) % 7 === 0 ? 0.06 : 0;
    }
    const d = deslocamento(at.id, t);
    if (d.andando) { y += Math.abs(Math.sin(t * 11)) * 0.06; sx *= 1 + Math.sin(t * 11) * 0.03; }
    at.pivo.scale.set(sx, sy, 1);
    at.pivo.position.set(x + d.x, y, d.z);
    at.sombra.position.set(d.x, 0.006, d.z);
    at.sombra.scale.set(1 - y * 0.8, 0.45 * (1 - y * 0.8), 1);
    // o recorte vira para a câmera só em parte: sobra perspectiva (profundidade)
    const dx = camera.position.x - (at.raiz.position.x + d.x), dz = camera.position.z - (at.raiz.position.z + d.z);
    const ang = Math.atan2(dx, dz);                       // 0 = câmera de frente para o personagem
    const graus = Math.abs(ang) * 180 / Math.PI;
    // kit de ângulos: passou de ~55° para o lado, a arte vira 3/4, perfil, 3/4 de costas ou costas
    // (o outro lado é espelhado) e o recorte fica de frente para a câmera
    const vista = graus < 55 ? null : graus < 80 ? 'tres-quartos' : graus < 122 ? 'perfil' : graus < 158 ? 'tres-quartos-costas' : 'costas';
    // de lado ele continua falando: usa a boca C/D desenhada naquele ângulo (se existir)
    const texVista = vista && ((b !== 'A' && (at.tex[`ang-${vista}-${b}`] || at.tex[`ang-${vista}-${b === 'C' ? 'D' : 'C'}`]))
      || at.tex[`ang-${vista}`]);
    if (texVista) {
      if (at.mat.map !== texVista) { at.mat.map = texVista; at.carta.customDepthMaterial.map = texVista; at.mat.needsUpdate = true; }
      at.carta.rotation.y = ang;
      at.carta.scale.x = ang > 0 ? -1 : 1;
    } else {
      at.carta.rotation.y = ang * 0.8;
      at.carta.scale.x = 1;
    }
  }
}

// ------------------------------------------------------------------ câmera: enquadramento calculado
// A distância sai do que precisa caber no quadro (meia largura e meia altura, em metros) e do formato:
// no vertical (Shorts) manda a largura, no horizontal (YouTube) manda a altura. Assim ninguém fica de fora.
const ASPECTO = L / A;
const PLANOS = {
  close: { meiaL: 0.42, meiaA: 0.40, fov: 36, alt: 0.82 },
  medio: { meiaL: 0.62, meiaA: 0.62, fov: 40, alt: 0.68 },
  aberto: { meiaL: 0.95, meiaA: 0.92, fov: 46, alt: 0.55 },
};
function distanciaParaCaber(meiaL, meiaA, fov) {
  const tv = Math.tan((fov * Math.PI / 180) / 2);
  return Math.max(meiaL / (tv * ASPECTO), meiaA / tv) + 0.15;
}
const orbita = (c, raio, ang, alt) => V(c.x + Math.sin(ang) * raio, alt, c.z + Math.cos(ang) * raio);
function limitar(cen, pos) {                            // a câmera não atravessa parede nem sai do palco
  const o = cen.origem;
  pos.x = Math.min(o.x + cen.xMax, Math.max(o.x - cen.xMax, pos.x));
  pos.z = Math.min(o.z + cen.zMax, Math.max(o.z + cen.zMin, pos.z));
  pos.y = Math.max(0.6, pos.y);
  return pos;
}
function enquadrar(cen, alvo, plano, ang, esc = 1, empurra = 0) {
  const p = PLANOS[plano] || PLANOS.medio;
  const d = distanciaParaCaber(p.meiaL * esc, p.meiaA * esc, p.fov) * (1 + empurra);
  const foco = alvo.clone();
  return { pos: limitar(cen, orbita(foco, d, ang, foco.y + 0.18 * esc)), alvo: foco, fov: p.fov, foco };
}
function estado(i, k, prof = 0) {
  const tm = P.tomadas[i];
  const tt = mix(tm.ini, tm.fim, Math.min(k, 0.999));
  const cen = posicionar(tt);
  const giroMax = cen.giroMax;
  const clampAng = (a) => Math.max(-giroMax, Math.min(giroMax, a));
  const plano = tm.plano || 'medio';
  const esc = ATORES[tm.ator]?.esc || 1;
  const visivel = Object.keys(ATORES).find((id) => ATORES[id].raiz.visible);
  const alvoAtor = ponto(tm.ator, tt, (PLANOS[plano] || PLANOS.medio).alt) || ponto(visivel, tt) || V(cen.origem.x, 1, cen.origem.z);
  if (tm.tipo === 'chicote' || (tm.tipo === 'impacto' && prof < 2)) {
    const mesmo = (j, t2) => j >= 0 && j < P.tomadas.length && cenaEm(t2)?.cenario === cenaEm(tm.ini + 0.001)?.cenario;
    const ant = i > 0 && mesmo(i - 1, P.tomadas[i - 1].fim - 0.001) ? estado(i - 1, 1, prof + 1) : null;
    if (tm.tipo === 'chicote') {
      const prox = mesmo(i + 1, P.tomadas[i + 1]?.ini + 0.001) ? estado(i + 1, 0, prof + 1) : ant;
      const a = ant || prox, b = prox || ant, kk = suave(k);
      return { pos: a.pos.clone().lerp(b.pos, kk), alvo: a.alvo.clone().lerp(b.alvo, suave(kk)), fov: mix(a.fov, b.fov, kk), foco: kk < 0.5 ? a.foco : b.foco, rapido: true };
    }
    const rosto = ponto(tm.ator, tt, 0.84) || alvoAtor;
    const fim = enquadrar(cen, rosto, 'close', clampAng(tm.lado || 0), esc, -0.12);
    fim.fov = 34;
    const abertura = enquadrar(cen, alvoAtor, 'aberto', clampAng(tm.lado || 0), esc, 0.2);
    const ini = ant || abertura, kk = suave(entre(k, 0, 0.55));
    return { pos: ini.pos.clone().lerp(fim.pos, kk), alvo: ini.alvo.clone().lerp(fim.alvo, suave(entre(k, 0, 0.4))), fov: mix(ini.fov, fim.fov, suave(entre(k, 0.3, 0.7))), foco: k < 0.3 ? ini.foco : fim.foco };
  }
  if (tm.tipo === 'voo') {
    const de = cen.origem.clone().add(cen.entrada);
    const para = enquadrar(cen, alvoAtor, plano, clampAng(tm.lado ?? 0.2), esc);
    const kk = suave(k);
    return { pos: de.lerp(para.pos, kk), alvo: V(cen.origem.x - 0.5, 1.7, cen.origem.z - 4).lerp(para.alvo, kk), fov: mix(48, para.fov, k), foco: para.foco };
  }
  if (tm.tipo === 'dois') {
    const pts = (tm.atores || []).map((id) => ponto(id, tt, 0.55)).filter(Boolean);
    if (!pts.length) pts.push(alvoAtor);
    const minX = Math.min(...pts.map((p) => p.x)), maxX = Math.max(...pts.map((p) => p.x));
    const meio = V((minX + maxX) / 2, 0.8, pts.reduce((s, p) => s + p.z, 0) / pts.length);
    const fov = 44;
    const d = distanciaParaCaber((maxX - minX) / 2 + 0.75, 0.95, fov) * mix(1.1, 0.96, suave(k));   // aproxima devagar
    const pos = limitar(cen, V(meio.x + (tm.lado || 0) * 0.5, mix(1.3, 1.55, suave(k)), meio.z + d));
    return { pos, alvo: meio, fov, foco: meio };
  }
  // fala: câmera parada (só uma aproximação lenta); órbita: a volta grande dos momentos fortes.
  // Nas duas, a câmera acompanha se o personagem andar ou correr.
  const orbitando = tm.tipo === 'orbita';
  const giro = orbitando ? (tm.giro ?? 1.7) : (tm.giro ?? 0);
  const ang = clampAng(mix(tm.lado || 0, (tm.lado || 0) + giro, suave(k)));
  return enquadrar(cen, alvoAtor, plano, ang, esc, orbitando ? mix(0.15, 0, suave(k)) : mix(0.05, 0, k));
}
let tremor = 0;
let focoAtual = null;                                      // quem a tomada está mostrando (não some)
function cameraEm(t) {
  let i = (P.tomadas || []).findIndex((tm) => t >= tm.ini && t < tm.fim);
  if (i < 0) i = P.tomadas.length - 1;
  const tm = P.tomadas[i];
  const r = estado(i, entre(t, tm.ini, tm.fim));
  focoAtual = new Set([tm.ator, ...(tm.atores || [])].filter(Boolean));
  posicionar(t);
  tremor = tremorEm(t);
  const tr = 0.004 + tremor;                               // quase parada; treme só nos efeitos                                // câmera na mão (determinística) + tremor dos efeitos
  r.pos.x += Math.sin(t * 7.1 + (tremor ? t * 40 : 0)) * tr; r.pos.y += Math.sin(t * 5.3 + 1 + (tremor ? t * 37 : 0)) * tr;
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
      c.rgb += (r(vUv * 1000.0) - 0.5) * 0.018;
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
// efeitos: onomatopeia em estouro de quadrinho, confete, linhas de velocidade, clarão (o tremor vai na câmera)
const EFEITOS = [...(P.efeitos || [])];
for (const tm of (P.tomadas || [])) {                       // chicote e impacto ganham efeitos sozinhos
  if (tm.tipo === 'chicote') EFEITOS.push({ tipo: 'linhas', ini: tm.ini, fim: tm.fim + 0.05 });
  if (tm.tipo === 'impacto') {
    EFEITOS.push({ tipo: 'tremor', ini: tm.ini + 0.35, fim: tm.ini + 0.7, forca: 0.05 });
    EFEITOS.push({ tipo: 'linhas', ini: tm.ini, fim: tm.ini + 0.45 });
    EFEITOS.push({ tipo: 'clarao', ini: tm.ini + 0.3, fim: tm.ini + 0.45 });
  }
}
const ativos = (t, tipo) => EFEITOS.filter((e) => e.tipo === tipo && t >= e.ini && t < e.fim);
function tremorEm(t) {
  return ativos(t, 'tremor').reduce((s, e) => s + (e.forca || 0.04) * Math.sin(entre(t, e.ini, e.fim) * Math.PI), 0);
}
function estouro(x, y, raio, pontas, cor, giro) {
  g2.save(); g2.translate(x, y); g2.rotate(giro);
  g2.beginPath();
  for (let i = 0; i < pontas * 2; i++) {
    const r = i % 2 ? raio * 0.62 : raio * (1 + semente(i) * 0.15);
    const a = (i / (pontas * 2)) * Math.PI * 2;
    g2.lineTo(Math.cos(a) * r, Math.sin(a) * r);
  }
  g2.closePath(); g2.fillStyle = cor; g2.fill(); g2.lineWidth = 10; g2.strokeStyle = '#111'; g2.stroke();
  g2.restore();
}
function efeitos2d(t) {
  for (const e of ativos(t, 'linhas')) {                  // linhas de velocidade saindo do centro
    const a = Math.sin(entre(t, e.ini, e.fim) * Math.PI) * 0.55;
    g2.save(); g2.globalAlpha = a; g2.strokeStyle = '#ffffff'; g2.lineCap = 'round';
    for (let i = 0; i < 36; i++) {
      const ang = (i / 36) * Math.PI * 2 + semente(i) * 0.1, r0 = Math.max(L, A) * (0.32 + semente(i + 5) * 0.12);
      g2.lineWidth = 4 + semente(i + 2) * 10;
      g2.beginPath(); g2.moveTo(L / 2 + Math.cos(ang) * r0, A / 2 + Math.sin(ang) * r0);
      g2.lineTo(L / 2 + Math.cos(ang) * Math.max(L, A), A / 2 + Math.sin(ang) * Math.max(L, A)); g2.stroke();
    }
    g2.restore();
  }
  for (const e of ativos(t, 'clarao')) {
    g2.save(); g2.globalAlpha = Math.sin(entre(t, e.ini, e.fim) * Math.PI) * 0.5; g2.fillStyle = '#fff'; g2.fillRect(0, 0, L, A); g2.restore();
  }
  for (const e of ativos(t, 'confete')) {
    const k = t - e.ini;
    for (let i = 0; i < 110; i++) {
      const x = semente(i) * L + Math.sin(k * 3 + i) * 30, y = -40 + ((semente(i + 3) * A * 0.4 + k * (380 + semente(i + 1) * 420)) % (A + 80));
      g2.save(); g2.translate(x, y); g2.rotate(k * 6 + i);
      g2.fillStyle = ['#ff4d6d', '#ffd23f', '#7cf08a', '#7fd3ff', '#c3a6ff'][i % 5];
      g2.fillRect(-9, -5, 18, 10); g2.restore();
    }
  }
  for (const e of ativos(t, 'onomatopeia')) {              // "PUF!", "BUM!" em estouro de quadrinho
    const k = entre(t, e.ini, e.fim);
    const pop = k < 0.15 ? suave(k / 0.15) * 1.15 : (k > 0.85 ? 1 - suave((k - 0.85) / 0.15) : 1);
    const x = (e.x ?? 0.5) * L, y = (e.y ?? 0.36) * A, giro = (semente(e.ini * 10) - 0.5) * 0.4;
    g2.save(); g2.translate(x, y); g2.scale(pop, pop); g2.translate(-x, -y);
    estouro(x, y, Math.min(L, A) * 0.24, 12, e.cor || '#ffd23f', giro);
    g2.save(); g2.translate(x, y); g2.rotate(giro * 0.6);
    textoGrosso(String(e.texto || '').toUpperCase(), 0, Math.min(L, A) * 0.04, Math.min(L, A) * 0.12, '#ff4d6d', 18);
    g2.restore(); g2.restore();
  }
}
// fecho: selo redondo do canal flutuando + nome; nas novelinhas, "CONTINUA…" também
let imgLogo = null;
if (P.final?.logo) { imgLogo = new Image(); imgLogo.src = BASE + P.final.logo; }
function fecho(t) {
  const f = P.final;
  if (!f || !imgLogo?.complete || t < f.ini) return;
  const k = t - f.ini;
  const entra = k < 0.35 ? 1 - Math.pow(1 - k / 0.35, 3) * 1.0 : 1;          // pop de entrada
  const sobra = k < 0.35 ? Math.sin((k / 0.35) * Math.PI) * 0.12 : 0;
  const esc = Math.max(0.01, entra + sobra);
  const raio = Math.min(L, A) * (L > A ? 0.17 : 0.24);
  const cx = L / 2, cy = A * (L > A ? 0.4 : 0.36) + Math.sin(k * 2.6) * raio * 0.08;   // flutua
  g2.save(); g2.translate(cx, cy); g2.rotate(Math.sin(k * 1.9) * 0.06); g2.scale(esc, esc);
  g2.beginPath(); g2.arc(0, 0, raio + 12, 0, Math.PI * 2); g2.fillStyle = '#111'; g2.fill();
  g2.beginPath(); g2.arc(0, 0, raio, 0, Math.PI * 2); g2.save(); g2.clip();
  g2.drawImage(imgLogo, -raio, -raio, raio * 2, raio * 2); g2.restore();
  g2.restore();
  if (k > 0.25) {
    const a = Math.min(1, (k - 0.25) / 0.25);
    g2.save(); g2.globalAlpha = a;
    textoGrosso(f.texto || '', cx, cy + raio + Math.min(L, A) * 0.13, Math.min(L, A) * 0.1, '#ffd23f', 18);
    if (f.continua) {
      const pontos = '.'.repeat(1 + Math.floor(k * 3) % 3);
      textoGrosso('CONTINUA' + pontos, cx, cy + raio + Math.min(L, A) * 0.25 + Math.sin(k * 3.1) * 8, Math.min(L, A) * 0.085, '#ffffff', 16);
    }
    g2.restore();
  }
}
function hud(t) {
  efeitos2d(t);
  fecho(t);
  const p = (P.legendas || []).find((w) => t >= w.ini && t < w.fim + 0.06);
  if (p) {
    const pop = 1 + Math.max(0, 0.12 - (t - p.ini)) * 1.6;
    g2.save(); g2.translate(L / 2, A * (L > A ? 0.86 : 0.8)); g2.scale(pop, pop);
    textoGrosso(String(p.texto).toUpperCase(), 0, 0, L > A ? 84 : 104, p.cor || '#ffffff');
    g2.restore();
  }
  const ti = P.titulo;
  if (ti && t < ti.ate) {
    g2.globalAlpha = Math.min(1, t * 4) * (1 - entre(t, ti.ate - 0.35, ti.ate));
    const topo = L > A ? 140 : 250, passo = L > A ? 90 : 100;
    (ti.linhas || []).forEach((l, i) => textoGrosso(l, L / 2, topo + i * passo, i ? 92 : 76, i ? '#ffd23f' : '#ffffff', 16));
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
    ceu(ti);
    for (const f of ANIMAR) f(ti);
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
