// Serviço do motor 2,5D (roda no Docker do PC; o estúdio do .24 chama pela Tailscale).
//   GET  /saude                      -> {ok, fila, rodando}
//   POST /trabalhos                  -> {id}    corpo: {pacote: {...}, arquivos: {"nome.png": "<base64>"}}
//   GET  /trabalhos/:id              -> {estado: na_fila|rodando|pronto|falhou, quadro, total, erro}
//   GET  /trabalhos/:id/video        -> o MP4 pronto
//   DELETE /trabalhos/:id            -> apaga a pasta do trabalho (o estúdio chama depois de baixar)
// Um trabalho por vez (eles disputam a mesma máquina). Pastas com mais de 24 h somem sozinhas.
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { spawn } from 'node:child_process';
import { chromium } from 'playwright';

const PORTA = Number(process.env.PORTA || 8191);
const RAIZ = path.resolve('web');
const THREE = path.resolve('node_modules/three');
const TRABALHOS = path.resolve(process.env.PASTA_TRABALHOS || '/trabalhos');
const LIMITE_CORPO = 400 * 1024 * 1024;
fs.mkdirSync(TRABALHOS, { recursive: true });

const TIPOS = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png',
  '.jpg': 'image/jpeg', '.webp': 'image/webp', '.wav': 'audio/wav', '.mp3': 'audio/mpeg', '.mp4': 'video/mp4' };
const estados = new Map();          // id -> {estado, quadro, total, erro, criado}
const fila = [];
let rodando = null;

const nomeSeguro = (n) => /^[A-Za-z0-9._-]{1,120}$/.test(n) && !n.startsWith('.');
const json = (res, cod, dados) => { res.writeHead(cod, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(dados)); };
function servirArquivo(res, arq) {
  if (!fs.existsSync(arq) || !fs.statSync(arq).isFile()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'Content-Type': TIPOS[path.extname(arq).toLowerCase()] || 'application/octet-stream',
    'Content-Length': fs.statSync(arq).size });
  fs.createReadStream(arq).pipe(res);
}
function dentro(base, rel) {
  const alvo = path.resolve(base, '.' + path.sep + rel);
  return alvo.startsWith(base + path.sep) ? alvo : null;
}
function lerCorpo(req) {
  return new Promise((ok, erro) => {
    const partes = []; let tam = 0;
    req.on('data', (c) => { tam += c.length; if (tam > LIMITE_CORPO) { erro(new Error('pacote grande demais')); req.destroy(); } else partes.push(c); });
    req.on('end', () => ok(Buffer.concat(partes)));
    req.on('error', erro);
  });
}

// ------------------------------------------------------------------ render
let navegador = null;
async function abrirNavegador() {
  if (navegador?.isConnected()) return navegador;
  navegador = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  return navegador;
}
function ffmpeg(args) {
  return new Promise((ok, erro) => {
    const p = spawn('ffmpeg', ['-v', 'error', '-y', ...args]);
    let saida = '';
    p.stderr.on('data', (d) => { saida += d; });
    p.on('close', (c) => (c === 0 ? ok() : erro(new Error('ffmpeg: ' + saida.slice(-400)))));
  });
}
async function renderizar(id) {
  const est = estados.get(id);
  const pasta = path.join(TRABALHOS, id);
  const quadros = path.join(pasta, 'quadros');
  fs.mkdirSync(quadros, { recursive: true });
  est.estado = 'rodando'; est.inicio = Date.now();
  const nav = await abrirNavegador();
  const pacote = JSON.parse(fs.readFileSync(path.join(pasta, 'pacote.json'), 'utf8'));
  const { largura = 1080, altura = 1920, fps = 30 } = pacote.formato || {};
  const pagina = await nav.newPage({ viewport: { width: largura, height: altura } });
  const errosPagina = [];
  pagina.on('pageerror', (e) => errosPagina.push(String(e)));
  try {
    await pagina.goto(`http://127.0.0.1:${PORTA}/motor/index.html?t=${id}`);
    await pagina.waitForFunction(() => window.PRONTO === true, null, { timeout: 120000 })
      .catch(() => { throw new Error('o motor não carregou: ' + (errosPagina[0] || 'tempo esgotado')); });
    est.total = await pagina.evaluate(() => window.TOTAL);
    for (let n = 0; n < est.total; n++) {
      const dados = await pagina.evaluate((k) => window.quadro(k), n);
      fs.writeFileSync(path.join(quadros, `q${String(n).padStart(5, '0')}.jpg`), Buffer.from(dados.split(',')[1], 'base64'));
      est.quadro = n + 1;
      if (est.cancelado) throw new Error('cancelado');
    }
  } finally {
    await pagina.close().catch(() => {});
  }
  est.estado = 'montando';
  const video = path.join(pasta, 'video.mp4');
  const audio = pacote.audio && nomeSeguro(pacote.audio) ? path.join(pasta, pacote.audio) : null;
  // sons sincronizados (whoosh do chicote, pancada da onomatopeia, passos): entram por cima da mixagem
  const sons = (pacote.sons || []).filter((s) => nomeSeguro(s.arquivo || '') && fs.existsSync(path.join(pasta, s.arquivo)));
  const temAudio = audio && fs.existsSync(audio);
  const entradas = [], filtros = [];
  if (temAudio && sons.length) {
    sons.forEach((s, i) => {
      entradas.push('-i', path.join(pasta, s.arquivo));
      const ms = Math.max(0, Math.round((s.t || 0) * 1000));
      filtros.push(`[${i + 2}:a]aformat=channel_layouts=stereo,adelay=${ms}|${ms},volume=${Number(s.volume ?? 0.5).toFixed(2)}[s${i}]`);
    });
    filtros.push(`[1:a]aformat=channel_layouts=stereo[base]`);
    filtros.push(`[base]${sons.map((_, i) => `[s${i}]`).join('')}amix=inputs=${sons.length + 1}:normalize=0:duration=first[a]`);
  }
  await ffmpeg(['-framerate', String(fps), '-i', path.join(quadros, 'q%05d.jpg'),
    ...(temAudio ? ['-i', audio] : []), ...entradas,
    ...(filtros.length ? ['-filter_complex', filtros.join(';'), '-map', '0:v', '-map', '[a]'] : []),
    ...(temAudio ? ['-c:a', 'aac', '-b:a', '192k', '-shortest'] : []),
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '23', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', video]);
  fs.rmSync(quadros, { recursive: true, force: true });
  est.estado = 'pronto'; est.segundos = Math.round((Date.now() - est.inicio) / 1000);
}
async function puxar() {
  if (rodando || !fila.length) return;
  const id = fila.shift();
  rodando = id;
  try { await renderizar(id); } catch (e) {
    const est = estados.get(id);
    if (est) { est.estado = 'falhou'; est.erro = String(e.message || e).slice(0, 500); }
  } finally { rodando = null; setImmediate(puxar); }
}
setInterval(() => {                                       // limpeza: trabalhos com mais de 24 h
  for (const nome of fs.readdirSync(TRABALHOS)) {
    const p = path.join(TRABALHOS, nome);
    try { if (Date.now() - fs.statSync(p).mtimeMs > 24 * 3600e3 && nome !== rodando) { fs.rmSync(p, { recursive: true, force: true }); estados.delete(nome); } } catch {}
  }
}, 3600e3);

// ------------------------------------------------------------------ HTTP
http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://x');
  const caminho = decodeURIComponent(url.pathname);
  try {
    if (caminho === '/saude') return json(res, 200, { ok: true, fila: fila.length, rodando });
    if (req.method === 'POST' && caminho === '/trabalhos') {
      const corpo = JSON.parse((await lerCorpo(req)).toString('utf8'));
      if (!corpo.pacote || typeof corpo.pacote !== 'object') return json(res, 400, { erro: 'falta o pacote' });
      const id = crypto.randomBytes(8).toString('hex');
      const pasta = path.join(TRABALHOS, id);
      fs.mkdirSync(pasta, { recursive: true });
      for (const [nome, b64] of Object.entries(corpo.arquivos || {})) {
        if (!nomeSeguro(nome)) return json(res, 400, { erro: `nome de arquivo recusado: ${nome}` });
        fs.writeFileSync(path.join(pasta, nome), Buffer.from(b64, 'base64'));
      }
      fs.writeFileSync(path.join(pasta, 'pacote.json'), JSON.stringify(corpo.pacote));
      estados.set(id, { estado: 'na_fila', quadro: 0, total: 0, erro: '', criado: Date.now() });
      fila.push(id);
      setImmediate(puxar);
      return json(res, 202, { id, posicao: fila.length });
    }
    const m = caminho.match(/^\/trabalhos\/([a-f0-9]{16})(\/video)?$/);
    if (m) {
      const est = estados.get(m[1]);
      if (!est) return json(res, 404, { erro: 'trabalho não existe (o serviço reiniciou?)' });
      if (req.method === 'DELETE') {
        est.cancelado = true;
        const i = fila.indexOf(m[1]); if (i >= 0) fila.splice(i, 1);
        if (rodando !== m[1]) { fs.rmSync(path.join(TRABALHOS, m[1]), { recursive: true, force: true }); estados.delete(m[1]); }
        return json(res, 200, { ok: true });
      }
      if (m[2]) return est.estado === 'pronto' ? servirArquivo(res, path.join(TRABALHOS, m[1], 'video.mp4')) : json(res, 409, { erro: 'ainda não está pronto' });
      return json(res, 200, { id: m[1], ...est, posicao: fila.indexOf(m[1]) + 1 || null });
    }
    // arquivos do motor, do three.js e do trabalho (só leitura, sem sair das pastas)
    if (caminho.startsWith('/motor/')) { const a = dentro(RAIZ, caminho.slice(7)); return a ? servirArquivo(res, a) : json(res, 404, {}); }
    if (caminho.startsWith('/vendor/three/')) { const a = dentro(THREE, caminho.slice(14)); return a ? servirArquivo(res, a) : json(res, 404, {}); }
    const j = caminho.match(/^\/job\/([a-f0-9]{16})\/(.+)$/);
    if (j) { const a = dentro(path.join(TRABALHOS, j[1]), j[2]); return a ? servirArquivo(res, a) : json(res, 404, {}); }
    json(res, 404, { erro: 'não existe' });
  } catch (e) {
    json(res, 500, { erro: String(e.message || e).slice(0, 300) });
  }
}).listen(PORTA, '0.0.0.0', () => console.log(`motor 2,5D na porta ${PORTA}`));
