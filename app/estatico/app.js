// Estúdio E Se Fosse — portal
// Uma página só, sem dependências. Cada tela é uma função telaX(); os cliques
// passam por data-acao (delegação) e as atualizações ao vivo por relógios.

// =========================================================================
// Base
// =========================================================================

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const tela = $('#tela');

const esc = (t) => String(t ?? '').replace(/[&<>"']/g, (c) =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// Token do estúdio (quando ESTUDIO_TOKEN está definido no servidor): pedido
// uma vez e guardado neste navegador. O token humano (aprovações, apagar,
// chaves) é pedido na hora e NUNCA guardado.
const lerTokenSalvo = () => { try { return localStorage.getItem('estudio-token') || ''; } catch { return ''; } };
const SO_JULIO = new Set(['APAGAR_SO_JULIO', 'SEGREDO_SO_JULIO', 'AJUSTE_SO_JULIO', 'APROVACAO_HUMANA', 'CREDENCIAL_SO_JULIO']);

async function api(caminho, { metodo = 'GET', corpo, tokenHumano = '', tentativa = 0, cabecalhos = {} } = {}) {
  const headers = { ...cabecalhos };
  if (corpo) headers['content-type'] = 'application/json';
  const token = lerTokenSalvo();
  if (token) headers['X-Estudio-Token'] = token;
  if (tokenHumano) headers['X-Estudio-Aprovacao'] = tokenHumano;
  const r = await fetch(`/api${caminho}`, { method: metodo, headers, body: corpo ? JSON.stringify(corpo) : undefined });
  const texto = await r.text();
  let dados = null;
  try { dados = texto ? JSON.parse(texto) : null; } catch { dados = { detail: texto }; }
  if (!r.ok) {
    const codigo = dados?.erro?.codigo;
    if (r.status === 401 && codigo === 'TOKEN_AUSENTE' && tentativa < 2) {
      const novo = await pedirToken('Token do estúdio', 'O estúdio está protegido por token. Digite o ESTUDIO_TOKEN (fica guardado neste navegador).');
      if (novo) {
        try { localStorage.setItem('estudio-token', novo); } catch { /* sem armazenamento: vale só agora */ }
        return api(caminho, { metodo, corpo, tokenHumano, cabecalhos, tentativa: tentativa + 1 });
      }
    }
    if (r.status === 403 && SO_JULIO.has(codigo) && !tokenHumano && tentativa < 2) {
      const humano = await pedirToken('Confirmação do Julio', `${dados.erro.mensagem}\nDigite o token humano (ESTUDIO_TOKEN_HUMANO). Ele não é guardado.`);
      if (humano) return api(caminho, { metodo, corpo, tokenHumano: humano, cabecalhos, tentativa: tentativa + 1 });
    }
    const d = dados?.detail || dados?.erro?.mensagem;
    const dica = dados?.erro?.como_resolver ? ` ${dados.erro.como_resolver}` : '';
    const falha = new Error(typeof d === 'string' ? d + dica : `Erro ${r.status}`);
    falha.detalhes = dados?.erro?.detalhes || {};   // ex.: a lista de erros de uma cena do Laboratório
    throw falha;
  }
  return dados;
}

function pedirToken(titulo, texto, { senha = true, permitirVazio = false } = {}) {
  return new Promise((resolver) => {
    const fundo = $('#modal');
    fundo.innerHTML = `<form class="modal" role="dialog" aria-modal="true" aria-labelledby="tok-titulo">
      <h2 id="tok-titulo">${esc(titulo)}</h2><p>${esc(texto)}</p>
      <div class="campo"><input type="${senha ? 'password' : 'text'}" id="tok-valor" autocomplete="off" aria-label="${senha ? 'Token' : 'Texto'}"></div>
      <div class="acoes"><button type="button" class="btn fantasma" data-r="0">Cancelar</button>
        <button type="submit" class="btn primario">Confirmar</button></div></form>`;
    fundo.hidden = false;
    const fechar = (v) => { fundo.hidden = true; fundo.innerHTML = ''; resolver(v); };
    $('form', fundo).onsubmit = (e) => { e.preventDefault(); const v = $('#tok-valor').value.trim(); fechar(v || (permitirVazio ? '' : null)); };
    $('[data-r="0"]', fundo).onclick = () => fechar(null);
    $('#tok-valor').focus();
  });
}

const PILARES = ['Escola', 'Família', 'Jogo', 'Brasil', 'Sátira'];
const SATIRAS = ['Filmes', 'Escola', 'Jogos', 'Contos e lendas'];
// pilares novos aprovados nos Gerentes (Análises › Gerentes)
let PILARES_NOVOS = [];
api('/pilares').then((r) => { PILARES_NOVOS = (r.extras || []).map((p) => p.nome); }).catch(() => {});

function opcoesPilar(atual = 'Escola') {
  const opcao = (valor, rotulo = valor) =>
    `<option value="${esc(valor)}"${valor === atual ? ' selected' : ''}>${esc(rotulo)}</option>`;
  const satiras = SATIRAS.map((nome) => opcao(`Sátira > ${nome}`, `Sátira → ${nome}`)).join('');
  const novos = PILARES_NOVOS.filter((p) => !PILARES.includes(p) && !SATIRAS.some((n) => p === `Sátira > ${n}`));
  const anterior = atual && !PILARES.includes(atual) && !novos.includes(atual)
    && !SATIRAS.some((nome) => atual === `Sátira > ${nome}`) ? opcao(atual) : '';
  return PILARES.map((p) => opcao(p)).join('') + `<optgroup label="Tipos de sátira">${satiras}</optgroup>`
    + (novos.length ? `<optgroup label="Pilares novos">${novos.map((p) => opcao(p, p.replace(' > ', ' → '))).join('')}</optgroup>` : '')
    + anterior;
}

// ------------------------------------------------------------------ ícones
const ICONES = {
  casa: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V20h14V9.5"/><path d="M10 20v-6h4v6"/>',
  lampada: '<path d="M9 18h6M10 21h4"/><path d="M12 3a6 6 0 0 0-3.6 10.8c.6.5 1 1.2 1.1 2V16h5v-.2c.1-.8.5-1.5 1.1-2A6 6 0 0 0 12 3Z"/>',
  filme: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4"/>',
  calendario: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/>',
  imagem: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-5-5L5 21"/>',
  pessoas: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14a6 6 0 0 1 3.5 6"/>',
  musica: '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
  pulso: '<path d="M3 12h4l3-8 4 16 3-8h4"/>',
  engrenagem: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z"/>',
  mais: '<path d="M12 5v14M5 12h14"/>',
  play: '<path d="M7 4v16l13-8Z"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  conversa: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20.5l1.4-4.6A8 8 0 1 1 21 12Z"/><path d="M8.5 11h.01M12 11h.01M15.5 11h.01"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  girar: '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/>',
  enviar: '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 16v4h16v-4"/>',
  baixar: '<path d="M12 4v12M7 11l5 5 5-5"/><path d="M4 20h16"/>',
  busca: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  seta: '<path d="m9 18 6-6-6-6"/>',
  sol: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  lua: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z"/>',
  lixo: '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6"/>',
  arquivo: '<rect x="3" y="4" width="18" height="5" rx="1"/><path d="M5 9v11h14V9M10 13h4"/>',
  lapis: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 1 1 3 3L7 19l-4 1 1-4Z"/>',
  microfone: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0M12 17v5"/>',
  varinha: '<path d="m15 4 5 5L8 21l-5-5Z"/><path d="M14 5l5 5M5 3v4M3 5h4M19 15v4M17 17h4"/>',
  radar: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><path d="M12 12l6-6"/>',
  relogio: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  externo: '<path d="M14 4h6v6M20 4l-9 9"/><path d="M18 14v6H4V6h6"/>',
  alerta: '<path d="M12 3 2 20h20Z"/><path d="M12 10v4M12 17.5v.5"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>',
  livro: '<path d="M4 4h10a4 4 0 0 1 4 4v12H8a4 4 0 0 1-4-4Z"/><path d="M4 16a4 4 0 0 1 4-4h10"/>',
  claquete: '<path d="M4 11h16v9H4z"/><path d="m4 11 1.5-6L20 8l-1 3"/><path d="m8 5.5 2 4.5M13 6.5l2 4.5"/>',
  copiar: '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
  dinheiro: '<circle cx="12" cy="12" r="9"/><path d="M15 9.5c-.5-1-1.6-1.5-3-1.5-1.7 0-3 .8-3 2s1.3 1.7 3 2 3 .8 3 2-1.3 2-3 2c-1.4 0-2.5-.5-3-1.5M12 6v2M12 16v2"/>',
  disco: '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  pausa: '<path d="M8 5v14M16 5v14"/>',
  terminal: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="m7 9 3 3-3 3M13 15h4"/>',
  youtube: '<rect x="2" y="5" width="20" height="14" rx="4"/><path d="m10 9 5 3-5 3Z"/>',
};
const ic = (nome, extra = '') => `<svg class="i ${extra}" viewBox="0 0 24 24" aria-hidden="true">${ICONES[nome] || ''}</svg>`;

// ------------------------------------------------------------------ formatação
const DIAS = ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb'];
const MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
const dois = (n) => String(n).padStart(2, '0');

function dataLocal(iso) {
  if (!iso) return null;
  const d = new Date(iso);   // "2026-12-01T08:00" (sem fuso) é lido como hora local
  return isNaN(d) ? null : d;
}
function quando(iso) {
  const d = dataLocal(iso);
  if (!d) return '—';
  return `${DIAS[d.getDay()]}, ${dois(d.getDate())}/${dois(d.getMonth() + 1)} às ${dois(d.getHours())}:${dois(d.getMinutes())}`;
}
function relativo(iso) {
  const d = dataLocal(iso);
  if (!d) return '';
  const s = (Date.now() - d.getTime()) / 1000;
  if (s < 60) return 'agora';
  if (s < 3600) return `há ${Math.round(s / 60)} min`;
  if (s < 86400) return `há ${Math.round(s / 3600)} h`;
  if (s < 86400 * 30) return `há ${Math.round(s / 86400)} dia(s)`;
  return `${dois(d.getDate())}/${dois(d.getMonth() + 1)}/${d.getFullYear()}`;
}
function duracao(seg) {
  if (seg == null) return '—';
  seg = Math.round(seg);
  if (seg < 60) return `${seg}s`;
  const m = Math.floor(seg / 60), s = seg % 60;
  if (m < 60) return `${m}min ${dois(s)}s`;
  return `${Math.floor(m / 60)}h ${dois(m % 60)}min`;
}
const minSeg = (s) => s == null ? '—' : `${Math.floor(s / 60)}:${dois(Math.round(s % 60))}`;
const praInput = (iso) => (iso || '').slice(0, 16);
const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;

// =========================================================================
// Avisos, confirmação e tema
// =========================================================================

function avisar(mensagem, tipo = '') {
  const el = document.createElement('div');
  el.className = `aviso ${tipo}`;
  el.innerHTML = `${ic(tipo === 'erro' ? 'alerta' : tipo === 'bom' ? 'check' : 'info')}<span>${esc(mensagem)}</span>`;
  $('#avisos').appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transition = 'opacity .3s'; }, tipo === 'erro' ? 7000 : 4500);
  setTimeout(() => el.remove(), tipo === 'erro' ? 7400 : 4900);
}

function perguntar({ titulo, texto = '', sim = 'Confirmar', perigo = false }) {
  return new Promise((resolver) => {
    const fundo = $('#modal');
    fundo.innerHTML = `<div class="modal" role="alertdialog" aria-modal="true" aria-labelledby="modal-titulo">
      <h2 id="modal-titulo">${esc(titulo)}</h2>
      ${texto ? `<p>${esc(texto)}</p>` : ''}
      <div class="acoes">
        <button class="btn fantasma" data-r="0">Cancelar</button>
        <button class="btn ${perigo ? 'perigo cheio' : 'primario'}" data-r="1">${esc(sim)}</button>
      </div></div>`;
    fundo.hidden = false;
    const fechar = (v) => { fundo.hidden = true; fundo.innerHTML = ''; document.removeEventListener('keydown', tecla); resolver(v); };
    const tecla = (e) => { if (e.key === 'Escape') fechar(false); };
    document.addEventListener('keydown', tecla);
    fundo.onclick = (e) => {
      const b = e.target.closest('[data-r]');
      if (b) fechar(b.dataset.r === '1');
      else if (e.target === fundo) fechar(false);
    };
    $('[data-r="1"]', fundo).focus();
  });
}

function aplicarTema() {
  let t = null;
  try { t = localStorage.getItem('tema'); } catch { /* sem armazenamento */ }
  if (t) document.documentElement.dataset.tema = t; else delete document.documentElement.dataset.tema;
  const escuro = t ? t === 'escuro' : matchMedia('(prefers-color-scheme: dark)').matches;
  $('#tema').innerHTML = ic(escuro ? 'sol' : 'lua');
}
$('#tema').onclick = () => {
  const escuro = document.documentElement.dataset.tema
    ? document.documentElement.dataset.tema === 'escuro'
    : matchMedia('(prefers-color-scheme: dark)').matches;
  try { localStorage.setItem('tema', escuro ? 'claro' : 'escuro'); } catch { /* ok */ }
  aplicarTema();
};

async function ocupado(botao, fazer, rotulo = 'aguarde…') {
  const antes = botao?.innerHTML;
  if (botao) { botao.disabled = true; botao.innerHTML = `<span class="girando">${ic('girar', 'p')}</span>${esc(rotulo)}`; }
  try { return await fazer(); }
  catch (e) { avisar(e.message, 'erro'); return undefined; }
  finally { if (botao && botao.isConnected) { botao.disabled = false; botao.innerHTML = antes; } }
}

async function copiarTexto(texto) {
  try { await navigator.clipboard.writeText(texto); avisar('Copiado.', 'bom'); }
  catch { avisar('Não consegui copiar. Selecione e copie à mão.', 'erro'); }
}

// =========================================================================
// Peças reaproveitadas
// =========================================================================

function anel(fracao, estado = '', tamanho = 52) {
  const r = 22, c = 2 * Math.PI * r;
  const pct = Math.round((fracao || 0) * 100);
  return `<svg class="anel ${estado}" viewBox="0 0 52 52" width="${tamanho}" height="${tamanho}" aria-label="${pct}%">
    <circle class="fundo" cx="26" cy="26" r="${r}"/>
    <circle class="frente" cx="26" cy="26" r="${r}" stroke-dasharray="${c}" stroke-dashoffset="${c * (1 - (fracao || 0))}"/>
    ${tamanho >= 40 ? `<text x="26" y="30" text-anchor="middle">${pct}%</text>` : ''}
  </svg>`;
}

const ESTADO_TRABALHO = {
  na_fila: ['Na fila', 'amarela'], rodando: ['Produzindo', 'amarela'], pronto: ['Pronto', 'verde'],
  falhou: ['Falhou', 'vermelha'], cancelado: ['Cancelado', ''],
};

function linhaTempo(t) {
  return `<ol class="linha-tempo">${t.etapas.map((e) => `
    <li class="lt-etapa ${e.estado}">
      <span class="lt-marca">${e.estado === 'pronto' ? ic('check') : e.estado === 'rodando' ? ic('girar') : e.estado === 'falhou' ? ic('x') : ''}</span>
      <div>
        <span class="lt-nome">${esc(e.nome)}</span>
        ${e.detalhe ? `<span class="lt-detalhe">${esc(e.detalhe)}</span>` : ''}
        ${e.estado === 'rodando' && e.fracao > 0 ? `<div class="barra fina listrada"><i style="width:${Math.round(e.fracao * 100)}%"></i></div>` : ''}
      </div>
      <span class="lt-tempo">${e.segundos != null ? duracao(e.segundos) : ''}</span>
    </li>`).join('')}</ol>`;
}

function cartaoTrabalho(t, { comLinha = true, comLink = true } = {}) {
  const [rotulo, cor] = ESTADO_TRABALHO[t.estado] || [t.estado, ''];
  const vivo = t.estado === 'rodando' || t.estado === 'na_fila';
  return `<div class="trabalho" data-trabalho="${t.id}">
    <div class="trabalho-cabeca">
      ${anel(t.progresso, t.estado)}
      <div class="corpo">
        <strong style="display:block;font-size:15px">${esc(t.titulo)}</strong>
        <span class="dica">${vivo ? `Agora: ${esc(t.etapa_atual)}` : rotulo}${t.terminou_em ? ` · terminou ${relativo(t.terminou_em)}` : ` · começou ${relativo(t.criado_em)}`}</span>
      </div>
      <span class="tag ${cor}">${rotulo}</span>
      ${vivo ? `<button class="btn p perigo" data-acao="cancelar-trabalho" data-id="${t.id}">${ic('x', 'p')}Cancelar</button>` : ''}
      ${comLink && t.episodio_id ? `<button class="btn p" data-acao="abrir-episodio" data-id="${t.episodio_id}" data-aba="producao">Abrir</button>` : ''}
    </div>
    ${t.erro ? `<div class="alerta erro">${ic('alerta')}<div>${esc(t.erro)}</div></div>` : ''}
    ${t.resultado?.aviso ? `<div class="alerta">${ic('alerta')}<div>${esc(t.resultado.aviso)}</div></div>` : ''}
    ${comLinha ? linhaTempo(t) : ''}
  </div>`;
}

function vazio(icone, titulo, texto = '', botao = '') {
  return `<div class="vazio">${ic(icone)}<strong>${esc(titulo)}</strong>${texto ? `<span>${esc(texto)}</span>` : ''}${botao ? `<div>${botao}</div>` : ''}</div>`;
}

function alerta(tipo, icone, html) {
  return `<div class="alerta ${tipo}">${ic(icone)}<div>${html}</div></div>`;
}

function interruptor(id, rotulo, ligado, extra = '') {
  return `<label class="interruptor"><input type="checkbox" id="${id}" ${ligado ? 'checked' : ''} ${extra}><span class="trilho"></span>${rotulo}</label>`;
}

function segmentos(nome, opcoes, atual) {
  return `<div class="segmentos" role="group" data-seg="${nome}">${opcoes.map(([v, r, n]) =>
    `<button type="button" data-valor="${esc(v)}" aria-pressed="${v === atual}">${r}${n != null ? ` <span class="n">${n}</span>` : ''}</button>`).join('')}</div>`;
}
function ligarSegmentos(raiz, nome, aoMudar) {
  const caixa = $(`[data-seg="${nome}"]`, raiz);
  if (!caixa) return;
  caixa.onclick = (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    $$('button', caixa).forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
    aoMudar(b.dataset.valor);
  };
}

const estadoEpisodio = (ep, ativo) => {
  if (ativo) return ['Produzindo', 'amarela'];
  if (ep.youtube_id || ep.status === 'publicado') return ['Publicado', 'azul'];
  if (ep.status === 'pronto') return ['Pronto', 'verde'];
  return ['Em criação', ''];
};

// =========================================================================
// Menu, relógios e batimento
// =========================================================================

const V2 = /^\/v2\/?$/.test(location.pathname);
const MENU_V1 = [
  ['Estúdio', [['', 'Visão geral', 'casa'], ['ideias', 'Ideias', 'lampada'], ['episodios', 'Episódios', 'filme'], ['melhorias', 'Melhorias', 'varinha'], ['agenda', 'Agenda', 'calendario'], ['analises', 'Análises', 'pulso']]],
  ['Acervo', [['galeria', 'Galeria', 'imagem'], ['banco', 'Banco de imagens', 'arquivo'], ['elenco', 'Elenco', 'pessoas'], ['som', 'Som', 'musica']]],
  ['Sistema', [['monitor', 'Monitor', 'pulso'], ['integracao', 'Integração', 'externo'], ['ajustes', 'Ajustes', 'engrenagem']]],
];
const MENU_V2 = [
  ['Estúdio', [['', 'Hoje', 'casa'], ['ideias', 'Ideias', 'lampada'], ['episodios', 'Episódios', 'filme'], ['melhorias', 'Melhorias', 'varinha'], ['agenda', 'Agenda', 'calendario']]],
  ['Acervo', [['elenco', 'Elenco', 'pessoas'], ['galeria', 'Galeria', 'imagem'], ['banco', 'Banco de imagens', 'arquivo'], ['som', 'Som', 'musica']]],
  ['Canal', [['analises', 'Análises', 'pulso']]],
  ['Sistema', [['monitor', 'Monitor', 'pulso'], ['laboratorio', 'Laboratório', 'varinha'], ['integracao', 'Integração', 'externo'], ['ajustes', 'Ajustes', 'engrenagem']]],
];
const MENU = V2 ? MENU_V2 : MENU_V1;

// Modelos de vídeo (app/servicos/modelos.py): o seletor no topo da barra lateral troca o painel inteiro.
const MODELOS = { lista: [], por: {} };
let MODELO = 'e-se-fosse';
try { MODELO = localStorage.getItem('modelo') || MODELO; } catch { /* sem armazenamento: o padrão */ }
let SELETOR_ABERTO = false;
const modeloDaUrl = () => (/[?&]modelo=([\w-]+)/.exec(location.hash) || [])[1] || null;
const modeloAtual = () => MODELOS.por[MODELO] || null;
const modeloEmConstrucao = () => { const m = modeloAtual(); return !!m && m.estado !== 'pronto'; };
function escolherModelo(mid) {
  if (!MODELOS.por[mid]) return false;
  MODELO = mid;
  try { localStorage.setItem('modelo', mid); } catch { /* ok */ }
  return true;
}
async function carregarModelos() {
  try {
    MODELOS.lista = await api('/modelos');
    MODELOS.por = Object.fromEntries(MODELOS.lista.map((m) => [m.id, m]));
  } catch { MODELOS.lista = []; MODELOS.por = {}; }
  if (!MODELOS.por[MODELO]) MODELO = 'e-se-fosse';
}
// no v2 o menu vem do modelo: Estúdio e Acervo dele; Canal e Sistema são iguais em todos
function menuAtual() {
  const m = modeloAtual();
  if (!V2 || !m) return MENU;
  return [['Estúdio', m.menu_estudio], ['Acervo', m.acervo], ...MENU_V2.slice(2)];
}
const nomesRota = () => Object.fromEntries(menuAtual().flatMap(([, itens]) => itens.map(([r, n]) => [r, n])));
const tagModelo = (mid) => {
  const m = MODELOS.por[mid || 'e-se-fosse'];
  return m && MODELOS.lista.length > 1 ? `<span class="tag modelo-tag" title="Modelo: ${esc(m.nome)}">${ic(m.icone, 'p')}${esc(m.nome)}</span>` : '';
};
function seletorModelo() {
  const m = modeloAtual();
  if (!V2 || !m || MODELOS.lista.length < 2) return '';
  return `<div class="seletor-modelo">
    <button class="modelo-atual" data-acao="modelo-abrir" aria-expanded="${SELETOR_ABERTO}" title="Trocar o modelo de vídeo">
      <span class="modelo-bol">${ic(m.icone)}</span><span class="modelo-txt"><b>${esc(m.nome)}</b><small>${esc(m.estilo)}</small></span>
      <span class="modelo-seta">${SELETOR_ABERTO ? '▴' : '▾'}</span></button>
    ${SELETOR_ABERTO ? `<div class="modelo-lista">${MODELOS.lista.map((x) => `
      <button class="modelo-op${x.id === MODELO ? ' on' : ''}" data-acao="modelo-trocar" data-modelo="${esc(x.id)}">
        <span class="modelo-bol p">${ic(x.icone, 'p')}</span><span>${esc(x.nome)}</span>
        <small>${x.estado === 'pronto' ? (x.na_fila ? `${x.na_fila} na fila` : '') : 'em construção'}</small></button>`).join('')}</div>
      <p class="modelo-nota">Trocar o modelo troca o painel inteiro: menu, ideias, vídeos e melhorias. A agenda é do canal.</p>` : ''}
  </div>`;
}
function telaEmConstrucao(rota) {
  const m = modeloAtual();
  tela.innerHTML = `<header class="cabeca"><div><h1>${esc(nomesRota()[rota] || m.nome)}</h1><p>${esc(m.nome)} · ${esc(m.estilo)}</p></div></header>
    ${vazio(m.icone, 'Este modelo ainda está em construção', `${m.promessa} Ele chega na parte ${m.chega_na_parte} do plano. Enquanto isso, as Melhorias e a Agenda já funcionam para ele.`)}`;
}

const GLOBAL = { ativos: 0, trabalho: null, conectado: null, rota: '', pc: null };

// Docker do PC (ComfyUI): online ou não. Aparece no menu, ao lado de Ajustes, e no topo de Ajustes.
function etiquetaPC(pequena = true) {
  const pc = GLOBAL.pc;
  if (!pc) return '';
  const on = !!pc.online;
  const texto = on ? 'PC online' : 'PC offline';
  const dica = on ? 'Docker do PC (ComfyUI) respondendo' : 'Docker do PC (ComfyUI) sem resposta';
  return `<span class="tag ${on ? 'verde' : 'vermelha'}" title="${dica}" style="${pequena ? 'margin-left:auto;font-size:11px;padding:1px 8px' : 'display:inline-block;width:110px;text-align:center'}">${texto}</span>`;
}

async function checarPC() {
  const d = await api('/pc').catch(() => null);
  if (!d) return;
  const antes = GLOBAL.pc && GLOBAL.pc.online;
  GLOBAL.pc = d;
  if (antes !== d.online) montarMenu();
  const faixa = document.getElementById('aj-pc');
  if (faixa && !faixa.contains(document.activeElement)) faixa.outerHTML = faixaPC();   // não atrapalha quem está digitando
}

// Ajustes › Docker do PC: o porteiro do PC lê isto a cada minuto (liga só o serviço que cada trabalho
// precisa e desliga quando fica parado). Aqui dá para forçar "ligado por 1 h" ou "desligado".
const NOME_SERVICO = { comfyui: 'Desenho (ComfyUI)', voz: 'Voz (Chatterbox)', ouvido: 'Ouvido (Whisper)', motor25d: 'Motor 2,5D' };
function faixaPC() {
  const pc = GLOBAL.pc;
  if (!pc) return '<div id="aj-pc"></div>';
  const c = pc.controle || { modo: 'automatico', ocioso_min: 10, atelie_pode_ligar: false };
  const quando = pc.ultima_checagem ? new Date(pc.ultima_checagem).toLocaleTimeString('pt-BR') : '—';
  const serv = pc.servicos || {};
  const pedidos = new Set(pc.demanda?.servicos || []);
  const botaoModo = (m, rotulo) => `<button class="btn p ${c.modo === m ? 'primario' : ''}" data-acao="pc-modo" data-modo="${m}" aria-pressed="${c.modo === m}">${rotulo}</button>`;
  const ate = c.modo === 'ligado' && c.ligado_ate ? ` até ${new Date(c.ligado_ate).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}` : '';
  return `<section class="cartao" id="aj-pc" style="margin-bottom:16px">
    <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">${etiquetaPC(false)}
      <b>Docker do PC</b><span class="dica">conferido às ${quando}</span>
      ${pc.porteiro ? `<span class="tag ${pc.porteiro.vivo ? 'verde' : 'vermelha'}" title="O porteiro é a tarefa do Windows que liga e desliga o Docker do PC">porteiro ${pc.porteiro.vivo ? 'ativo' : (pc.porteiro.visto ? 'parado desde ' + new Date(pc.porteiro.visto).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }) : 'sem contato')}</span>` : ''}</div>
    ${pc.motivo_espera ? `<p class="dica bp-aviso" style="margin:6px 0 0">${esc(pc.motivo_espera)}</p>` : ''}
    <p class="dica" style="margin:6px 0 10px">O PC liga só o serviço que cada trabalho precisa e desliga sozinho quando fica parado. Parado, o Docker ocupa bastante memória: aqui você manda.</p>
    <div class="acoes" style="justify-content:flex-start;margin-bottom:10px">
      ${botaoModo('automatico', 'Automático')}${botaoModo('ligado', 'Ligado por 1 h')}${botaoModo('desligado', 'Desligado')}
      <span class="dica">${c.modo === 'automatico' ? 'liga quando há trabalho, desliga depois de ' + c.ocioso_min + ' min parado'
        : c.modo === 'ligado' ? 'tudo ligado' + ate + ', depois volta ao automático'
        : 'tudo desligado: produção e desenho esperam na fila'}</span>
    </div>
    <div class="acoes" style="justify-content:flex-start;margin-bottom:10px">${Object.keys(NOME_SERVICO).map((k) =>
      `<span class="tag ${serv[k] ? 'verde' : ''}" title="${pedidos.has(k) ? 'pedido agora' : 'sem pedido'}">${serv[k] ? '●' : '○'} ${NOME_SERVICO[k]}${pedidos.has(k) ? ' · pedido' : ''}</span>`).join('')}</div>
    ${(pc.demanda?.motivos || []).length ? `<p class="dica" style="margin:0 0 10px">Pedidos agora: ${esc(pc.demanda.motivos.join('; '))}</p>` : ''}
    <div class="linha-campos" style="display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end">
      <label class="campo" style="width:auto"><span>Desligar depois de (min parado)</span><input id="pc-ocioso" type="number" min="2" max="240" value="${c.ocioso_min}" style="width:90px"></label>
      <label class="campo" style="width:auto"><span>O Ateliê pode ligar o PC?</span><select id="pc-atelie"><option value="0"${c.atelie_pode_ligar ? '' : ' selected'}>não (só trabalha se já estiver ligado)</option><option value="1"${c.atelie_pode_ligar ? ' selected' : ''}>sim</option></select></label>
      <button class="btn p" data-acao="pc-salvar">Salvar</button>
    </div>
  </section>`;
}
async function recarregarPC() {
  const d = await api('/pc').catch(() => null);
  if (!d) return;
  GLOBAL.pc = d;
  const faixa = document.getElementById('aj-pc');
  if (faixa) faixa.outerHTML = faixaPC();
}

function montarMenu() {
  $('#menu').innerHTML = seletorModelo() + menuAtual().map(([grupo, itens]) => `
    <div class="menu-grupo">${grupo}</div>
    ${itens.map(([rota, nome, icone]) => `
      <a class="menu-item" href="#/${rota}${V2 && MODELOS.lista.length ? `?modelo=${MODELO}` : ''}"${rota === GLOBAL.rota ? ' aria-current="page"' : ''}>
        ${ic(icone)}<span>${nome}</span>
        ${rota === 'monitor' && GLOBAL.ativos ? '<span class="vivo" title="Produzindo agora"></span>' : ''}
        ${rota === 'ajustes' ? etiquetaPC() : ''}
      </a>`).join('')}`).join('')
    + `<a class="menu-item menu-versao" href="${V2 ? '/' : '/v2'}">${ic('seta')}<span>${V2 ? 'Voltar ao painel antigo' : 'Experimentar o painel v2'}</span></a>`;
  $('#migalha').innerHTML = `Estúdio <span aria-hidden="true">/</span> <b>${esc(nomesRota()[GLOBAL.rota] || '')}</b>`;
}

let relogiosTela = [];
function relogio(fn, ms) { relogiosTela.push(setInterval(fn, ms)); }
function pararRelogios() { relogiosTela.forEach(clearInterval); relogiosTela = []; }

checarPC();
setInterval(checarPC, 60000);

async function batimento() {
  const srv = $('#servidor');
  try {
    const { trabalhos, ativos } = await api('/trabalhos');
    const antes = GLOBAL.ativos;
    GLOBAL.ativos = ativos;
    GLOBAL.trabalho = trabalhos.find((t) => t.estado === 'rodando') || trabalhos.find((t) => t.estado === 'na_fila') || null;
    if (GLOBAL.conectado === false) avisar('Servidor de volta.', 'bom');
    GLOBAL.conectado = true;
    srv.className = 'servidor ok';
    $('.servidor-texto', srv).textContent = ativos ? `produzindo · ${ativos} na fila` : 'estúdio no ar';
    const pil = $('#pilula');
    if (GLOBAL.trabalho) {
      const t = GLOBAL.trabalho;
      pil.hidden = false;
      const esperaPC = t.estado === 'na_fila' && GLOBAL.pc?.ativo && !GLOBAL.pc.online;
      pil.innerHTML = `${anel(t.progresso, t.estado, 26)}<span><b>${Math.round(t.progresso * 100)}%</b> · ${esperaPC ? 'esperando o PC' : esc(t.etapa_atual)} · ${esc(t.titulo)}</span>`;
      pil.title = esperaPC ? (GLOBAL.pc.motivo_espera || '') : '';
    } else pil.hidden = true;
    bannerProducao(GLOBAL.trabalho);
    if (antes !== ativos) montarMenu();
    if (antes && !ativos) {
      const ultimo = trabalhos[0];
      if (ultimo?.estado === 'pronto') avisar(`“${ultimo.titulo}” ficou pronto.`, 'bom');
      if (ultimo?.estado === 'falhou') avisar(`“${ultimo.titulo}” falhou. Veja no Monitor.`, 'erro');
    }
  } catch {
    if (GLOBAL.conectado !== false) avisar('O servidor não responde. Ele está rodando?', 'erro');
    GLOBAL.conectado = false;
    srv.className = 'servidor fora';
    $('.servidor-texto', srv).textContent = 'servidor fora do ar';
  }
}

// Banner fixo da produção: etapa anterior, atual e próxima. Minimiza num botão discreto
// (fica minimizado entre telas e recargas) e some quando nada está rodando.
function bannerProducao(t) {
  let el = document.getElementById('banner-producao');
  if (!t) { if (el) el.remove(); return; }
  if (!el) {
    el = document.createElement('aside');
    el.id = 'banner-producao';
    el.setAttribute('aria-live', 'polite');
    document.body.appendChild(el);
  }
  const min = localStorage.getItem('banner-producao-min') === '1';
  const pct = Math.round((t.progresso || 0) * 100);
  el.className = `banner-producao${min ? ' minimizado' : ''}`;
  if (min) {
    el.innerHTML = `<button class="bp-chip" data-acao="banner-abrir" title="Mostrar as etapas">${anel(t.progresso, t.estado, 22)}<span><b>${pct}%</b> · ${esc(t.etapa_atual)}</span></button>`;
    return;
  }
  const etapas = t.etapas || [];
  let i = etapas.findIndex((e) => e.estado === 'rodando');
  if (i < 0) i = etapas.findIndex((e) => e.estado === 'na_fila');
  const feitas = etapas.filter((e, k) => k < i && e.estado !== 'na_fila');
  const anterior = feitas[feitas.length - 1];
  const atual = i >= 0 ? etapas[i] : null;
  const proxima = i >= 0 ? etapas.slice(i + 1).find((e) => e.estado === 'na_fila') : null;
  const esperandoPC = t.estado === 'na_fila' && GLOBAL.pc && GLOBAL.pc.ativo && !GLOBAL.pc.online;
  const linha = (rotulo, e, classe, extra = '') => `<div class="bp-linha ${classe}">
      <span class="bp-rotulo">${rotulo}</span>
      <div><b>${e ? esc(e.nome) : '—'}</b>${extra}</div></div>`;
  const detalheAtual = atual ? [
    atual.detalhe ? `<span class="dica">${esc(atual.detalhe)}</span>` : '',
    atual.estado === 'rodando' && atual.fracao ? `<div class="bp-barra"><i style="width:${Math.round(atual.fracao * 100)}%"></i></div>` : '',
  ].join('') : '';
  el.innerHTML = `
    <div class="bp-topo">${anel(t.progresso, t.estado, 30)}
      <div class="bp-titulo"><b>${esc(t.titulo)}</b><span class="dica">${pct}% · ${t.estado === 'rodando' ? 'produzindo' : 'na fila'}</span></div>
      <button class="btn p bp-min" data-acao="banner-minimizar" title="Minimizar" aria-label="Minimizar">–</button></div>
    ${esperandoPC ? `<p class="dica bp-aviso">${esc(GLOBAL.pc.motivo_espera || 'Esperando o PC ligar o Docker (o porteiro liga sozinho em até 1–3 min).')}</p>` : ''}
    ${linha('antes', anterior, 'feita', anterior?.segundos ? `<span class="dica"> · ${Math.round(anterior.segundos)} s</span>` : '')}
    ${linha('agora', atual, 'atual', detalheAtual)}
    ${linha('depois', proxima, 'proxima')}
    ${t.episodio_id ? `<div class="bp-pe"><button class="btn p" data-acao="mesa-abrir" data-eid="${t.episodio_id}" title="A conversa das IAs sobre o roteiro e a direção">${ic('conversa', 'p')}Entrar na reunião</button>
      <a class="bp-link" href="#/episodios/${t.episodio_id}">Abrir o episódio</a></div>` : ''}`;
}


// Mesa das IAs: a conversa (roteiro e direção) num painel lateral, ao vivo enquanto acontece.
const MESA = { eid: null, relogio: null, total: -1 };
const NOME_FASE = { roteiro: 'Roteiro', direcao: 'Direção', fim: 'Fim' };
async function abrirMesa(eid) {
  fecharMesa();
  MESA.eid = Number(eid);
  MESA.total = -1;
  const el = document.createElement('aside');
  el.id = 'mesa-ias';
  el.className = 'mesa-ias';
  el.setAttribute('role', 'dialog');
  el.setAttribute('aria-label', 'Mesa das IAs');
  el.innerHTML = `<div class="mesa-topo"><div><b>Mesa das IAs</b><span class="dica" id="mesa-estado">carregando…</span></div>
      <button class="btn p" data-acao="mesa-fechar" aria-label="Fechar">${ic('x', 'p')}</button></div>
    <div class="mesa-quem" id="mesa-quem"></div>
    <div class="mesa-corpo" id="mesa-corpo"></div>`;
  document.body.appendChild(el);
  await atualizarMesa();
  MESA.relogio = setInterval(atualizarMesa, 2000);
}
function fecharMesa() {
  if (MESA.relogio) clearInterval(MESA.relogio);
  MESA.relogio = null;
  document.getElementById('mesa-ias')?.remove();
}
async function atualizarMesa() {
  if (!MESA.eid || !document.getElementById('mesa-ias')) return fecharMesa();
  let db;
  try { db = await api(`/episodios/${MESA.eid}/mesa`); } catch { return; }
  const msgs = db.mensagens || [];
  $('#mesa-estado').innerHTML = db.ao_vivo ? '<span class="ponto"></span> ao vivo · conversando agora'
    : (msgs.length ? `encerrada${db.nota_final != null ? ` · nota ${db.nota_final}/10` : ''}` : 'ainda sem conversa neste episódio');
  const fora = new Set(db.fora_da_mesa || []);
  $('#mesa-quem').innerHTML = (db.participantes || []).map((p) =>
    `<span class="tag ${fora.has(p) ? '' : (COR_QUEM[p] || '')}" style="${fora.has(p) ? 'text-decoration:line-through;opacity:.6' : ''}">${esc(p)}</span>`).join('');
  if (msgs.length === MESA.total) return;
  const corpo = $('#mesa-corpo');
  MESA.total = msgs.length;
  let fase = '';
  corpo.innerHTML = msgs.map((m) => {
    const f = m.fase || 'roteiro';
    const sep = f !== fase ? `<div class="mesa-fase">${esc(NOME_FASE[f] || f)}</div>` : '';
    fase = f;
    const sistema = m.quem === 'Estúdio' || m.papel === 'saiu';
    return `${sep}<div class="mesa-msg${sistema ? ' sistema' : ''}">
      ${sistema ? '' : `<span class="tag ${COR_QUEM[m.quem] || ''}" style="flex:none;width:78px;text-align:center">${esc(m.quem)}</span>`}
      <div class="mesa-bolha"><div class="dica">${esc(m.papel)}${m.reescrita ? ' · reescreveu' : ''}${m.em ? ' · ' + new Date(m.em).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : ''}</div>
        <div>${esc(m.texto)}</div>
        ${m.notas ? `<div class="acoes" style="margin-top:4px;justify-content:flex-start">${Object.entries(m.notas).map(([k, v]) => `<span class="tag">${esc(k)} ${v}</span>`).join('')}</div>` : ''}
        ${(m.dicas || []).length ? `<ul>${m.dicas.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}</div></div>`;
  }).join('') || '<p class="dica">Quando a IA começar a escrever, a conversa aparece aqui.</p>';
  corpo.scrollTop = corpo.scrollHeight;   // mensagem nova: desce até ela
}

// =========================================================================
// Delegação de cliques
// =========================================================================

const ACOES = {};
ACOES['cc-produzir'] = (b) => ocupado(b, () => produzirEpisodio(GAVETA.id, {
  rascunho: false, estilo: GAVETA.dados?.estilo || '2d',
}), 'enviando…');
// estilo marcado no cartão "Começar o vídeo" fica gravado no episódio na hora
document.addEventListener('click', async (e) => {
  const bt = e.target.closest('[data-seg="cc-estilo"] button');
  if (!bt || !GAVETA.id) return;
  $$('[data-seg="cc-estilo"] button').forEach((x) => x.setAttribute('aria-pressed', String(x === bt)));
  const v = bt.dataset.valor;
  const dica = $('#cc-estilo-dica');
  if (dica) dica.textContent = v === '2-5d' ? 'Câmera 3D voando pelo cenário (renderiza no PC).' : v === 'ambos' ? 'As duas versões com o mesmo áudio; você escolhe qual publica.' : 'O desenho de sempre.';
  try { GAVETA.dados = await api(`/episodios/${GAVETA.id}`, { metodo: 'PATCH', corpo: { estilo: v } }); } catch (erro) { avisar(erro.message, 'erro'); }
});
ACOES['pc-modo'] = async (b) => {
  const r = await ocupado(b, () => api('/pc/controle', { metodo: 'PATCH', corpo: { modo: b.dataset.modo, horas: 1 } }), '…');
  if (r) { avisar(b.dataset.modo === 'desligado' ? 'O PC desliga o Docker em até 1 minuto.' : b.dataset.modo === 'ligado' ? 'O PC liga tudo em até 1 minuto (por 1 hora).' : 'Docker do PC no automático.', 'bom'); await recarregarPC(); }
};
ACOES['pc-salvar'] = async (b) => {
  const r = await ocupado(b, () => api('/pc/controle', { metodo: 'PATCH', corpo: { ocioso_min: Number($('#pc-ocioso').value), atelie_pode_ligar: $('#pc-atelie').value === '1' } }), 'salvando…');
  if (r) { avisar('Docker do PC ajustado.', 'bom'); await recarregarPC(); }
};
ACOES['mesa-abrir'] = (b) => abrirReuniao('mesa', b.dataset.eid);   // a reunião em tela cheia

// =========================================================================
// Reunião das IAs em tela cheia: a sala desenhada (mesa, cadeiras, quem fala),
// o placar na parede e o chat completo ao lado. Ao vivo enquanto acontece;
// depois dá para "Rever a reunião" como animação, mensagem por mensagem.
// Serve para a Mesa das IAs (roteiro e direção) e para a Sala de roteiristas.
// =========================================================================
const REUNIAO = { tipo: null, eid: null, dados: null, poll: null, play: null, i: -1, vel: 1, chave: '', parado: false };
const FASE_REUNIAO = { roteiro: 'Roteiro', direcao: 'Direção', fim: 'Fim', ideias: 'Ideias', votos: 'Votação' };
const CRITERIOS_NOTA = ['graca', 'gancho', 'satira', 'ritmo', 'final', 'personagens', 'dialogo', 'originalidade'];

function rostoIA(nome, estado, tam = 64) {
  const cor = estado === 'fora' ? '#9ca3af' : (COR_CONVIDADO[nome] || '#10b981');
  const boca = estado === 'falando' ? '<ellipse class="sala-boca" cx="40" cy="50" rx="7" ry="5" fill="#3b1d12"/>'
    : estado === 'fora' ? '<path d="M32 53 q8 -6 16 0" stroke="#3b1d12" stroke-width="3" fill="none" stroke-linecap="round"/>'
      : estado === 'pensando' ? '<path d="M33 51 h14" stroke="#3b1d12" stroke-width="3" stroke-linecap="round"/>'
        : '<path d="M32 48 q8 7 16 0" stroke="#3b1d12" stroke-width="3" fill="none" stroke-linecap="round"/>';
  const olhoY = estado === 'pensando' ? 33 : 37;
  return `<svg viewBox="0 0 80 80" width="${tam}" height="${tam}" aria-hidden="true">
      <circle cx="40" cy="40" r="27" fill="${cor}"/>
      <circle cx="31" cy="36" r="4.5" fill="#fff"/><circle cx="49" cy="36" r="4.5" fill="#fff"/>
      <circle cx="32" cy="${olhoY}" r="2.2" fill="#111"/><circle cx="50" cy="${olhoY}" r="2.2" fill="#111"/>${boca}</svg>`;
}

// Dados das duas fontes no mesmo formato: participantes, mensagens (com fase), fora, ao vivo, vez.
async function buscarReuniao() {
  if (REUNIAO.tipo === 'sala') {
    const r = await api('/sala');
    const s = r.atual || { participantes: [], mensagens: [] };
    const fase = (m) => m.papel === 'juri' ? 'votos' : m.papel === 'fim' ? 'fim' : 'ideias';
    return { titulo: `Sala de roteiristas · ${s.pilar || ''}`, participantes: s.participantes || [], fora: s.fora || [],
      ao_vivo: !!s.ao_vivo, vez: s.vez, tempo_ia: s.tempo_ia, desvio: r.agora ? Date.now() - Date.parse(r.agora) : 0,
      mensagens: (s.mensagens || []).map((m) => ({ ...m, fase: m.fase || fase(m) })), ideias: s.ideias || [], fases: ['ideias', 'votos', 'fim'] };
  }
  const db = await api(`/episodios/${REUNIAO.eid}/mesa`);
  return { titulo: `Mesa das IAs · ${GAVETA.dados?.id === REUNIAO.eid ? GAVETA.dados.titulo : `episódio ${REUNIAO.eid}`}`,
    participantes: db.participantes || [], fora: db.fora_da_mesa || [], ao_vivo: !!db.ao_vivo,
    mensagens: (db.mensagens || []).map((m) => ({ ...m, fase: m.fase || 'roteiro' })), nota_final: db.nota_final,
    nota_minima: db.nota_minima, decisao: db.decisao, fases: ['roteiro', 'direcao', 'fim'] };
}

async function abrirReuniao(tipo, eid) {
  fecharReuniao();
  Object.assign(REUNIAO, { tipo, eid: eid ? Number(eid) : null, dados: null, i: -1, chave: '', parado: false });
  const fundo = document.createElement('div');
  fundo.id = 'reuniao';
  fundo.className = 'reuniao-fundo';
  fundo.innerHTML = `<div class="reuniao" role="dialog" aria-modal="true" aria-labelledby="reuniao-titulo">
    <header class="reuniao-topo">
      <div style="min-width:0"><h2 id="reuniao-titulo">Reunião</h2><div class="acoes" id="reuniao-estado" style="justify-content:flex-start"></div></div>
      <div class="acoes" id="reuniao-controles"></div>
      <button class="btn p" data-acao="reuniao-fechar" aria-label="Fechar">${ic('x', 'p')}</button>
    </header>
    <div class="reuniao-corpo">
      <section class="reuniao-sala" id="reuniao-sala"></section>
      <section class="reuniao-chat" id="reuniao-chat" aria-live="polite"></section>
    </div></div>`;
  fundo.addEventListener('click', (e) => { if (e.target === fundo) fecharReuniao(); });
  document.body.appendChild(fundo);
  document.addEventListener('keydown', teclaReuniao);
  await atualizarReuniao();
  REUNIAO.poll = setInterval(atualizarReuniao, 2500);
}
function teclaReuniao(e) { if (e.key === 'Escape') fecharReuniao(); }
function fecharReuniao() {
  clearInterval(REUNIAO.poll); clearInterval(REUNIAO.play);
  REUNIAO.poll = REUNIAO.play = null;
  document.removeEventListener('keydown', teclaReuniao);
  document.getElementById('reuniao')?.remove();
}
async function atualizarReuniao() {
  if (!document.getElementById('reuniao')) return fecharReuniao();
  if (REUNIAO.play || REUNIAO.parado) return;                    // revendo ou parado numa mensagem: não mexe na cena
  try { REUNIAO.dados = await buscarReuniao(); } catch { return; }
  desenharReuniao(REUNIAO.dados.mensagens.length - 1);
}

// Desenha a cena como estava na mensagem de índice `ate` (ao vivo: a última).
function desenharReuniao(ate) {
  const d = REUNIAO.dados;
  if (!d) return;
  const msgs = d.mensagens.slice(0, ate + 1);
  const revendo = !!REUNIAO.play || (ate < d.mensagens.length - 1);
  const ultima = msgs[msgs.length - 1];
  const fala = [...msgs].reverse().find((m) => m.quem !== 'Estúdio' && m.papel !== 'saiu');
  const saiu = new Set(revendo ? msgs.filter((m) => m.papel === 'saiu').map((m) => m.quem) : d.fora);
  const aoVivo = d.ao_vivo && !revendo;
  const faseAtual = ultima?.fase || d.fases[0];
  const pensando = aoVivo && d.vez?.quem ? d.vez.quem : null;
  const falando = pensando ? null : (ultima && ultima.quem !== 'Estúdio' && ultima.papel !== 'saiu' ? ultima.quem : null);

  $('#reuniao-titulo').textContent = d.titulo;
  $('#reuniao-estado').innerHTML = `
    ${aoVivo ? '<span class="tag amarela"><span class="ponto"></span> ao vivo</span>' : revendo ? '<span class="tag roxa">revendo</span>' : '<span class="tag">encerrada</span>'}
    ${d.fases.map((f) => `<span class="tag ${f === faseAtual ? 'verde' : ''}">${FASE_REUNIAO[f] || f}</span>`).join('<span class="dica">›</span>')}
    ${aoVivo && pensando ? `<span class="tag">${esc(pensando)} tem <b data-conta-ate="${Date.parse(d.vez.ate) + (d.desvio || 0)}">…</b></span>` : ''}`;
  $('#reuniao-controles').innerHTML = d.mensagens.length ? `
    <button class="btn p" data-acao="reuniao-rever">${ic(REUNIAO.play ? 'pausa' : 'play', 'p')}${REUNIAO.play ? 'Pausar' : revendo ? 'Continuar' : 'Rever a reunião'}</button>
    ${revendo ? `<button class="btn p" data-acao="reuniao-vel">${REUNIAO.vel}x</button><button class="btn p" data-acao="reuniao-agora">Ir para o fim</button>` : ''}
    <span class="dica">${Math.max(0, ate + 1)} de ${d.mensagens.length}</span>` : '';

  // placar na parede: a última nota (mesa) ou o ranking (sala)
  const ultNotas = [...msgs].reverse().find((m) => m.notas);
  const notaGeral = ultNotas?.nota ?? null;
  const placar = REUNIAO.tipo === 'sala'
    ? (!revendo && d.ideias?.length ? `<b>Ranking</b>${d.ideias.slice(0, 3).map((i, n) => `<div class="placar-linha"><span>#${n + 1} ${esc(i.titulo)}</span><b>${i.nota}</b></div>`).join('')}`
      : `<b>Ideias na mesa</b><div class="dica">${msgs.filter((m) => m.papel === 'brainstorm').reduce((t, m) => t + (m.ideias || []).length, 0)} até agora</div>`)
    : ultNotas ? `<div class="placar-nota"><b>${notaGeral ?? '–'}</b><span>/10</span>${d.nota_minima ? `<span class="dica"> · mínimo ${d.nota_minima}</span>` : ''}
          ${aoVivo ? '<span class="placar-vivo">● atualizando ao vivo</span>' : ''}
          <span class="dica placar-quem">nota de ${esc(ultNotas.quem)} · tentativa ${Math.min(2, 1 + msgs.slice(0, msgs.indexOf(ultNotas)).filter((m) => m.reescrita).length)} de 2</span></div>
        <div class="placar-criterios">${CRITERIOS_NOTA.filter((k) => k in ultNotas.notas).map((k) => { const v = Number(ultNotas.notas[k] ?? 0); return `<div class="placar-linha"><span>${k === 'satira' ? 'sátira' : k === 'dialogo' ? 'diálogo' : k === 'graca' ? 'graça' : k}</span>
          <i class="placar-barra"><i style="width:${v * 10}%;background:${v >= 8 ? 'var(--verde)' : v >= 5 ? '#f59e0b' : '#ef4444'}"></i></i><b>${v}</b></div>`; }).join('')}</div>`
      : '<div class="placar-nota"><b>–</b><span>/10</span><span class="dica"> · a nota aparece quando o revisor falar</span></div>';

  // lugares em volta da mesa
  const dentro = d.participantes;
  const n = Math.max(dentro.length, 1);
  const lugares = dentro.map((p, k) => {
    const ang = (2 * Math.PI * k) / n - Math.PI / 2;
    const cx = Math.cos(ang).toFixed(3), cy = Math.sin(ang).toFixed(3);
    const pos = `left:calc(50% + ${cx} * var(--r));top:calc(50% + ${cy} * var(--r));--cor:${COR_CONVIDADO[p] || '#10b981'}`;
    if (saiu.has(p)) return `<div class="lugar vaga" style="${pos}"><i class="cadeira-vaga">vaga</i></div>`;
    const est = p === pensando ? 'pensando' : p === falando ? 'falando' : 'ouvindo';
    return `<div class="lugar ${est}" style="${pos}">
      ${est === 'pensando' ? `<div class="sala-balao">⏱ <b data-conta-ate="${Date.parse(d.vez?.ate || '') + (d.desvio || 0)}">…</b></div>` : est === 'falando' ? '<div class="sala-balao">💬</div>' : ''}
      ${rostoIA(p, est === 'pensando' ? 'pensando' : est, est === 'ouvindo' ? 58 : 74)}
      <b>${esc(p)}</b><span class="dica">${esc(papelNaMesa(p, msgs))}</span></div>`;
  }).join('');
  const foraHtml = [...saiu].filter((p) => d.participantes.includes(p)).map((p) => {
    const m = msgs.find((x) => x.papel === 'saiu' && x.quem === p) || d.mensagens.find((x) => x.papel === 'saiu' && x.quem === p);
    return `<div class="lugar-fora" title="${esc(m?.texto || '')}">${rostoIA(p, 'fora', 40)}<span><b>${esc(p)}</b>
      <span class="dica">saiu: ${esc(motivoSaida(m?.texto))}</span></span></div>`;
  }).join('');

  const legenda = fala ? `<div class="legenda" style="border-color:${COR_CONVIDADO[fala.quem] || 'var(--borda)'}">
      <b style="color:${COR_CONVIDADO[fala.quem] || 'inherit'}">${esc(fala.quem)}</b> <span class="dica">${esc(fala.papel)}</span>
      <div class="legenda-texto" data-chave="${esc((fala.em || '') + fala.quem)}">${esc(fala.texto)}</div></div>`
    : `<div class="legenda"><span class="dica">${esc(ultima?.texto || 'A reunião ainda não começou.')}</span></div>`;

  $('#reuniao-sala').innerHTML = `
    <div class="placar">${placar}</div>
    <div class="sala-dentro">
      ${foraHtml ? `<div class="fora-canto">${foraHtml}</div>` : ''}
      ${ultima?.quem === 'Estúdio' ? `<div class="aviso-estudio">${esc(ultima.texto)}</div>` : ''}
      <div class="mesa-redonda" aria-hidden="true"></div>
      ${lugares}
      ${legenda}
    </div>`;
  digitarLegenda();

  // chat: tudo até aqui, com notas e dicas; clicar numa mensagem volta a cena para ela
  let fase = '';
  const chat = $('#reuniao-chat');
  chat.innerHTML = msgs.map((m, k) => {
    const sep = m.fase !== fase ? `<div class="mesa-fase">${esc(FASE_REUNIAO[m.fase] || m.fase)}</div>` : '';
    fase = m.fase;
    const sistema = m.quem === 'Estúdio' || m.papel === 'saiu';
    return `${sep}<button class="chat-msg${sistema ? ' sistema' : ''}${k === msgs.length - 1 ? ' atual' : ''}" data-acao="reuniao-ir" data-i="${k}">
      ${sistema ? '' : `<span class="chat-rosto">${rostoIA(m.quem, 'ouvindo', 30)}</span>`}
      <span class="chat-bolha"><span class="dica">${esc(m.quem)} · ${esc(m.papel)}${m.reescrita ? ' · reescreveu' : ''}${m.em ? ' · ' + new Date(m.em).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : ''}</span>
        <span class="chat-texto">${esc(m.texto)}</span>
        ${m.notas ? `<span class="acoes" style="margin-top:4px;justify-content:flex-start">${Object.entries(m.notas).map(([c, v]) => `<span class="tag ${v >= 7 ? 'verde' : v >= 5 ? 'amarela' : 'vermelha'}">${esc(c)} ${v}</span>`).join('')}</span>` : ''}
        ${(m.ideias || []).length ? `<ul>${m.ideias.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
        ${(m.dicas || []).length ? `<ul>${m.dicas.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}</span></button>`;
  }).join('') || '<p class="dica">Quando as IAs começarem, a conversa aparece aqui.</p>';
  chat.scrollTop = chat.scrollHeight;
  REUNIAO.i = ate;
  contarSala();
}
function papelNaMesa(p, msgs) {
  const m = [...msgs].reverse().find((x) => x.quem === p);
  return m ? m.papel : 'esperando a vez';
}
function motivoSaida(texto = '') {
  const t = texto.toLowerCase();
  if (t.includes('crédito') || t.includes('402')) return 'acabaram os créditos';
  if (t.includes('não respondeu') || t.includes('timeout')) return 'não respondeu a tempo';
  if (t.includes('429') || t.includes('limite')) return 'chegou ao limite do dia';
  return 'saiu da conversa';
}
// a fala aparece letra por letra (só quando a mensagem é nova)
function digitarLegenda() {
  const el = document.querySelector('#reuniao .legenda-texto');
  if (!el || el.dataset.chave === REUNIAO.chave) return;
  REUNIAO.chave = el.dataset.chave;
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const cheio = el.textContent;
  let k = 0;
  el.textContent = '';
  const passo = Math.max(2, Math.round(cheio.length / 90));
  const t = setInterval(() => {
    k += passo;
    el.textContent = cheio.slice(0, k);
    if (k >= cheio.length || !document.body.contains(el)) clearInterval(t);
  }, 22);
}
function reverReuniao() {
  const d = REUNIAO.dados;
  if (!d?.mensagens.length) return;
  if (REUNIAO.play) { clearInterval(REUNIAO.play); REUNIAO.play = null; REUNIAO.parado = true; return desenharReuniao(REUNIAO.i); }
  REUNIAO.parado = false;
  let i = REUNIAO.i >= d.mensagens.length - 1 ? 0 : REUNIAO.i + 1;
  const tique = () => {
    desenharReuniao(i);
    i += 1;
    if (i >= d.mensagens.length) { clearInterval(REUNIAO.play); REUNIAO.play = null; desenharReuniao(d.mensagens.length - 1); }
  };
  REUNIAO.play = setInterval(tique, 3600 / REUNIAO.vel);
  tique();
}
ACOES['reuniao-fechar'] = () => fecharReuniao();
ACOES['reuniao-rever'] = () => reverReuniao();
ACOES['reuniao-vel'] = () => {
  REUNIAO.vel = REUNIAO.vel === 1 ? 2 : REUNIAO.vel === 2 ? 4 : 1;
  if (REUNIAO.play) { clearInterval(REUNIAO.play); REUNIAO.play = null; REUNIAO.i -= 1; reverReuniao(); } else desenharReuniao(REUNIAO.i);
};
ACOES['reuniao-agora'] = () => { clearInterval(REUNIAO.play); REUNIAO.play = null; REUNIAO.parado = false; atualizarReuniao(); };
ACOES['reuniao-ir'] = (b) => { clearInterval(REUNIAO.play); REUNIAO.play = null; REUNIAO.parado = true; desenharReuniao(Number(b.dataset.i)); };
ACOES['reuniao-sala'] = () => abrirReuniao('sala');

ACOES['mesa-fechar'] = () => fecharMesa();
ACOES['banner-minimizar'] = () => { localStorage.setItem('banner-producao-min', '1'); bannerProducao(GLOBAL.trabalho); };
ACOES['banner-abrir'] = () => { localStorage.removeItem('banner-producao-min'); bannerProducao(GLOBAL.trabalho); };

document.addEventListener('click', (e) => {
  const el = e.target.closest('[data-acao]');
  if (el && ACOES[el.dataset.acao]) { e.preventDefault(); ACOES[el.dataset.acao](el, e); return; }
  const ir = e.target.closest('[data-ir]');
  if (ir) { location.hash = `#/${ir.dataset.ir}`; }
});

ACOES['cancelar-trabalho'] = async (b) => {
  if (!await perguntar({ titulo: 'Cancelar a produção?', texto: 'O que já foi gerado fica no disco, mas o vídeo não é montado.', sim: 'Cancelar produção', perigo: true })) return;
  await ocupado(b, () => api(`/trabalhos/${b.dataset.id}`, { metodo: 'DELETE' }));
  avisar('Produção cancelada.');
  batimento();
};
ACOES['abrir-episodio'] = (b) => abrirEpisodio(Number(b.dataset.id), b.dataset.aba || 'resumo');
ACOES['copiar'] = (b) => copiarTexto(b.dataset.texto || $(b.dataset.alvo)?.textContent || '');
ACOES['fechar-gaveta'] = () => fecharGaveta();

// =========================================================================
// Gaveta (painel lateral)
// =========================================================================

const GAVETA = { tipo: null, id: null, aba: null, dados: null, relogio: null };

function abrirGaveta(html) {
  const g = $('#gaveta');
  liberarAmostraVoz();
  g.innerHTML = html;
  g.classList.add('aberta');
  g.setAttribute('aria-hidden', 'false');
  $('#gaveta-fundo').hidden = false;
  document.body.style.overflow = 'hidden';
}
function liberarAmostraVoz() {
  const audio = $('#pe-audio');
  if (!audio) return;
  audio.pause();
  if (audio.src.startsWith('blob:')) URL.revokeObjectURL(audio.src);
  audio.removeAttribute('src');
  audio.load();
}
function fecharGaveta() {
  liberarAmostraVoz();
  clearInterval(GAVETA.relogio);
  Object.assign(GAVETA, { tipo: null, id: null, aba: null, dados: null, relogio: null });
  const g = $('#gaveta');
  g.classList.remove('aberta');
  g.setAttribute('aria-hidden', 'true');
  $('#gaveta-fundo').hidden = true;
  document.body.style.overflow = '';
  if (/^#\/episodios\/\d+/.test(location.hash)) history.replaceState(null, '', '#/episodios');
}
$('#gaveta-fundo').onclick = fecharGaveta;
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && GAVETA.tipo && $('#modal').hidden) fecharGaveta();
});

function topoGaveta(titulo, sub = '', direita = '') {
  return `<div class="gaveta-topo">
    <div class="titulo"><h2>${titulo}</h2>${sub ? `<div class="acoes" style="margin-top:8px">${sub}</div>` : ''}</div>
    ${direita}
    <button class="btn-icone" data-acao="fechar-gaveta" aria-label="Fechar">${ic('x')}</button>
  </div>`;
}

// =========================================================================
// Tela: Visão geral
// =========================================================================

async function telaInicio() {
  const d = await api('/painel');
  const c = d.contagem;
  const faltam = Math.max(0, d.fila.minimo - d.fila.agendados);
  const hora = new Date().getHours();
  const saudacao = hora < 12 ? 'Bom dia' : hora < 18 ? 'Boa tarde' : 'Boa noite';
  const ativo = d.trabalhos.find((t) => t.estado === 'rodando' || t.estado === 'na_fila');
  const ultimo = d.trabalhos[0];

  tela.innerHTML = `
    <header class="cabeca">
      <div><h1>${saudacao}! 👋</h1>
        <p>${esc(d.canal.nome)} · Short todo dia às ${esc(d.canal.horario_short)} · longo ${esc(d.canal.dias_longo.join(' e '))} às ${esc(d.canal.hora_longo)}</p></div>
      <div class="acoes">
        <a class="btn" href="#/monitor">${ic('pulso')}Monitor</a>
        <a class="btn primario" href="#/ideias">${ic('mais')}Novo episódio</a>
      </div>
    </header>

    ${faltam ? alerta('', 'alerta', `<b>A fila tem ${plural(d.fila.agendados, 'dia', 'dias')} de ${d.fila.minimo}.</b> Produza mais ${plural(faltam, 'episódio', 'episódios')} para o canal não ficar sem vídeo. <a href="#/ideias">Ver ideias</a>`) : ''}

    <section class="grade grade-4">
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('filme')}Episódios</span>
        <span class="kpi-valor">${c.episodios}</span>
        <span class="kpi-nota">${c.rascunhos} em criação · ${c.prontos} prontos</span></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('calendario')}Fila agendada</span>
        <span class="kpi-valor">${d.fila.agendados}<small> / ${d.fila.minimo} dias</small></span>
        <div class="barra ${faltam ? '' : 'verde'}"><i style="width:${Math.min(100, 100 * d.fila.agendados / Math.max(1, d.fila.minimo))}%"></i></div></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('youtube')}Publicados</span>
        <span class="kpi-valor">${c.publicados}</span>
        <span class="kpi-nota">${d.galeria.videos} vídeos · ${d.galeria.minutos_short} min de Short</span></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('dinheiro')}Gasto com imagens</span>
        <span class="kpi-valor">US$ ${Number(d.gasto.usd || 0).toFixed(2)}</span>
        <span class="kpi-nota">${d.gasto.imagens || 0} imagens · ${d.gasto.hoje || 0} hoje (estimativa)</span></div>
    </section>

    <div class="grade grade-lado secao">
      <div class="pilha">
        <section class="cartao ${ativo ? 'destaque' : ''}" id="inicio-producao">
          <div class="cartao-topo"><div><h2>Produção</h2><p>${ativo ? 'Acompanhando ao vivo' : 'Nada produzindo agora'}</p></div>
            <a class="btn p" href="#/monitor">Abrir monitor ${ic('seta', 'p')}</a></div>
          <div id="inicio-trabalho">${ativo ? cartaoTrabalho(ativo)
            : ultimo ? cartaoTrabalho(ultimo, { comLinha: false })
            : vazio('claquete', 'Nenhuma produção ainda', 'Crie um episódio, revise a direção e mande produzir.', '<a class="btn primario" href="#/ideias">Começar</a>')}</div>
        </section>

        <section class="cartao">
          <div class="cartao-topo"><div><h2>Mexidos por último</h2></div><a class="btn p fantasma" href="#/episodios">Ver todos ${ic('seta', 'p')}</a></div>
          ${d.recentes.length ? `<div class="lista">${d.recentes.map((ep) => {
            const [r, cor] = estadoEpisodio(ep, ativo?.episodio_id === ep.id);
            return `<div class="lista-item clicavel" data-acao="abrir-episodio" data-id="${ep.id}">
              <div class="corpo"><strong>${esc(ep.titulo)}</strong><span class="dica">${esc(ep.pilar)} · ${relativo(ep.alterado_em)}</span></div>
              <span class="tag ${cor}">${r}</span></div>`;
          }).join('')}</div>` : vazio('filme', 'Nenhum episódio ainda')}
        </section>
      </div>

      <div class="pilha">
        <section class="cartao">
          <div class="cartao-topo"><h2>Próximas publicações</h2><a class="btn p fantasma" href="#/agenda">Agenda</a></div>
          ${d.proximos.length ? `<div class="lista">${d.proximos.map((ep) => {
            const dt = dataLocal(ep.publicar_em);
            return `<div class="lista-item clicavel" data-acao="abrir-episodio" data-id="${ep.id}">
              <div class="data-bloco"><b>${dois(dt.getDate())}</b><span>${MESES[dt.getMonth()]}</span></div>
              <div class="corpo"><strong>${esc(ep.titulo)}</strong><span class="dica">${DIAS[dt.getDay()]} às ${dois(dt.getHours())}:${dois(dt.getMinutes())}</span></div></div>`;
          }).join('')}</div>` : `<p class="dica">Nada agendado. Episódios prontos entram na agenda sozinhos.</p>`}
        </section>

        <section class="cartao">
          <div class="cartao-topo"><h2>Saúde do estúdio</h2><a class="btn p fantasma" href="#/ajustes">Ajustes</a></div>
          <dl class="info-linhas">
            <dt>Roteiro</dt><dd>${esc(d.provedores.roteiro)}</dd>
            <dt>Voz</dt><dd>${esc(d.provedores.voz)}</dd>
            <dt>Desenho</dt><dd>${esc(d.provedores.imagem)}</dd>
            <dt>Elenco</dt><dd>${plural(c.personagens, 'personagem', 'personagens')}</dd>
          </dl>
          <div style="margin-top:16px">
            <div class="cartao-topo" style="margin-bottom:6px"><span class="rotulo">Biblioteca de som</span><span class="dica">${d.som.percentual}%</span></div>
            <div class="barra ${d.som.percentual >= 100 ? 'verde' : 'azul'}"><i style="width:${d.som.percentual}%"></i></div>
            ${d.som.faltando ? `<p class="dica" style="margin:6px 0 0">${plural(d.som.faltando, 'som faltando', 'sons faltando')} · <a href="#/som">ver</a></p>` : ''}
          </div>
        </section>
      </div>
    </div>`;

  if (ativo) {
    relogio(async () => {
      try {
        const { trabalhos } = await api('/trabalhos');
        const t = trabalhos.find((x) => x.id === ativo.id);
        const caixa = $('#inicio-trabalho');
        if (t && caixa) caixa.innerHTML = cartaoTrabalho(t);
      } catch { /* servidor reiniciando */ }
    }, 2500);
  }
}

// =========================================================================
// Tela: Ideias
// =========================================================================

const IDEIAS = { aba: 'ia', sugeridas: [], radar: 'youtube' };
try { IDEIAS.sugeridas = JSON.parse(sessionStorage.getItem('ideias') || '[]'); } catch { /* ok */ }

// Estilo do vídeo: 2D clássico (como sempre) ou 2,5D (câmera 3D, render no PC). O roteiro é o mesmo.
const ESTILOS = [['2d', '2D clássico'], ['2-5d', '2,5D · câmera 3D'], ['ambos', 'Ambos']];
let ESTILO_NOVO = localStorage.getItem('estilo-novo') || '2d';
const tagEstilo = (e) => e === '2-5d' ? '<span class="tag roxa" title="Câmera 3D: recortes do elenco num cenário 3D (render no PC)">2,5D</span>'
  : e === 'ambos' ? '<span class="tag roxa" title="Sai em 2D e em 2,5D; você escolhe qual publica">2D + 2,5D</span>' : '';

async function criarEpisodio(tema, pilar, origem = '', estilo = ESTILO_NOVO) {
  const ep = await api('/episodios', { metodo: 'POST', corpo: { tema, pilar, origem, estilo, modelo: MODELO } });
  avisar('Episódio criado. Agora escreva o roteiro.', 'bom');
  return ep;
}

async function telaIdeias() {
  tela.innerHTML = `
    <header class="cabeca">
      <div><h1>Ideias</h1>
        <p>Todo episódio começa aqui: escreva um tema, chame a Sala de roteiristas (as IAs criam e votam ideias engraçadas), transforme os virais do dia em temas nossos ou use um roteiro pronto.</p></div>
    </header>

    <section class="cartao destaque">
      <h2 style="margin-bottom:12px">Escrever um tema</h2>
      <div class="campo"><input id="tema-novo" class="entrada-grande" placeholder="E se o professor fosse um NPC?" maxlength="160" autocomplete="off"></div>
      <div class="acoes" style="margin-bottom:10px">
        ${segmentos('formato-novo', [['sketch', 'Sketch'], ['novelinha', 'Novelinha']], 'sketch')}
        <label id="qtd-novelinha-caixa" style="display:none;align-items:center;gap:6px">
          <span class="dica">Episódios</span>
          <select id="qtd-novelinha" style="width:auto">${[2, 3, 4, 5].map((n) => `<option value="${n}"${n === 5 ? ' selected' : ''}>${n}</option>`).join('')}</select>
        </label>
      </div>
      <div class="acoes" style="margin-bottom:10px;align-items:center">
        <span class="dica">Estilo do vídeo</span>
        ${segmentos('estilo-novo', ESTILOS, ESTILO_NOVO)}
        <span class="dica" id="estilo-dica">${ESTILO_NOVO === '2-5d' ? 'Câmera 3D voando pelo cenário; renderiza no PC.' : ESTILO_NOVO === 'ambos' ? 'Sai nas duas versões (mesmo áudio); você escolhe qual publica.' : 'O desenho de sempre.'}</span>
      </div>
      <div class="acoes" style="justify-content:space-between">
        <div class="campo"><label for="pilar-novo">Pilar</label><select id="pilar-novo">${opcoesPilar()}</select></div>
        <div class="acoes"><button class="btn g" data-acao="ir-sala">${ic('varinha')}Sala de roteiristas</button>
        <button class="btn primario g" id="criar-tema-btn" data-acao="criar-tema">${ic('mais')}Criar episódio</button></div>
      </div>
      <p class="dica" style="margin:10px 0 0">Nome de marca no tema (um jogo, um filme) vira o clichê na hora de produzir, para não levar bloqueio. Dá para mudar isso em Ajustes.</p>
    </section>

    <div class="secao">
      <div class="abas" role="tablist">
        <button role="tab" data-aba="ia" aria-selected="${IDEIAS.aba === 'ia'}">${ic('varinha', 'p')}Sala de roteiristas</button>
        <button role="tab" data-aba="radar" aria-selected="${IDEIAS.aba === 'radar'}">${ic('radar', 'p')}Radar de virais</button>
        <button role="tab" data-aba="roteiros" aria-selected="${IDEIAS.aba === 'roteiros'}">${ic('livro', 'p')}Roteiros prontos</button>
      </div>
      <div id="ideias-corpo"></div>
    </div>`;

  let formatoNovo = 'sketch';
  // Novelinha é a mesma ideia de partida, mas vira uma série: o painel pergunta
  // quantos episódios e cria todos de uma vez, em vez de um sketch só.
  ligarSegmentos(tela, 'formato-novo', (v) => {
    formatoNovo = v;
    $('#qtd-novelinha-caixa').style.display = v === 'novelinha' ? 'flex' : 'none';
    const b = $('#criar-tema-btn');
    if (b) b.innerHTML = `${ic('mais')}${v === 'novelinha' ? 'Criar novelinha' : 'Criar episódio'}`;
  });
  ligarSegmentos(tela, 'estilo-novo', (v) => {
    ESTILO_NOVO = v; localStorage.setItem('estilo-novo', v);
    $('#estilo-dica').textContent = v === '2-5d' ? 'Câmera 3D voando pelo cenário; renderiza no PC.' : v === 'ambos' ? 'Sai nas duas versões (mesmo áudio); você escolhe qual publica.' : 'O desenho de sempre.';
  });
  $('#tema-novo').addEventListener('keydown', (e) => { if (e.key === 'Enter') ACOES['criar-tema']($('[data-acao="criar-tema"]')); });
  ACOES['criar-tema'] = async (b) => {
    const tema = $('#tema-novo').value.trim();
    if (!tema) { $('#tema-novo').focus(); return avisar('Escreva o tema primeiro.', 'erro'); }
    const pilarNovo = $('#pilar-novo').value;
    if (formatoNovo === 'novelinha') {
      const episodios = Number($('#qtd-novelinha').value);
      const r = await ocupado(b, () => api('/novelinhas', { metodo: 'POST',
        corpo: { tema, pilar: pilarNovo, episodios, estilo: ESTILO_NOVO } }), 'planejando a série…');
      if (!r) return;
      $('#tema-novo').value = '';
      avisar(`Novelinha “${r.plano.serie}”: ${plural(r.episodios.length, 'episódio criado', 'episódios criados')}. Cada um termina na pergunta do próximo.`, 'bom');
      abrirEpisodio(r.episodios[0].id, 'resumo');
      return;
    }
    const ep = await ocupado(b, () => criarEpisodio(tema, pilarNovo), 'criando…');
    if (ep) { $('#tema-novo').value = ''; abrirEpisodio(ep.id, 'resumo'); }
  };

  $('.abas', tela).onclick = (e) => {
    const b = e.target.closest('[data-aba]');
    if (!b) return;
    IDEIAS.aba = b.dataset.aba;
    $$('.abas [data-aba]', tela).forEach((x) => x.setAttribute('aria-selected', String(x === b)));
    desenharAbaIdeias();
  };
  desenharAbaIdeias();
}

function cartaoIdeia(tema, pilar, extra = '') {
  return `<div class="ideia">
    <div class="corpo"><strong>${esc(tema)}</strong>${extra}</div>
    <span class="tag amarela">${esc(pilar)}</span>
    <button class="btn p" data-acao="usar-ideia" data-tema="${esc(tema)}">Editar</button>
    <button class="btn p primario" data-acao="criar-ideia" data-tema="${esc(tema)}" data-pilar="${esc(pilar)}">${ic('mais', 'p')}Criar</button>
  </div>`;
}
ACOES['ir-sala'] = () => {
  IDEIAS.aba = 'ia';
  $$('.abas [data-aba]').forEach((x) => x.setAttribute('aria-selected', String(x.dataset.aba === 'ia')));
  desenharAbaIdeias();
  $('#ideias-corpo')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
};
ACOES['usar-ideia'] = (b) => { const i = $('#tema-novo'); i.value = b.dataset.tema; i.focus(); i.scrollIntoView({ behavior: 'smooth', block: 'center' }); };
ACOES['criar-ideia'] = async (b) => {
  const ep = await ocupado(b, () => criarEpisodio(b.dataset.tema, b.dataset.pilar || 'Escola', b.dataset.origem || ''), '…');
  if (ep) abrirEpisodio(ep.id, 'resumo');
};

// ------------------------------------------------------------------ Sala de roteiristas
// As IAs fazem brainstorm de ideias engraçadas, votam nas dos colegas e sugerem títulos melhores.
const COR_SALA = { Gemini: 'azul', Claude: 'roxa', DeepSeek: 'amarela', Grok: '', 'Estúdio': 'verde' };
const COR_CONVIDADO = { Gemini: '#3b82f6', DeepSeek: '#f59e0b', Claude: '#8b5cf6', Grok: '#111827' };
let SALA_TIMER = null;
const ANEL = 2 * Math.PI * 34;               // circunferência do relógio em volta de quem está respondendo

// Um convidado (rosto simples desenhado): boca abre e fecha enquanto ele responde.
function convidado(nome, estado, s, desvio) {
  const cor = estado === 'saiu' ? '#9ca3af' : (COR_CONVIDADO[nome] || '#10b981');
  const falando = estado === 'respondendo';
  const tam = falando ? 76 : 56;
  const anel = falando && s.vez?.ate ? `<circle cx="40" cy="40" r="34" fill="none" stroke="${cor}" stroke-width="5" stroke-linecap="round"
      stroke-dasharray="${ANEL}" stroke-dashoffset="0" transform="rotate(-90 40 40)"
      data-anel-ate="${Date.parse(s.vez.ate) + desvio}" data-anel-total="${s.tempo_ia || 150}"/>` : '';
  const boca = falando ? '<ellipse class="sala-boca" cx="40" cy="50" rx="7" ry="5" fill="#3b1d12"/>'
    : estado === 'saiu' ? '<path d="M32 53 q8 -6 16 0" stroke="#3b1d12" stroke-width="3" fill="none" stroke-linecap="round"/>'
      : '<path d="M32 48 q8 7 16 0" stroke="#3b1d12" stroke-width="3" fill="none" stroke-linecap="round"/>';
  const selo = { respondeu: '<span class="tag verde">✓ respondeu</span>', saiu: '<span class="tag vermelha">saiu: não respondeu</span>',
    esperando: '<span class="tag">esperando a vez</span>',
    respondendo: `<span class="tag amarela"><span class="ponto"></span> respondendo · <b data-conta-ate="${Date.parse(s.vez?.ate || 0) + desvio}">…</b></span>` }[estado] || '';
  return `<div class="sala-convidado ${estado}" style="display:flex;flex-direction:column;align-items:center;gap:4px;min-width:96px">
    ${falando ? '<div class="sala-balao">pensando…</div>' : ''}
    <svg viewBox="0 0 80 80" width="${tam}" height="${tam}" aria-hidden="true">
      <circle cx="40" cy="40" r="27" fill="${cor}"/>
      <circle cx="31" cy="36" r="4.5" fill="#fff"/><circle cx="49" cy="36" r="4.5" fill="#fff"/>
      <circle cx="${estado === 'esperando' ? 29.5 : 32}" cy="37" r="2.2" fill="#111"/><circle cx="${estado === 'esperando' ? 47.5 : 50}" cy="37" r="2.2" fill="#111"/>
      ${boca}${anel}
    </svg>
    <b style="font-size:13px">${esc(nome)}</b>${selo}</div>`;
}

// A sala desenhada: quem está respondendo fica dentro, quem ainda não foi chamado espera do lado de fora.
function salaDesenhada(s, r) {
  if (!s) return '';
  const desvio = r.agora ? Date.now() - Date.parse(r.agora) : 0;     // relógio do servidor x do navegador
  const fase = s.vez?.fase || ((s.mensagens || []).some((m) => m.papel === 'juri') ? 'votos' : 'ideias');
  const papelFase = fase === 'votos' ? 'juri' : 'brainstorm';
  const estado = (p) => {
    if ((s.fora || []).includes(p)) return 'saiu';
    if (!s.ao_vivo) return 'respondeu';
    if (s.vez?.quem === p) return 'respondendo';
    return (s.mensagens || []).some((m) => m.quem === p && m.papel === papelFase) ? 'respondeu' : 'esperando';
  };
  const ps = s.participantes || [];
  const dentro = ps.filter((p) => ['respondendo', 'respondeu'].includes(estado(p)));
  const fora = ps.filter((p) => !dentro.includes(p));
  const titulo = !s.ao_vivo ? 'Sala fechada' : fase === 'votos' ? 'Rodada 2 de 2: cada um vota nas ideias dos outros' : 'Rodada 1 de 2: cada um traz ideias';
  return `<div class="cartao secao sala-desenho">
    <div class="acoes" style="justify-content:flex-start;margin-bottom:10px">
      <h2 style="margin:0">${titulo}</h2>
      ${s.ao_vivo && s.fecha_ate ? `<span class="tag">a sala fecha em até <b data-conta-ate="${Date.parse(s.fecha_ate) + desvio}">…</b></span>` : ''}
      ${s.ao_vivo ? `<span class="dica">cada convidado tem ${s.tempo_ia || 150} s; quem passar sai e os outros seguem</span>` : ''}
    </div>
    <div style="display:flex;align-items:stretch;min-height:190px;border-radius:14px;overflow:hidden;border:1px solid var(--borda)">
      <div style="flex:0 0 32%;padding:12px;background:#f1efe9 repeating-linear-gradient(90deg,rgba(0,0,0,.035) 0 22px,transparent 22px 44px)">
        <div class="dica" style="margin-bottom:8px">Lado de fora</div>
        <div style="display:flex;flex-wrap:wrap;gap:10px;justify-content:center">${fora.map((p) => convidado(p, estado(p), s, desvio)).join('') || '<span class="dica">ninguém</span>'}</div>
      </div>
      <div style="flex:0 0 14px;background:#8b5e3c;position:relative" title="porta">
        <div style="position:absolute;left:0;right:0;top:38%;height:62px;background:${s.ao_vivo ? '#f5deb3' : '#5c3b22'};border-radius:3px 3px 0 0"></div>
      </div>
      <div style="flex:1;padding:12px;background:linear-gradient(#fff8e7 0 70%,#e9d3a8 70%)">
        <div class="dica" style="margin-bottom:8px">Dentro da sala</div>
        <div style="display:flex;flex-wrap:wrap;gap:16px;justify-content:center;align-items:flex-end">${dentro.map((p) => convidado(p, estado(p), s, desvio)).join('') || '<span class="dica">a sala ainda está vazia</span>'}</div>
      </div>
    </div>
  </div>`;
}

// contagem regressiva (texto e anel) a cada segundo, sem buscar o servidor
function contarSala() {
  const agora = Date.now();
  document.querySelectorAll('[data-conta-ate]').forEach((el) => {
    const f = Math.max(0, Math.round((Number(el.dataset.contaAte) - agora) / 1000));
    el.textContent = `${Math.floor(f / 60)}:${String(f % 60).padStart(2, '0')}`;
  });
  document.querySelectorAll('[data-anel-ate]').forEach((c) => {
    const total = Number(c.dataset.anelTotal) * 1000;
    const falta = Math.max(0, Number(c.dataset.anelAte) - agora);
    c.style.strokeDashoffset = String(ANEL * (1 - falta / total));
  });
}
setInterval(contarSala, 1000);

async function desenharSala(corpo) {
  const r = await api('/sala').catch(() => ({ atual: null, anteriores: [] }));
  const s = r.atual;
  const rodando = r.tarefa?.estado === 'rodando' || s?.ao_vivo;
  const msg = (m) => `<div class="mesa-msg${m.quem === 'Estúdio' || m.papel === 'saiu' ? ' sistema' : ''}" style="display:flex;gap:10px;margin:8px 0">
      ${m.quem === 'Estúdio' ? '' : `<span class="tag ${COR_SALA[m.quem] || ''}" style="flex:none;width:78px;text-align:center">${esc(m.quem)}</span>`}
      <div style="flex:1;min-width:0"><div class="dica">${esc(m.papel)}</div><div>${esc(m.texto)}</div>
      ${(m.ideias || []).length ? `<ul style="margin:4px 0 0 18px;padding:0">${m.ideias.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>` : ''}
      ${(m.dicas || []).length ? `<ul style="margin:4px 0 0 18px;padding:0">${m.dicas.map((t) => `<li class="dica">${esc(t)}</li>`).join('')}</ul>` : ''}</div></div>`;
  const ideia = (i, n) => `
    <div class="cartao" style="padding:14px">
      <div class="acoes" style="justify-content:flex-start;margin-bottom:6px">
        <span class="tag ${n === 0 ? 'verde' : ''}">#${n + 1}</span>
        <span class="tag ${i.nota >= 8 ? 'verde' : i.nota >= 6 ? 'amarela' : 'vermelha'}" title="Média dos votos das outras IAs">nota ${i.nota}</span>
        <span class="tag ${COR_SALA[i.autor] || ''}">ideia de ${esc(i.autor)}</span>
      </div>
      <h3 style="font-size:17px;color:var(--texto);margin:0 0 6px">${esc(i.titulo)}</h3>
      ${(i.titulos_alternativos || []).length ? `<div class="acoes" style="justify-content:flex-start;margin-bottom:6px">${i.titulos_alternativos.map((t) =>
        `<button class="tag" data-acao="sala-titulo" data-id="${i.id}" data-titulo="${esc(t.titulo)}" title="Título sugerido por ${esc(t.de)}: clique para usar">${esc(t.titulo)}</button>`).join('')}</div>` : ''}
      <dl class="info-linhas" style="margin:0">
        <dt>Ideia</dt><dd>${esc(i.premissa)}</dd>
        <dt>Gancho</dt><dd>${esc(i.gancho)}</dd>
        <dt>Virada</dt><dd>${esc(i.virada)}</dd>
        <dt>Final</dt><dd>${esc(i.final)}</dd>
        ${(i.comparacoes || []).map(c => `<dt>Roteiro relacionado</dt><dd>${esc(c.resumo)}<br>Em comum: ${esc(c.termos.join(', '))}</dd>`).join('')}
        ${i.elenco?.length ? `<dt>Elenco</dt><dd>${esc(i.elenco.join(', '))}</dd>` : ''}
      </dl>
      ${(i.votos || []).length ? `<div class="dica" style="margin-top:6px">${i.votos.map((v) => `<b>${esc(v.de)}</b> ${v.nota}: ${esc(v.comentario)}`).join('<br>')}</div>` : ''}
      <div class="acoes" style="justify-content:flex-start;margin-top:10px">
        <button class="btn p primario" data-acao="sala-criar" data-id="${i.id}" id="sala-criar-${i.id}" data-titulo="${esc(i.titulo)}">${ic('mais', 'p')}Criar episódio</button>
        <button class="btn p" data-acao="sala-criar" data-outra="1" data-id="${i.id}" data-titulo="${esc(i.titulo)}">Criar com outra virada</button>
      </div>
    </div>`;
  const html = `
    <div class="cartao">
      <div class="cartao-topo"><div><h2>Sala de roteiristas</h2>
        <p>As IAs (Gemini, DeepSeek e Claude) trazem ideias engraçadas com título, gancho, virada e final, votam nas ideias umas das outras e sugerem títulos melhores. A mais votada vem primeiro. Ao criar o episódio, o roteiro é escrito a partir da ideia escolhida.</p></div></div>
      <div class="acoes" style="justify-content:flex-start">
        <select id="sala-pilar" aria-label="Pilar" style="width:auto">${opcoesPilar()}</select>
        <select id="sala-qtd" style="width:auto"><option value="4">4 ideias</option><option value="6" selected>6 ideias</option><option value="10">10 ideias</option></select>
        <button class="btn primario" data-acao="sala-chamar" ${rodando ? 'disabled' : ''}>${ic('varinha', 'p')}${rodando ? 'A sala está reunida…' : 'Chamar a sala'}</button>
        ${rodando ? '<button class="btn perigo" data-acao="tarefa-parar" data-chave="sala-roteiristas">Parar a sala</button>' : ''}
        ${s ? `<button class="btn" data-acao="reuniao-sala">${ic('conversa', 'p')}Entrar na reunião${rodando ? ' (ao vivo)' : ''}</button>` : ''}
        <span class="dica">Estilo ao criar: ${ESTILO_NOVO === '2-5d' ? '2,5D' : '2D'} (troque acima, no tema)</span>
      </div>
    </div>
    ${salaDesenhada(s, r)}
    ${s ? `<div class="secao" style="display:flex;flex-direction:column;gap:16px">
      ${(s.ideias || []).length ? `<div style="display:flex;flex-direction:column;gap:12px">${s.ideias.map(ideia).join('')}</div>` : ''}
      <div class="cartao"><h2 style="margin-bottom:6px">Conversa ${rodando ? '<span class="tag amarela"><span class="ponto"></span> ao vivo</span>' : ''}</h2>
        ${(s.ideias || []).length ? '' : `<p class="dica" style="margin:0 0 8px">${rodando ? 'As ideias aparecem acima da conversa quando a votação terminar.' : 'Sem ideias nesta rodada.'}</p>`}
        <div class="acoes" style="justify-content:flex-start">${(s.participantes || []).map((p) => `<span class="tag ${(s.fora || []).includes(p) ? '' : (COR_SALA[p] || '')}" style="${(s.fora || []).includes(p) ? 'text-decoration:line-through;opacity:.6' : ''}">${esc(p)}</span>`).join('')}</div>
        ${(s.mensagens || []).map(msg).join('')}</div>
    </div>` : '<p class="dica secao">Chame a sala para a primeira rodada de ideias.</p>'}`;
  // só redesenha quando algo mudou (alguém entrou, respondeu, saiu): sem piscar a cada atualização
  if (corpo.dataset.salaHtml !== html || !corpo.querySelector('[data-acao="sala-chamar"]')) {
    const pilar = $('#sala-pilar')?.value, qtd = $('#sala-qtd')?.value;
    corpo.innerHTML = html;
    corpo.dataset.salaHtml = html;
    if (pilar && $('#sala-pilar')) $('#sala-pilar').value = pilar;
    if (qtd && $('#sala-qtd')) $('#sala-qtd').value = qtd;
  }
  contarSala();
  ACOES['sala-chamar'] = async (b) => {
    const r2 = await ocupado(b, () => api('/sala', { metodo: 'POST', corpo: { pilar: $('#sala-pilar').value, quantas: Number($('#sala-qtd').value) } }), 'chamando…');
    if (r2) { avisar('A sala está reunida: as IAs trazem ideias e depois votam (1 a 3 min).', 'bom'); desenharSala(corpo); }
  };
  ACOES['sala-titulo'] = (b) => {
    const bt = document.getElementById(`sala-criar-${b.dataset.id}`);
    if (bt) { bt.dataset.titulo = b.dataset.titulo; bt.innerHTML = `${ic('mais', 'p')}Criar: “${esc(b.dataset.titulo)}”`; }
  };
  ACOES['sala-criar'] = async (b) => {
    const ep = await ocupado(b, () => api(`/sala/ideias/${b.dataset.id}/criar`, { metodo: 'POST', corpo: { titulo: b.dataset.titulo, outra_virada: !!b.dataset.outra, estilo: ESTILO_NOVO } }), 'criando…');
    if (ep) { avisar('Episódio criado com a ideia da sala. Escreva o roteiro: ele parte do gancho, da virada e do final.', 'bom'); abrirEpisodio(ep.id, 'resumo'); }
  };
  clearTimeout(SALA_TIMER);
  if (rodando) SALA_TIMER = setTimeout(() => { if ($('#ideias-corpo') && IDEIAS.aba === 'ia') desenharSala($('#ideias-corpo')); }, 3000);
}

async function desenharAbaIdeias() {
  const corpo = $('#ideias-corpo');
  if (!corpo) return;
  pararRelogios();

  if (IDEIAS.aba === 'ia') {
    await desenharSala(corpo);
    return;
  }

  if (IDEIAS.aba === 'roteiros') {
    corpo.innerHTML = '<p class="carregando">Lendo a pasta roteiros/…</p>';
    const lista = await api('/roteiros');
    corpo.innerHTML = `<div class="cartao">
      <div class="cartao-topo"><div><h2>Roteiros prontos</h2><p>Arquivos em <code>roteiros/</code>. Criar um episódio com eles pula a escrita e vai direto para a Direção, sem gastar IA. Os modelos antigos, feitos à mão antes do roteirista atual, foram aposentados em <code>roteiros/antigos/</code>.</p></div></div>
      ${lista.length ? `<div class="lista">${lista.map((r) => `
        <div class="lista-item">
          <div class="corpo"><strong>${esc(r.titulo)}</strong><span class="dica"><code>${esc(r.nome)}</code> · ${plural(r.cenas, 'cena', 'cenas')}</span></div>
          ${r.longo ? '<span class="tag roxa">longo</span>' : '<span class="tag">short</span>'}
          ${r.pilar ? `<span class="tag amarela">${esc(r.pilar)}</span>` : ''}
          <button class="btn p primario" data-acao="usar-roteiro" data-nome="${esc(r.nome)}">${ic('mais', 'p')}Criar episódio</button>
        </div>`).join('')}</div>` : vazio('livro', 'Nenhum roteiro pronto', 'Os antigos foram aposentados: hoje o roteirista escreve cada episódio com as regras novas.')}
    </div>`;
    ACOES['usar-roteiro'] = async (b) => {
      const r = await ocupado(b, () => api(`/roteiros/${encodeURIComponent(b.dataset.nome)}/usar`, { metodo: 'POST' }), 'criando…');
      if (r) { avisar('Episódio criado com o roteiro pronto.', 'bom'); abrirEpisodio(r.id, 'direcao'); }
    };
    return;
  }

  // ---------------------------------------------------------------- radar
  const subRadar = `<div class="abas sub-abas" role="tablist" style="margin-bottom:12px">
      <button role="tab" data-acao="radar-sub" data-sub="youtube" aria-selected="${IDEIAS.radar === 'youtube'}">${ic('youtube', 'p')}YouTube</button>
      <button role="tab" data-acao="radar-sub" data-sub="x" aria-selected="${IDEIAS.radar === 'x'}">${ic('externo', 'p')}X</button></div>`;
  ACOES['radar-sub'] = (b) => { IDEIAS.radar = b.dataset.sub; desenharAbaIdeias(); };
  if (IDEIAS.radar === 'x') {
    corpo.innerHTML = `${subRadar}<section class="cartao" id="licoes-x"><p class="carregando">Lendo as lições do X…</p></section>`;
    desenharLicoesX();
    return;
  }
  corpo.innerHTML = '<p class="carregando">Abrindo o radar…</p>';
  const r = await api('/radar');
  const rodando = r.coleta.estado === 'rodando';
  const quebrando = r.quebra && r.quebra.estado === 'rodando';
  corpo.innerHTML = `${subRadar}
    ${!r.ytdlp ? alerta('', 'alerta', '<b>yt-dlp não está instalado.</b> Sem ele o radar só lê os canais já vigiados e não descobre canais novos. Rode <code>pip install yt-dlp</code> no ambiente do estúdio.') : ''}
    <div class="grade grade-lado">
      <div class="pilha">
        <section class="cartao">
          <div class="cartao-topo">
            <div><h2>O que está bombando</h2><p>${r.data ? `Coleta de ${esc(r.data)} · outlier = views ÷ mediana do próprio canal` : 'Ainda não houve coleta.'}</p></div>
            <div class="acoes">
              <button class="btn" data-acao="radar-temas" ${r.ranking.length ? '' : 'disabled'}>${ic('varinha', 'p')}Virar temas nossos</button>
              <button class="btn primario" data-acao="radar-coletar" ${rodando ? 'disabled' : ''}>${rodando ? `<span class="girando">${ic('girar', 'p')}</span>coletando…` : `${ic('radar', 'p')}Rodar radar`}</button>
            </div>
          </div>
          ${r.coleta.estado === 'falhou' ? alerta('erro', 'alerta', esc(r.coleta.erro)) : ''}
          ${r.ranking.length ? `<div class="tabela-caixa"><table>
            <thead><tr><th>Vídeo</th><th>Canal</th><th class="num">Views</th><th class="num">Outlier</th><th class="num">Views/dia</th></tr></thead>
            <tbody>${r.ranking.map((v) => `<tr>
              <td><a href="https://youtube.com/watch?v=${esc(v.video_id)}" target="_blank" rel="noopener">${esc(v.titulo)}</a></td>
              <td class="dica">${esc(v.canal)}</td>
              <td class="num">${Number(v.views || 0).toLocaleString('pt-BR')}</td>
              <td class="num"><span class="tag ${v.outlier >= 3 ? 'verde' : v.outlier >= 1.5 ? 'amarela' : ''}">${v.outlier}×</span></td>
              <td class="num">${Number(v.views_por_dia || 0).toLocaleString('pt-BR')}</td></tr>`).join('')}</tbody></table></div>`
            : vazio('radar', 'Sem ranking ainda', 'Rode o radar para ler os canais vigiados e procurar virais do público jovem.')}
        </section>
        <section class="cartao">
          <div class="cartao-topo"><div><h2>Moldes dos virais</h2>
            <p>A estrutura do roteiro dos outliers curtos (gancho, degraus, virada, final), lida da legenda. Copiamos o molde, nunca o vídeo.</p></div></div>
          <div style="margin-bottom:10px"><button class="btn" data-acao="radar-moldes" ${quebrando || !r.ranking.length ? 'disabled' : ''}>${quebrando ? `<span class="girando">${ic('girar', 'p')}</span>quebrando…` : `${ic('varinha', 'p')}Quebrar os virais (até 3)`}</button></div>
          ${r.quebra && r.quebra.estado === 'falhou' ? alerta('erro', 'alerta', esc(r.quebra.erro)) : ''}
          <div class="lista">${(r.moldes || []).map(cartaoMolde).join('') || '<p class="dica">Nenhum molde ainda. Os gerentes também quebram 2 virais novos a cada rodada.</p>'}</div>
        </section>
      </div>
      <div class="pilha">
        <section class="cartao">
          <div class="cartao-topo"><h2>Temas do radar</h2></div>
          <div id="radar-ideias">${r.ideias.length ? r.ideias.map((i) => cartaoIdeiaRadar(i)).join('') : '<p class="dica">Clique em “Virar temas nossos”: a IA copia o formato que funcionou, nunca o vídeo.</p>'}</div>
        </section>
        <section class="cartao">
          <div class="cartao-topo"><div><h2>Canais vigiados</h2><p>${plural(r.canais.length, 'canal', 'canais')}</p></div></div>
          <div class="lista">${r.canais.map((c) => `<div class="lista-item">
            <div class="corpo"><strong>${esc(c.nome || c.channel_id)}</strong><span class="dica"><code>${esc(c.channel_id)}</code></span></div>
            <button class="btn-icone" data-acao="radar-esquecer" data-id="${esc(c.channel_id)}" aria-label="Parar de vigiar">${ic('lixo')}</button></div>`).join('') || '<p class="dica">Nenhum canal ainda. O radar adiciona sozinho os que acham vídeo forte.</p>'}</div>
          <div class="linha-campos" style="margin-top:12px">
            <input id="radar-cid" placeholder="ID do canal (UC…)">
            <input id="radar-nome" placeholder="Nome (opcional)">
          </div>
          <button class="btn p" style="margin-top:8px" data-acao="radar-vigiar">${ic('mais', 'p')}Vigiar canal</button>
        </section>
      </div>
    </div>`;

  if (quebrando) relogio(async () => {
    const e = await api('/tarefas/moldes').catch(() => null);
    if (e && e.estado !== 'rodando') { avisar(e.estado === 'pronto' ? 'Moldes prontos.' : `Moldes: ${e.erro}`, e.estado === 'pronto' ? 'bom' : 'erro'); desenharAbaIdeias(); }
  }, 3000);
  ACOES['radar-moldes'] = async (b) => {
    await ocupado(b, () => api('/radar/moldes', { metodo: 'POST' }), 'começando…');
    avisar('Lendo a legenda dos virais e quebrando o roteiro (1 a 2 min).');
    desenharAbaIdeias();
  };
  if (rodando) relogio(async () => {
    const e = await api('/tarefas/radar').catch(() => null);
    if (e && e.estado !== 'rodando') { avisar(e.estado === 'pronto' ? 'Radar terminou.' : `Radar: ${e.erro}`, e.estado === 'pronto' ? 'bom' : 'erro'); desenharAbaIdeias(); }
  }, 2500);

  ACOES['radar-coletar'] = async (b) => {
    await ocupado(b, () => api('/radar/coletar', { metodo: 'POST' }), 'começando…');
    avisar('Radar rodando. Pode levar alguns minutos; acompanhe no Monitor.');
    desenharAbaIdeias();
  };
  ACOES['radar-temas'] = async (b) => {
    const res = await ocupado(b, () => api('/radar/temas', { metodo: 'POST' }), 'pensando…');
    if (res) $('#radar-ideias').innerHTML = res.temas.map((i) => cartaoIdeiaRadar(i)).join('');
  };
  ACOES['radar-vigiar'] = async (b) => {
    const cid = $('#radar-cid').value.trim();
    if (!cid) return avisar('Cole o ID do canal.', 'erro');
    await ocupado(b, () => api('/radar/canais', { metodo: 'POST', corpo: { channel_id: cid, nome: $('#radar-nome').value.trim() } }));
    desenharAbaIdeias();
  };
  ACOES['radar-esquecer'] = async (b) => {
    await ocupado(b, () => api(`/radar/canais/${encodeURIComponent(b.dataset.id)}`, { metodo: 'DELETE' }));
    desenharAbaIdeias();
  };
}

// Molde de um viral: tudo alinhado à esquerda, um bloco embaixo do outro.
function cartaoMolde(m) {
  const g = m.gancho && typeof m.gancho === 'object' ? m.gancho : { como: m.gancho };
  const degraus = (m.degraus || []).map((d) => `<li><b>${esc(String(d.segundo ?? ''))}s</b> ${esc(d.o_que_acontece || '')}${d.por_que_segura ? ` <span class="dica">— ${esc(d.por_que_segura)}</span>` : ''}</li>`).join('');
  return `<div class="lista-item" style="display:block">
    <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:6px">
      <span class="tag verde" style="display:inline-block;width:104px;text-align:center">${esc(String(m.outlier ?? '?'))}× o canal</span>
      <span class="tag" style="display:inline-block;width:104px;text-align:center">${m.duracao ? esc(String(m.duracao)) + ' s' : '—'}</span>
      ${m.serve_para_short === false ? '<span class="tag laranja" style="display:inline-block;width:104px;text-align:center">não serve</span>' : ''}
      <span class="dica">${esc(m.canal || '')}</span></div>
    <a href="https://youtube.com/watch?v=${esc(m.video_id)}" target="_blank" rel="noopener"><b>${esc(m.titulo || m.video_id)}</b></a>
    <span style="display:block;margin-top:4px"><b>Molde:</b> ${esc(m.molde || '—')}</span>
    <span class="dica" style="display:block">Gancho (${esc(String(g.segundo ?? 0))}s): ${esc(g.como || '—')}</span>
    ${m.premissa ? `<span class="dica" style="display:block">Premissa: ${esc(m.premissa)}</span>` : ''}
    ${degraus ? `<ol style="margin:6px 0 4px 18px;padding:0">${degraus}</ol>` : ''}
    ${m.virada ? `<span class="dica" style="display:block">Virada: ${esc(m.virada.como || m.virada)}</span>` : ''}
    ${m.final ? `<span class="dica" style="display:block">Final: ${esc(m.final)}</span>` : ''}
    ${m.como_usar ? `<span style="display:block;margin-top:4px"><b>No nosso canal:</b> ${esc(m.como_usar)}</span>` : ''}
    ${m.nao_copiar ? `<span class="dica" style="display:block">Não copiar: ${esc(m.nao_copiar)}</span>` : ''}
    ${m.exemplo_tema ? `<div style="margin-top:8px;display:flex;gap:8px;align-items:center;flex-wrap:wrap">
      <button class="btn p primario" data-acao="criar-ideia" data-tema="${esc(m.exemplo_tema)}" data-pilar="${esc(m.pilar || 'Escola')}" data-origem="${esc('molde: ' + (m.titulo || ''))}">${ic('mais', 'p')}Criar</button>
      <span>${esc(m.exemplo_tema)}</span></div>` : ''}
  </div>`;
}

function cartaoIdeiaRadar(i) {
  return `<div class="ideia" style="align-items:flex-start;flex-wrap:wrap">
    <div class="corpo"><strong>${esc(i.tema)}</strong>
      <span class="dica">Formato: ${esc(i.formato || '—')}</span><br><span class="dica">Inspirado em: ${esc(i.origem || '—')}</span></div>
    <button class="btn p primario" data-acao="criar-ideia" data-tema="${esc(i.tema)}" data-pilar="${esc(i.pilar || 'Escola')}" data-origem="${esc('radar: ' + (i.origem || ''))}">${ic('mais', 'p')}Criar</button>
  </div>`;
}

// =========================================================================
// Tela: Episódios
// =========================================================================

const EPS = { filtro: 'todos', busca: '' };

async function telaEpisodios(idAbrir) {
  const [eps, { trabalhos }, capas] = await Promise.all([
    api(`/episodios?modelo=${MODELO}`), api('/trabalhos'), api('/capas').catch(() => ({}))]);
  const ativos = new Set(trabalhos.filter((t) => t.estado === 'rodando' || t.estado === 'na_fila').map((t) => t.episodio_id));
  const cat = (ep) => {
    if (ativos.has(ep.id)) return 'producao';
    if (ep.youtube_id || ep.status === 'publicado') return 'publicados';
    if (ep.status === 'pronto') return 'prontos';
    return 'criacao';
  };
  const conta = (k) => eps.filter((e) => cat(e) === k).length;

  tela.innerHTML = `
    <header class="cabeca">
      <div><h1>Episódios</h1><p>Cada episódio passa por roteiro, direção, produção e publicação. Clique em um para ver e continuar de onde parou.</p></div>
      <div class="acoes">
        <button class="btn" data-acao="zerar-roteiros" title="Troca o roteiro de todos os episódios não publicados pelo roteirista atual (com backup)">${ic('girar')}Zerar e refazer roteiros</button>
        <a class="btn primario" href="#/ideias">${ic('mais')}Novo episódio</a></div>
    </header>
    <div id="zerar-andamento"></div>
    <div class="acoes" style="justify-content:space-between;margin-bottom:16px">
      ${segmentos('filtro-ep', [['todos', 'Todos', eps.length], ['criacao', 'Em criação', conta('criacao')], ['producao', 'Produzindo', conta('producao')], ['prontos', 'Prontos', conta('prontos')], ['publicados', 'Publicados', conta('publicados')]], EPS.filtro)}
      <div class="busca" style="width:min(280px,100%)">${ic('busca')}<input type="search" id="busca-ep" placeholder="Buscar episódio" value="${esc(EPS.busca)}"></div>
    </div>
    <div id="lista-eps"></div>`;

  const desenhar = () => {
    const termo = EPS.busca.toLowerCase();
    const lista = eps.filter((e) => (EPS.filtro === 'todos' || cat(e) === EPS.filtro)
      && (!termo || `#${e.id} ${e.titulo} ${e.tema}`.toLowerCase().includes(termo) || termo.replace('#', '') === String(e.id)));
    $('#lista-eps').innerHTML = lista.length ? lista.map((ep) => {
      const [r, cor] = estadoEpisodio(ep, ativos.has(ep.id));
      const capa = capas[ep.id];
      return `<button class="ep-cartao" data-acao="abrir-episodio" data-id="${ep.id}">
        <span class="ep-capa">${capa ? `<img src="${esc(capa)}" alt="" loading="lazy">` : esc((ep.titulo || '?').replace(/^E se\s*/i, '').charAt(0).toUpperCase())}</span>
        <span style="min-width:0">
          <p class="ep-titulo"><span class="dica">#${ep.id}</span> ${esc(ep.titulo)}</p>
          <span class="ep-meta">
            <span class="tag amarela">${esc(ep.pilar)}</span>${tagEstilo(ep.estilo)}
            ${ep.nota_ia != null ? `<span class="tag ${ep.nota_ia >= 7 ? 'verde' : (ep.nota_ia >= 5 ? 'amarela' : 'vermelha')}" title="Nota da discussão do roteiro (${esc(ep.debate_ia)})">IA ${ep.nota_ia}/10</span>` : ''}
            ${ep.nota_ia != null ? `<span class="tag" title="Quanto a reescrita mudou as falas da primeira versão">${ep.alteracao_ia ? `reescrito ${ep.alteracao_ia}%` : 'sem reescrita'}</span>` : ''}
            ${ep.publicar_em ? `<span>${ic('calendario', 'p')} ${quando(ep.publicar_em)}</span>` : ''}
            ${ep.elenco.length ? `<span>${esc(ep.elenco.slice(0, 4).join(', '))}${ep.elenco.length > 4 ? '…' : ''}</span>` : ''}
            <span>· ${relativo(ep.alterado_em)}</span>
          </span>
        </span>
        <span class="acoes"><span class="tag ${cor}">${ativos.has(ep.id) ? '<span class="ponto"></span>' : ''}${r}</span>${ic('seta')}</span>
      </button>`;
    }).join('') : (eps.length ? vazio('busca', 'Nada com esse filtro') : vazio('filme', 'Nenhum episódio ainda', 'Comece por uma ideia.', '<a class="btn primario" href="#/ideias">Ir para Ideias</a>'));
  };
  ligarSegmentos(tela, 'filtro-ep', (v) => { EPS.filtro = v; desenhar(); });
  $('#busca-ep').oninput = (e) => { EPS.busca = e.target.value; desenhar(); };
  desenhar();
  vigiarZerar();
  if (idAbrir) abrirEpisodio(idAbrir);
}

// =========================================================================
// Gaveta do episódio
// =========================================================================

const ABAS_EP = [
  ['resumo', 'Resumo', 'info'], ['roteiro', 'Roteiro', 'livro'], ['direcao', 'Direção', 'claquete'],
  ['audio', 'Áudio', 'musica'], ['producao', 'Produção', 'pulso'], ['revisao', 'Revisão', 'lapis'], ['publicar', 'Publicar', 'youtube'],
];

function passosDoEpisodio(d) {
  const produzindo = d.trabalho && (d.trabalho.estado === 'rodando' || d.trabalho.estado === 'na_fila');
  const pronto = d.status === 'pronto' || d.status === 'publicado' || d.arquivos.length > 0;
  const feitos = {
    ideia: true,
    roteiro: !!d.roteiro,
    direcao: pronto || produzindo,
    producao: pronto,
    pronto,
    publicado: !!d.youtube_id || d.publicados.length > 0,
  };
  const nomes = [['ideia', 'Ideia'], ['roteiro', 'Roteiro'], ['direcao', 'Direção'], ['producao', 'Produção'], ['pronto', 'Pronto'], ['publicado', 'Publicado']];
  let atualMarcado = false;
  return `<div class="fluxo">${nomes.map(([k, n], i) => {
    let cls = feitos[k] ? 'feito' : '';
    if (!feitos[k] && !atualMarcado) { cls = 'atual'; atualMarcado = true; }
    return `<div class="fluxo-passo ${cls}"><span class="bola">${feitos[k] ? ic('check') : i + 1}</span><span>${n}</span></div>`;
  }).join('')}</div>`;
}

async function abrirEpisodio(id, aba = 'resumo') {
  clearInterval(GAVETA.relogio);
  Object.assign(GAVETA, { tipo: 'episodio', id, aba });
  if (!$('#gaveta').classList.contains('aberta')) abrirGaveta('<div class="gaveta-corpo"><p class="carregando">Abrindo o episódio…</p></div>');
  try {
    GAVETA.dados = await api(`/episodios/${id}`);
  } catch (e) {
    abrirGaveta(`${topoGaveta('Episódio')}<div class="gaveta-corpo">${alerta('erro', 'alerta', esc(e.message))}</div>`);
    return;
  }
  if (GLOBAL.rota === 'episodios') history.replaceState(null, '', `#/episodios/${id}`);
  desenharGavetaEpisodio();
  GAVETA.relogio = setInterval(atualizarGavetaEpisodio, 3000);
}

function desenharGavetaEpisodio() {
  const d = GAVETA.dados;
  const [r, cor] = estadoEpisodio(d, d.trabalho && ['rodando', 'na_fila'].includes(d.trabalho.estado));
  abrirGaveta(`
    ${topoGaveta(esc(d.titulo), `<span class="tag amarela">${esc(d.pilar)}</span>${tagEstilo(d.estilo)}<span class="tag ${cor}">${r}</span><span class="dica">#${d.id}${d.publicar_em ? ` · agendado para ${quando(d.publicar_em)}` : ''}</span>`)}
    <div style="padding:16px 24px 0" id="ep-fluxo">${passosDoEpisodio(d)}</div>
    <div class="abas" role="tablist">${ABAS_EP.map(([k, n, i]) => `<button role="tab" data-aba-ep="${k}" aria-selected="${k === GAVETA.aba}">${ic(i, 'p')}${n}</button>`).join('')}</div>
    <div class="gaveta-corpo" id="ep-corpo"></div>`);
  $('#gaveta .abas').onclick = (e) => {
    const b = e.target.closest('[data-aba-ep]');
    if (!b) return;
    GAVETA.aba = b.dataset.abaEp;
    $$('#gaveta [data-aba-ep]').forEach((x) => x.setAttribute('aria-selected', String(x === b)));
    desenharAbaEpisodio();
  };
  desenharAbaEpisodio();
}

function irParaAba(aba) {
  GAVETA.aba = aba;
  $$('#gaveta [data-aba-ep]').forEach((x) => x.setAttribute('aria-selected', String(x.dataset.abaEp === aba)));
  desenharAbaEpisodio();
}
ACOES['ir-aba'] = (b) => irParaAba(b.dataset.aba);

async function atualizarGavetaEpisodio() {
  if (GAVETA.tipo !== 'episodio') return;
  const antes = GAVETA.dados;
  const vivoAntes = antes?.trabalho && ['rodando', 'na_fila'].includes(antes.trabalho.estado);
  const publicandoAntes = antes?.publicando?.some((p) => p.estado === 'rodando');
  if (!vivoAntes && !publicandoAntes) return;     // nada mudando: não pergunta
  try { GAVETA.dados = await api(`/episodios/${GAVETA.id}`); } catch { return; }
  const d = GAVETA.dados;
  const fluxo = $('#ep-fluxo');
  if (fluxo) fluxo.innerHTML = passosDoEpisodio(d);
  const vivo = d.trabalho && ['rodando', 'na_fila'].includes(d.trabalho.estado);
  if (GAVETA.aba === 'producao' || GAVETA.aba === 'publicar' || (vivoAntes && !vivo)) desenharAbaEpisodio();
}

async function desenharAbaEpisodio() {
  const corpo = $('#ep-corpo');
  if (!corpo) return;
  const d = GAVETA.dados;
  const aba = GAVETA.aba;
  const fn = { resumo: abaResumo, roteiro: abaRoteiro, direcao: abaDirecao, audio: abaAudio, producao: abaProducao, revisao: abaRevisao, publicar: abaPublicar }[aba];
  try { await fn(corpo, d); } catch (e) { corpo.innerHTML = alerta('erro', 'alerta', esc(e.message)); }
}

// ------------------------------------------------------------------ resumo
function proximoPasso(d) {
  const vivo = d.trabalho && ['rodando', 'na_fila'].includes(d.trabalho.estado);
  if (vivo) return alerta('info', 'pulso', `<b>Em produção: ${esc(d.trabalho.etapa_atual)}.</b> ${Math.round(d.trabalho.progresso * 100)}% feito.
    <div class="acoes" style="margin-top:10px"><button class="btn p" data-acao="ir-aba" data-aba="producao">Acompanhar</button></div>`);
  if (d.youtube_id || d.publicados.length) return alerta('bom', 'check', `<b>Publicado.</b> ${d.publicados.map((p) => `<a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.formato)} (${esc(p.privacidade)})</a>`).join(' · ')}`);
  if (d.arquivos.length) return alerta('bom', 'check', `<b>Pronto.</b> Confira o vídeo e publique quando quiser.
    <div class="acoes" style="margin-top:10px"><button class="btn p primario" data-acao="ir-aba" data-aba="publicar">${ic('youtube', 'p')}Ver e publicar</button></div>`);
  return cartaoComecar(d);
}

// --------------------------------------------------- zerar e refazer roteiros
function cartaoZerar(z) {
  const l = z.lote || {};
  if (z.estado === 'parado' || !l.total) return '';
  const pct = Math.round((l.feitos / l.total) * 100);
  const falhas = (l.falhas || []).map((f) => `<li>Episódio ${esc(f.id)}: ${esc(String(f.erro).slice(0, 160))}</li>`).join('');
  const rodando = z.estado === 'rodando';
  return alerta(rodando ? 'info' : (falhas ? 'aviso' : 'bom'), rodando ? 'pulso' : 'check', `
    <b>${rodando ? 'Refazendo os roteiros' : 'Roteiros refeitos'}:</b> ${l.feitos} de ${l.total}
    (${l.ok} ${l.ok === 1 ? 'aprovado' : 'aprovados'}${l.falhas?.length ? `, ${l.falhas.length} com falha` : ''})
    ${l.atual ? ` · agora: episódio ${esc(l.atual)} <button class="btn p" data-acao="abrir-episodio" data-id="${esc(l.atual)}">${ic('conversa', 'p')}Ver a reunião</button>` : ''}
    <div style="height:6px;background:var(--borda);border-radius:3px;margin:8px 0"><div style="height:6px;width:${pct}%;background:var(--primaria, #f5b301);border-radius:3px"></div></div>
    ${falhas ? `<details><summary>Falhas (dá para refazer cada uma na gaveta do episódio)</summary><ul>${falhas}</ul></details>` : ''}
    ${l.removidos?.length ? `<span class="dica">Repetidos removidos: ${l.removidos.map(esc).join(', ')}.</span> ` : ''}
    ${l.backup ? `<span class="dica">Backup: <code>${esc(String(l.backup).split(/[\\/]/).pop())}</code></span>` : ''}
    ${rodando ? '<div class="acoes" style="margin-top:8px"><button class="btn p perigo" data-acao="zerar-parar">Parar</button></div>' : ''}`);
}

let VIGIA_ZERAR = null;
async function vigiarZerar() {
  clearInterval(VIGIA_ZERAR);
  const pintar = async () => {
    const caixa = $('#zerar-andamento');
    if (!caixa) { clearInterval(VIGIA_ZERAR); return; }
    let z;
    try { z = await api('/zerar-roteiros'); } catch { return; }
    caixa.innerHTML = cartaoZerar(z);
    if (z.estado !== 'rodando') clearInterval(VIGIA_ZERAR);
  };
  await pintar();
  VIGIA_ZERAR = setInterval(pintar, 5000);
}

ACOES['zerar-roteiros'] = async (b) => {
  const z = await api('/zerar-roteiros');
  if (z.estado === 'rodando') { avisar('Os roteiros já estão sendo refeitos.', 'bom'); return vigiarZerar(); }
  if (!window.confirm(`Zerar e refazer os roteiros de ${z.candidatos} episódio(s) não publicado(s)?\n\n`
    + '• Roteiro, direção, desenhos, vozes e vídeos de cada um saem (vão para um backup no servidor).\n'
    + '• Temas repetidos viram um só.\n'
    + '• O roteirista atual reescreve um por vez (alguns minutos cada), sem produzir sozinho.\n'
    + '• Episódios publicados não são tocados.')) return;
  const r = await ocupado(b, () => api('/zerar-roteiros?confirmar=sim', { metodo: 'POST' }), 'zerando…');
  if (!r) return;
  avisar('Roteiros zerados. O roteirista está refazendo um por vez: pode sair desta tela.', 'bom');
  telaEpisodios();
};

ACOES['zerar-parar'] = async (b) => {
  await ocupado(b, () => api('/zerar-roteiros/parar', { metodo: 'POST' }), 'parando…');
  vigiarZerar();
};

// "Começar o vídeo": roteiro (o estado de verdade), estilo e produzir, num cartão só.
function cartaoComecar(d) {
  const revisado = d.roteiro_origem === 'revisado';
  const escrevendo = d.roteiro_tarefa?.estado === 'rodando';
  const linhaRoteiro = escrevendo
    ? `<span class="tag amarela"><span class="ponto"></span> a IA está escrevendo</span>
       <button class="btn p perigo" data-acao="tarefa-parar" data-chave="roteiro-${d.id}">Parar</button>
       <button class="btn p" data-acao="mesa-abrir" data-eid="${d.id}">${ic('conversa', 'p')}Entrar na reunião</button>`
    : revisado
      ? `<span class="tag verde">pronto para produzir</span>
         <button class="btn p" data-acao="ir-aba" data-aba="roteiro">Ver roteiro</button>
         <button class="btn p" data-acao="escrever-roteiro">${ic('girar', 'p')}Refazer</button>`
      : d.roteiro
        ? `<span class="tag">o último roteiro já foi usado num vídeo</span>
           <button class="btn p primario" data-acao="escrever-roteiro">${ic('varinha', 'p')}Escrever um novo</button>
           <span class="dica">ou produza direto: a produção escreve um novo sem você revisar.</span>`
        : `<span class="tag amarela">ainda não escrito</span>
           <button class="btn p primario" data-acao="escrever-roteiro">${ic('varinha', 'p')}Escrever roteiro</button>
           <span class="dica">ou produza direto: a produção escreve sem você revisar.</span>`;
  const estilo = d.estilo || '2d';
  const passo = (n, titulo, conteudo) => `<div style="display:flex;gap:12px;align-items:flex-start;padding:10px 0;border-top:1px solid var(--borda)">
      <span class="tag" style="flex:none;width:26px;text-align:center">${n}</span>
      <div style="flex:1;min-width:0"><b>${titulo}</b><div class="acoes" style="justify-content:flex-start;margin-top:6px">${conteudo}</div></div></div>`;
  const tarefa = d.roteiro_tarefa || {};
  const avisoRoteiro = tarefa.estado === 'falhou'
    ? alerta('aviso', 'alerta', `<b>A última tentativa de roteiro não foi salva.</b> ${esc(String(tarefa.erro || '').slice(0, 240))}
        ${d.roteiro ? ' Este ainda é o roteiro anterior.' : ''} <button class="btn p" data-acao="mesa-abrir" data-eid="${d.id}">${ic('conversa', 'p')}Ver a reunião</button>`)
    : (d.roteiro_modelo_antigo && !escrevendo
      ? alerta('aviso', 'alerta', '<b>Roteiro do modelo antigo</b> (copiado de <code>roteiros/</code>, feito à mão antes do roteirista atual). Use <b>Refazer</b> para escrever com as regras novas.')
      : '');
  const dbr = d.debate_roteiro || {};
  const avisoMesa = dbr.abaixo_da_nota && !escrevendo && tarefa.estado !== 'falhou'
    ? alerta('aviso', 'alerta', `<b>A mesa achou fraco: nota ${esc(dbr.nota_final)}/10</b> (abaixo de 8, depois de ${esc(dbr.reescritas || 0)} reescrita(s)). Leia o roteiro e a reunião e decida: aprovar, pedir ajuste ou refazer. <button class="btn p" data-acao="mesa-abrir" data-eid="${d.id}">${ic('conversa', 'p')}Ver a reunião</button>`)
    : '';
  return `${avisoRoteiro}${avisoMesa}<section class="cartao destaque" style="margin-bottom:16px">
    <h2 style="margin-bottom:4px">Começar o vídeo</h2>
    <p class="dica" style="margin:0 0 6px">Três passos: o roteiro, o estilo e produzir.</p>
    ${passo(1, 'Roteiro', linhaRoteiro)}
    ${passo(2, 'Estilo do vídeo', `${segmentos('cc-estilo', ESTILOS, estilo)}
      <span class="dica" id="cc-estilo-dica">${estilo === '2-5d' ? 'Câmera 3D voando pelo cenário (renderiza no PC).' : estilo === 'ambos' ? 'As duas versões com o mesmo áudio; você escolhe qual publica.' : 'O desenho de sempre.'}</span>`)}
    ${passo(3, 'Produzir', `<span class="dica">Sai em 1080p, pronto para publicar.</span>
      <button class="btn primario" data-acao="cc-produzir" ${escrevendo ? 'disabled' : ''}>${ic('play', 'p')}Produzir vídeo</button>
      ${revisado ? '<button class="btn p" data-acao="ir-aba" data-aba="direcao">Ajustar a direção antes</button>' : ''}`)}
  </section>`;
}

const NOME_ETAPA = { roteiro: 'Roteiro', arte: 'Desenhos', previa: 'Prévia (vídeo assistido)', publicacao: 'Publicação' };
const COR_CP = { aprovado: 'verde', reprovado: 'vermelha', pendente: 'amarela', bloqueado: '' };

async function carregarAprovacoes(eid) {
  const caixa = $('#ep-aprovacoes');
  if (!caixa) return;
  try {
    const { checkpoints } = await api(`/episodios/${eid}/checkpoints`);
    caixa.innerHTML = `<div class="cartao-topo"><div><h2>Aprovações</h2>
        <p>Roteiro e desenhos: opcionais (dá para produzir sem). Prévia e publicação: só você, antes de ir ao ar.</p></div></div>
      <div class="lista">${checkpoints.map((c) => `
        <div class="lista-item" style="flex-wrap:wrap">
          <div class="corpo"><strong>${esc(NOME_ETAPA[c.etapa] || c.etapa)}</strong>
            <span class="dica">${c.estado === 'aprovado' || c.estado === 'reprovado'
              ? `${esc(c.estado)} por ${esc(c.por || '?')}${c.nota ? ` · “${esc(c.nota)}”` : ''}`
              : esc(c.motivo || (c.quem_pode === 'julio' ? 'só o Julio aprova' : 'você ou o Grok Bot'))}</span></div>
          <span class="tag ${COR_CP[c.estado] || ''}">${esc(c.estado)}</span>
          ${c.etapa === 'roteiro' && c.estado === 'reprovado' ? botaoRefazer() : ''}
          ${c.estado !== 'aprovado' ? `<button class="btn p" data-acao="cp-decidir" data-etapa="${c.etapa}" data-aprovar="1" ${c.estado === 'bloqueado' ? 'disabled' : ''}>${ic('check', 'p')}Aprovar</button>` : ''}
          <button class="btn p fantasma" data-acao="cp-decidir" data-etapa="${c.etapa}" data-aprovar="0">Reprovar</button>
        </div>`).join('')}</div>`;
  } catch (e) { caixa.innerHTML = alerta('erro', 'alerta', esc(e.message)); }
}
ACOES['cp-decidir'] = async (b) => {
  const aprovar = b.dataset.aprovar === '1';
  let nota = '';
  if (!aprovar) {
    nota = await pedirToken('Reprovar', 'O que precisa ser refeito? (vai para o Grok Bot e fica no histórico)', { senha: false });
    if (!nota) return;
  }
  const r = await ocupado(b, () => api(`/episodios/${GAVETA.id}/checkpoints/${b.dataset.etapa}/${aprovar ? 'aprovar' : 'reprovar'}`, { metodo: 'POST', corpo: { nota } }));
  if (r) { avisar(`${NOME_ETAPA[r.etapa] || r.etapa}: ${r.estado}.`, aprovar ? 'bom' : ''); carregarAprovacoes(GAVETA.id); }
};

// Topo do Resumo: a capa do feed (9:16) e a capa do YouTube (16:9), quando o episódio já tem vídeo.
function capaDoResumo(d) {
  const arq = (nome) => (d.arquivos || []).find((a) => a.nome === nome);
  const q0 = arq('quadro0.png'), capa = arq('capa_a.png'), short = arq('short.mp4');
  if (!q0 && !capa) return '';
  const NOME_V = { '2d': '2D', '2-5d': '2,5D' };
  return `<section class="cartao" style="display:flex;gap:16px;align-items:center;flex-wrap:wrap;margin-bottom:16px">
    ${q0 ? `<a href="${esc(q0.url)}" target="_blank" rel="noopener" title="Capa no feed (Short)"><img src="${esc(q0.url)}" alt="Capa do Short"
      style="height:180px;aspect-ratio:9/16;object-fit:cover;border-radius:12px;border:1px solid var(--borda);display:block"></a>` : ''}
    ${capa ? `<a href="${esc(capa.url)}" target="_blank" rel="noopener" title="Capa do YouTube"><img src="${esc(capa.url)}" alt="Capa do YouTube"
      style="height:180px;aspect-ratio:16/9;object-fit:cover;border-radius:12px;border:1px solid var(--borda);display:block"></a>` : ''}
    <div style="flex:1;min-width:200px">
      <h2 style="margin:0 0 6px">${esc(d.titulo)}</h2>
      <div class="acoes" style="justify-content:flex-start;margin-bottom:8px">
        ${tagEstilo(d.estilo)}
        ${short?.duracao ? `<span class="tag">${minSeg(short.duracao)}</span>` : ''}
        ${d.versoes ? `<span class="tag verde">no ar: ${NOME_V[d.versoes.short] || d.versoes.short}</span>` : ''}
      </div>
      <button class="btn p primario" data-acao="ir-aba" data-aba="publicar">${ic('youtube', 'p')}Ver e publicar</button>
    </div>
  </section>`;
}

async function abaResumo(corpo, d) {
  setTimeout(() => carregarAprovacoes(d.id), 0);
  corpo.innerHTML = `
    ${capaDoResumo(d)}
    ${proximoPasso(d)}
    <section class="cartao" id="ep-aprovacoes" style="margin-bottom:16px"><p class="carregando">Lendo as aprovações…</p></section>
    <div class="grade grade-2">
      <section class="cartao">
        <h2 style="margin-bottom:14px">Dados do episódio</h2>
        <div class="campo"><label for="ep-tema">Tema</label><textarea id="ep-tema" rows="2">${esc(d.tema || d.titulo)}</textarea>
          ${d.status !== 'rascunho' ? '<span class="dica">O título final veio do roteiro; mudar o tema só vale para o próximo roteiro.</span>' : ''}</div>
        <div class="campo"><label for="ep-pilar">Pilar</label><select id="ep-pilar">${opcoesPilar(d.pilar)}</select></div>
        <div class="campo"><label for="ep-estilo">Estilo do vídeo</label><select id="ep-estilo">${ESTILOS.map(([v, r]) =>
          `<option value="${v}"${(d.estilo || '2d') === v ? ' selected' : ''}>${r}</option>`).join('')}</select>
          <span class="dica">Vale na próxima produção. "Ambos" sai em 2D e em 2,5D com o mesmo áudio; na aba Publicar você escolhe qual vai ao ar.</span></div>
        <div class="campo"><label for="ep-agenda">Publicar em</label>
          <div class="acoes" style="flex-wrap:nowrap"><input type="datetime-local" id="ep-agenda" value="${esc(praInput(d.publicar_em))}">
          ${d.publicar_em ? `<button class="btn-icone" data-acao="ep-sem-agenda" title="Tirar da agenda">${ic('x')}</button>` : ''}</div></div>
        <button class="btn primario" data-acao="ep-salvar">Salvar</button>
      </section>
      <section class="cartao">
        <h2 style="margin-bottom:14px">Detalhes</h2>
        <dl class="info-linhas">
          <dt>Criado</dt><dd>${relativo(d.criado_em)}</dd>
          <dt>Alterado</dt><dd>${relativo(d.alterado_em)}</dd>
          <dt>Elenco</dt><dd>${esc(d.elenco.join(', ') || '—')}</dd>
          <dt>Origem</dt><dd>${esc(d.origem || 'tema escrito à mão')}</dd>
          <dt>Roteiro</dt><dd>${d.roteiro ? `${plural(d.roteiro.cenas?.length || 0, 'cena', 'cenas')} · ${d.roteiro_origem === 'revisado' ? 'aguardando produção' : 'usado na produção'}` : 'ainda não escrito'}</dd>
          <dt>Pasta</dt><dd>${d.pasta ? `<code>${esc(d.pasta)}</code>` : '—'}</dd>
          <dt>YouTube</dt><dd>${d.youtube_id ? `<a href="https://studio.youtube.com/video/${esc(d.youtube_id)}/edit" target="_blank" rel="noopener">${esc(d.youtube_id)}</a>` : '—'}</dd>
        </dl>
        <div style="margin-top:20px;padding-top:14px;border-top:1px solid var(--borda)">
          <button class="btn p perigo" data-acao="ep-remover">${ic('lixo', 'p')}Remover da lista</button>
          <p class="dica" style="margin:6px 0 0">Os vídeos continuam no disco; apague pela Galeria se quiser.</p>
        </div>
      </section>
    </div>`;
}

ACOES['ep-salvar'] = async (b) => {
  const corpo = { tema: $('#ep-tema').value.trim(), pilar: $('#ep-pilar').value, estilo: $('#ep-estilo')?.value };
  const ag = $('#ep-agenda').value;
  if (ag) corpo.publicar_em = ag;
  const r = await ocupado(b, () => api(`/episodios/${GAVETA.id}`, { metodo: 'PATCH', corpo }), 'salvando…');
  if (r) { GAVETA.dados = r; avisar('Salvo.', 'bom'); desenharGavetaEpisodio(); recarregarTelaAtual(); }
};
ACOES['ep-versao'] = async (b) => {
  const r = await ocupado(b, () => api(`/episodios/${GAVETA.id}/versao`, { metodo: 'POST', corpo: { estilo: b.dataset.estilo } }), 'trocando…');
  if (r) { GAVETA.dados = r; avisar(`Agora vai ao ar a versão ${b.dataset.estilo === '2-5d' ? '2,5D' : '2D'}.`, 'bom'); desenharGavetaEpisodio(); }
};
ACOES['ep-sem-agenda'] = async (b) => {
  const r = await ocupado(b, () => api(`/episodios/${GAVETA.id}`, { metodo: 'PATCH', corpo: { limpar_agenda: true } }));
  if (r) { GAVETA.dados = r; avisar('Tirado da agenda.'); desenharGavetaEpisodio(); recarregarTelaAtual(); }
};
ACOES['ep-remover'] = async () => {
  if (!await perguntar({ titulo: 'Remover este episódio da lista?', texto: 'O roteiro revisado e as correções de direção somem. Vídeos já produzidos continuam na Galeria.', sim: 'Remover', perigo: true })) return;
  try {
    await api(`/episodios/${GAVETA.id}?confirmar=sim`, { metodo: 'DELETE' });
    avisar('Episódio removido.');
    fecharGaveta();
    recarregarTelaAtual();
  } catch (e) { avisar(e.message, 'erro'); }
};
ACOES['escrever-roteiro'] = async (b) => {
  let pedido = '';
  if (GAVETA.dados?.roteiro) {
    const pronto = GAVETA.dados.arquivos?.length > 0;
    pedido = await pedirToken('Refazer roteiro', `O que mudar? Vai para a IA (vazio = usa o motivo da reprovação). O roteiro atual e as correções de direção serão trocados.${pronto ? ' O vídeo pronto só muda quando você produzir de novo.' : ''}`, { senha: false, permitirVazio: true });
    if (pedido === null) return;
  }
  const eid = GAVETA.id;
  const r = await ocupado(b, () => api(`/episodios/${eid}/roteiro`, { metodo: 'POST', corpo: { pedido } }), 'mandando para a IA…');
  if (!r) return;
  avisar('A IA está escrevendo o roteiro. Pode sair desta tela: aviso quando terminar.', 'bom');
  vigiarRoteiro(eid);
  if (GAVETA.tipo === 'episodio' && GAVETA.id === eid) {
    GAVETA.dados = await api(`/episodios/${eid}`);
    desenharGavetaEpisodio();
  }
};

function botaoRefazer(cls = 'btn p primario') {
  const rodando = GAVETA.dados?.roteiro_tarefa?.estado === 'rodando';
  if (rodando) {
    vigiarRoteiro(GAVETA.id);
    return `<button class="${cls}" disabled>${ic('girar', 'p')}A IA está escrevendo…</button>
      <button class="btn p" data-acao="mesa-abrir" data-eid="${GAVETA.id}">${ic('conversa', 'p')}Entrar na reunião</button>`;
  }
  return `<button class="${cls}" data-acao="escrever-roteiro">${ic('girar', 'p')}Refazer roteiro</button>`;
}

// Acompanha a escrita do roteiro em segundo plano, mesmo com a gaveta fechada ou em outra tela.
const VIGIAS_ROTEIRO = new Set();
function vigiarRoteiro(eid) {
  if (VIGIAS_ROTEIRO.has(eid)) return;
  VIGIAS_ROTEIRO.add(eid);
  const relogio = setInterval(async () => {
    let d;
    try { d = await api(`/episodios/${eid}`); } catch { return; }
    const t = d.roteiro_tarefa || {};
    if (t.estado === 'rodando') return;
    clearInterval(relogio);
    VIGIAS_ROTEIRO.delete(eid);
    if (t.estado === 'pronto') avisar(`Roteiro pronto: “${d.titulo}”. Revise a direção.`, 'bom');
    else if (t.estado === 'falhou') avisar(`O roteiro de “${d.titulo}” falhou: ${t.erro || 'erro'}`, 'erro');
    if (GAVETA.tipo === 'episodio' && GAVETA.id === eid) { GAVETA.dados = d; desenharGavetaEpisodio(); }
  }, 4000);
}

// ------------------------------------------------------------------ roteiro
ACOES['previa-virada'] = async b => {
  const caixa = $('#player-virada');
  const comparar = b.dataset.comparar === '1';
  await ocupado(b, async () => {
    let tarefa = await api(`/episodios/${b.dataset.id}/${comparar ? 'comparar' : 'previa-virada'}?estilo=${encodeURIComponent(b.dataset.estilo)}`, { metodo: 'POST' });
    while (['na_fila', 'rodando'].includes(tarefa.estado) && caixa.isConnected) {
      await new Promise(resolve => setTimeout(resolve, 2000));
      tarefa = await api(`/trabalhos/${tarefa.id}`);
    }
    if (!caixa.isConnected) return;
    if (tarefa.estado !== 'pronto') throw new Error(tarefa.erro || 'Prévia interrompida.');
    caixa.innerHTML = (comparar ? '<p class="dica">Esquerda: como é hoje. Direita: com as melhorias (vida no fundo, céu, objeto em ação, sons pela voz).</p>' : '')
      + `<video controls playsinline style="max-height:480px;max-width:100%" src="${esc(tarefa.resultado.url)}?v=${Date.now()}"></video>`;
  }, comparar ? 'Fazendo a cena dos dois jeitos…' : 'Preparando a cena…');
};

function memoriaDaSerie(d) {
  if (!d.serie) return '';
  const capitulos = [...(d.memoria_anterior || [])];
  if (d.roteiro) capitulos.push({capitulo: d.serie_numero, continuidade: d.roteiro.continuidade, gancho: d.roteiro.gancho});
  if (!capitulos.length) return '';
  return `<section class="cartao"><h3>Continuidade da série</h3>${capitulos.map(c => {
    const m = c.continuidade;
    return `<details ${c === capitulos.at(-1) ? 'open' : ''}><summary>Ao fim do capítulo ${esc(c.capitulo)}</summary>
      ${m?.sabem ? `<dl>${Object.entries(m.sabem).map(([nome, fato]) => `<dt>${esc(nome)}</dt><dd>${esc(fato)}</dd>`).join('')}</dl>
      <strong>Pendências</strong><p>${(m.pendencias || []).map(esc).join('<br>') || 'Nenhuma registrada.'}</p>` : '<p>Roteiro sem registro de continuidade.</p>'}
      ${c.gancho ? `<p>Gancho: ${esc(c.gancho)}</p>` : ''}</details>`;
  }).join('')}</section>`;
}

async function abaRoteiro(corpo, d) {
  const r = d.roteiro;
  if (!r) {
    corpo.innerHTML = memoriaDaSerie(d) + vazio('livro', 'Ainda sem roteiro', 'A IA escreve cenas, falas, ação de cada fala, capas e hashtags.', `<button class="btn primario" data-acao="escrever-roteiro">${ic('varinha', 'p')}Escrever roteiro</button>`);
    return;
  }
  corpo.innerHTML = `
    <div class="cartao-topo">
      <div><h2>${esc(r.titulo)}</h2>${r.titulo_feed ? `<p>No feed: “${esc(r.titulo_feed)}”</p>` : ''}</div>
      <div class="acoes">
        <span class="tag ${d.roteiro_origem === 'revisado' ? 'amarela' : 'verde'}">${d.roteiro_origem === 'revisado' ? 'aguardando produção' : 'usado no vídeo'}</span>
        ${botaoRefazer('btn p')}
      </div>
    </div>
    ${(d.estilo === 'ambos' ? ['2d', '2-5d'] : [d.estilo || '2d']).map(e =>
      `<button class="btn" data-acao="previa-virada" data-id="${d.id}" data-estilo="${esc(e)}">Ver a virada em ${e === '2d' ? '2D' : '2,5D'} com som</button>
       <button class="btn" data-acao="previa-virada" data-comparar="1" data-id="${d.id}" data-estilo="${esc(e)}">Comparar hoje × melhorias (${e === '2d' ? '2D' : '2,5D'})</button>`).join(' ')}
    <div id="player-virada"></div>
    ${memoriaDaSerie(d)}
    ${htmlDebate(d.debate_roteiro)}
    ${r.quadro0 ? `<p class="dica">Abertura: <b>${esc(r.quadro0.texto)}</b> com ${esc(r.quadro0.personagem)} (${esc(r.quadro0.emocao)})</p>` : ''}
    ${(r.cenas || []).map((c) => `
      <div class="cena">
        <div class="cena-cabeca">
          <span class="cena-numero">${c.id}</span>
          <span class="tag">${esc(c.cenario)}</span><span class="tag">${esc(c.hora || 'dia')}</span><span class="tag">${esc(c.camera || 'medio')}</span>
          ${c.piada ? '<span class="tag amarela">piada</span>' : ''}
          ${c.palavra_chave ? `<span class="tag azul">${esc(c.palavra_chave)}</span>` : ''}
          ${c.onomatopeia ? `<span class="tag roxa">${esc(c.onomatopeia)}</span>` : ''}
        </div>
        ${c.descricao_visual ? `<div class="cena-desc">${esc(c.descricao_visual)}</div>` : ''}
        ${(c.arte || []).map((a) => `<div class="cena-arte">${ic('varinha', 'p')} ${esc(a.personagem)}: ${esc(a.desenho)}</div>`).join('')}
        <div class="falas">${(c.falas || []).map((f) => `
          <div class="fala"><span class="fala-quem">${esc(f.personagem)}</span>
            <span><span class="fala-texto">${esc(f.texto)}</span>
            <span class="fala-acao">${esc(f.emocao || '')}${['aguda', 'grave'].includes(f.tom_voz) ? ` · voz ${esc(f.tom_voz)}` : ''}${f.acao_visual ? ` · ${esc(f.acao_visual)}` : ''}</span></span></div>`).join('')}</div>
      </div>`).join('')}
    <div class="grade grade-2 secao">
      <div class="cartao"><span class="sobre">Fim do episódio</span>
        <dl class="info-linhas"><dt>Pergunta</dt><dd>${esc(r.pergunta || '—')}</dd><dt>Comentário</dt><dd>${esc(r.comentario || '—')}</dd><dt>Gancho</dt><dd>${esc(r.gancho || '—')}</dd></dl></div>
      <div class="cartao"><span class="sobre">Capas e hashtags</span>
        <div class="acoes">${(r.capas || []).map((c) => `<span class="tag">${esc(c.texto)} · ${esc(c.personagem)}</span>`).join('') || '<span class="dica">—</span>'}</div>
        <div class="acoes" style="margin-top:8px">${(r.hashtags || []).map((h) => `<span class="tag azul">${esc(h)}</span>`).join('')}</div>
        ${(r.novos_personagens || []).length ? `<p class="dica" style="margin:10px 0 0">Personagens novos: ${esc(r.novos_personagens.map((p) => p.nome).join(', '))}</p>` : ''}
      </div>
    </div>`;
}

// Gemini x Claude: a conversa em que uma IA escreve e a outra revisa o roteiro.
const COR_QUEM = { Gemini: 'azul', Claude: 'roxa', DeepSeek: 'amarela', Grok: '', 'Estúdio': 'verde' };
function htmlDebate(db) {
  if (!db || !(db.mensagens || []).length) {
    return `<section class="cartao" style="margin:12px 0"><h2>Discussão do roteiro</h2>
      <p class="dica">Ainda sem discussão. Nos próximos roteiros, uma IA escreve e a outra revisa (gancho, sátira, ritmo, final e personagens) antes de chegar a você.</p></section>`;
  }
  const corNota = (n) => n >= 7 ? 'verde' : (n >= 5 ? 'amarela' : 'vermelha');
  const msgs = db.mensagens.map((m) => `
    <div style="display:flex;gap:10px;align-items:flex-start;margin:10px 0">
      <span class="tag ${COR_QUEM[m.quem] || ''}" style="display:inline-block;width:76px;text-align:center;flex:none">${esc(m.quem)}</span>
      <div style="flex:1;min-width:0">
        <div class="dica" style="margin:0 0 2px">${esc(m.papel)}${m.reescrita ? ' · reescreveu' : ''}${m.em ? ' · ' + new Date(m.em).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }) : ''}</div>
        <div>${esc(m.texto)}</div>
        ${m.notas ? `<div class="acoes" style="margin-top:6px;justify-content:flex-start">${Object.entries(m.notas).map(([k, v]) => `<span class="tag ${corNota(v)}">${esc(k)} ${v}</span>`).join('')}</div>` : ''}
        ${(m.dicas || []).length ? `<ul style="margin:6px 0 0 18px;padding:0">${m.dicas.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
      </div>
    </div>`).join('');
  const sugestoes = (db.sugestoes_texto || []).length ? `<div class="alerta info" style="margin:10px 0">
      <b>Sugestões de texto da mesa (você decide; o roteiro não mudou):</b>
      <ul style="margin:6px 0 0 18px;padding:0">${db.sugestoes_texto.map((s) => `<li>cena ${esc(s.cena)}, fala ${esc(s.fala)} · <b>${esc(s.de)}</b>: “${esc(s.texto)}”${s.porque ? ` <span class="dica">(${esc(s.porque)})</span>` : ''}</li>`).join('')}</ul></div>` : '';
  return `<section class="cartao" style="margin:12px 0">
    <h2 style="margin-bottom:4px">Discussão do roteiro</h2>
    <div style="margin:4px 0 8px"><button class="btn p" data-acao="mesa-abrir" data-eid="${esc(db.episodio ?? GAVETA.id)}">${ic('conversa', 'p')}${db.ao_vivo ? 'Entrar na reunião (ao vivo)' : 'Entrar na reunião'}</button></div>
    ${sugestoes}
    <div class="acoes" style="justify-content:flex-start;margin-bottom:6px">
      <span class="tag">${esc((db.participantes || []).join(' · ') || db.autor + ' · ' + db.revisor)}</span>
      ${(db.fora_da_mesa || []).length ? `<span class="tag vermelha">saiu: ${esc(db.fora_da_mesa.join(', '))}</span>` : ''}
      ${db.nota_final != null ? `<span class="tag ${corNota(db.nota_final)}">nota final ${db.nota_final}/10</span>` : ''}
      ${db.decisao ? `<span class="tag">${esc(db.decisao)}</span>` : ''}
      ${db.alteracao_pct ? `<span class="tag" title="Quanto as falas mudaram da primeira versão para a reescrita">${db.reescrita_usada ? 'reescrito' : 'reescrita descartada'} ${db.alteracao_pct}%</span>` : ''}
    </div>
    ${msgs}
  </section>`;
}

// ------------------------------------------------------------------ direção
let direcaoAtual = null;

async function abaDirecao(corpo) {
  corpo.innerHTML = '<p class="carregando">Lendo a direção de cena…</p>';
  direcaoAtual = await api(`/episodios/${GAVETA.id}/direcao`);
  const m = direcaoAtual;
  if (!m.tem_roteiro) {
    const d = GAVETA.dados;
    corpo.innerHTML = d.status !== 'rascunho'
      ? vazio('claquete', 'A direção deste episódio já foi usada', 'Ela vale para o roteiro antes de produzir. Para refazer o vídeo, escreva outro roteiro.', `<button class="btn" data-acao="escrever-roteiro">${ic('varinha', 'p')}Escrever outro roteiro</button>`)
      : vazio('claquete', 'Primeiro, o roteiro', 'O diretor só escolhe a ação de cada fala depois que o roteiro existe. Assim nenhuma imagem é desenhada sem você ver.', `<button class="btn primario" data-acao="escrever-roteiro">${ic('varinha', 'p')}Escrever roteiro</button>`);
    return;
  }
  const opcoes = '<option value="">Só falando (automático)</option>' + m.acoes.map((a) => `<option value="${esc(a.chave)}">${esc(a.rotulo)}</option>`).join('');
  const totalFalas = m.cenas.reduce((n, c) => n + c.falas.filter((f) => !f.narrador).length, 0);

  corpo.innerHTML = `
    <div class="cartao-topo">
      <div><h2>Direção de cena</h2>
        <p>${plural(m.cenas.length, 'cena', 'cenas')} · ${plural(totalFalas, 'desenho de fala', 'desenhos de fala')} · ${m.imagens} já no disco · ${m.desligadas} desligadas · ${plural(m.ajustes, 'correção salva', 'correções salvas')}</p></div>
    </div>
    ${alerta('info', 'info', 'A <b>ação</b> é o que aparece no desenho de cada fala. Troque no seletor, ajuste o prompt (em inglês) ou desligue a imagem — aí a fala usa a pose do personagem e não gasta crédito.')}
    ${m.cenas.map((c) => `
      <div class="cena">
        <div class="cena-cabeca"><span class="cena-numero">${c.id}</span><span class="tag">${esc(c.cenario)}</span>
          <span class="dica" style="flex:1;min-width:0">${esc(c.descricao_visual || '')}</span></div>
        ${c.falas.map((f) => f.narrador ? `
          <div class="dir-fala"><div class="dir-mini">narração</div>
            <div><span class="tag">${esc(f.personagem)}</span> <span>${esc(f.texto)}</span>
            <p class="dica" style="margin:4px 0 0">Narração não tem desenho de ação.</p></div></div>` : `
          <div class="dir-fala ${f.desligado ? 'desligada' : ''}" data-fala data-cena="${c.id}" data-linha="${f.linha}"
              data-auto="${esc(f.acao)}" data-objeto="${esc(f.objeto)}">
            <div class="dir-mini">${f.imagem ? `<a href="${esc(f.imagem)}" target="_blank" rel="noopener"><img src="${esc(f.imagem)}" alt="Ação desenhada"></a>` : 'ainda não desenhada'}</div>
            <div style="min-width:0">
              <div><span class="tag amarela">${esc(f.personagem)}</span> <span>${esc(f.texto)}</span> ${f.corrigida ? '<span class="tag azul">corrigida</span>' : ''}</div>
              <div class="dir-controles">
                <select aria-label="Ação">${opcoes}</select>
                <input class="prompt" value="${esc(f.prompt)}" data-original="${esc(f.prompt)}" aria-label="Prompt da imagem" title="O que vai no desenho (em inglês)">
                ${interruptor(`img-${c.id}-${f.linha}`, 'Nova imagem', !f.desligado, 'class="sem"')}
              </div>
            </div>
          </div>`).join('')}
      </div>`).join('')}
    <div class="acoes" style="position:sticky;bottom:-40px;background:var(--fundo);padding:14px 0;margin-top:12px;border-top:1px solid var(--borda);justify-content:flex-end">
      <button class="btn" data-acao="escrever-roteiro">${ic('girar', 'p')}Outro roteiro</button>
      <button class="btn" data-acao="dir-salvar">Salvar direção</button>
      <button class="btn primario" data-acao="dir-produzir">${ic('play', 'p')}Salvar e produzir</button>
    </div>`;

  $$('[data-fala]', corpo).forEach((linha) => {
    const sel = $('select', linha);
    const inp = $('input.prompt', linha);
    const sem = $('input.sem', linha);
    sel.value = linha.dataset.auto || '';
    const marcar = () => linha.classList.toggle('mudou',
      (sel.value || '') !== (linha.dataset.auto || '') || inp.value !== inp.dataset.original || !sem.checked);
    sel.onchange = () => {
      const a = m.acoes.find((x) => x.chave === sel.value);
      if (a) inp.value = a.modelo.replace('{obj}', (linha.dataset.objeto || '').trim() || a.padrao);
      marcar();
    };
    inp.oninput = marcar;
    sem.onchange = () => { linha.classList.toggle('desligada', !sem.checked); marcar(); };
  });
}

function linhasDaDirecao() {
  return $$('#ep-corpo [data-fala]').map((linha) => {
    const sel = $('select', linha), inp = $('input.prompt', linha), sem = $('input.sem', linha);
    const igual = (sel.value || '') === (linha.dataset.auto || '');
    return {
      cena: Number(linha.dataset.cena), linha: Number(linha.dataset.linha),
      acao: igual ? '' : (sel.value || ''),
      prompt: inp.value !== inp.dataset.original ? inp.value : '',
      desligado: !sem.checked,
    };
  });
}
async function salvarDirecao(b) {
  const r = await ocupado(b, () => api(`/episodios/${GAVETA.id}/direcao`, { metodo: 'PUT', corpo: { linhas: linhasDaDirecao() } }), 'salvando…');
  if (r) avisar(`${plural(r.salvas, 'correção guardada', 'correções guardadas')}.`, 'bom');
  return r;
}
ACOES['dir-salvar'] = async (b) => { if (await salvarDirecao(b)) desenharAbaEpisodio(); };
ACOES['dir-produzir'] = async (b) => {
  if (!await salvarDirecao(b)) return;
  await produzirEpisodio(GAVETA.id, { rascunho: false, longo: false });
};

// ------------------------------------------------------------------ áudio
async function abaAudio(corpo) {
  corpo.innerHTML = '<p class="carregando">Montando a direção de áudio…</p>';
  const m = await api(`/episodios/${GAVETA.id}/audio`);
  if (m.vazio) { corpo.innerHTML = vazio('musica', 'Sem roteiro ainda', m.aviso); return; }
  const som = m.som;
  corpo.innerHTML = `
    <div class="cartao-topo"><div><h2>Direção de áudio</h2><p>O app escolhe sozinho o ambiente, a trilha de cada ato e os efeitos pelo que a cena descreve.</p></div></div>
    ${som.pode_renderizar ? alerta('bom', 'check', `Todos os ${som.usa} sons existem na biblioteca.`)
      : alerta('', 'alerta', `Faltam ${som.ausentes.length} de ${som.usa} sons: ${esc(som.ausentes.map((a) => a.nome).join(', '))}. O estúdio sintetiza o que faltar. <a href="#/som">Ver biblioteca</a>`)}
    <div class="tabela-caixa"><table>
      <thead><tr><th>Cena</th><th>Ambiente</th><th>Trilha</th><th>Efeitos</th><th>Falas</th></tr></thead>
      <tbody>${m.cenas.map((c) => `<tr>
        <td><span class="cena-numero">${c.cena}</span></td>
        <td>${esc(c.ambiente.nome)}<div class="dica">${esc(c.ambiente.elementos.join(', '))}</div></td>
        <td><span class="tag azul">${esc(c.trilha.momento)}</span><div class="dica">${esc(c.trilha.faixa)}</div></td>
        <td>${c.efeitos.map((e) => `<span class="tag">${esc(e)}</span>`).join(' ') || '<span class="dica">—</span>'}</td>
        <td>${esc(c.falas.map((f) => f.personagem).join(', ')) || '<span class="dica">—</span>'}</td></tr>`).join('')}</tbody>
    </table></div>`;
}

// ------------------------------------------------------------------ produção
async function produzirEpisodio(id, opcoes) {
  try {
    const r = await api(`/episodios/${id}/produzir`, { metodo: 'POST', corpo: opcoes });
    avisar(r.ja_na_fila ? 'Este episódio já está na fila.' : 'Produção na fila. Acompanhe ao vivo.', 'bom');
    batimento();
    if (GAVETA.tipo === 'episodio' && GAVETA.id === id) {
      GAVETA.dados = await api(`/episodios/${id}`);
      GAVETA.aba = 'producao';
      desenharGavetaEpisodio();
    }
  } catch (e) { avisar(e.message, 'erro'); }
}

async function abaProducao(corpo, d) {
  const t = d.trabalho;
  const vivo = t && ['rodando', 'na_fila'].includes(t.estado);
  const revisado = d.roteiro_origem === 'revisado';
  let registroHtml = '';
  if (t) {
    const reg = await api('/registro?desde=0').catch(() => ({ linhas: [] }));
    const linhas = reg.linhas.filter((l) => l.origem === `#${t.id}` || (vivo && l.origem === 'terminal')).slice(-40);
    registroHtml = `<section class="cartao" style="margin-top:16px">
      <div class="cartao-topo"><div><h2>Registro desta produção</h2><p>O que o estúdio anotou, passo a passo.</p></div><a class="btn p" href="#/monitor">${ic('terminal', 'p')}Registro completo</a></div>
      <div class="console" style="height:240px">${linhas.length ? linhas.map(linhaConsole).join('') : '<div class="console-vazio">Nada anotado ainda.</div>'}</div></section>`;
  }
  corpo.innerHTML = `
    ${vivo ? '' : `<section class="cartao" style="margin-bottom:16px">
      <h2 style="margin-bottom:6px">${d.arquivos.length ? 'Produzir de novo' : 'Produzir'}</h2>
      <p class="dica" style="margin:0 0 14px">${revisado ? 'Vai usar o roteiro e a direção que você revisou.' : d.roteiro && d.status !== 'rascunho' ? 'A IA escreve um roteiro novo para esta produção.' : 'A IA escreve o roteiro no meio da produção, sem revisão.'}</p>
      <div class="acoes" style="margin-bottom:12px;align-items:center;justify-content:flex-start">
        <span class="dica">Estilo do vídeo</span>
        ${segmentos('prod-estilo', ESTILOS, d.estilo || '2d')}
      </div>
      <p class="dica" id="prod-estilo-dica" style="margin:-4px 0 12px">${(d.estilo || '2d') === '2-5d' ? 'Mesmo roteiro, vozes e som; o vídeo sai do motor 2,5D no PC (Short vertical e, com o vídeo longo ligado, também o 16:9 do YouTube; ~20 s de render por segundo).' : 'O desenho de sempre: Desenhista, cenas e montagem.'}</p>
      <div class="pilha" style="gap:10px;margin-bottom:16px">
        <span class="dica">Sai em 1080p, pronto para publicar.</span>
        ${interruptor('prod-longo', 'Vídeo longo (14 cenas, 5–6 min)', false, revisado ? 'disabled' : '')}
        ${revisado ? '<span class="dica">O vídeo longo precisa de um roteiro próprio; o revisado tem 5 cenas.</span>' : ''}
      </div>
      <button class="btn primario g" data-acao="prod-iniciar">${ic('play')}Mandar produzir</button>
    </section>`}
    ${t ? `<section class="cartao ${vivo ? 'destaque' : ''}">${cartaoTrabalho(t, { comLink: false })}</section>`
      : vazio('claquete', 'Nenhuma produção deste episódio ainda', 'A produção roda uma de cada vez, porque todas usam a mesma placa de vídeo.')}
    ${registroHtml}`;
}
ACOES['prod-iniciar'] = (b) => {
  const estilo = $('[data-seg="prod-estilo"] [aria-pressed="true"]')?.dataset.valor || GAVETA.dados?.estilo || '2d';
  return ocupado(b, () => produzirEpisodio(GAVETA.id, {
    rascunho: false, longo: $('#prod-longo').checked && !$('#prod-longo').disabled,
    estilo,
  }), 'enviando…');
};
// troca de estilo no cartão Produzir (o motivo aparece embaixo; o longo é só no 2D por enquanto)
document.addEventListener('click', (e) => {
  const bt = e.target.closest('[data-seg="prod-estilo"] button');
  if (!bt) return;
  $$('[data-seg="prod-estilo"] button').forEach((x) => x.setAttribute('aria-pressed', String(x === bt)));
  const v = bt.dataset.valor;
  const dica = $('#prod-estilo-dica');
  if (dica) dica.textContent = v === '2-5d' ? 'Mesmo roteiro, vozes e som; o vídeo sai do motor 2,5D no PC (Short vertical e, com o vídeo longo ligado, também o 16:9 do YouTube; ~20 s de render por segundo).' : 'O desenho de sempre: Desenhista, cenas e montagem.';
});

// ------------------------------------------------------------------ revisão (considerações → melhorias)
// O Julio assiste o vídeo e escreve livre o que poderia ser melhor; a IA tira instruções gerais que os
// vídeos novos seguem (página Melhorias). Nada preso ao segundo do vídeo (decisão de 03/12/2026).
const REV = { eid: null, salvar: null };
const GRUPOS_REV = [
  ['roteiro', '✍️ Roteiro', 'sala de ideias, roteirista e mesa leem antes de escrever e de dar nota', ['roteiro', 'outro']],
  ['desenho', '🎨 Desenho e cenário', 'desenhista e diretor de arte leem antes de cada desenho', ['desenho', 'cenario']],
  ['voz', '🎙️ Voz e som', 'produção, na hora de gerar as falas e mixar', ['voz', 'som']],
  ['animacao', '🎬 Edição e animação', 'diretor de câmera do 2D e do 2,5D', ['animacao']],
];
const NOME_ESTADO_MEL = { criada: 'criada', editada: 'editada por você', reforcada: 'reforçada', refeita: 'refeita (transformou de novo)',
  ativa: 'ligada', desligada: 'desligada', excluida: 'excluída', programacao: 'esperando programação', programada: 'programada' };

function marcaMelhoria(r, eid) {
  if (eid && r.episodio_origem === eid) return '<span class="mel-b novo">novo</span>';
  if (eid && (r.reforcos || []).includes(eid)) return '<span class="mel-b ref">reforçada</span>';
  if (!eid && (r.reforcos || []).length) return `<span class="mel-b ref">reforçada ${r.reforcos.length}×</span>`;
  return '';
}

function origemMelhoria(r) {
  const eps = [r.episodio_origem, ...(r.reforcos || [])].filter(Boolean);
  return eps.length ? `de ${eps.map((e) => `<a href="#/episodios/${e}" class="mel-ep">#${e}</a>`).join(', ')}` : '';
}

function itemMelhoria(r, eid, completo) {
  const desl = r.estado === 'desligada';
  const prog = r.estado === 'programacao' || r.estado === 'programada';
  const acoes = completo ? `<span class="mel-acoes">
      ${prog ? '' : `<button class="mel-link" data-acao="mel-editar" data-id="${r.id}">editar</button>`}
      <button class="mel-link perigo" data-acao="mel-excluir" data-id="${r.id}">excluir</button>
      <button class="mel-link" data-acao="mel-hist" data-id="${r.id}">histórico</button>
      ${prog ? '' : `<button class="mel-chave ${desl ? '' : 'on'}" data-acao="mel-chave" data-id="${r.id}" role="switch" aria-checked="${!desl}" title="${desl ? 'Desligada: os vídeos novos não seguem. Clique para ligar.' : 'Valendo. Clique para desligar.'}"></button>`}
    </span>` : '';
  const estado = prog ? `<span class="mel-st ${r.estado === 'programada' ? 'ok' : ''}">${r.estado === 'programada' ? `programada${r.pr ? ' · ' + esc(r.pr) : ''}` : 'na fila do Claude'}</span>` : '';
  return `<div class="mel-item ${desl ? 'desl' : ''} ${marcaMelhoria(r, eid) && eid ? 'destaque' : ''}" data-mel="${r.id}">
    <p class="mel-texto">${esc(r.regra)}</p>
    <div class="mel-meta">${marcaMelhoria(r, eid)}${estado}${completo ? origemMelhoria(r) : ''}${desl ? ' · desligada' : ''}${acoes}</div>
    <div class="mel-hist-caixa" hidden></div>
  </div>`;
}

function blocoInstrucoes(lista, eid, completo) {
  const vivas = lista.filter((r) => r.estado !== 'excluida');
  if (!vivas.length) {
    return `<div class="rev-cab"><b>O que os próximos vídeos vão seguir</b></div>
      <p class="dica">Ainda não há instruções. Escreva suas considerações e clique em “Transformar em melhorias”.</p>`;
  }
  const valendo = vivas.filter((r) => r.estado === 'ativa').length;
  const novas = eid ? vivas.filter((r) => r.episodio_origem === eid || (r.reforcos || []).includes(eid)).length : 0;
  const ordem = (a, b) => (marcaMelhoria(b, eid) ? 1 : 0) - (marcaMelhoria(a, eid) ? 1 : 0) || String(b.criada_em).localeCompare(String(a.criada_em));
  const grupo = ([chave, nome, quem, areas]) => {
    const itens = vivas.filter((r) => areas.includes(r.area) && r.estado !== 'programacao' && r.estado !== 'programada').sort(ordem);
    if (!itens.length) return '';
    const visiveis = completo ? itens : itens.filter((r) => marcaMelhoria(r, eid));
    const resto = completo ? [] : itens.filter((r) => !marcaMelhoria(r, eid));
    return `<section class="mel-grupo" data-grupo="${chave}">
      <div class="mel-gcab">${nome}<span class="mel-n">${itens.filter((r) => r.estado === 'ativa').length} valendo</span></div>
      <div class="mel-quem">${quem}</div>
      ${visiveis.map((r) => itemMelhoria(r, eid, completo)).join('')}
      ${resto.length ? `<details class="mel-resto"><summary>+ ${plural(resto.length, 'instrução', 'instruções')}</summary>${resto.map((r) => itemMelhoria(r, eid, completo)).join('')}</details>` : ''}
    </section>`;
  };
  const progs = vivas.filter((r) => r.estado === 'programacao' || r.estado === 'programada').sort(ordem);
  return `<div class="rev-cab"><b>O que os próximos vídeos vão seguir</b>
      <span class="dica">${plural(valendo, 'instrução valendo', 'instruções valendo')}${novas ? ` · <span class="mel-novas">${plural(novas, 'nova deste vídeo', 'novas deste vídeo')}</span>` : ''}</span></div>
    ${GRUPOS_REV.map(grupo).join('')}
    ${progs.length ? `<section class="mel-grupo prog">
      <div class="mel-gcab">⚙ Esperando programação<span class="mel-n">não dá para resolver só com instrução: vai para o Claude</span></div>
      ${progs.map((r) => itemMelhoria(r, eid, completo)).join('')}</section>` : ''}
    ${completo ? '' : '<p class="dica" style="margin-top:8px">Editar, excluir, desligar e ver o histórico de cada instrução: <a href="#/melhorias">página Melhorias →</a></p>'}`;
}

async function abaRevisao(corpo, d) {
  const videos = d.arquivos.filter((a) => a.tipo === 'video' && /^short(-outra)?\.mp4$/.test(a.nome));
  const rv = await api(`/episodios/${d.id}/revisao`);
  REV.eid = d.id;
  const v2d = videos.find((a) => a.nome === 'short.mp4') || videos[0];
  const v25 = videos.find((a) => a.nome === 'short-outra.mp4');
  const c = rv.consideracoes;
  corpo.innerHTML = `
    <div class="rev-topo">
      <div class="rev-video">
        ${v2d ? `<video id="rev-video" src="${esc(v2d.url)}" controls playsinline preload="metadata"></video>
          ${v25 ? `<div class="rev-seg"><button data-acao="rev-versao" data-url="${esc(v2d.url)}" aria-pressed="true">2D</button><button data-acao="rev-versao" data-url="${esc(v25.url)}" aria-pressed="false">2,5D</button></div>` : ''}`
        : `<div class="rev-semvideo">${ic('filme')}<span>O vídeo aparece aqui quando a produção terminar.</span></div>`}
      </div>
      <div class="rev-campo">
        <div class="rev-cab"><b>Suas considerações</b><span class="dica">escreva do seu jeito, quantas quiser</span></div>
        <textarea id="rev-texto" rows="10" placeholder="O que poderia ser melhor neste vídeo? Ex.: o fundo ficou vazio, a voz da professora está sem emoção, esse desenho não faz sentido…">${esc(c.texto)}</textarea>
        <div class="rev-botoes">
          <span class="dica" id="rev-salvo">${c.salvo_em ? `salvo ${relativo(c.salvo_em)}` : ''}</span>
          <button class="btn p" data-acao="rev-transformar">${ic('varinha', 'p')}Transformar em melhorias</button>
          <button class="btn p primario" data-acao="rev-refazer" id="rev-refazer" ${rv.pode_refazer ? '' : 'disabled'}
            title="Mesma história, roteiro reescrito pela mesa com as melhorias e desenhos refeitos. Fica pendente para você ler antes de produzir.">${ic('girar', 'p')}Refazer com as melhorias</button>
        </div>
        <p class="dica" id="rev-dica-refazer">${rv.pode_refazer ? 'Refazer guarda o vídeo atual como “versão anterior” e reescreve o roteiro; você lê antes de produzir.' : 'O Refazer acende depois que as considerações viram melhorias.'}</p>
      </div>
    </div>
    <div class="rev-largo" id="rev-instrucoes">${blocoInstrucoes(rv.instrucoes, d.id, false)}</div>`;
  const campo = $('#rev-texto');
  campo.oninput = () => {
    $('#rev-refazer').disabled = true;
    $('#rev-salvo').textContent = 'salvando…';
    clearTimeout(REV.salvar);
    REV.salvar = setTimeout(() => salvarConsideracoes(d.id).catch((e) => avisar(e.message, 'erro')), 800);
  };
}

async function salvarConsideracoes(eid) {
  clearTimeout(REV.salvar);
  const campo = $('#rev-texto');
  if (!campo) return null;
  const rv = await api(`/episodios/${eid}/consideracoes`, { metodo: 'PUT', corpo: { texto: campo.value } });
  const salvo = $('#rev-salvo');
  if (salvo) salvo.textContent = 'salvo agora';
  const bt = $('#rev-refazer');
  if (bt) bt.disabled = !rv.pode_refazer;
  return rv;
}

ACOES['rev-versao'] = (b) => {
  const v = $('#rev-video');
  if (v) { v.src = b.dataset.url; v.play().catch(() => {}); }
  $$('[data-acao="rev-versao"]').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
};

ACOES['rev-transformar'] = (b) => ocupado(b, async () => {
  const eid = REV.eid;
  const salvo = await salvarConsideracoes(eid);
  if (!salvo?.consideracoes?.texto?.trim()) { avisar('Escreva suas considerações primeiro.', 'erro'); return; }
  const rv = await api(`/episodios/${eid}/consideracoes/transformar`, { metodo: 'POST' });
  $('#rev-instrucoes').innerHTML = blocoInstrucoes(rv.instrucoes, eid, false);
  $('#rev-refazer').disabled = !rv.pode_refazer;
  $('#rev-dica-refazer').textContent = 'Refazer guarda o vídeo atual como “versão anterior” e reescreve o roteiro; você lê antes de produzir.';
  avisar(`${plural(rv.novas.length, 'melhoria nova', 'melhorias novas')} para os próximos vídeos.`, 'bom');
}, 'a IA está lendo…');

ACOES['rev-refazer'] = async (b) => {
  if (!await perguntar({ titulo: 'Refazer este vídeo com as melhorias?',
    texto: 'Mesma história: a mesa reescreve o roteiro seguindo as melhorias e, na produção, os desenhos são refeitos. O vídeo atual fica guardado como “versão anterior”. O roteiro novo fica esperando você ler e mandar produzir.',
    sim: 'Refazer' })) return;
  await ocupado(b, async () => {
    await api(`/episodios/${REV.eid}/refazer-com-melhorias`, { metodo: 'POST' });
    avisar('Reescrevendo o roteiro com as melhorias. Acompanhe na reunião da mesa.', 'bom');
    GAVETA.dados = await api(`/episodios/${REV.eid}`);
    irParaAba('roteiro');
  }, 'começando…');
};

// ------------------------------------------------------------------ página Melhorias
const MEL = { aba: 'valendo' };

async function telaMelhorias() {
  const m = await api(`/melhorias?modelo=${MODELO}`);
  const c = m.contagem;
  const progs = (c.programacao || 0);
  tela.innerHTML = `
    <header class="cabeca"><div><h1>Melhorias</h1>
      <p>Tudo o que os vídeos novos seguem, tirado das suas considerações. Vale para todo episódio criado daqui para frente.</p></div></header>
    <div class="abas mel-abas" role="tablist">
      <button role="tab" data-acao="mel-aba" data-aba="valendo" aria-selected="${MEL.aba === 'valendo'}">Instruções valendo</button>
      <button role="tab" data-acao="mel-aba" data-aba="historico" aria-selected="${MEL.aba === 'historico'}">Histórico</button>
    </div>
    <div class="mel-resumo">
      <span class="mel-pill"><b>${c.ativa || 0}</b> valendo</span>
      <span class="mel-pill"><b>${c.desligada || 0}</b> desligadas</span>
      <span class="mel-pill"><b>${progs}</b> esperando programação</span>
      <span class="mel-pill"><b>${c.programada || 0}</b> programadas</span>
      ${MEL.aba === 'valendo' ? '<input class="mel-busca" id="mel-busca" type="search" placeholder="buscar instrução…">' : ''}
    </div>
    <div id="mel-corpo"></div>`;
  if (MEL.aba === 'valendo') {
    $('#mel-corpo').innerHTML = `<div class="cartao">${blocoInstrucoes(m.instrucoes, null, true)}</div>`;
    $('#mel-busca').oninput = (e) => {
      const termo = e.target.value.toLowerCase();
      $$('#mel-corpo .mel-item').forEach((x) => { x.hidden = termo && !x.textContent.toLowerCase().includes(termo); });
    };
  } else {
    await desenharHistoricoMelhorias();
  }
}

async function desenharHistoricoMelhorias() {
  const h = await api('/melhorias/historico');
  const porDia = {};
  for (const e of h.historico) (porDia[String(e.em).slice(0, 10)] ||= []).push(e);
  const dia = (d) => { const [a, mm, dd] = d.split('-'); return `${dd}/${mm}/${a}`; };
  $('#mel-corpo').innerHTML = `<div class="cartao">
    ${h.excluidas.length ? `<div class="mel-dia">Excluídas (dá para restaurar)</div>${h.excluidas.map((r) => `<div class="mel-item desl">
        <p class="mel-texto">${esc(r.regra)}</p>
        <div class="mel-meta">${origemMelhoria(r)}<span class="mel-acoes"><button class="mel-link" data-acao="mel-restaurar" data-id="${r.id}">restaurar</button></span></div></div>`).join('')}` : ''}
    ${Object.keys(porDia).length ? Object.entries(porDia).map(([d, evs]) => `<div class="mel-dia">${dia(d)}</div>
      ${evs.map((e) => `<div class="mel-ev"><span class="mel-q">${String(e.em).slice(11, 16)} · ${esc(NOME_ESTADO_MEL[e.tipo] || e.tipo)}</span>
        ${e.episodio_id ? ` · <a href="#/episodios/${e.episodio_id}" class="mel-ep">#${e.episodio_id}</a>` : ''}
        <div>${e.tipo === 'editada' ? `<span class="mel-antes">${esc(e.antes)}</span> → ${esc(e.depois)}` : esc(e.regra)}${e.pr ? ` · ${esc(e.pr)}` : ''}</div></div>`).join('')}`).join('')
      : '<p class="dica">Nada ainda. O histórico começa quando você transforma as primeiras considerações.</p>'}
  </div>`;
}

async function recarregarMelhorias() {
  if (GLOBAL.rota === 'melhorias') return telaMelhorias();
  if (GAVETA.tipo === 'episodio' && GAVETA.aba === 'revisao' && REV.eid) {
    const rv = await api(`/episodios/${REV.eid}/revisao`);
    const caixa = $('#rev-instrucoes');
    if (caixa) caixa.innerHTML = blocoInstrucoes(rv.instrucoes, REV.eid, false);
  }
  return undefined;
}

ACOES['mel-aba'] = (b) => { MEL.aba = b.dataset.aba; telaMelhorias().catch((e) => avisar(e.message, 'erro')); };

ACOES['mel-chave'] = (b) => ocupado(b, async () => {
  const ligar = b.getAttribute('aria-checked') !== 'true';
  await api(`/melhorias/${b.dataset.id}`, { metodo: 'PATCH', corpo: { estado: ligar ? 'ativa' : 'desligada' } });
  avisar(ligar ? 'Instrução ligada: os vídeos novos seguem.' : 'Instrução desligada: os vídeos novos não seguem mais.', 'bom');
  await recarregarMelhorias();
}, '');

ACOES['mel-excluir'] = async (b) => {
  const item = b.closest('[data-mel]');
  if (!await perguntar({ titulo: 'Excluir esta instrução?', texto: `“${$('.mel-texto', item)?.textContent || ''}”\nEla sai da lista e os vídeos novos não seguem mais. Fica no Histórico, de onde dá para restaurar.`, sim: 'Excluir', perigo: true })) return;
  await ocupado(b, async () => {
    await api(`/melhorias/${b.dataset.id}`, { metodo: 'PATCH', corpo: { estado: 'excluida' } });
    avisar('Instrução excluída.', 'bom');
    await recarregarMelhorias();
  }, '');
};

ACOES['mel-restaurar'] = (b) => ocupado(b, async () => {
  await api(`/melhorias/${b.dataset.id}`, { metodo: 'PATCH', corpo: { estado: 'ativa' } });
  avisar('Instrução restaurada e valendo de novo.', 'bom');
  await recarregarMelhorias();
}, '');

ACOES['mel-editar'] = (b) => {
  const item = b.closest('[data-mel]');
  const p = $('.mel-texto', item);
  if (!p || $('textarea', item)) return;
  p.outerHTML = `<div class="mel-edita"><textarea rows="3">${esc(p.textContent)}</textarea>
    <div class="acoes"><button class="btn p fantasma" data-acao="mel-cancelar">Cancelar</button><button class="btn p primario" data-acao="mel-salvar" data-id="${b.dataset.id}">Salvar</button></div></div>`;
  $('textarea', item).focus();
};
ACOES['mel-cancelar'] = () => recarregarMelhorias();
ACOES['mel-salvar'] = (b) => ocupado(b, async () => {
  const texto = $('textarea', b.closest('[data-mel]')).value;
  await api(`/melhorias/${b.dataset.id}`, { metodo: 'PATCH', corpo: { texto } });
  avisar('Instrução editada. Transformar de novo não desfaz sua edição.', 'bom');
  await recarregarMelhorias();
}, 'salvando…');

ACOES['mel-hist'] = async (b) => {
  const item = b.closest('[data-mel]');
  const caixa = $('.mel-hist-caixa', item);
  if (!caixa.hidden) { caixa.hidden = true; return; }
  const h = await api('/melhorias/historico').catch((e) => { avisar(e.message, 'erro'); return null; });
  if (!h) return;
  const evs = h.historico.filter((e) => e.regra_id === b.dataset.id);
  caixa.innerHTML = evs.length ? evs.map((e) => `<div class="mel-ev"><span class="mel-q">${quando(e.em)} · ${esc(NOME_ESTADO_MEL[e.tipo] || e.tipo)}</span>
      ${e.episodio_id ? ` · <a href="#/episodios/${e.episodio_id}" class="mel-ep">#${e.episodio_id}</a>` : ''}
      ${e.tipo === 'editada' ? `<div><span class="mel-antes">${esc(e.antes)}</span> → ${esc(e.depois)}</div>` : ''}</div>`).join('')
    : '<p class="dica">Sem histórico.</p>';
  caixa.hidden = false;
};

// ------------------------------------------------------------------ publicar
function midiaHtml(a, todos = []) {
  const vertical = a.proporcao === '9:16';
  // capa enquanto o vídeo está parado: quadro 0 no Short, capa A no longo
  const capa = todos.find((x) => x.nome === (a.nome === 'short.mp4' ? 'quadro0.png' : 'capa_a.png'));
  const conteudo = a.tipo === 'video'
    ? `<video src="${esc(a.url)}" controls preload="metadata" playsinline${capa ? ` poster="${esc(capa.url)}"` : ''}></video>`
    : `<a href="${esc(a.url)}" target="_blank" rel="noopener"><img src="${esc(a.url)}" alt="${esc(a.rotulo)}" loading="lazy"></a>`;
  return `<figure class="midia ${vertical ? 'vertical' : 'horizontal'}">${conteudo}
    <figcaption><span>${esc(a.rotulo)}${a.duracao ? ` · ${minSeg(a.duracao)}` : ''} · ${a.mb} MB${a.alterado_em ? ` · ${dataHora(a.alterado_em)}` : ''}</span>
    <a href="${esc(a.url)}" download title="Baixar">${ic('baixar', 'p')}</a></figcaption></figure>`;
}

const NOME_FORMATO = { short: 'Short (9:16)', longo: 'Vídeo longo (16:9)', completo: 'Novelinha completa (9:16)' };
const NOME_CURTO = { short: 'Short', longo: 'Longo', completo: 'Completo' };

async function abaPublicar(corpo, d) {
  if (!d.arquivos.length) {
    corpo.innerHTML = vazio('youtube', 'Nada para publicar ainda', 'Quando a produção terminar, o vídeo, as capas e o texto do YouTube aparecem aqui.', '<button class="btn" data-acao="ir-aba" data-aba="producao">Ir para Produção</button>');
    return;
  }
  const videos = d.arquivos.filter((a) => a.tipo === 'video');
  const imagens = d.arquivos.filter((a) => a.tipo !== 'video');
  const p = d.publicacao;
  const cfg = await api('/ajustes');
  const seriado = d.serie || d.serie_id || ['novelinha', 'novela', 'série', 'serie'].includes(d.formato);
  const formatos = videos.map((v) => v.nome.replace('.mp4', ''))
    .filter(f => f !== 'completo' && !f.endsWith('-outra') && !seriado && cfg.canal.destinos.avulso.youtube);
  const vs = d.versoes;
  const NOME_V = { '2d': '2D', '2-5d': '2,5D' };
  const cartaoVersoes = vs ? `<section class="cartao" style="margin-bottom:16px">
      <h2 style="margin-bottom:6px">Duas versões deste episódio</h2>
      <p class="dica" style="margin:0 0 10px">O mesmo áudio, em 2D e em 2,5D. Vai ao ar a que estiver no Short: hoje é a <b>${NOME_V[vs.short]}</b>. A outra fica guardada aqui embaixo.</p>
      <div class="acoes" style="justify-content:flex-start">
        ${['2d', '2-5d'].map((e) => `<button class="btn p ${vs.short === e ? 'primario' : ''}" data-acao="ep-versao" data-estilo="${e}" ${vs.short === e ? 'disabled' : ''}>${vs.short === e ? 'No ar: ' : 'Publicar a '}${NOME_V[e]}</button>`).join('')}
      </div></section>` : '';
  corpo.innerHTML = `${cartaoVersoes}
    <section class="cartao">
      <div class="cartao-topo"><h2>Vídeos</h2><span class="dica">pasta <code>${esc(d.pasta)}</code></span></div>
      <div class="midias">${videos.map((v) => midiaHtml(v, d.arquivos)).join('')}</div>
      <h3 style="margin:18px 0 10px">Capas e primeiro quadro</h3>
      <div class="midias">${imagens.map((i) => midiaHtml(i)).join('')}</div>
    </section>

    <div class="grade grade-2 secao">
      <section class="cartao">
        <h2 style="margin-bottom:14px">Texto do YouTube</h2>
        ${p ? `
          <span class="rotulo">Título</span>
          <div class="copiar"><pre id="pub-titulo">${esc(p.titulo)}</pre><button class="btn-icone" data-acao="copiar" data-alvo="#pub-titulo" title="Copiar">${ic('copiar')}</button></div>
          <span class="rotulo">Descrição</span>
          <div class="copiar"><pre id="pub-desc">${esc(p.descricao)}</pre><button class="btn-icone" data-acao="copiar" data-alvo="#pub-desc" title="Copiar">${ic('copiar')}</button></div>
          <div class="acoes">${(p.hashtags || []).map((h) => `<span class="tag azul">${esc(h)}</span>`).join('')}</div>`
          : '<p class="dica">Sem publicacao.json: produza de novo para gerar título, descrição e hashtags.</p>'}
      </section>

      <section class="cartao">
        <h2 style="margin-bottom:6px">Enviar para o YouTube</h2>
        <p class="dica" style="margin:0 0 14px">Sobe como <b>privado</b> por padrão: você confere no YouTube Studio e publica com um clique.</p>
        ${formatos.length ? '' : '<p class="dica">YouTube indisponível para este conteúdo. Consulte Ajustes › Canal.</p>'}
        ${formatos.map((f) => {
          const t = d.publicando.find((x) => x.chave === `publicar-${d.id}-${f}`) || {};
          const pub = d.publicados.find((x) => x.formato === f);
          return `<div class="lista-item" style="flex-wrap:wrap">
            <div class="corpo"><strong>${NOME_FORMATO[f] || f}</strong>
              <span class="dica">${pub ? `enviado: <a href="${esc(pub.url)}" target="_blank" rel="noopener">${esc(pub.url)}</a> (${esc(pub.privacidade)})`
                : t.estado === 'rodando' ? 'enviando…' : t.estado === 'falhou' ? `<span class="erro-txt">${esc(t.erro)}</span>` : 'ainda não enviado'}</span></div>
            <select id="priv-${f}" style="width:auto"><option value="private">Privado</option><option value="unlisted">Não listado</option><option value="public">Público</option></select>
            <button class="btn p primario" data-acao="publicar" data-formato="${f}" ${t.estado === 'rodando' ? 'disabled' : ''}>${t.estado === 'rodando' ? `<span class="girando">${ic('girar', 'p')}</span>enviando` : `${ic('enviar', 'p')}Enviar`}</button>
          </div>`;
        }).join('')}
        <p class="dica" style="margin:14px 0 0">Na primeira vez: salve a credencial OAuth do Google Cloud como <code>dados/youtube-client.json</code>. O navegador abre para você autorizar.</p>
      </section>
    </div>
    <section class="cartao secao" id="ep-antes"><p class="carregando">Conferindo a lista Antes de publicar…</p></section>
    <section class="cartao secao" id="ep-pedidos"><p class="carregando">Lendo os pedidos de publicação…</p></section>`;
  carregarPedidos(d, formatos);
}

// Antes de publicar: a lista anti-desmonetização (app/servicos/antes_de_publicar.py). Trava "Aprovar publicação".
const ESTADO_ADP = { ok: ['verde', 'check'], problema: ['vermelha', 'alerta'] };
const ADP = { eid: null, r: null };
function cartaoAntesDePublicar(eid, r) {
  const grupos = [...new Set(r.itens.map((i) => i.grupo))];
  const faltam = r.itens.filter((i) => i.estado === 'problema' || (i.estado === 'mao' && !i.marcado)).length;
  return `<div class="cartao-topo"><div><h2>Antes de publicar</h2>
      <p>O YouTube corta a monetização de vídeo com cara de fábrica. O que dá, o estúdio confere sozinho; o resto é com você.</p></div>
      <span class="tag ${r.pode_aprovar ? 'verde' : 'amarela'}">${r.pode_aprovar ? 'tudo certo' : `${faltam} pendente${faltam > 1 ? 's' : ''}`}</span></div>
    <div class="adp-grupos">${grupos.map((g) => `<div class="adp-grupo"><p class="sobre">${esc(g)}</p>${r.itens.filter((i) => i.grupo === g).map((i) => {
      if (i.estado === 'mao') {
        return `<button class="adp-item mao${i.marcado ? ' marcado' : ''}" data-acao="adp-marcar" data-eid="${eid}" data-item="${esc(i.id)}" data-marcado="${i.marcado ? 1 : 0}" aria-pressed="${i.marcado}">
          <span class="adp-caixa">${i.marcado ? '✓' : ''}</span><span><b>${esc(i.texto)}</b><small>${esc(i.motivo || 'confira e marque')}</small></span></button>`;
      }
      const [cor, icone] = ESTADO_ADP[i.estado] || ['', 'check'];
      return `<div class="adp-item ${i.estado}"><span class="tag ${cor}">${ic(icone, 'p')}</span><span><b>${esc(i.texto)}</b><small>${esc(i.motivo)}</small></span></div>`;
    }).join('')}</div>`).join('')}</div>
    ${r.pode_aprovar ? '' : '<p class="dica" style="margin:12px 0 0">"Aprovar publicação" fica desligado até todos os itens estarem ok.</p>'}`;
}
function aplicarAntesDePublicar(eid, r) {
  ADP.eid = eid; ADP.r = r;
  const caixa = $('#ep-antes');
  if (caixa) caixa.innerHTML = cartaoAntesDePublicar(eid, r);
  $$('[data-acao="pub-aprovar"]').forEach((x) => { x.disabled = !r.pode_aprovar; x.title = r.pode_aprovar ? '' : 'Complete a lista Antes de publicar'; });
}
async function carregarAntesDePublicar(eid) {
  try { aplicarAntesDePublicar(eid, await api(`/episodios/${eid}/antes-de-publicar`)); } catch (e) {
    const caixa = $('#ep-antes');
    if (caixa) caixa.innerHTML = alerta('erro', 'alerta', `Não consegui conferir a lista Antes de publicar: ${esc(e.message)}`);
  }
}
ACOES['adp-marcar'] = async (b) => {
  const r = await ocupado(b, () => api(`/episodios/${b.dataset.eid}/antes-de-publicar/${b.dataset.item}`,
    { metodo: 'PUT', corpo: { marcado: b.dataset.marcado !== '1' } }));
  if (r) aplicarAntesDePublicar(Number(b.dataset.eid), r);
};

const COR_PEDIDO = { aguardando_aprovacao: 'amarela', aprovado: 'verde', enviando: 'amarela', enviado: 'azul',
  falhou: 'vermelha', reprovado: 'vermelha', cancelado: '', invalidado: 'laranja' };

async function carregarPedidos(d, formatos) {
  const caixa = $('#ep-pedidos');
  if (!caixa) return;
  carregarAntesDePublicar(d.id);
  let dados;
  try { dados = await api(`/episodios/${d.id}/publicacao`); } catch (e) { caixa.innerHTML = alerta('erro', 'alerta', esc(e.message)); return; }
  const pedidos = dados.pedidos || [];
  caixa.innerHTML = `
    <div class="cartao-topo"><div><h2>Pedidos de publicação</h2>
      <p>O Grok Bot (ou você) pede; só você aprova, preso ao vídeo exato: outro render invalida a aprovação.</p></div></div>
    ${pedidos.length ? `<div class="lista">${pedidos.map((p) => `
      <div class="lista-item" style="flex-wrap:wrap">
        <div class="corpo"><strong>#${p.id} · ${NOME_CURTO[p.formato] || p.formato} · ${esc({ private: 'privado', unlisted: 'não listado', public: 'público' }[p.privacidade] || p.privacidade)}${p.publicar_em ? ` · agendado ${quando(p.publicar_em)}` : ''}</strong>
          <span class="dica">pedido por ${esc(p.criado_por || '?')} · vídeo ${esc(p.video_sha256.slice(0, 12))}…${p.erro ? ` · <span class="erro-txt">${esc(p.erro)}</span>` : ''}${p.video_id ? ` · YouTube ${esc(p.video_id)}` : ''}</span></div>
        <span class="tag ${COR_PEDIDO[p.estado] || ''}">${esc(p.estado.replace('_', ' '))}</span>
        ${p.estado === 'aguardando_aprovacao' ? `
          <button class="btn p primario" data-acao="pub-aprovar" data-id="${p.id}" data-sha="${esc(p.video_sha256)}" data-titulo="${esc(p.titulo)}">${ic('check', 'p')}Aprovar publicação</button>
          <button class="btn p fantasma" data-acao="pub-decidir" data-id="${p.id}" data-acao-pub="reprovar">Reprovar</button>` : ''}
        ${p.estado === 'aprovado' ? `<button class="btn p primario" data-acao="pub-decidir" data-id="${p.id}" data-acao-pub="enviar">${ic('enviar', 'p')}Enviar agora</button>` : ''}
        ${['aguardando_aprovacao', 'aprovado'].includes(p.estado) ? `<button class="btn p fantasma" data-acao="pub-decidir" data-id="${p.id}" data-acao-pub="cancelar">Cancelar</button>` : ''}
      </div>`).join('')}</div>` : '<p class="dica">Nenhum pedido ainda.</p>'}
    <div class="acoes" style="margin-top:14px;flex-wrap:wrap">
      <select id="ped-formato" style="width:auto">${formatos.map((f) => `<option value="${f}">${NOME_CURTO[f] || f}</option>`).join('')}</select>
      <select id="ped-priv" style="width:auto"><option value="private">Privado</option><option value="unlisted">Não listado</option><option value="public">Público</option></select>
      <input type="datetime-local" id="ped-quando" style="width:auto" title="Opcional: o YouTube publica sozinho nessa hora">
      <button class="btn p" data-acao="pub-pedir" ${formatos.length ? '' : 'disabled'}>${ic('mais', 'p')}Pedir publicação</button>
    </div>`;
  if (ADP.eid === d.id && ADP.r) aplicarAntesDePublicar(d.id, ADP.r);   // a lista pode ter chegado antes dos pedidos
}
ACOES['pub-pedir'] = async (b) => {
  const corpo = { formato: $('#ped-formato').value, privacidade: $('#ped-priv').value, publicar_em: $('#ped-quando').value || null };
  if (await ocupado(b, () => api(`/episodios/${GAVETA.id}/publicacao/pedidos`, { metodo: 'POST', corpo }), 'conferindo…')) {
    avisar('Pedido criado. Assista à prévia e aprove.', 'bom');
    desenharAbaEpisodio();
  }
};
ACOES['pub-aprovar'] = async (b) => {
  if (!await perguntar({ titulo: 'Aprovar esta publicação?', texto: `“${b.dataset.titulo}”\nVocê assistiu ao vídeo que está aqui agora? A aprovação vale só para ele (hash ${b.dataset.sha.slice(0, 12)}…).`, sim: 'Assisti e aprovo' })) return;
  if (await ocupado(b, () => api(`/episodios/${GAVETA.id}/publicacao/pedidos/${b.dataset.id}/aprovar`, { metodo: 'POST', corpo: { video_sha256: b.dataset.sha } }))) {
    avisar('Publicação aprovada.', 'bom');
    desenharAbaEpisodio();
  }
};
ACOES['pub-decidir'] = async (b) => {
  const acao = b.dataset.acaoPub;
  let nota = '';
  if (acao === 'reprovar') {
    nota = await pedirToken('Reprovar publicação', 'O que precisa mudar?', { senha: false });
    if (!nota) return;
  }
  if (await ocupado(b, () => api(`/episodios/${GAVETA.id}/publicacao/pedidos/${b.dataset.id}/${acao}`, { metodo: 'POST', corpo: { nota } }))) {
    avisar({ reprovar: 'Pedido reprovado.', enviar: 'Envio começou.', cancelar: 'Pedido cancelado.' }[acao], 'bom');
    GAVETA.dados = await api(`/episodios/${GAVETA.id}`);
    desenharAbaEpisodio();
  }
};
ACOES['publicar'] = async (b) => {
  const f = b.dataset.formato;
  const priv = $(`#priv-${f}`).value;
  if (priv === 'public' && !await perguntar({ titulo: 'Publicar direto como público?', texto: 'O vídeo entra no ar assim que terminar de enviar.', sim: 'Publicar público' })) return;
  const r = await ocupado(b, () => api(`/episodios/${GAVETA.id}/publicar`, { metodo: 'POST', corpo: { formato: f, privacidade: priv } }), 'enviando…');
  if (!r) return;
  avisar('Envio começou. Pode levar alguns minutos.', 'bom');
  GAVETA.dados = await api(`/episodios/${GAVETA.id}`);
  desenharAbaEpisodio();
};

// =========================================================================
// Tela: Agenda
// =========================================================================

async function telaAgenda() {
  const a = await api('/agenda');
  const c = a.canal;
  const diasLongo = new Set(c.dias_longo.map((d) => ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sab'].indexOf(d)));
  const hoje = new Date(); hoje.setHours(0, 0, 0, 0);
  const porDia = {};
  for (const ep of a.agendados) {
    const d = dataLocal(ep.publicar_em);
    if (!d) continue;
    const k = `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
    (porDia[k] ||= []).push({ ...ep, hora: `${dois(d.getHours())}:${dois(d.getMinutes())}` });
  }
  const futuros = a.agendados.filter((e) => dataLocal(e.publicar_em) >= hoje);
  const dias = Array.from({ length: 14 }, (_, i) => { const d = new Date(hoje); d.setDate(d.getDate() + i); return d; });
  // 3+ Shorts seguidos do mesmo modelo: avisa (a agenda alterna sozinha quando outro modelo tem vídeo pronto)
  let seq = 0, ultimo = null, repeticao = '';
  for (const d of dias) {
    const k = `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
    const longoDia = diasLongo.has(d.getDay());
    const s = (porDia[k] || []).find((e) => !(longoDia && e.hora === c.hora_longo));
    const mod = s ? (s.modelo || 'e-se-fosse') : null;
    seq = mod && mod === ultimo ? seq + 1 : (mod ? 1 : 0);
    ultimo = mod;
    if (seq === 3 && MODELOS.lista.length > 1 && !repeticao) repeticao = alerta('aviso', 'alerta', `<b>3 dias seguidos de ${esc(MODELOS.por[mod]?.nome || mod)}</b> a partir de ${d.getDate() - 2}/${d.getMonth() + 1}. Alternar os modelos deixa o canal com menos cara de fábrica.`);
  }

  tela.innerHTML = `
    <header class="cabeca">
      <div><h1>Agenda</h1><p>Short todo dia às ${esc(c.horario_short)} · longo ${esc(c.dias_longo.join(' e '))} às ${esc(c.hora_longo)}. Cada episódio pronto entra sozinho na próxima vaga livre.</p></div>
      <div class="acoes"><a class="btn" href="#/ajustes">${ic('engrenagem', 'p')}Mudar horários</a></div>
    </header>
    <section class="grade grade-3">
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('calendario')}Agendados à frente</span><span class="kpi-valor">${futuros.length}<small> / ${c.fila_minima_dias} dias</small></span>
        <div class="barra ${futuros.length >= c.fila_minima_dias ? 'verde' : ''}"><i style="width:${Math.min(100, 100 * futuros.length / Math.max(1, c.fila_minima_dias))}%"></i></div></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('check')}Prontos sem data</span><span class="kpi-valor">${a.prontos_sem_data.length}</span><span class="kpi-nota">dá para agendar abaixo</span></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('relogio')}Próximo</span><span class="kpi-valor" style="font-size:20px">${futuros[0] ? quando(futuros[0].publicar_em) : '—'}</span><span class="kpi-nota">${esc(futuros[0]?.titulo || 'nada agendado')}</span></div>
    </section>

    ${repeticao}
    <section class="secao">
      <p class="sobre">Próximos 14 dias</p>
      <div class="calendario">${dias.map((d) => {
        const k = `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
        const eps = porDia[k] || [];
        const diaDeLongo = diasLongo.has(d.getDay());
        const temLongo = diaDeLongo && eps.some((e) => e.hora === c.hora_longo);
        const temShort = eps.some((e) => !(diaDeLongo && e.hora === c.hora_longo));
        return `<div class="dia ${d.getTime() === hoje.getTime() ? 'hoje' : ''}">
          <div class="dia-topo"><span>${DIAS[d.getDay()]}</span><b>${d.getDate()}</b></div>
          ${eps.map((e) => `<button class="vaga cheia ${e.youtube_id ? 'publicado' : ''}" data-acao="abrir-episodio" data-id="${e.id}" title="${esc((MODELOS.por[e.modelo]?.nome ? `${MODELOS.por[e.modelo].nome}: ` : '') + e.titulo)}">${MODELOS.lista.length > 1 ? ic(MODELOS.por[e.modelo || 'e-se-fosse']?.icone || 'filme', 'p') : ''}${e.hora} · ${esc(e.titulo)}</button>`).join('')}
          ${!temShort ? `<span class="vaga livre">${esc(c.horario_short)} short livre</span>` : ''}
          ${diaDeLongo && !temLongo ? `<span class="vaga livre">${esc(c.hora_longo)} longo livre</span>` : ''}
        </div>`;
      }).join('')}</div>
    </section>

    <div class="grade grade-2 secao">
      <section class="cartao">
        <div class="cartao-topo"><div><h2>Prontos sem data</h2><p>Escolha quando cada um vai ao ar.</p></div></div>
        ${a.prontos_sem_data.length ? `<div class="lista">${a.prontos_sem_data.map((e) => `
          <div class="lista-item" style="flex-wrap:wrap">
            <div class="corpo"><strong>${esc(e.titulo)}</strong><span class="dica">${esc(e.pilar)} ${tagModelo(e.modelo)}</span></div>
            <input type="datetime-local" id="ag-${e.id}" style="width:auto">
            <button class="btn p primario" data-acao="agendar" data-id="${e.id}">Agendar</button>
          </div>`).join('')}</div>` : '<p class="dica">Nenhum. Tudo que está pronto já tem data.</p>'}
      </section>
      <section class="cartao">
        <div class="cartao-topo"><h2>Todos os agendamentos</h2></div>
        ${a.agendados.length ? `<div class="lista">${a.agendados.slice().reverse().map((e) => `
          <div class="lista-item">
            <div class="corpo clicavel" data-acao="abrir-episodio" data-id="${e.id}" style="cursor:pointer"><strong>${esc(e.titulo)}</strong><span class="dica">${quando(e.publicar_em)}</span></div>
            ${e.youtube_id ? '<span class="tag azul">publicado</span>' : dataLocal(e.publicar_em) < hoje ? '<span class="tag laranja">passou</span>' : '<span class="tag verde">agendado</span>'}
            <button class="btn-icone" data-acao="desagendar" data-id="${e.id}" title="Tirar da agenda">${ic('x')}</button>
          </div>`).join('')}</div>` : '<p class="dica">Nada agendado.</p>'}
      </section>
    </div>`;
}
ACOES['agendar'] = async (b) => {
  const v = $(`#ag-${b.dataset.id}`).value;
  if (!v) return avisar('Escolha a data e a hora.', 'erro');
  if (await ocupado(b, () => api(`/episodios/${b.dataset.id}`, { metodo: 'PATCH', corpo: { publicar_em: v } }))) { avisar('Agendado.', 'bom'); telaAgenda(); }
};
ACOES['desagendar'] = async (b) => {
  if (await ocupado(b, () => api(`/episodios/${b.dataset.id}`, { metodo: 'PATCH', corpo: { limpar_agenda: true } }))) { avisar('Tirado da agenda.'); telaAgenda(); }
};

// =========================================================================
// Tela: Galeria
// =========================================================================

let GALERIA = null;
let GALERIA_ABA = 'tudo';

const ORDENS_GALERIA = {
  recentes: ['Mais recentes', (a, b) => (b.produzido_em || '').localeCompare(a.produzido_em || '')],
  antigos: ['Mais antigos', (a, b) => (a.produzido_em || '9').localeCompare(b.produzido_em || '9')],
  titulo: ['Título (A–Z)', (a, b) => a.titulo.localeCompare(b.titulo, 'pt-BR')],
  duracao: ['Duração do Short', (a, b) => durShort(b) - durShort(a)],
};
const durShort = (g) => g.arquivos.find((x) => x.nome === 'short.mp4')?.duracao || 0;
function ordemGaleria() {
  let o = 'recentes';
  try { o = localStorage.getItem('galeria-ordem') || o; } catch { /* sem armazenamento */ }
  return ORDENS_GALERIA[o] ? o : 'recentes';
}
function dataHora(iso) {
  const d = dataLocal(iso);
  return d ? `${dois(d.getDate())}/${dois(d.getMonth() + 1)}/${d.getFullYear()} ${dois(d.getHours())}:${dois(d.getMinutes())}` : '';
}

// As novelinhas são gravadas como episódios soltos; aqui elas voltam a ser
// série: um cartão por série, com os episódios na ordem do gancho.
function gruposDeSerie(episodios) {
  const mapa = new Map();
  for (const g of episodios) {
    if (!g.serie) continue;
    // a id separa duas novelinhas de mesmo nome; sem ela, cai no nome
    const chave = g.serie_id || g.serie;
    if (!mapa.has(chave)) mapa.set(chave, { nome: g.serie, total: 0, eps: [], recente: '' });
    const gr = mapa.get(chave);
    gr.eps.push(g);
    gr.total = Math.max(gr.total, g.serie_total || 0);
    if ((g.produzido_em || '') > gr.recente) gr.recente = g.produzido_em || '';
  }
  const grupos = [...mapa.values()];
  grupos.forEach((gr) => gr.eps.sort((a, b) => (a.serie_numero || 0) - (b.serie_numero || 0)));
  return grupos.sort((a, b) => b.recente.localeCompare(a.recente));
}

function cartaoDaSerie(gr) {
  // episódio produzido duas vezes não conta como dois degraus
  const prontos = new Set(gr.eps.map((g) => g.serie_numero || 0));
  const faltam = Math.max(0, gr.total - prontos.size);
  const completa = gr.total > 0 && !faltam;
  const selo = completa ? 'série completa' : gr.total ? `${faltam} a produzir` : 'em produção';
  return `<section class="cartao secao">
    <div class="cartao-topo"><div><h2>${esc(gr.nome)}</h2>
      <p>${plural(prontos.size, 'episódio', 'episódios')}${gr.total ? ` de ${gr.total}` : ''} produzidos · cada um termina na pergunta do próximo</p></div>
      <span class="tag ${completa ? 'verde' : 'amarela'}">${selo}</span></div>
    <div class="lista">${gr.eps.map((g) => `<div class="lista-item">
      <div class="corpo"><strong>${g.serie_numero ? `Episódio ${g.serie_numero} · ` : ''}${esc(g.titulo)}</strong>
        <span class="dica">${g.produzido_em ? `${dataHora(g.produzido_em)} · ` : ''}${plural(g.cenas, 'cena', 'cenas')} · ${plural(g.falas, 'fala', 'falas')}</span>
        ${g.gancho ? `<span class="dica">Gancho: ${esc(g.gancho)}</span>` : ''}</div>
      <button class="btn p" data-acao="abrir-pasta" data-pasta="${esc(g.pasta)}">Abrir</button></div>`).join('')}</div>
  </section>`;
}

async function telaGaleria() {
  GALERIA = await api('/galeria');
  desenharGaleria();
}

function desenharGaleria() {
  const { resumo, arquivados } = GALERIA;
  const ordem = ordemGaleria();
  const episodios = [...GALERIA.episodios].sort(ORDENS_GALERIA[ordem][1]);
  const grupos = gruposDeSerie(episodios);
  tela.innerHTML = `
    <header class="cabeca">
      <div><h1>Galeria</h1><p>Tudo o que já foi produzido: Shorts, vídeos longos, capas e o primeiro quadro, uma pasta por episódio.</p></div>
      <div class="acoes">
        <label class="dica" for="galeria-ordem">Ordenar</label>
        <select id="galeria-ordem" style="width:auto">${Object.entries(ORDENS_GALERIA).map(([k, [r]]) =>
          `<option value="${k}"${k === ordem ? ' selected' : ''}>${r}</option>`).join('')}</select>
        <button class="btn" data-acao="recarregar">${ic('girar', 'p')}Atualizar</button></div>
    </header>
    <section class="grade grade-4">
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('filme')}Pastas</span><span class="kpi-valor">${resumo.episodios}</span></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('play')}Vídeos</span><span class="kpi-valor">${resumo.videos}</span></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('imagem')}Capas</span><span class="kpi-valor">${resumo.capas}</span></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('relogio')}Minutos de Short</span><span class="kpi-valor">${resumo.minutos_short}</span></div>
    </section>
    <section class="secao">${segmentos('galeria-aba', [['tudo', 'Tudo', episodios.length], ['serie', 'Novela & série', grupos.length]], GALERIA_ABA)}</section>
    <section class="secao">
      ${GALERIA_ABA === 'serie'
        ? (grupos.length ? grupos.map(cartaoDaSerie).join('')
          : vazio('filme', 'Nenhuma novelinha produzida', 'Os episódios de uma série aparecem aqui agrupados, na ordem, quando forem produzidos.'))
        : episodios.length ? `<div class="mosaico">${episodios.map((g) => {
        const capa = g.arquivos.find((a) => a.nome === 'capa_a.png');
        const q0 = g.arquivos.find((a) => a.nome === 'quadro0.png');
        const img = capa || q0;
        const short = g.arquivos.find((a) => a.nome === 'short.mp4');
        return `<button class="peca-cartao" data-acao="abrir-pasta" data-pasta="${esc(g.pasta)}">
          <div class="peca-imagem ${!capa && q0 ? 'vertical' : ''}">${img ? `<img src="${esc(img.url)}" alt="" loading="lazy">` : ic('filme')}
            <span class="selos"><span class="tag ${g.completo ? 'verde' : 'amarela'}">${g.completo ? 'completo' : 'parcial'}</span>
            ${g.serie ? `<span class="tag">${g.serie_numero ? `Ep. ${g.serie_numero}` : 'novelinha'}</span>` : ''}
            ${short?.duracao ? `<span class="tag">${minSeg(short.duracao)}</span>` : ''}</span></div>
          <div class="peca-corpo"><strong>${esc(g.titulo)}</strong>
            ${g.produzido_em ? `<span class="dica" title="Data e hora do vídeo">${ic('relogio', 'p')} ${dataHora(g.produzido_em)}</span>` : ''}
            <span class="dica">${plural(g.cenas, 'cena', 'cenas')} · ${plural(g.falas, 'fala', 'falas')}${g.pilar ? ` · ${esc(g.pilar)}` : ''}</span></div>
        </button>`;
      }).join('')}</div>` : vazio('imagem', 'Nada produzido ainda', 'Os vídeos aparecem aqui quando a primeira produção terminar.')}
    </section>
    ${arquivados.length ? `<section class="cartao secao">
      <div class="cartao-topo"><div><h2>Arquivados (${arquivados.length})</h2><p>Fora da galeria, mas os arquivos continuam no disco.</p></div></div>
      <div class="lista">${arquivados.map((a) => `<div class="lista-item">
        <div class="corpo"><strong>${esc(a.titulo)}</strong><span class="dica"><code>${esc(a.pasta)}</code> · ${plural(a.videos, 'vídeo', 'vídeos')} · ${a.mb} MB</span></div>
        <button class="btn p" data-acao="restaurar" data-pasta="${esc(a.pasta)}">Restaurar</button>
        <button class="btn p perigo" data-acao="apagar-pasta" data-pasta="${esc(a.pasta)}" data-arquivado="true">Apagar</button></div>`).join('')}</div>
    </section>` : ''}`;
  $('#galeria-ordem').onchange = (e) => {
    try { localStorage.setItem('galeria-ordem', e.target.value); } catch { /* vale só agora */ }
    telaGaleria();
  };
  ligarSegmentos(tela, 'galeria-aba', (v) => { GALERIA_ABA = v; desenharGaleria(); });
}
ACOES['recarregar'] = () => recarregarTelaAtual();
ACOES['abrir-pasta'] = (b) => {
  const g = GALERIA?.episodios.find((x) => x.pasta === b.dataset.pasta);
  if (!g) return;
  clearInterval(GAVETA.relogio);
  Object.assign(GAVETA, { tipo: 'pasta', id: g.pasta });
  const m = /^ep(\d{3})-/.exec(g.pasta);
  const videos = g.arquivos.filter((a) => a.tipo === 'video');
  const imagens = g.arquivos.filter((a) => a.tipo !== 'video');
  abrirGaveta(`
    ${topoGaveta(esc(g.titulo), `<span class="tag ${g.completo ? 'verde' : 'amarela'}">${g.completo ? 'completo' : 'parcial'}</span><span class="dica"><code>${esc(g.pasta)}</code></span>`)}
    <div class="gaveta-corpo">
      <div class="acoes" style="margin-bottom:16px">
        ${m ? `<button class="btn primario" data-acao="abrir-episodio" data-id="${Number(m[1])}">Abrir episódio</button>` : ''}
        <button class="btn" data-acao="arquivar" data-pasta="${esc(g.pasta)}">${ic('arquivo', 'p')}Arquivar</button>
        <button class="btn perigo" data-acao="apagar-pasta" data-pasta="${esc(g.pasta)}">${ic('lixo', 'p')}Apagar de vez</button>
      </div>
      <h3 style="margin-bottom:10px">Vídeos</h3>
      <div class="midias">${videos.map((v) => midiaHtml(v, g.arquivos)).join('') || '<span class="dica">nenhum vídeo</span>'}</div>
      <h3 style="margin:18px 0 10px">Capas (teste A/B) e primeiro quadro</h3>
      <div class="midias">${imagens.map((i) => midiaHtml(i)).join('') || '<span class="dica">nenhuma capa</span>'}</div>
      ${g.pergunta || g.gancho ? `<div class="cartao secao"><dl class="info-linhas"><dt>Pergunta</dt><dd>${esc(g.pergunta || '—')}</dd><dt>Gancho</dt><dd>${esc(g.gancho || '—')}</dd></dl></div>` : ''}
    </div>`);
  $$('#gaveta video').forEach((v) => v.addEventListener('play', () => $$('#gaveta video').forEach((o) => { if (o !== v) o.pause(); })));
};
ACOES['arquivar'] = async (b) => {
  if (await ocupado(b, () => api(`/galeria/${encodeURIComponent(b.dataset.pasta)}/arquivar`, { metodo: 'POST' }))) {
    avisar('Arquivado. Dá para restaurar no fim da galeria.', 'bom'); fecharGaveta(); telaGaleria();
  }
};
ACOES['restaurar'] = async (b) => {
  if (await ocupado(b, () => api(`/galeria/${encodeURIComponent(b.dataset.pasta)}/restaurar`, { metodo: 'POST' }))) { avisar('Restaurado.', 'bom'); telaGaleria(); }
};
ACOES['apagar-pasta'] = async (b) => {
  const pasta = b.dataset.pasta;
  if (!await perguntar({ titulo: `Apagar “${pasta}” de vez?`, texto: 'Remove o vídeo, as capas, as vozes e o roteiro desta pasta. Não dá para desfazer.', sim: 'Apagar', perigo: true })) return;
  try {
    const r = await api(`/galeria/${encodeURIComponent(pasta)}?confirmar=sim&arquivado=${b.dataset.arquivado === 'true'}`, { metodo: 'DELETE' });
    avisar(`Apagado. ${r.mb_liberados} MB liberados.`, 'bom');
    if (GAVETA.tipo === 'pasta') fecharGaveta();
    telaGaleria();
  } catch (e) { avisar(e.message, 'erro'); }
};

// =========================================================================
// Tela: Elenco (personagens e cenários)
// =========================================================================

const ELENCO = { aba: 'personagens', lista: [] };

async function telaElenco() {
  tela.innerHTML = `
    <header class="cabeca">
      <div><h1>Elenco</h1><p>Personagens com desenho e voz próprios, e os cenários reaproveitados entre episódios. Cada história nova pode trazer personagem novo.</p></div>
      <div class="acoes"><button class="btn primario" data-acao="novo-personagem">${ic('mais')}Novo personagem</button></div>
    </header>
    <div class="abas" role="tablist">
      <button role="tab" data-aba-el="personagens" aria-selected="${ELENCO.aba === 'personagens'}">${ic('pessoas', 'p')}Personagens</button>
      <button role="tab" data-aba-el="cenarios" aria-selected="${ELENCO.aba === 'cenarios'}">${ic('imagem', 'p')}Cenários</button>
      <button role="tab" data-aba-el="atelie" aria-selected="${ELENCO.aba === 'atelie'}">${ic('varinha', 'p')}Ateliê</button>
    </div>
    <div id="elenco-corpo"><p class="carregando">Carregando…</p></div>`;
  $('.abas', tela).onclick = (e) => {
    const b = e.target.closest('[data-aba-el]');
    if (!b) return;
    ELENCO.aba = b.dataset.abaEl;
    $$('.abas [data-aba-el]', tela).forEach((x) => x.setAttribute('aria-selected', String(x === b)));
    desenharElenco();
  };
  desenharElenco();
}

// ------------------------------------------------------------------ Ateliê do elenco
// Com o estúdio ocioso, o Ateliê melhora os personagens sozinho (ângulos, bocas de frente e de lado,
// ações com mais quadros) e deixa tudo como PROPOSTA: nada entra em uso sem você aprovar.
const TIPO_ATELIE = { angulo: 'ângulo', boca: 'boca', sequencia: 'ação', refazer: 'refazer' };
const corNota = (n) => (n >= 8 ? 'verde' : n >= 6 ? 'amarela' : 'vermelha');
async function desenharAtelie(corpo, silencioso = false) {
  let r;
  try { r = await api('/atelie'); } catch (e) { if (!silencioso) corpo.innerHTML = alerta('erro', 'alerta', esc(e.message)); return; }
  if (silencioso && ELENCO.atelieAssinatura === JSON.stringify([r.fila.length, r.propostas.length, r.trabalhando?.id, r.parado, r.feitos_hoje])) return;
  ELENCO.atelieAssinatura = JSON.stringify([r.fila.length, r.propostas.length, r.trabalhando?.id, r.parado, r.feitos_hoje]);
  const a = r.ajustes;
  const estado = r.trabalhando
    ? `<span class="tag amarela"><span class="ponto"></span> desenhando: ${esc(r.trabalhando.personagem)} · ${esc(TIPO_ATELIE[r.trabalhando.tipo])} ${esc(r.trabalhando.alvo)}</span>`
    : r.parado ? `<span class="tag">parado: ${esc(r.parado)}</span>` : '<span class="tag verde">pronto para trabalhar</span>';
  const proposta = (p) => `
    <div class="cartao" style="padding:12px">
      <div class="acoes" style="justify-content:flex-start;margin-bottom:8px">
        <b>${esc(p.personagem)}</b><span class="tag">${esc(TIPO_ATELIE[p.tipo] || p.tipo)} · ${esc(p.alvo)}</span>
        <span class="tag ${corNota(p.nota)}" title="${esc(p.fiscal?.motivo || 'cores e proporção iguais à arte de frente')}">nota ${p.nota}</span>
      </div>
      <div style="display:grid;grid-template-columns:repeat(${p.atual ? 3 : 2},1fr);gap:8px;text-align:center">
        <figure style="margin:0"><img src="${esc(p.frente)}" alt="" style="width:100%;background:#fff;border-radius:8px"><figcaption class="dica">frente</figcaption></figure>
        ${p.atual ? `<figure style="margin:0"><img src="${esc(p.atual)}" alt="" style="width:100%;background:#fff;border-radius:8px"><figcaption class="dica">atual</figcaption></figure>` : ''}
        <figure style="margin:0"><img src="${esc(p.url)}" alt="" style="width:100%;background:#fff;border-radius:8px;outline:3px solid var(--verde, #2a9d5b)"><figcaption class="dica">proposta</figcaption></figure>
      </div>
      ${p.fiscal?.motivo ? `<p class="dica" style="margin:6px 0 0">Fiscal: ${esc(p.fiscal.motivo)}</p>` : ''}
      <div class="acoes" style="justify-content:flex-start;margin-top:8px">
        <button class="btn p primario" data-acao="atelie-decidir" data-id="${p.id}" data-d="aprovar">Aprovar</button>
        <button class="btn p" data-acao="atelie-decidir" data-id="${p.id}" data-d="refazer">Refazer</button>
        <button class="btn p" data-acao="atelie-decidir" data-id="${p.id}" data-d="descartar">Descartar</button>
      </div>
    </div>`;
  const personagem = (i) => `
    <div class="lista-item" style="align-items:flex-start">
      <img src="${esc(i.retrato)}" alt="" style="width:56px;height:56px;object-fit:contain;background:#fff;border-radius:8px;flex:none">
      <div class="corpo" style="min-width:0">
        <strong>${esc(i.nome)}</strong>
        <div class="bp-barra" style="height:6px;border-radius:6px;background:var(--borda);margin:6px 0;overflow:hidden"><i style="display:block;height:100%;width:${Math.round(i.completo * 100)}%;background:var(--verde, #2a9d5b)"></i></div>
        <span class="dica">${Math.round(i.completo * 100)}% completo · ${i.angulos.length}/4 ângulos · ${i.bocas_lado.length}/4 bocas de lado · ${Object.values(i.acoes).filter((q) => q.length >= 5).length}/5 ações</span>
        <div class="acoes" style="justify-content:flex-start;margin-top:6px">${i.faltas.slice(0, 10).map((f) =>
          `<button class="tag" data-acao="atelie-pedir" data-p="${esc(i.nome)}" data-t="${esc(f.tipo)}" data-a="${esc(f.alvo)}" title="Pôr na frente da fila">${esc(f.rotulo)}</button>`).join('')}
          ${i.faltas.length > 10 ? `<span class="dica">+${i.faltas.length - 10}</span>` : ''}${i.faltas.length ? '' : '<span class="tag verde">kit completo</span>'}</div>
      </div>
    </div>`;
  corpo.innerHTML = `
    <section class="cartao" style="margin-bottom:16px">
      <div class="cartao-topo"><div><h2>Ateliê do elenco</h2>
        <p>Quando o estúdio fica parado, o Ateliê usa a placa do PC para melhorar os personagens: ângulos para a câmera 3D, bocas de frente e de lado, ações com mais quadros. Um fiscal compara cada desenho com a arte de frente e dá nota. <b>Nada entra em uso sem você aprovar.</b></p></div></div>
      <div class="acoes" style="justify-content:flex-start;margin:6px 0 12px">${estado}
        <span class="tag">${r.feitos_hoje}/${a.limite_dia} desenhos hoje</span><span class="tag">${r.fila.length} na fila</span>
        <span class="tag ${r.propostas.length ? 'amarela' : ''}">${r.propostas.length} para aprovar</span></div>
      <div class="acoes" style="justify-content:flex-start">
        <button class="btn p primario" data-acao="atelie-agora">${ic('play', 'p')}Desenhar o próximo agora</button>
        <button class="btn p" data-acao="atelie-planejar">${ic('lampada', 'p')}Planejar o que falta</button>
      </div>
      <div class="linha-campos" style="margin-top:14px;display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end">
        <label class="campo" style="width:auto"><span>Ligado</span><select id="at-ligado"><option value="1"${a.ligado ? ' selected' : ''}>sim</option><option value="0"${a.ligado ? '' : ' selected'}>não</option></select></label>
        <label class="campo" style="width:auto"><span>Ocioso há (min)</span><input id="at-ocioso" type="number" min="1" max="600" value="${a.ocioso_min}" style="width:90px"></label>
        <label class="campo" style="width:auto"><span>Horário</span><input id="at-horario" value="${esc(a.horario)}" style="width:130px" placeholder="00:00-06:00"></label>
        <label class="campo" style="width:auto"><span>Limite por dia</span><input id="at-limite" type="number" min="0" max="500" value="${a.limite_dia}" style="width:90px"></label>
        <label class="campo" style="width:auto"><span>Aprovar sozinho</span><select id="at-auto"><option value="0"${a.auto_aprovar ? '' : ' selected'}>não (eu aprovo)</option><option value="1"${a.auto_aprovar ? ' selected' : ''}>sim, nota ≥</option></select></label>
        <label class="campo" style="width:auto"><span>Nota mínima</span><input id="at-nota" type="number" min="0" max="10" step="0.5" value="${a.nota_auto}" style="width:80px"></label>
        <button class="btn p" data-acao="atelie-ajustes">Salvar</button>
      </div>
    </section>
    <section class="secao">
      <h2 style="margin-bottom:10px">Para aprovar</h2>
      ${r.propostas.length ? `<div class="grade grade-2">${r.propostas.map(proposta).join('')}</div>` : '<p class="dica">Nenhuma proposta esperando. Quando o Ateliê desenhar algo, aparece aqui com o antes e depois.</p>'}
    </section>
    <section class="secao grade grade-2" style="align-items:start">
      <div class="cartao"><h2 style="margin-bottom:8px">Elenco: o que falta</h2>
        <p class="dica" style="margin:0 0 8px">Clique numa falta para pôr na frente da fila.</p>
        <div class="lista">${r.personagens.map(personagem).join('')}</div></div>
      <div class="cartao"><h2 style="margin-bottom:8px">Fila</h2>
        ${r.fila.length ? `<div class="lista">${r.fila.slice(0, 25).map((t) => `
          <div class="lista-item"><div class="corpo"><strong>${esc(t.personagem)}</strong>
            <span class="dica">${esc(TIPO_ATELIE[t.tipo] || t.tipo)} · ${esc(t.alvo)} · ${t.origem === 'automatico' ? 'automático' : 'pedido de ' + esc(t.origem)}</span></div>
            <button class="btn p" data-acao="atelie-tirar" data-id="${t.id}" title="Tirar da fila">${ic('x', 'p')}</button></div>`).join('')}</div>`
          : '<p class="dica">Fila vazia. Com o estúdio parado, o Ateliê planeja sozinho o que falta.</p>'}
        ${r.decididas.length ? `<h3 style="margin:14px 0 6px">Decididas há pouco</h3><div class="acoes" style="justify-content:flex-start">${r.decididas.slice(0, 12).map((p) =>
          `<span class="tag ${p.estado === 'aprovada' ? 'verde' : ''}">${esc(p.personagem)} · ${esc(p.alvo)} · ${esc(p.estado)}${p.decidido_por === 'automatico' ? ' (auto)' : ''}</span>`).join('')}</div>` : ''}
      </div>
    </section>`;
}
ACOES['atelie-decidir'] = async (b) => {
  const r = await ocupado(b, () => api(`/atelie/propostas/${b.dataset.id}/${b.dataset.d}`, { metodo: 'POST' }), '…');
  if (r) { avisar(b.dataset.d === 'aprovar' ? `Aprovado: ${r.personagem} · ${r.alvo} já vale nos próximos vídeos.` : b.dataset.d === 'refazer' ? 'Voltou para a fila, na frente.' : 'Descartado.', 'bom'); ELENCO.atelieAssinatura = ''; desenharAtelie($('#elenco-corpo')); }
};
ACOES['atelie-pedir'] = async (b) => {
  const r = await ocupado(b, () => api('/atelie/pedidos', { metodo: 'POST', corpo: { personagem: b.dataset.p, tipo: b.dataset.t, alvo: b.dataset.a } }), '…');
  if (r) { avisar(`Na frente da fila: ${r.personagem} · ${r.alvo}.`, 'bom'); ELENCO.atelieAssinatura = ''; desenharAtelie($('#elenco-corpo')); }
};
ACOES['atelie-tirar'] = async (b) => { await ocupado(b, () => api(`/atelie/fila/${b.dataset.id}`, { metodo: 'DELETE' }), '…'); ELENCO.atelieAssinatura = ''; desenharAtelie($('#elenco-corpo')); };
ACOES['atelie-planejar'] = async (b) => {
  const r = await ocupado(b, () => api('/atelie/planejar', { metodo: 'POST' }), 'planejando…');
  if (r) { avisar(r.novos ? `${r.novos} melhoria(s) na fila.` : 'Nada novo: a fila já cobre o que falta.', 'bom'); ELENCO.atelieAssinatura = ''; desenharAtelie($('#elenco-corpo')); }
};
ACOES['atelie-agora'] = async (b) => {
  const r = await ocupado(b, () => api('/atelie/agora', { metodo: 'POST' }), 'chamando o PC…');
  if (r) avisar('Desenhando no PC (o porteiro liga o ComfyUI). A proposta aparece aqui em 1 a 3 min.', 'bom');
};
ACOES['atelie-ajustes'] = async (b) => {
  const corpo = { ligado: $('#at-ligado').value === '1', ocioso_min: Number($('#at-ocioso').value), horario: $('#at-horario').value.trim(),
    limite_dia: Number($('#at-limite').value), auto_aprovar: $('#at-auto').value === '1', nota_auto: Number($('#at-nota').value) };
  if (await ocupado(b, () => api('/atelie/ajustes', { metodo: 'PATCH', corpo }), 'salvando…')) { avisar('Ateliê ajustado.', 'bom'); ELENCO.atelieAssinatura = ''; desenharAtelie($('#elenco-corpo')); }
};

async function desenharElenco() {
  const corpo = $('#elenco-corpo');
  pararRelogios();
  if (ELENCO.aba === 'atelie') { await desenharAtelie(corpo); relogio(() => desenharAtelie(corpo, true), 6000); return; }
  if (ELENCO.aba === 'personagens') {
    const [lista, vet, vozes] = await Promise.all([
      api('/personagens'), api('/vetor/personagens').catch(() => ({ personagens: [] })),
      api('/personagens/vozes'),
    ]);
    ELENCO.vozes = vozes;
    ELENCO.lista = lista;
    ELENCO.vetoriais = new Set(vet.personagens.map((v) => v.nome));
    const l = ELENCO.lista;
    const comArte = l.filter((p) => p.retrato).length, comVoz = l.filter((p) => p.tem_voz).length;
    corpo.innerHTML = `
      <div class="acoes" style="margin-bottom:16px">
        <span class="tag ${comArte === l.length ? 'verde' : 'amarela'}">${comArte}/${l.length} com desenho</span>
        <span class="tag ${comVoz === l.length ? 'verde' : 'amarela'}">${comVoz}/${l.length} com voz</span>
      </div>
      <div class="elenco">${l.map((p) => `
        <button class="ator" data-acao="abrir-personagem" data-id="${p.id}">
          <div class="ator-retrato" style="background:color-mix(in srgb, ${esc(p.cor || '#FFC83D')} 28%, var(--superficie-2))">
            ${p.retrato ? `<img src="${esc(p.retrato)}" alt="${esc(p.nome)}" loading="lazy">` : `<span class="inicial">${esc(p.nome.charAt(0))}</span>`}
          </div>
          <div class="ator-corpo">
            <strong>${esc(p.nome)}${p.mascote ? ' <span class="tag amarela">mascote</span>' : ''}</strong>
            <span class="dica">${esc(p.papel)}</span>
            <div class="ator-selos">
              <span class="tag ${p.retrato ? 'verde' : ''}">${p.total} poses</span>
              <span class="tag ${p.tem_voz ? 'verde' : ''}">${esc(p.voz_disponivel || 'voz a configurar')}</span>
              <span class="tag">${p.episodios} ep.</span>
              <span class="tag ${p.arte_tipo === 'vetor' ? 'roxa' : 'azul'}" title="Como é desenhado nos vídeos">${p.arte_tipo === 'vetor' ? 'vetor' : 'imagem'}</span>
            </div>
          </div>
        </button>`).join('')}
        <button class="ator ator-novo" data-acao="novo-personagem">${ic('mais')}<span>Novo personagem</span></button>
      </div>`;
    return;
  }
  // ---------------------------------------------------------------- cenários
  const c = await api('/cenarios');
  const grupos = {};
  for (const x of c.cenarios) (grupos[x.nome.replace(/-[hv]$/, '')] ||= []).push(x);
  const bib = c.biblioteca || {};
  const rotuloCenario = (chave) => {          // "biblioteca-magica-noite" → "Biblioteca mágica · noite"
    const hora = c.horas.find((h) => chave.endsWith(`-${h}`));
    const id = hora ? chave.slice(0, -(hora.length + 1)) : chave;
    return { nome: bib[id]?.nome || id, hora: hora || '', historia: bib[id]?.origem === 'historia' };
  };
  corpo.innerHTML = `
    <div class="grade grade-lado">
      <div>${Object.keys(grupos).length ? `<div class="mosaico">${Object.entries(grupos).map(([nome, itens]) => {
        const h = itens.find((i) => !i.vertical) || itens[0];
        const r = rotuloCenario(nome);
        const id = r.hora ? nome.slice(0, -(r.hora.length + 1)) : nome;
        return `<div class="peca-cartao">
          <a href="${esc(h.url)}" target="_blank" rel="noopener"><div class="peca-imagem"><img src="${esc(h.url)}" alt="${esc(r.nome)}" loading="lazy">
            ${r.historia ? '<span class="selos"><span class="tag roxa">criado por uma história</span></span>' : ''}</div></a>
          <div class="peca-corpo"><strong>${esc(r.nome)}${r.hora ? ` · ${esc(r.hora)}` : ''}</strong><span class="dica">${itens.map((i) => i.vertical ? '9:16' : '16:9').join(' · ')}</span>
            <div class="acoes" style="justify-content:flex-start;margin-top:6px">
              ${r.hora && c.tipos.includes(id) ? `<button class="btn p" data-acao="cenario-refazer" data-tipo="${esc(id)}" data-hora="${esc(r.hora)}" title="Desenha de novo (16:9 e 9:16)">${ic('girar', 'p')}Refazer</button>` : ''}
              <button class="btn p perigo" data-acao="cenario-apagar" data-nome="${esc(nome)}" title="Vai para a lixeira; dá para recuperar">${ic('lixo', 'p')}Apagar</button>
            </div></div></div>`;
      }).join('')}</div>` : vazio('imagem', 'Nenhum cenário ainda')}</div>
      <section class="cartao">
        <h2 style="margin-bottom:6px">Desenhar cenário</h2>
        <p class="dica" style="margin:0 0 14px">Gera as duas versões (16:9 e 9:16), sem personagem, para reaproveitar. Usa o provedor de desenho. Lugar novo que uma história pede entra aqui sozinho.</p>
        <div class="campo"><label for="cen-tipo">Lugar</label><select id="cen-tipo">${c.tipos.map((t) => `<option value="${esc(t)}">${esc(bib[t]?.nome || t)}</option>`).join('')}</select></div>
        <div class="campo"><label for="cen-hora">Hora</label><select id="cen-hora">${c.horas.map((h) => `<option>${esc(h)}</option>`).join('')}</select></div>
        <button class="btn primario" data-acao="gerar-cenario">${ic('varinha', 'p')}Desenhar</button>
        <div id="cen-estado" style="margin-top:12px"></div>
      </section>
    </div>`;
}
ACOES['gerar-cenario'] = async (b) => {
  const tipo = $('#cen-tipo').value, hora = $('#cen-hora').value;
  const r = await ocupado(b, () => api('/cenarios', { metodo: 'POST', corpo: { tipo, hora } }));
  if (!r) return;
  const chave = r.chave;
  $('#cen-estado').innerHTML = `<p class="carregando">Desenhando ${esc(tipo)} (${esc(hora)})…</p>`;
  relogio(async () => {
    const e = await api(`/tarefas/${encodeURIComponent(chave)}`).catch(() => null);
    if (!e || e.estado === 'rodando') return;
    pararRelogios();
    avisar(e.estado === 'pronto' ? 'Cenário desenhado.' : `Cenário falhou: ${e.erro}`, e.estado === 'pronto' ? 'bom' : 'erro');
    desenharElenco();
  }, 2500);
};

function abrirPersonagem(p, aba = 'perfil') {
  Object.assign(GAVETA, { tipo: 'personagem', id: p?.id || null, aba });
  const novo = !p;
  const v = p?.perfil_voz;
  const campos = (x = {}) => `
    ${novo ? `<div class="campo"><label for="pe-nome">Nome</label><input id="pe-nome" placeholder="Pombo Malandro"></div>` : ''}
    <div class="campo"><label for="pe-papel">Papel</label><input id="pe-papel" value="${esc(x.papel || '')}" placeholder="Ave encrenqueira"></div>
    <div class="campo"><label for="pe-desc">Personalidade</label><textarea id="pe-desc" rows="3" placeholder="Pombo folgado que rouba lanche e fala rápido.">${esc(x.descricao || '')}</textarea>
      <span class="dica">A voz é escolhida a partir daqui: idade, sexo, energia e espécie.</span></div>
    <div class="linha-campos">
      <div class="campo"><label for="pe-nunca">Nunca faz</label><input id="pe-nunca" value="${esc(x.nunca_faz || '')}"></div>
      <div class="campo"><label for="pe-bordoes">Bordões</label><input id="pe-bordoes" value="${esc(x.bordoes || '')}"></div>
    </div>
    <div class="campo"><label for="pe-arte">Aparência (em inglês, para o desenho)</label><textarea id="pe-arte" rows="3">${esc(x.prompt_arte || '')}</textarea></div>
    <div class="linha-campos">
      <div class="campo"><label for="pe-sexo">Voz: sexo</label><select id="pe-sexo">${['auto', 'masculino', 'feminino', 'neutro'].map((o) => `<option${(x.voz_sexo || 'auto') === o ? ' selected' : ''}>${o}</option>`).join('')}</select></div>
      <div class="campo"><label for="pe-idade">Voz: idade</label><select id="pe-idade">${['auto', 'crianca', 'jovem', 'adulto', 'idoso'].map((o) => `<option${(x.voz_idade || 'auto') === o ? ' selected' : ''}>${o}</option>`).join('')}</select></div>
      <div class="campo"><label for="pe-cor">Cor</label><input type="color" id="pe-cor" value="${esc(x.cor || '#FFC83D')}" style="min-height:38px;padding:3px;width:100%"></div>
    </div>
    <div style="margin-bottom:16px">${interruptor('pe-mascote', 'Mascote do canal', !!x.mascote)}</div>`;

  if (novo) {
    abrirGaveta(`${topoGaveta('Novo personagem')}
      <div class="gaveta-corpo"><section class="cartao">${campos()}
        <button class="btn primario" data-acao="criar-personagem">${ic('mais', 'p')}Cadastrar, desenhar e dar voz</button>
        <p class="dica" style="margin:10px 0 0">A voz nasce da descrição, sem clonar pessoa real. O desenho usa o provedor de imagem.</p>
      </section></div>`);
    return;
  }
  abrirGaveta(`
    ${topoGaveta(esc(p.nome), `${p.mascote ? '<span class="tag amarela">mascote</span>' : ''}<span class="dica">${esc(p.papel)}</span>`)}
    <div class="gaveta-corpo">
      <div class="grade grade-perfil">
        <div class="pilha">
          <div class="ator-retrato cartao" style="padding:0;background:color-mix(in srgb, ${esc(p.cor || '#FFC83D')} 28%, var(--superficie-2))">
            ${p.retrato ? `<img src="${esc(p.retrato)}" alt="${esc(p.nome)}">` : `<span class="inicial">${esc(p.nome.charAt(0))}</span>`}</div>
          <section class="cartao">
            <span class="sobre">Como é desenhado</span>
            <div class="segmentos" role="group" style="margin-bottom:10px">
              <button type="button" data-acao="arte-tipo" data-tipo="imagem" aria-pressed="${p.arte_tipo !== 'vetor'}">${ic('imagem', 'p')}Imagem (IA)</button>
              <button type="button" data-acao="arte-tipo" data-tipo="vetor" aria-pressed="${p.arte_tipo === 'vetor'}" ${ELENCO.vetoriais?.has(p.nome) ? '' : 'disabled title="Ainda não tem versão vetorial"'}>${ic('varinha', 'p')}Vetor</button>
            </div>
            <p class="dica" style="margin:0 0 10px">${ELENCO.vetoriais?.has(p.nome)
              ? 'Vetor: o esqueleto anima o corpo (aponta, cai, come), sem custo de imagem e sempre igual.'
              : 'Sem versão vetorial ainda: fica como imagem gerada por IA.'}</p>
            ${ELENCO.vetoriais?.has(p.nome) ? `<button class="btn p" data-acao="abrir-vetor" data-nome="${esc(p.nome)}">${ic('play', 'p')}Ver animação</button>` : ''}
          </section>
          <section class="cartao">
            <h2>Voz do personagem</h2>
            <div class="campo"><label for="pe-voz-edge">Voz Edge em português</label>
              <select id="pe-voz-edge">
                <option value="">Automática pelo perfil</option>
                ${[['Português do Brasil', true], ['Multilíngues', false]].map(([grupo, brasileira]) => `
                  <optgroup label="${grupo}">
                    ${Object.entries(ELENCO.vozes?.edge || {})
                      .filter(([id]) => id.startsWith('pt-BR-') === brasileira)
                      .map(([id, nome]) => `<option value="${esc(id)}" ${p.voz_edge === id ? 'selected' : ''}>${esc(nome)}</option>`).join('')}
                  </optgroup>`).join('')}
              </select>
              ${ELENCO.vozes?.provedor === 'edge' ? '' : '<span class="dica">Esta escolha vale para amostras e produções com Edge TTS.</span>'}
            </div>
            <div class="acoes">
              <span class="tag">${esc(v.idade)}</span><span class="tag">${esc(v.sexo)}</span><span class="tag">energia ${esc(v.energia)}</span>
              <span class="tag">tom ${v.altura > 0 ? '+' : ''}${v.altura}</span><span class="tag">${v.velocidade}×</span>
              ${v.especie !== 'humano' ? `<span class="tag amarela">${esc(v.especie)}</span>` : ''}
            </div>
            <div class="campo" style="margin:14px 0 8px"><input id="pe-ouvir" value="Deixa comigo! Isso aqui vai dar muito errado." aria-label="Frase de teste"></div>
            <div class="acoes">
              <button class="btn p" data-acao="ouvir-personagem">${ic('play', 'p')}Ouvir amostra</button>
              <button class="btn p" data-acao="salvar-voz-personagem">Salvar voz</button>
              ${ELENCO.vozes?.provedor !== 'edge' ? `<button class="btn p" data-acao="voz-personagem">${ic('microfone', 'p')}${p.tem_referencia_voz ? 'Refazer referência' : 'Criar referência'}</button>` : ''}
            </div>
            <audio id="pe-audio" controls preload="none" style="width:100%;margin-top:10px" hidden aria-label="Amostra de voz"></audio>
          </section>
        </div>
        <div class="pilha">
          <section class="cartao">
            <div class="cartao-topo"><div><h2>Desenhos</h2><p>${plural(p.total, 'pose', 'poses')} · aparece em ${plural(p.episodios, 'episódio', 'episódios')}</p></div>
              <button class="btn p" data-acao="arte-personagem">${ic('varinha', 'p')}${p.retrato ? 'Mais poses' : 'Desenhar'}</button>
              <button class="btn p" data-acao="angulos-personagem" title="3/4, perfil e costas, para a câmera 3D girar em volta">${ic('girar', 'p')}Ângulos 2,5D</button></div>
            ${p.poses.length ? `<div class="poses">${p.poses.map((q) => `<figure class="pose"><img src="${esc(q.url)}" alt="${esc(q.nome)}" loading="lazy"><figcaption>${esc(q.nome)}</figcaption></figure>`).join('')}</div>`
              : '<p class="dica">Sem desenhos ainda.</p>'}
          </section>
          ${p.sequencias?.length ? `<section class="cartao">
            <h2>Sequências reaproveitáveis</h2>
            ${p.sequencias.map((seq) => `<details><summary>${esc(seq.id.replaceAll('-', ' '))} · ${seq.quadros.length} quadros</summary>
              <div class="poses">${seq.quadros.map((url, i) => `<figure class="pose">
                <a href="${esc(url)}" target="_blank" rel="noopener"><img src="${esc(url)}" alt="Quadro ${i + 1}" loading="lazy"></a>
                <figcaption>Quadro ${i + 1}</figcaption></figure>`).join('')}</div>
            </details>`).join('')}
          </section>` : ''}
          <section class="cartao">
            <h2 style="margin-bottom:14px">Perfil</h2>
            ${campos(p)}
            <button class="btn primario" data-acao="salvar-personagem">Salvar</button>
          </section>
        </div>
      </div>
    </div>`);
}
const lerVozPersonagem = () => ({
  voz_sexo: $('#pe-sexo').value, voz_idade: $('#pe-idade').value,
  voz_edge: $('#pe-voz-edge')?.value || '',
});
const lerPersonagem = () => ({
  papel: $('#pe-papel').value.trim(), descricao: $('#pe-desc').value.trim(),
  nunca_faz: $('#pe-nunca').value.trim(), bordoes: $('#pe-bordoes').value.trim(),
  prompt_arte: $('#pe-arte').value.trim(), cor: $('#pe-cor').value,
  ...lerVozPersonagem(), mascote: $('#pe-mascote').checked,
});
const personagemAberto = () => ELENCO.lista.find((x) => x.id === GAVETA.id);
async function reabrirPersonagem() {
  ELENCO.lista = await api('/personagens');
  const p = personagemAberto();
  if (p) abrirPersonagem(p);
  if (GLOBAL.rota === 'elenco' && ELENCO.aba === 'personagens') desenharElenco();
}
ACOES['arte-tipo'] = async (b) => {
  const tipo = b.dataset.tipo;
  if (await ocupado(b, () => api(`/personagens/${GAVETA.id}`, { metodo: 'PATCH', corpo: { arte_tipo: tipo } }), '…')) {
    avisar(tipo === 'vetor' ? 'Agora é vetor: o próximo vídeo anima pelo esqueleto.' : 'Agora é imagem (IA).', 'bom');
    reabrirPersonagem();
  }
};
ACOES['abrir-personagem'] = (b) => { const p = ELENCO.lista.find((x) => x.id === Number(b.dataset.id)); if (p) abrirPersonagem(p); };
ACOES['novo-personagem'] = () => abrirPersonagem(null);
ACOES['criar-personagem'] = async (b) => {
  const nome = $('#pe-nome').value.trim();
  if (!nome) return avisar('Dê um nome ao personagem.', 'erro');
  const dados = lerPersonagem();
  await ocupado(b, async () => {
    const novo = await api('/personagens', { metodo: 'POST', corpo: { nome, papel: dados.papel, descricao: dados.descricao, nunca_faz: dados.nunca_faz, bordoes: dados.bordoes, prompt_arte: dados.prompt_arte, cor: dados.cor, mascote: dados.mascote } });
    await api(`/personagens/${novo.id}`, { metodo: 'PATCH', corpo: { voz_sexo: dados.voz_sexo, voz_idade: dados.voz_idade } });
    avisar(`${nome} cadastrado. Criando voz e desenho…`, 'bom');
    GAVETA.id = novo.id;
    try { await api(`/personagens/${novo.id}/voz`, { metodo: 'POST' }); } catch (e) { avisar(`Voz: ${e.message}`, 'erro'); }
    try { await api(`/personagens/${novo.id}/arte`, { metodo: 'POST' }); } catch (e) { avisar(`Desenho: ${e.message}`, 'erro'); }
    await reabrirPersonagem();
  }, 'criando…');
};
ACOES['salvar-personagem'] = async (b) => {
  if (await ocupado(b, () => api(`/personagens/${GAVETA.id}`, { metodo: 'PATCH', corpo: lerPersonagem() }), 'salvando…')) {
    avisar('Salvo.', 'bom'); reabrirPersonagem();
  }
};
ACOES['voz-personagem'] = async (b) => {
  const r = await ocupado(b, () => api(`/personagens/${GAVETA.id}/voz`, { metodo: 'POST' }), 'criando voz…');
  if (r) { avisar(r.estado === 'pendente' ? r.erro : 'Voz pronta.', r.estado === 'pendente' ? 'erro' : 'bom'); reabrirPersonagem(); }
};
ACOES['angulos-personagem'] = async (b) => {
  const r = await ocupado(b, () => api(`/personagens/${GAVETA.id}/angulos`, { metodo: 'POST' }), 'pedindo…');
  if (r) avisar('Desenhando os ângulos no PC (1 a 3 min). Eles entram sozinhos nos vídeos 2,5D.', 'bom');
};
ACOES['tarefa-parar'] = async (b) => {
  const r = await ocupado(b, () => api(`/tarefas/${b.dataset.chave}/cancelar`, { metodo: 'POST' }), 'parando…');
  if (!r) return;
  avisar(b.dataset.chave === 'sala-roteiristas' ? 'Sala encerrada.' : 'Escrita do roteiro parada.', 'bom');
  if (b.dataset.chave === 'sala-roteiristas') { if ($('#ideias-corpo')) desenharSala($('#ideias-corpo')); }
  else if (GAVETA.id) { GAVETA.dados = await api(`/episodios/${GAVETA.id}`); desenharGavetaEpisodio(); }
};
ACOES['cenario-apagar'] = async (b) => {
  if (!window.confirm('Apagar este cenário (16:9 e 9:16)? Ele vai para a lixeira do servidor; a próxima história que pedir esse lugar desenha de novo.')) return;
  const r = await ocupado(b, () => api(`/cenarios/${b.dataset.nome}`, { metodo: 'DELETE' }), 'apagando…');
  if (r) { avisar('Cenário apagado (foi para a lixeira).', 'bom'); desenharElenco(); }
};
ACOES['cenario-refazer'] = async (b) => {
  const r = await ocupado(b, () => api('/cenarios', { metodo: 'POST', corpo: { tipo: b.dataset.tipo, hora: b.dataset.hora } }), 'pedindo…');
  if (r) avisar('Desenhando o cenário de novo (o PC liga o ComfyUI). Aparece aqui em 1 a 3 min.', 'bom');
};
ACOES['arte-personagem'] = async (b) => {
  const r = await ocupado(b, () => api(`/personagens/${GAVETA.id}/arte`, { metodo: 'POST' }), 'desenhando…');
  if (r) { avisar(`${plural(r.gerados.length, 'desenho novo', 'desenhos novos')}.`, 'bom'); reabrirPersonagem(); }
};
ACOES['salvar-voz-personagem'] = async (b) => {
  if (await ocupado(b, () => api(`/personagens/${GAVETA.id}`,
    { metodo: 'PATCH', corpo: lerVozPersonagem() }), 'salvando…')) {
    avisar('Voz salva.', 'bom');
    await reabrirPersonagem();
  }
};
ACOES['ouvir-personagem'] = async (b) => {
  const id = GAVETA.id;
  const audio = $('#pe-audio');
  const texto = $('#pe-ouvir').value.trim() || 'Oi!';
  await ocupado(b, async () => {
    const r = await api(`/personagens/${id}/ouvir`,
      { metodo: 'POST', corpo: { ...lerVozPersonagem(), texto } });
    if (!audio?.isConnected) return;
    const token = lerTokenSalvo();
    const url = `${r.url}?v=${Date.now()}`;
    if (token) {
      const resposta = await fetch(url, { headers: { 'X-Estudio-Token': token } });
      if (!resposta.ok) throw new Error(`Falha ao carregar a amostra (${resposta.status}).`);
      const blob = await resposta.blob();
      if (!audio.isConnected || GAVETA.id !== id) return;
      const fonte = URL.createObjectURL(blob);
      if (audio.src.startsWith('blob:')) URL.revokeObjectURL(audio.src);
      audio.src = fonte;
    } else {
      audio.src = url;
    }
    audio.hidden = false;
    audio.onerror = () => avisar('O navegador não conseguiu carregar a amostra.', 'erro');
    try { await audio.play(); }
    catch (erro) {
      if (erro.name !== 'NotAllowedError') throw erro;
      avisar('Amostra pronta. Aperte o play no player.');
      return;
    }
    avisar(r.aviso || `Tocando com ${r.voz || r.provedor}.`);
  }, 'gerando…');
};

// =========================================================================
// Tela: Som
// =========================================================================

async function telaSom() {
  const s = await api('/som/situacao');
  tela.innerHTML = `
    <header class="cabeca">
      <div><h1>Som</h1><p>Efeitos, ambientes e trilhas. Só entra o que tem licença para canal monetizado; o que faltar, o estúdio sintetiza.</p></div>
      <span class="tag ${s.completo ? 'verde' : 'amarela'}" style="height:28px;font-size:13px">${s.percentual}% completo</span>
    </header>
    <section class="cartao">
      <div class="cartao-topo"><div><h2>Biblioteca</h2><p>${s.prontos.length} de ${s.total} sons na pasta <code>dados/trilhas</code></p></div></div>
      <div class="barra ${s.completo ? 'verde' : 'azul'}"><i style="width:${s.percentual}%"></i></div>
    </section>
    ${s.bloqueados.length ? `<section class="cartao secao">
      <div class="cartao-topo"><div><h2 class="erro-txt">Licença proibida</h2><p>Esses arquivos travam o render final. Troque por versões CC0 ou Pixabay.</p></div></div>
      <div class="tabela-caixa"><table><tbody>${s.bloqueados.map((b) => `<tr><td><span class="tag vermelha">${esc(b.licenca)}</span></td><td>${esc(b.nome)}</td><td class="dica">${esc(b.arquivo)}</td></tr>`).join('')}</tbody></table></div>
    </section>` : ''}
    <section class="cartao secao">
      ${s.faltando.length ? `
        <div class="cartao-topo"><div><h2>Faltando (${s.faltando.length})</h2><p>Salve como <code>dados/trilhas/&lt;tipo&gt;/&lt;nome&gt;.wav</code>. As três fontes liberam uso comercial.</p></div></div>
        <div class="tabela-caixa"><table>
          <thead><tr><th>Tipo</th><th>Arquivo</th><th>Buscar por</th><th>Onde baixar</th></tr></thead>
          <tbody>${s.faltando.map((f) => `<tr><td><span class="tag">${esc(f.tipo)}</span></td><td><code>${esc(f.nome)}</code></td><td class="dica">${esc(f.busca)}</td>
            <td>${f.onde.map((o) => `<a href="${esc(o.url)}" target="_blank" rel="noopener">${esc(o.site)}</a>`).join(' · ')}</td></tr>`).join('')}</tbody>
        </table></div>` : alerta('bom', 'check', 'Biblioteca completa.')}
    </section>`;
}

// =========================================================================
// Tela: Monitor
// =========================================================================

const MONITOR = { linhas: [], ultimo: 0, filtro: 'todos', busca: '', pausado: false, expandido: null };

function linhaConsole(l) {
  return `<div class="console-linha ${l.nivel}"><span class="console-hora">${esc(l.hora)}</span><span class="console-origem">${esc(l.origem)}</span><span class="console-texto">${esc(l.texto)}</span></div>`;
}

async function telaMonitor() {
  tela.innerHTML = `
    <header class="cabeca">
      <div><h1>Monitor</h1><p>Tudo o que o estúdio está fazendo agora: produção, tarefas em segundo plano, gasto, disco e o registro ao vivo do terminal.</p></div>
      <div class="acoes"><span class="tag verde"><span class="ponto"></span>atualizando ao vivo</span></div>
    </header>
    <div id="mon-topo"><p class="carregando">Lendo o estado do estúdio…</p></div>
    <section class="cartao secao">
      <div class="cartao-topo"><div><h2>Registro ao vivo</h2><p>Avisos, erros e cada passo da produção, na hora em que acontecem.</p></div></div>
      <div class="console-barra">
        ${segmentos('mon-filtro', [['todos', 'Tudo'], ['aviso', 'Avisos'], ['erro', 'Erros'], ['producao', 'Produção']], MONITOR.filtro)}
        <div class="busca">${ic('busca')}<input type="search" id="mon-busca" placeholder="Filtrar texto" value="${esc(MONITOR.busca)}"></div>
        <button class="btn p" data-acao="mon-pausar">${MONITOR.pausado ? `${ic('play', 'p')}Continuar` : `${ic('pausa', 'p')}Pausar rolagem`}</button>
        <button class="btn p fantasma" data-acao="mon-limpar">Limpar tela</button>
      </div>
      <div class="console" id="mon-console"></div>
      <p class="dica" style="margin:8px 0 0" id="mon-contagem"></p>
    </section>`;

  ligarSegmentos(tela, 'mon-filtro', (v) => { MONITOR.filtro = v; desenharConsole(true); });
  $('#mon-busca').oninput = (e) => { MONITOR.busca = e.target.value; desenharConsole(true); };

  await Promise.all([atualizarMonitor(), puxarRegistro(true)]);
  relogio(atualizarMonitor, 3000);
  relogio(() => puxarRegistro(false), 1500);
}
ACOES['mon-pausar'] = (b) => {
  MONITOR.pausado = !MONITOR.pausado;
  b.innerHTML = MONITOR.pausado ? `${ic('play', 'p')}Continuar` : `${ic('pausa', 'p')}Pausar rolagem`;
  if (!MONITOR.pausado) desenharConsole(true);
};
ACOES['mon-limpar'] = () => { MONITOR.linhas = []; desenharConsole(true); };
ACOES['mon-expandir'] = (b, e) => { if (e.target.closest('.trabalho')) return; const id = Number(b.dataset.id); MONITOR.expandido = MONITOR.expandido === id ? null : id; atualizarMonitor(); };

function filtrarLinhas() {
  const t = MONITOR.busca.toLowerCase();
  return MONITOR.linhas.filter((l) =>
    (MONITOR.filtro === 'todos'
      || (MONITOR.filtro === 'aviso' && (l.nivel === 'aviso' || l.nivel === 'erro'))
      || (MONITOR.filtro === 'erro' && l.nivel === 'erro')
      || (MONITOR.filtro === 'producao' && l.origem.startsWith('#')))
    && (!t || l.texto.toLowerCase().includes(t) || l.origem.toLowerCase().includes(t)));
}

function desenharConsole(tudo) {
  const caixa = $('#mon-console');
  if (!caixa) return;
  const linhas = filtrarLinhas();
  if (tudo || !caixa.dataset.n) {
    caixa.innerHTML = linhas.length ? linhas.map(linhaConsole).join('') : '<div class="console-vazio">Nada por aqui ainda. Quando o estúdio fizer algo, aparece na hora.</div>';
  }
  caixa.dataset.n = linhas.length;
  $('#mon-contagem').textContent = `${plural(linhas.length, 'linha', 'linhas')}${MONITOR.filtro !== 'todos' || MONITOR.busca ? ` (de ${MONITOR.linhas.length})` : ''} · o registro fica só na memória e zera quando o servidor reinicia`;
  if (!MONITOR.pausado) caixa.scrollTop = caixa.scrollHeight;
}

async function puxarRegistro(inicio) {
  try {
    const r = await api(`/registro?desde=${inicio ? 0 : MONITOR.ultimo}`);
    if (inicio) MONITOR.linhas = r.linhas;
    else if (r.ultimo < MONITOR.ultimo) MONITOR.linhas = r.linhas;   // servidor reiniciou
    else MONITOR.linhas.push(...r.linhas);
    if (MONITOR.linhas.length > 2000) MONITOR.linhas = MONITOR.linhas.slice(-2000);
    const novas = !inicio && r.linhas.length;
    MONITOR.ultimo = r.ultimo;
    if (inicio || novas) {
      if (novas && !inicio && $('#mon-console')?.dataset.n) {
        const vis = r.linhas.filter((l) => filtrarLinhas().includes(l));
        const caixa = $('#mon-console');
        if ($('.console-vazio', caixa)) caixa.innerHTML = '';
        caixa.insertAdjacentHTML('beforeend', vis.map(linhaConsole).join(''));
        desenharConsole(false);
      } else desenharConsole(true);
    }
  } catch { /* servidor reiniciando */ }
}

async function atualizarMonitor() {
  const alvo = $('#mon-topo');
  if (!alvo) return;
  let m;
  try { m = await api('/monitor'); } catch (e) { alvo.innerHTML = alerta('erro', 'alerta', `O servidor não responde: ${esc(e.message)}`); return; }
  const ativo = m.trabalhos.find((t) => t.estado === 'rodando');
  const fila = m.trabalhos.filter((t) => t.estado === 'na_fila');
  const historico = m.trabalhos.filter((t) => t !== ativo && t.estado !== 'na_fila');
  const s = m.sistema;
  const maxMb = Math.max(1, ...m.disco.pastas.map((p) => p.mb));

  alvo.innerHTML = `
    <section class="grade grade-4">
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('pulso')}Estúdio no ar</span><span class="kpi-valor">${duracao(s.no_ar_segundos)}</span><span class="kpi-nota">Python ${esc(s.python)} · ffmpeg ${s.ffmpeg ? 'ok' : '<span class="erro-txt">não achado</span>'}</span></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('claquete')}Produção</span><span class="kpi-valor">${ativo ? 1 : 0}<small> rodando · ${fila.length} na fila</small></span><span class="kpi-nota">${m.trabalhos.filter((t) => t.estado === 'pronto').length} prontos desde que ligou</span></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('dinheiro')}Gasto com imagens</span><span class="kpi-valor">US$ ${Number(m.gasto.usd || 0).toFixed(2)}</span><span class="kpi-nota">${m.gasto.imagens || 0} no total · ${m.gasto.hoje || 0} hoje</span></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('disco')}Disco</span><span class="kpi-valor">${m.disco.livre_gb}<small> GB livres</small></span><span class="kpi-nota">dados/ ocupa ${(m.disco.total_mb / 1024).toFixed(2)} GB</span></div>
    </section>

    <div class="grade grade-lado secao">
      <div class="pilha">
        <section class="cartao ${ativo ? 'destaque' : ''}">
          <div class="cartao-topo"><div><h2>Produzindo agora</h2><p>Uma produção por vez: todas usam a mesma placa de vídeo.</p></div></div>
          ${ativo ? cartaoTrabalho(ativo) : vazio('claquete', 'Nada produzindo', 'Mande produzir pela aba Produção de um episódio.')}
          ${fila.length ? `<h3 style="margin:16px 0 8px">Esperando a vez</h3><div class="lista">${fila.map((t) => `<div class="lista-item"><div class="corpo"><strong>${esc(t.titulo)}</strong><span class="dica">entrou ${relativo(t.criado_em)}</span></div>
            <button class="btn p perigo" data-acao="cancelar-trabalho" data-id="${t.id}">Tirar da fila</button></div>`).join('')}</div>` : ''}
        </section>
        <section class="cartao">
          <div class="cartao-topo"><div><h2>Histórico desta sessão</h2><p>Clique para ver as etapas e o tempo de cada uma.</p></div></div>
          ${historico.length ? `<div class="lista">${historico.map((t) => {
            const [r, cor] = ESTADO_TRABALHO[t.estado] || [t.estado, ''];
            const total = t.terminou_em ? (new Date(t.terminou_em) - new Date(t.criado_em)) / 1000 : null;
            return `<div class="lista-item clicavel" data-acao="mon-expandir" data-id="${t.id}" style="flex-wrap:wrap">
              <div class="corpo"><strong>${esc(t.titulo)}</strong><span class="dica">#${t.id} · ${relativo(t.criado_em)}${total != null ? ` · levou ${duracao(total)}` : ''}</span></div>
              <span class="tag ${cor}">${r}</span>${ic('seta')}
              ${MONITOR.expandido === t.id ? `<div style="flex-basis:100%;padding-top:10px;cursor:default">${cartaoTrabalho(t)}</div>` : ''}
            </div>`;
          }).join('')}</div>` : '<p class="dica">Nenhuma produção terminou desde que o estúdio ligou.</p>'}
        </section>
      </div>
      <div class="pilha">
        <section class="cartao">
          <div class="cartao-topo"><div><h2>Tarefas em segundo plano</h2><p>Radar, cenários e envios ao YouTube.</p></div></div>
          ${m.tarefas.length ? `<div class="lista">${m.tarefas.map((t) => `<div class="lista-item">
            <div class="corpo"><strong>${esc(t.rotulo)}</strong><span class="dica">${relativo(t.inicio)}${t.erro ? ` · <span class="erro-txt">${esc(t.erro)}</span>` : ''}</span></div>
            <span class="tag ${t.estado === 'pronto' ? 'verde' : t.estado === 'falhou' ? 'vermelha' : 'amarela'}">${t.estado === 'rodando' ? '<span class="ponto"></span>' : ''}${esc(t.estado)}</span></div>`).join('')}</div>`
            : '<p class="dica">Nenhuma tarefa desde que o estúdio ligou.</p>'}
        </section>
        <section class="cartao">
          <div class="cartao-topo"><div><h2>Uso de disco</h2><p>Pastas dentro de <code>dados/</code></p></div></div>
          ${m.disco.pastas.map((p) => `<div class="medidor"><span>${esc(p.nome)}</span><div class="barra fina azul"><i style="width:${100 * p.mb / maxMb}%"></i></div><span>${p.mb >= 1024 ? (p.mb / 1024).toFixed(1) + ' GB' : p.mb + ' MB'}</span></div>`).join('')}
          <p class="dica" style="margin:10px 0 0">${m.disco.livre_gb} GB livres de ${m.disco.disco_gb} GB no disco.</p>
        </section>
        <section class="cartao">
          <h2 style="margin-bottom:12px">Sistema</h2>
          <dl class="info-linhas">
            <dt>Ligado em</dt><dd>${quando(s.ligado_em)}</dd>
            <dt>Pasta</dt><dd><code>${esc(s.pasta)}</code></dd>
            <dt>Python</dt><dd>${esc(s.python)}</dd>
            <dt>ffmpeg</dt><dd>${s.ffmpeg ? '<span class="estado ok">encontrado</span>' : '<span class="estado falta">não encontrado</span>'}</dd>
          </dl>
          <a class="btn p" href="/api/docs" target="_blank" rel="noopener" style="margin-top:14px">${ic('externo', 'p')}Documentação da API</a>
        </section>
      </div>
    </div>`;
}

// =========================================================================
// Tela: Ajustes
// =========================================================================

const AJUSTES = { aba: 'provedores' };

async function telaAjustes() {
  tela.innerHTML = `
    <header class="cabeca">
      <div><h1>Ajustes</h1><p>Provedores testados na hora, horários do canal, chaves de API e opções de produção.</p></div>
      <div class="acoes"><button class="btn" data-acao="retestar">${ic('girar', 'p')}Testar de novo</button></div>
    </header>
    <div class="abas" role="tablist">
      ${[['provedores', 'Provedores', 'pulso'], ['canal', 'Canal e agenda', 'calendario'], ['chaves', 'Chaves', 'engrenagem'], ['producao', 'Produção', 'claquete'], ['diagnostico', 'Diagnóstico', 'info']]
        .map(([k, n, i]) => `<button role="tab" data-aba-aj="${k}" aria-selected="${AJUSTES.aba === k}">${ic(i, 'p')}${n}</button>`).join('')}
    </div>
    ${faixaPC()}
    <div id="aj-corpo"><p class="carregando">Testando o que está funcionando…</p></div>`;
  checarPC();
  $('.abas', tela).onclick = (e) => {
    const b = e.target.closest('[data-aba-aj]');
    if (!b) return;
    AJUSTES.aba = b.dataset.abaAj;
    $$('.abas [data-aba-aj]', tela).forEach((x) => x.setAttribute('aria-selected', String(x === b)));
    desenharAjustes();
  };
  const [cfg, diag] = await Promise.all([api('/ajustes'), api('/diagnostico')]);
  AJUSTES.cfg = cfg; AJUSTES.diag = diag;
  desenharAjustes();
}
ACOES['retestar'] = () => telaAjustes();

const SELO = { ok: '<span class="estado ok">funciona</span>', aviso: '<span class="estado aviso">atenção</span>', falta: '<span class="estado falta">indisponível</span>' };

function desenharAjustes() {
  const corpo = $('#aj-corpo');
  const { cfg, diag } = AJUSTES;
  if (!corpo || !cfg) return;
  const salvarAj = (chave) => `<button class="btn primario" data-acao="salvar-ajuste" data-grupo="${chave}">Salvar</button>`;

  if (AJUSTES.aba === 'provedores') {
    const grupo = (chave, g, extra = '') => {
      const atual = g.itens.find((i) => i.id === g.escolhido);
      const reserva = g.itens.find((i) => i.id === 'reserva');
      return `<section class="cartao aj-cartao">
        <div class="cartao-topo"><div><h2>${esc(g.titulo)}</h2><p>${g.itens.filter((i) => i.usavel).length} opção(ões) disponível(eis)</p></div>
          ${atual && !atual.usavel ? '<span class="tag vermelha">o escolhido não está disponível</span>' : ''}</div>
        <div class="lista">${g.itens.filter((i) => i.id !== 'reserva').map((i) => `
          <label class="lista-item" style="cursor:${i.usavel ? 'pointer' : 'not-allowed'};opacity:${i.usavel ? 1 : .65}">
            <input type="radio" name="prov-${chave}" value="${esc(i.id)}" ${i.id === g.escolhido ? 'checked' : ''} ${i.usavel ? '' : 'disabled'} style="width:auto;min-height:0">
            <div class="corpo"><strong>${esc(i.nome)}</strong><span class="dica">${esc(i.detalhe)}</span></div>${SELO[i.estado] || ''}
          </label>`).join('')}</div>
        ${reserva ? `<p class="dica">Reserva automática: ${esc(reserva.detalhe)}</p>` : ''}
        ${extra}
        <div class="aj-pe">${salvarAj(chave)}</div>
      </section>`;
    };
    const extraRoteiro = `
      <div class="linha-campos" style="margin-top:14px">
        <div class="campo"><label for="rmod">Modelo (opcional)</label><input id="rmod" value="${esc(cfg.roteiro.modelo || '')}" placeholder="vazio = padrão de cada um"></div>
        <div class="campo"><label for="rmarcas">Nome de marca no tema</label><select id="rmarcas">
          <option value="nao"${!cfg.roteiro.permitir_marcas ? ' selected' : ''}>Trocar pelo clichê (seguro)</option>
          <option value="sim"${cfg.roteiro.permitir_marcas ? ' selected' : ''}>Manter o nome (assumo o risco)</option></select></div>
      </div>`;
    corpo.innerHTML = `
      ${diag.problemas ? alerta('erro', 'alerta', `<b>${diag.problemas} provedor(es) escolhido(s) não está(ão) disponível(eis).</b> O estúdio usa a reserva automática enquanto isso.`) : ''}
      <div class="grade grade-3 aj-grade">
        ${grupo('roteiro', diag.grupos.roteiro, extraRoteiro)}
        ${grupo('voz', diag.grupos.voz)}
        ${grupo('imagem', diag.grupos.imagem)}
      </div>`;
    return;
  }

  if (AJUSTES.aba === 'canal') {
    const c = cfg.canal;
    const dias = [['seg', 'Seg'], ['ter', 'Ter'], ['qua', 'Qua'], ['qui', 'Qui'], ['sex', 'Sex'], ['sab', 'Sáb'], ['dom', 'Dom']];
    corpo.innerHTML = `<section class="cartao aj-unico">
      <h2 style="margin-bottom:14px">Canal e agenda</h2>
      <div class="linha-campos">
        <div class="campo"><label for="c-nome">Nome do canal</label><input id="c-nome" value="${esc(c.nome)}"></div>
        <div class="campo"><label for="c-publico">Público (idade)</label><input id="c-publico" value="${esc(c.publico)}"></div>
      </div>
      <div class="linha-campos">
        <div class="campo"><label for="c-short">Horário do Short (todo dia)</label><input type="time" id="c-short" value="${esc(c.horario_short)}"></div>
        <div class="campo"><label for="c-longo">Horário do longo</label><input type="time" id="c-longo" value="${esc(c.hora_longo)}"></div>
        <div class="campo"><label for="c-fila">Fila mínima (dias)</label><input type="number" min="1" max="60" id="c-fila" value="${c.fila_minima_dias}"></div>
      </div>
      <div class="campo"><span class="rotulo">Dias do vídeo longo</span>
        <div class="acoes" id="c-dias">${dias.map(([k, n]) => `<label class="tag" style="height:30px;padding:0 12px;cursor:pointer"><input type="checkbox" value="${k}" ${c.dias_longo.includes(k) ? 'checked' : ''} style="width:auto;min-height:0;margin:0 4px 0 0">${n}</label>`).join('')}</div></div>
      <div style="margin:6px 0 18px">${interruptor('c-criancas', 'Feito para crianças (YouTube Kids)', c.feito_para_criancas)}
        <p class="dica" style="margin:6px 0 0">Deixe desligado: o canal é para 10–16 anos. Ligado, o YouTube corta comentários e anúncios personalizados.</p></div>
      <h3>Destinos de publicação</h3>
      <table><thead><tr><th>História</th><th>YouTube</th><th>TikTok</th><th>Instagram Reels</th></tr></thead><tbody>
      ${['avulso', 'serie'].map(g => `<tr><th>${g === 'serie' ? 'Séries e novelas' : 'Avulsas'}</th>${['youtube', 'tiktok', 'instagram'].map(r =>
        `<td><input type="checkbox" aria-label="${g} — ${r}" id="dest-${g}-${r}" ${g === 'serie' && r === 'youtube' ? 'disabled' : c.destinos[g][r] ? 'checked' : ''}></td>`).join('')}</tr>`).join('')}</tbody></table>
      <p class="dica">Séries e novelas são exclusivas de TikTok e Reels. O TikTok recebe rascunhos. A integração do Instagram está pendente.</p>
      ${salvarAj('canal')}
    </section>`;
    return;
  }

  if (AJUSTES.aba === 'chaves') {
    const seg = cfg._segredos;
    const chave = (nome, rotulo, dica) => `<div class="lista-item" style="flex-wrap:wrap;align-items:flex-start">
      <div class="corpo" style="min-width:220px"><strong>${rotulo} ${seg[nome] ? '<span class="estado ok" style="margin-left:6px">guardada</span>' : '<span class="estado falta" style="margin-left:6px">não configurada</span>'}</strong><span class="dica" style="white-space:normal">${dica}</span></div>
      <div class="acoes" style="flex:1;min-width:240px;flex-wrap:nowrap"><input id="k-${nome}" type="password" placeholder="${seg[nome] ? '•••••••• (trocar)' : 'colar a chave'}" autocomplete="off">
      <button class="btn p" data-acao="guardar-chave" data-nome="${nome}">Guardar</button></div></div>`;
    corpo.innerHTML = `<section class="cartao aj-unico">
      <div class="cartao-topo"><div><h2>Chaves de API</h2><p>Ficam no cofre do Windows (serviço <code>e-se-fosse</code>), nunca em arquivo. Depois de formatar o PC, é preciso guardar de novo.</p></div></div>
      <div class="lista">
        ${chave('gemini', 'Google Gemini', 'Faz desenhos e roteiros. Precisa de cobrança ativa no AI Studio.')}
        ${chave('gemini_gratis', 'Gemini (plano grátis)', 'Chave de um projeto SEM cobrança no AI Studio. Usada primeiro para roteiro e revisão; desenho continua na chave acima.')}
        ${chave('deepseek', 'DeepSeek', 'Roteirista ou revisor barato. Chave em platform.deepseek.com.')}
        ${chave('anthropic', 'Anthropic', 'Só se o roteirista for “Anthropic API”.')}
        ${chave('xai', 'xAI (Grok)', 'Grok como roteirista ou revisor, e a pesquisa ampla do Radar do X. Chave em console.x.ai.')}
      </div>
      ${alerta('info', 'youtube', 'O YouTube não usa chave: salve a credencial OAuth (App para computador) como <code>dados/youtube-client.json</code> e autorize no primeiro envio.')}
    </section>`;
    return;
  }

  if (AJUSTES.aba === 'producao') {
    corpo.innerHTML = `<section class="cartao aj-unico">
      <h2 style="margin-bottom:14px">Produção</h2>
      <div style="margin-bottom:16px">${interruptor('p-fala', 'Voltar ao modo antigo: um desenho novo a cada fala', cfg.imagem.voltar_desenho_por_fala === true)}
        <p class="dica" style="margin:6px 0 0">Desligado (recomendado, regra 18): o Desenhista faz 1 desenho por personagem por cena, juntando a transformação do roteiro com a ação mais forte; as outras ações viram movimento. Ligado, cada fala ganha um desenho próprio: o personagem “pisca” entre falas e o custo de arte multiplica.</p></div>
      <div class="linha-campos" style="margin-bottom:6px">
        <div class="campo"><label for="p-teto">Teto de gasto pago por dia (US$)</label>
          <input type="number" min="0" step="0.5" id="p-teto" value="${Number(cfg.imagem.teto_usd_dia ?? 10)}">
          <span class="dica">Vale junto com o limite de imagens: o que bater primeiro para o Gemini.</span></div>
        <div class="campo"><label for="p-fluxo">Fluxo do FLUX.2 [klein]</label>
          <select id="p-fluxo"><option value="v3"${cfg.imagem.fluxo_klein !== 'oficial' ? ' selected' : ''}>Testado (20 passos)</option>
            <option value="oficial"${cfg.imagem.fluxo_klein === 'oficial' ? ' selected' : ''}>Oficial da ComfyUI (4 passos, mais rápido)</option></select></div>
      </div>
      <div class="cartao" style="box-shadow:none;background:var(--superficie-2);margin-bottom:16px">
        <span class="sobre">Desenho grátis primeiro, Gemini só de reserva</span>
        <div style="margin-bottom:12px">${interruptor('p-reserva', 'Usar o Gemini (pago) quando o desenho local falhar', cfg.imagem.gemini_reserva !== false)}
          <p class="dica" style="margin:6px 0 0">Desligado, a fala usa a pose do kit em vez de gastar. O vídeo sai do mesmo jeito.</p></div>
        <div class="campo" style="margin:0;max-width:280px"><label for="p-limite">Limite de imagens pagas por dia</label>
          <input type="number" min="0" max="500" id="p-limite" value="${Number(cfg.imagem.limite_diario_gemini ?? 40)}">
          <span class="dica">0 = sem limite. Gemini 3 Pro ≈ US$ 0,13 por imagem; o kit usa o Flash, ≈ US$ 0,07.</span></div>
      </div>
      <div class="campo"><label for="p-estilo">Estilo do desenho (prompt base, em inglês)</label><textarea id="p-estilo" rows="4">${esc(cfg.imagem.estilo || '')}</textarea></div>
      <div class="linha-campos">
        <div class="campo"><label for="p-comfy">Endereço do ComfyUI</label><input id="p-comfy" value="${esc(cfg.imagem.comfyui_url || '')}"></div>
        <div class="campo"><label for="p-voz">Endereço do VoiceStudio</label><input id="p-voz" value="${esc(cfg.voz.base_url || '')}"></div>
      </div>
      <div class="campo"><label for="p-modvoz">Modelo de voz no VoiceStudio</label><input id="p-modvoz" value="${esc(cfg.voz.modelo || '')}">
        <span class="dica">Use Chatterbox pt-BR (MIT) ou Qwen3-TTS (Apache 2.0). OmniVoice, F5-TTS e XTTS são bloqueados: licença não comercial.</span></div>
      ${salvarAj('producao')}
    </section>`;
    return;
  }

  // ---------------------------------------------------------------- diagnóstico
  const lista = (g) => `<section class="cartao aj-cartao"><h2 style="margin-bottom:10px">${esc(g.titulo)}</h2>
    <div class="lista">${g.itens.map((i) => `<div class="lista-item"><div class="corpo"><strong>${esc(i.nome)}</strong><span class="dica" style="white-space:normal">${esc(i.detalhe)}</span></div>${SELO[i.estado] || ''}</div>`).join('')}</div></section>`;
  corpo.innerHTML = `<div class="grade grade-2 aj-grade">${lista(diag.grupos.producao)}${diag.grupos.custos ? lista(diag.grupos.custos) : ''}${lista(diag.grupos.youtube)}</div>`;
}

ACOES['salvar-ajuste'] = async (b) => {
  const g = b.dataset.grupo;
  let dados = {};
  if (['roteiro', 'voz', 'imagem'].includes(g)) {
    const marcado = $(`input[name="prov-${g}"]:checked`);
    dados[g] = { provedor: marcado ? marcado.value : undefined };
    if (g === 'roteiro') { dados.roteiro.modelo = $('#rmod').value.trim(); dados.roteiro.permitir_marcas = $('#rmarcas').value === 'sim'; }
  } else if (g === 'canal') {
    dados = { canal: {
      nome: $('#c-nome').value.trim(), publico: $('#c-publico').value.trim(),
      horario_short: $('#c-short').value, hora_longo: $('#c-longo').value,
      fila_minima_dias: Number($('#c-fila').value) || 7,
      destinos: Object.fromEntries(['avulso', 'serie'].map(g => [g, Object.fromEntries(
        ['youtube', 'tiktok', 'instagram'].map(r => [r, $(`#dest-${g}-${r}`).checked]))])),
      dias_longo: $$('#c-dias input:checked').map((i) => i.value),
      feito_para_criancas: $('#c-criancas').checked,
    } };
  } else if (g === 'producao') {
    dados = {
      imagem: {
        voltar_desenho_por_fala: $('#p-fala').checked, estilo: $('#p-estilo').value.trim(), comfyui_url: $('#p-comfy').value.trim(),
        teto_usd_dia: Math.max(0, Number($('#p-teto').value) || 0), fluxo_klein: $('#p-fluxo').value,
        gemini_reserva: $('#p-reserva').checked, limite_diario_gemini: Math.max(0, Number($('#p-limite').value) || 0),
      },
      voz: { base_url: $('#p-voz').value.trim(), modelo: $('#p-modvoz').value.trim() },
    };
  }
  if (await ocupado(b, () => api('/ajustes', { metodo: 'PUT', corpo: { dados } }), 'salvando…')) {
    avisar('Salvo.', 'bom');
    telaAjustes();
  }
};
ACOES['guardar-chave'] = async (b) => {
  const nome = b.dataset.nome;
  const valor = $(`#k-${nome}`).value.trim();
  if (!valor) return avisar('Cole a chave antes de guardar.', 'erro');
  if (await ocupado(b, () => api('/ajustes/segredo', { metodo: 'PUT', corpo: { nome, valor } }))) {
    avisar(`Chave ${nome} guardada no cofre.`, 'bom');
    telaAjustes();
  }
};

// =========================================================================
// Roteador
// =========================================================================

// =========================================================================
// Desenho vetorial: tocador "animação de site" (mesmos quadros-chave do vídeo)
// =========================================================================

const VETOR = { catalogo: null };

function suavizar(nome, p) {
  p = Math.max(0, Math.min(1, p));
  if (nome === 'linear') return p;
  if (nome === 'in') return p * p * p;
  if (nome === 'out') return 1 - (1 - p) ** 3;
  if (nome === 'back') { const c1 = 1.70158, c3 = 2.70158; return 1 + c3 * (p - 1) ** 3 + c1 * (p - 1) ** 2; }
  if (nome === 'elastic') { if (p === 0 || p === 1) return p; return 2 ** (-10 * p) * Math.sin((p * 10 - 0.75) * (2 * Math.PI) / 3) + 1; }
  return p < 0.5 ? 4 * p ** 3 : 1 - (-2 * p + 2) ** 3 / 2;
}
const PADRAO_POSE = { r: 0, x: 0, y: 0, sx: 1, sy: 1 };
function valorTrilha(quadros, prop, p) {
  const com = quadros.filter((q) => prop in q);
  if (!com.length) return PADRAO_POSE[prop];
  if (p <= com[0].t) return com[0][prop];
  for (let i = 0; i < com.length - 1; i++) {
    const a = com[i], b = com[i + 1];
    if (a.t <= p && p <= b.t) return a[prop] + (b[prop] - a[prop]) * suavizar(b.ease || 'inOut', (p - a.t) / Math.max(1e-9, b.t - a.t));
  }
  return com[com.length - 1][prop];
}
// As mesmas duas regras do movimentos.pose (Python): pose segurada no desenho
// ("em duas") e ação secundária. As constantes vêm do catálogo, para a prévia
// nunca divergir do vídeo.
const ANIMACAO_PADRAO = {
  desenhos_por_segundo: 15,
  atraso_secundario: 0.10,
  seguidores: { braco_e_inf: ['braco_e_sup', 0.30], braco_d_inf: ['braco_d_sup', 0.30], cabeca: ['tronco', 0.18] },
};
function tempoDoMovimento(mov, segundos, extra = 0) {
  const t = segundos + extra;
  if (!mov.loop) return Math.min(mov.duracao, Math.max(0, t));
  return ((t % mov.duracao) + mov.duracao) % mov.duracao;
}
function desenhoDe(mov, t, anim) {
  if (!mov.loop && t >= mov.duracao) return mov.duracao;
  // `segura` = desenhos parados na mesma pose (hold + snap); 1 é o "em duas"
  const passo = Math.max(1, mov.segura || 1) / anim.desenhos_por_segundo;
  return Math.floor(t / passo) * passo;
}
// Pé no chão (IK de perna): sem passo, a perna gira e encurta o quanto for
// preciso para o tornozelo continuar onde estava, com o quadril balançando,
// girando ou descendo. Mesma conta do movimentos._pregar_pes (Python).
// Arrasto (smear): quanto o quadro anterior fica atrás, de 0 a 0,45, medindo o
// giro dos ossos principais entre este desenho e o anterior. Mesma conta do
// movimentos.smear (Python): devagar não borra, gesto rápido deixa rastro.
function smearDe(mov, segundos, anim) {
  const t = desenhoDe(mov, tempoDoMovimento(mov, segundos), anim);
  const antes = desenhoDe(mov, tempoDoMovimento(mov, Math.max(0, t - 1 / 30)), anim);
  if (antes === t || !(mov.duracao > 0)) return 0;
  const p1 = t / mov.duracao, p0 = antes / mov.duracao;
  let giro = 0;
  for (const osso of ['raiz', 'tronco', 'braco_e_sup', 'braco_d_sup', 'perna_e', 'perna_d']) {
    const quadros = mov.trilhas[osso];
    if (quadros) giro += Math.abs(valorTrilha(quadros, 'r', p1) - valorTrilha(quadros, 'r', p0));
  }
  const velocidade = giro * 30;                 // graus por segundo
  const L = 420, MAX = 0.45;
  return velocidade <= L ? 0 : MAX * Math.min(1, (velocidade - L) / L);
}
function smearVetor(nome, segundos) {
  const cat = VETOR.catalogo || { movimentos: {} };
  const anim = cat.animacao || ANIMACAO_PADRAO;
  const chave = (cat.apelidos || {})[nome] || nome;
  const mov = (cat.movimentos || {})[chave] || (cat.movimentos || {}).fala;
  return mov ? smearDe(mov, segundos, anim) : 0;
}

function pregarPes(mov, pose, cat) {
  if (mov.passo) return;
  const raiz = pose.raiz;
  if (!raiz) return;
  const perna = (cat.animacao && cat.animacao.perna) || 182;
  const dx = raiz.x || 0, dy = raiz.y || 0, giro = raiz.r || 0, baixo = raiz.sy || 1;
  if (Math.abs(dx) < 0.01 && Math.abs(dy) < 0.01 && Math.abs(giro) < 0.01 && Math.abs(baixo - 1) < 0.01) return;
  const alvo = perna / baixo - dy;
  const a = -giro * Math.PI / 180;
  const vx = -dx * Math.cos(a) - alvo * Math.sin(a);
  const vy = -dx * Math.sin(a) + alvo * Math.cos(a);
  const dist = Math.hypot(vx, vy);
  if (dist < 1e-6 || dist > perna * 1.18) return;
  const r = Math.atan2(vx, vy) * 180 / Math.PI;
  const sy = Math.min(1.18, Math.max(0.55, dist / perna));
  for (const osso of ['perna_e', 'perna_d']) {
    pose[osso] = pose[osso] || { ...PADRAO_POSE };
    pose[osso].r = r;
    pose[osso].sy = sy;
  }
}

// Atuação do rosto: o braço levantado puxa o olhar para o seu lado e levanta a
// sobrancelha; o tronco empurrando para a frente baixa a sobrancelha. Mesma
// conta do movimentos.rosto (Python), com as constantes do catálogo.
function rostoDe(pose, regras) {
  const R = regras || { olhar_x: 6, olhar_y: 5, sobrancelha: 7, braco_erguido: 40, braco_alto: 70 };
  let ox = 0, acima = 0, esforco = 0;
  for (const [lado, tela] of [['e', -1], ['d', 1]]) {
    const r = ((pose[`braco_${lado}_sup`] || PADRAO_POSE).r) || 0;
    const fora = lado === 'e' ? r : -r;
    const peso = Math.max(0, Math.min(1, (fora - R.braco_erguido) / 60));
    ox += tela * peso;
    acima = Math.max(acima, Math.max(0, Math.min(1, (fora - R.braco_alto) / 60)));
    esforco = Math.max(esforco, peso);
  }
  const tronco = ((pose.tronco || PADRAO_POSE).r) || 0;
  const inclina = Math.max(0, Math.min(1, (-tronco - 8) / 12));
  return { olhar: [Math.max(-1, Math.min(1, ox)) * R.olhar_x, -acima * R.olhar_y],
           sobrancelha: (esforco * 0.6 - inclina * 0.7) * R.sobrancelha };
}

// Sombra no chão: encolhe e clareia conforme o corpo sobe (mesma conta do
// movimentos.sombra).
function sombraDe(pose, chao) {
  const anim = (VETOR.catalogo && VETOR.catalogo.animacao) || ANIMACAO_PADRAO;
  const regra = anim.sombra || { altura: 0.22, opacidade: 0.30 };
  const raiz = pose.raiz || PADRAO_POSE;
  const k = chao.escala || 1;
  const altura = Math.max(0, -(raiz.y || 0) * k);
  const encolhe = 1 / (1 + altura / Math.max(1e-6, chao.perna || 1));
  const rx = chao.raio * encolhe;
  const ry = rx * regra.altura;
  return { cx: chao.x + (raiz.x || 0) * k, cy: chao.y - ry * 0.8, rx, ry,
           opacidade: regra.opacidade * encolhe };
}

function poseVetor(nome, segundos) {
  const cat = VETOR.catalogo;
  const anim = cat.animacao || ANIMACAO_PADRAO;
  const chave = cat.apelidos[nome] || nome;
  const mov = cat.movimentos[chave] || cat.movimentos.fala;
  const dur = mov.duracao;
  const segurado = desenhoDe(mov, tempoDoMovimento(mov, segundos), anim);
  const p = segurado / dur;
  const pose = {};
  for (const [osso, quadros] of Object.entries(mov.trilhas)) {
    pose[osso] = {};
    for (const prop of ['r', 'x', 'y', 'sx', 'sy']) pose[osso][prop] = valorTrilha(quadros, prop, p);
  }
  pregarPes(mov, pose, cat);
  const fade = mov.loop ? 1 : Math.max(0, Math.min(1, Math.min(segurado / 0.10, (dur - segurado) / 0.15)));
  if (fade <= 0) return pose;
  for (const [osso, [pai, fator]] of Object.entries(anim.seguidores || {})) {
    const quadros = mov.trilhas[pai];
    if (!quadros) continue;
    const antesT = desenhoDe(mov, tempoDoMovimento(mov, segurado, -anim.atraso_secundario), anim);
    const antes = valorTrilha(quadros, 'r', antesT / dur);
    const delta = pose[pai].r - antes;
    if (Math.abs(delta) < 0.01) continue;
    pose[osso] = pose[osso] || { ...PADRAO_POSE };
    pose[osso].r = pose[osso].r - fator * delta * fade;
  }
  return pose;
}

async function carregarVetor(nome) {
  if (!VETOR.catalogo) VETOR.catalogo = await api('/vetor/movimentos');
  return api(`/vetor/personagens/${encodeURIComponent(nome)}`);
}

// Monta o SVG com um <g> por osso e anima com requestAnimationFrame.
function tocadorVetor(caixa, info, estado) {
  const [vx, vy, vw, vh] = info.viewbox;
  const g = (osso, dentro) => `<g data-osso="${osso}">${dentro}</g>`;
  const p = info.partes;
  const braco = (lado) => g(`braco_${lado}_sup`, (p[`braco_${lado}_sup`] || '') + g(`braco_${lado}_inf`, p[`braco_${lado}_inf`] || ''));
  const cabeca = g('cabeca', '<g data-cabeca></g>');
  const corpo = g('raiz', g('perna_d', p.perna_d || '') + g('perna_e', p.perna_e || '') +
    g('tronco', braco('d') + (p.tronco || '') + braco('e') + cabeca));
  const sombra = info.chao ? '<ellipse data-sombra fill="#000" rx="1" ry="1"/>' : '';
  // o corpo aparece duas vezes: o desenho de agora e o arrasto do quadro anterior
  caixa.innerHTML = `<svg viewBox="${vx} ${vy} ${vw} ${vh}" style="width:100%;height:100%" aria-label="${esc(info.nome)} animado">${sombra}<g data-arrasto opacity="0">${corpo}</g><g data-corpo="1">${corpo}</g></svg>`;
  const corpoEl = caixa.querySelector('[data-corpo="1"]');
  const arrastoEl = caixa.querySelector('[data-arrasto]');
  const ossos = Object.fromEntries([...corpoEl.querySelectorAll('[data-osso]')].map((n) => [n.dataset.osso, n]));
  const ossosArrasto = Object.fromEntries([...arrastoEl.querySelectorAll('[data-osso]')].map((n) => [n.dataset.osso, n]));
  const sombraEl = caixa.querySelector('[data-sombra]');
  const alvoCabeca = corpoEl.querySelector('[data-cabeca]');
  const alvoCabecaArrasto = arrastoEl.querySelector('[data-cabeca]');
  const aplicar = (alvo, mapa) => {
    for (const [osso, no] of Object.entries(mapa)) {
      const [px, py] = info.pivos[osso] || [0, 0];
      const v = alvo[osso] || PADRAO_POSE;
      no.setAttribute('transform', `translate(${px + (v.x || 0)},${py + (v.y || 0)}) rotate(${v.r || 0}) scale(${v.sx ?? 1},${v.sy ?? 1})`);
    }
  };
  let rostoAtual = '';
  const inicio = performance.now();
  let rodando = true;
  const quadro = (agora) => {
    if (!rodando || !caixa.isConnected) return;
    const s = (agora - inicio) / 1000;
    const pose = poseVetor(estado.movimento, s);
    aplicar(pose, ossos);
    const forca = smearVetor(estado.movimento, s);
    arrastoEl.setAttribute('opacity', forca.toFixed(2));
    if (forca > 0) aplicar(poseVetor(estado.movimento, Math.max(0, s - 1 / 30)), ossosArrasto);
    if (sombraEl) {
      const sm = sombraDe(pose, info.chao);
      sombraEl.setAttribute('cx', sm.cx.toFixed(1));
      sombraEl.setAttribute('cy', sm.cy.toFixed(1));
      sombraEl.setAttribute('rx', sm.rx.toFixed(1));
      sombraEl.setAttribute('ry', sm.ry.toFixed(1));
      sombraEl.setAttribute('opacity', sm.opacidade.toFixed(2));
    }
    const rosto = rostoDe(pose, (VETOR.catalogo.animacao || {}).rosto);
    for (const el of caixa.querySelectorAll('[data-pupila]')) {
      el.setAttribute('transform', `translate(${rosto.olhar[0].toFixed(2)},${rosto.olhar[1].toFixed(2)})`);
    }
    for (const el of caixa.querySelectorAll('[data-sobrancelha]')) {
      el.setAttribute('transform', `translate(0,${(-rosto.sobrancelha).toFixed(2)})`);
    }
    const piscando = (s % 3.7) < 0.13;
    const bocas = ['A', 'E', 'M', 'O', 'E', 'A', 'X', 'E'];
    const boca = estado.falando ? bocas[Math.floor(s * 11) % bocas.length] : (info.boca_da_expressao[estado.expressao] || 'X');
    const chaveRosto = `${estado.expressao}|${boca}|${piscando ? 1 : 0}`;
    if (chaveRosto !== rostoAtual) {
      rostoAtual = chaveRosto;
      const rosto = info.rostos[chaveRosto] || info.rostos[`neutro|X|0`] || '';
      alvoCabeca.innerHTML = (p.cabeca || '').replace('{ROSTO}', rosto).replace('{ROSTO_CAO}', rosto);
      alvoCabecaArrasto.innerHTML = alvoCabeca.innerHTML;      // o arrasto leva a mesma cara
    }
    requestAnimationFrame(quadro);
  };
  requestAnimationFrame(quadro);
  return () => { rodando = false; };
}

// Olhos da cabeça da arte: a arte é um desenho só, então a pupila antiga é
// coberta com a cor do branco do olho e a nova é desenhada deslocada. A tampa
// usa o raio medido no Python (para no contorno) e o deslocamento fica preso no
// branco. Mesma conta do vetor/boneco_arte.olhar_na_cabeca.
function olhosArte(achados, olhar, regras) {
  if (!achados || !achados.length || (!olhar[0] && !olhar[1])) return '';
  const R = regras || { olhar_x: 6, olhar_y: 5 };
  return achados.map((o) => {
    const hx = o.px - o.x, hy = o.py - o.y;
    let dx = (olhar[0] / R.olhar_x) * 0.45 * o.r;
    let dy = (olhar[1] / R.olhar_y) * 0.45 * o.r;
    const limite = Math.max(Math.max(0, o.r - o.pr) * 0.95, Math.hypot(hx, hy));
    const longe = Math.hypot(hx + dx, hy + dy);
    if (longe > limite && longe > 0) {
      const f = limite / longe;
      dx = (hx + dx) * f - hx;
      dy = (hy + dy) * f - hy;
    }
    const tampa = o.tampa > 0 ? o.tampa : o.pr * 1.05;
    return `<circle cx="${o.px.toFixed(1)}" cy="${o.py.toFixed(1)}" r="${tampa.toFixed(1)}" fill="${o.branco}"/>` +
      `<circle cx="${(o.px + dx).toFixed(1)}" cy="${(o.py + dy).toFixed(1)}" r="${o.pr.toFixed(1)}" fill="${o.pupila}"/>`;
  }).join('');
}

// Boneco da arte original (peças vetorizadas): mesma conta do vídeo (vetor/boneco_arte.py).
function tocadorArte(caixa, info, estado) {
  const a = info.arte, k = a.escala, R = a.regras;
  const [vx, vy, vw, vh] = a.viewbox;
  // duas cópias do corpo: o desenho de agora e o arrasto do quadro anterior
  caixa.innerHTML = `<svg viewBox="${vx} ${vy} ${vw} ${vh}" style="width:100%;height:100%" aria-label="${esc(info.nome)} animado">${a.chao ? '<ellipse data-sombra fill="#000" rx="1" ry="1"/>' : ''}<g data-arrasto opacity="0">${a.corpo}</g><g data-corpo="1">${a.corpo}</g></svg>`;
  const corpoEl = caixa.querySelector('[data-corpo="1"]');
  const arrastoEl = caixa.querySelector('[data-arrasto]');
  const ossos = Object.fromEntries([...corpoEl.querySelectorAll('[data-osso]')].map((n) => [n.dataset.osso, n]));
  const ossosArrasto = Object.fromEntries([...arrastoEl.querySelectorAll('[data-osso]')].map((n) => [n.dataset.osso, n]));
  const sombraEl = caixa.querySelector('[data-sombra]');
  const alvoCabeca = corpoEl.querySelector('[data-cabeca]');
  const alvoCabecaArrasto = arrastoEl.querySelector('[data-cabeca]');
  const alvoBraco = ossos.braco_d_sup;
  const bracoOriginal = alvoBraco.innerHTML;
  let bracoAtual = bracoOriginal;
  const giroBraco = (lado, r) => {
    let fora = lado === 'e' ? r : -r;
    if (fora < -R.braco_max_dentro) fora = -R.braco_max_dentro;
    else if (fora > R.braco_alto) fora = R.braco_alto + (fora - R.braco_alto) * 0.4;
    return lado === 'e' ? fora : -fora;
  };
  // mesma transformação do vídeo para cada osso, agora parametrizada pela pose
  const aplicar = (alvo, mapa) => {
    for (const [osso, no] of Object.entries(mapa)) {
      const [px, py] = a.pivos[osso] || [0, 0];
      const v = { ...PADRAO_POSE, ...(alvo[osso] || {}) };
      const m = osso.match(/^braco_([ed])_sup$/);
      if (m) v.r = giroBraco(m[1], v.r + R.antebraco * ((alvo[`braco_${m[1]}_inf`] || {}).r || 0));
      if (osso.startsWith('perna_')) v.r *= R.perna;
      no.setAttribute('transform', `translate(${px + v.x * k},${py + v.y * k}) rotate(${v.r}) scale(${v.sx},${v.sy}) translate(${-px},${-py})`);
    }
  };
  let cabecaAtual = '';
  let olhosHtml = '';
  let piscarHtml = null;
  let bocaHtml = '';
  // mesmo ritmo do vídeo (render.piscando): cada personagem pisca no seu tempo
  const deslocaPisca = ([...info.nome].reduce((t, c) => t + c.codePointAt(0), 0) % 10) * 0.37;
  const regrasRosto = (VETOR.catalogo.animacao || {}).rosto;
  const inicio = performance.now();
  let rodando = true;
  const quadro = (agora) => {
    if (!rodando || !caixa.isConnected) return;
    const s = (agora - (estado.inicioMovimento ?? inicio)) / 1000;
    const pose = poseVetor(estado.movimento, s);
    const variante = a.bracos_por_movimento?.[estado.movimento];
    const progresso = s / VETOR.catalogo.movimentos[estado.movimento].duracao;
    const braco = variante && progresso < variante.fim
      ? variante.quadros.filter((q) => q.t <= progresso).at(-1)?.svg : null;
    const desenhoBraco = braco || bracoOriginal;
    if (desenhoBraco !== bracoAtual) {
      bracoAtual = desenhoBraco;
      alvoBraco.innerHTML = desenhoBraco;
    }
    aplicar(pose, ossos);
    const forca = smearVetor(estado.movimento, s);
    arrastoEl.setAttribute('opacity', forca.toFixed(2));
    if (forca > 0) aplicar(poseVetor(estado.movimento, Math.max(0, s - 1 / 30)), ossosArrasto);
    if (sombraEl) {
      const sm = sombraDe(pose, a.chao);
      sombraEl.setAttribute('cx', sm.cx.toFixed(1));
      sombraEl.setAttribute('cy', sm.cy.toFixed(1));
      sombraEl.setAttribute('rx', sm.rx.toFixed(1));
      sombraEl.setAttribute('ry', sm.ry.toFixed(1));
      sombraEl.setAttribute('opacity', sm.opacidade.toFixed(2));
    }
    const bocas = ['A', 'E', 'M', 'O', 'E', 'A', 'X', 'E'];
    const boca = estado.falando ? bocas[Math.floor(s * 11) % bocas.length] : 'X';
    const chaveBoca = `${estado.expressao}|${boca}`;
    const chave = a.cabeca_por[chaveBoca] || a.cabeca_por['neutro|X'];
    if (chave !== cabecaAtual) {
      cabecaAtual = chave;
      alvoCabeca.innerHTML = a.cabecas[chave] || '';
      alvoCabecaArrasto.innerHTML = alvoCabeca.innerHTML;   // o arrasto leva a mesma cabeça
      olhosHtml = '';                    // a cabeça nova vem sem as pupilas deslocadas
      piscarHtml = null;
      bocaHtml = '';
    }
    // piscando, o olho fechado é pintado por cima da arte e a pupila sai de cena
    const piscando = ((agora - inicio) / 1000 + deslocaPisca) % 3.7 < 0.13;
    const olhar = rostoDe(pose, regrasRosto).olhar;
    const html = piscando ? '' : olhosArte((a.olhos || {})[chave], olhar, regrasRosto);
    const fechado = piscando ? ((a.piscar || {})[chave] || '') : '';
    if (html !== olhosHtml || fechado !== piscarHtml) {
      olhosHtml = html;
      piscarHtml = fechado;
      const alvoOlhos = alvoCabeca.querySelector('[data-olhos-arte]');
      if (alvoOlhos) alvoOlhos.innerHTML = html;
      const alvoPiscar = alvoCabeca.querySelector('[data-piscar]');
      if (alvoPiscar) alvoPiscar.innerHTML = fechado;
      alvoCabecaArrasto.innerHTML = alvoCabeca.innerHTML;
    }
    const desenhoBoca = estado.falando ? a.bocas?.[chaveBoca] || '' : '';
    if (desenhoBoca !== bocaHtml) {
      bocaHtml = desenhoBoca;
      const alvoBoca = alvoCabeca.querySelector('[data-boca-arte]');
      if (alvoBoca) alvoBoca.innerHTML = desenhoBoca;
      alvoCabecaArrasto.innerHTML = alvoCabeca.innerHTML;
    }
    requestAnimationFrame(quadro);
  };
  requestAnimationFrame(quadro);
  return () => { rodando = false; };
}

const EXPRESSOES = ['neutro', 'feliz', 'panico', 'surpresa', 'bravo', 'triste'];

async function abrirVetor(nome) {
  clearInterval(GAVETA.relogio);
  Object.assign(GAVETA, { tipo: 'vetor', id: nome });
  abrirGaveta(`${topoGaveta(esc(nome), '<span class="tag roxa">vetor</span><span class="dica">peças no esqueleto comum · animação por quadros-chave</span>')}
    <div class="gaveta-corpo"><p class="carregando">Montando o esqueleto…</p></div>`);
  let info;
  try { info = await carregarVetor(nome); } catch (e) { $('#gaveta .gaveta-corpo').innerHTML = alerta('erro', 'alerta', esc(e.message)); return; }
  const movimentos = Object.keys(VETOR.catalogo.movimentos).sort();
  const estado = { movimento: 'fala', expressao: 'feliz', falando: true };
  $('#gaveta .gaveta-corpo').innerHTML = `
    <div class="grade grade-perfil">
      <div class="cartao" style="padding:0;aspect-ratio:1;background:linear-gradient(180deg,var(--azul-suave),var(--superficie-2))" id="vetor-palco"></div>
      <section class="cartao">
        <h2 style="margin-bottom:12px">Testar movimentos</h2>
        <div class="campo"><label for="vt-mov">Movimento</label><select id="vt-mov">${movimentos.map((m) => `<option${m === estado.movimento ? ' selected' : ''}>${m}</option>`).join('')}</select></div>
        <div class="campo"><label for="vt-exp">Expressão</label><select id="vt-exp">${EXPRESSOES.map((x) => `<option${x === estado.expressao ? ' selected' : ''}>${x}</option>`).join('')}</select></div>
        <div style="margin-bottom:14px">${interruptor('vt-fala', 'Falando (boca mexendo)', true)}</div>
        <dl class="info-linhas"><dt>Origem</dt><dd>${esc(info.arte ? 'arte original do canal, vetorizada por partes' : info.origem === 'vetorizado' ? 'vetorizado de imagem' : 'desenhado por código')}</dd>
          <dt>Esqueleto</dt><dd>${esc(info.esqueleto)}</dd><dt>Movimentos</dt><dd>${movimentos.length} (os mesmos para todo personagem)</dd></dl>
        <p class="dica" style="margin:12px 0 0">É a mesma animação que vai para o vídeo: o roteiro (acao_visual) e o diretor de cena escolhem o movimento de cada fala.</p>
      </section>
    </div>`;
  const parar = (info.arte ? tocadorArte : tocadorVetor)($('#vetor-palco'), info, estado);
  $('#vt-mov').onchange = (e) => {
    estado.movimento = e.target.value;
    estado.inicioMovimento = performance.now();
  };
  $('#vt-exp').onchange = (e) => { estado.expressao = e.target.value; };
  $('#vt-fala').onchange = (e) => { estado.falando = e.target.checked; };
  GAVETA.relogio = null;
  const fechar = $('#gaveta [data-acao="fechar-gaveta"]');
  if (fechar) fechar.addEventListener('click', parar, { once: true });
}
ACOES['abrir-vetor'] = (b) => abrirVetor(b.dataset.nome);

// =========================================================================
// Tela: Banco de imagens
// =========================================================================

const BANCO = { tipo: '', categoria: '', personagem: '', busca: '', dados: null };

async function telaBanco() {
  BANCO.dados = await api('/banco-imagens');
  const { resumo, itens } = BANCO.dados;
  const personagensLista = [...new Set(itens.map((i) => i.personagem).filter(Boolean))].sort();
  tela.innerHTML = `
    <header class="cabeca">
      <div><h1>Banco de imagens</h1><p>Tudo o que o estúdio já desenhou. <b>Vetor</b> é desenho por código, animável e sem custo; <b>imagem</b> é gerada por IA (ComfyUI ou Gemini).</p></div>
      <div class="acoes"><button class="btn" data-acao="vetorizar-arte">${ic('varinha', 'p')}Vetorizar a arte</button>
        <button class="btn" data-acao="recarregar">${ic('girar', 'p')}Atualizar</button></div>
    </header>
    <section class="grade grade-4">
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('arquivo')}Itens</span><span class="kpi-valor">${resumo.total}</span></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('varinha')}Vetor</span><span class="kpi-valor">${resumo.vetor}</span><span class="kpi-nota">animável, custo zero</span></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('imagem')}Imagem</span><span class="kpi-valor">${resumo.imagem}</span><span class="kpi-nota">gerada por IA</span></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('pessoas')}Personagens</span><span class="kpi-valor">${personagensLista.length}</span></div>
    </section>
    <div class="acoes secao" style="justify-content:space-between;margin-bottom:16px">
      ${segmentos('banco-tipo', [['', 'Tudo', resumo.total], ['vetor', 'Vetor', resumo.vetor], ['imagem', 'Imagem', resumo.imagem]], BANCO.tipo)}
      <div class="acoes">
        <select id="banco-cat" style="width:auto"><option value="">Todas as categorias</option>${Object.entries(resumo.categorias).map(([c, n]) => `<option value="${esc(c)}"${c === BANCO.categoria ? ' selected' : ''}>${esc(c)} (${n})</option>`).join('')}</select>
        <select id="banco-pers" style="width:auto"><option value="">Todos os personagens</option>${personagensLista.map((p) => `<option${p === BANCO.personagem ? ' selected' : ''}>${esc(p)}</option>`).join('')}</select>
        <div class="busca" style="width:220px">${ic('busca')}<input type="search" id="banco-busca" placeholder="Buscar" value="${esc(BANCO.busca)}"></div>
      </div>
    </div>
    <div id="banco-grade"></div>`;
  const desenhar = () => {
    const t = BANCO.busca.toLowerCase();
    const lista = itens.filter((i) => (!BANCO.tipo || i.tipo === BANCO.tipo) && (!BANCO.categoria || i.categoria === BANCO.categoria)
      && (!BANCO.personagem || i.personagem === BANCO.personagem)
      && (!t || `${i.nome} ${i.personagem || ''} ${i.episodio || ''}`.toLowerCase().includes(t)));
    $('#banco-grade').innerHTML = lista.length ? `<div class="mosaico">${lista.slice(0, 400).map((i) => `
      <button class="peca-cartao" data-acao="${i.tipo === 'vetor' && i.animacao ? 'abrir-vetor' : 'abrir-banco'}" data-nome="${esc(i.personagem || i.nome)}" data-id="${esc(i.id)}">
        <div class="peca-imagem" style="background:var(--superficie-2)"><img src="${esc(i.url)}" alt="" loading="lazy" style="object-fit:contain">
          <span class="selos"><span class="tag ${i.tipo === 'vetor' ? 'roxa' : 'azul'}">${i.tipo === 'vetor' ? 'vetor' : 'imagem'}</span>
          ${i.em_uso ? '<span class="tag verde">em uso</span>' : ''}${i.aprovado === false ? '<span class="tag vermelha">reprovado</span>' : ''}</span></div>
        <div class="peca-corpo"><strong>${esc(i.personagem && i.categoria !== 'personagem vetorial' ? `${i.personagem} · ${i.nome}` : i.nome)}</strong>
          <span class="dica">${esc(i.categoria)} · ${esc(i.origem)}${i.licenca ? ` · ${esc(i.licenca.split('·')[0].trim())}` : ''}${i.episodio ? ` · ${esc(i.episodio)}` : ''}</span></div>
      </button>`).join('')}</div>${lista.length > 400 ? `<p class="dica">Mostrando 400 de ${lista.length}. Use os filtros.</p>` : ''}`
      : vazio('imagem', 'Nada com esse filtro');
  };
  ligarSegmentos(tela, 'banco-tipo', (v) => { BANCO.tipo = v; desenhar(); });
  $('#banco-cat').onchange = (e) => { BANCO.categoria = e.target.value; desenhar(); };
  $('#banco-pers').onchange = (e) => { BANCO.personagem = e.target.value; desenhar(); };
  $('#banco-busca').oninput = (e) => { BANCO.busca = e.target.value; desenhar(); };
  desenhar();
}
ACOES['abrir-banco'] = (b) => {
  const i = BANCO.dados?.itens.find((x) => x.id === b.dataset.id);
  if (!i) return;
  Object.assign(GAVETA, { tipo: 'banco', id: i.id });
  abrirGaveta(`${topoGaveta(esc(i.nome), `<span class="tag ${i.tipo === 'vetor' ? 'roxa' : 'azul'}">${i.tipo}</span><span class="dica">${esc(i.categoria)}</span>`)}
    <div class="gaveta-corpo"><div class="grade grade-perfil">
      <a href="${esc(i.url)}" target="_blank" rel="noopener" class="cartao" style="padding:8px;background:var(--superficie-2)"><img src="${esc(i.url)}" alt="${esc(i.nome)}" style="width:100%;object-fit:contain"></a>
      <section class="cartao"><dl class="info-linhas">
        <dt>Tipo</dt><dd>${i.tipo === 'vetor' ? 'vetor (código)' : 'imagem (IA)'}</dd>
        <dt>Categoria</dt><dd>${esc(i.categoria)}</dd>
        <dt>Personagem</dt><dd>${esc(i.personagem || '—')}</dd>
        <dt>Episódio</dt><dd>${esc(i.episodio || '—')}</dd>
        <dt>Origem</dt><dd>${esc(i.origem)}${i.modelo ? ` · ${esc(i.modelo)}` : ''}</dd>
        <dt>Licença</dt><dd>${esc(i.licenca || '—')}</dd>
        <dt>Tamanho</dt><dd>${i.mb} MB</dd>
        <dt>Alterado</dt><dd>${i.alterado ? relativo(i.alterado) : '—'}</dd>
        ${i.expressao ? `<dt>Expressão</dt><dd>${esc(i.expressao)} (a usada para essa expressão)</dd>` : ''}
        <dt>Arquivo</dt><dd><code>${esc(i.id)}</code></dd></dl>
        ${i.peca === 'cabeca' ? `<div class="acoes" style="margin-top:14px">
          <button class="btn" data-acao="cabeca-nao-usar" data-slug="${esc(i.slug)}" data-arquivo="${esc(i.nome)}">Não usar esta cabeça</button>
          <span class="dica">Sai da biblioteca sem apagar (vai para <code>nao-usadas</code>). Use quando sobrar mão ou objeto no rosto.</span></div>` : ''}</section>
    </div></div>`);
};
ACOES['cabeca-nao-usar'] = async (b) => {
  if (await ocupado(b, () => api(`/vetor/arte/${encodeURIComponent(b.dataset.slug)}/cabecas/${encodeURIComponent(b.dataset.arquivo)}/nao-usar`, { metodo: 'POST' }))) {
    avisar('Cabeça fora da biblioteca. O arquivo continua guardado.', 'bom'); fecharGaveta(); telaBanco();
  }
};
ACOES['vetorizar-arte'] = async () => {
  const { personagens } = await api('/vetor/arte');
  Object.assign(GAVETA, { tipo: 'vetorizar-arte', id: 'arte' });
  abrirGaveta(`${topoGaveta('Vetorizar a arte do canal', '<span class="dica">por partes: cabeças, braço + manga, roupa + pernas</span>')}
    <div class="gaveta-corpo">
      <p class="dica" style="margin-bottom:14px">Separa a cabeça de cada desenho do personagem e vetoriza no traço original. Cada expressão vira uma peça que gira no pescoço. Desenhos com mão no rosto ou outra pose são deixados de fora sozinhos; o que escapar, tire em <b>Não usar</b>.</p>
      <div class="lista">${personagens.map((p) => `<div class="lista-item">
        <div class="corpo"><strong>${esc(p.slug)}</strong>
          <span class="dica">${plural(p.artes, 'desenho', 'desenhos')} · ${p.cabecas ? `${plural(p.cabecas, 'cabeça vetorial', 'cabeças vetoriais')} · ${p.descartadas} fora` : 'ainda não vetorizado'}${Object.keys(p.expressoes || {}).length ? ` · ${esc(Object.keys(p.expressoes).join(', '))}` : ''}${p.bracos ? ' · braço + manga ✓' : ''}${p.roupa ? ' · roupa ✓' : ''}${p.pernas ? ' · pernas ✓' : ''}</span></div>
        <button class="btn p" data-acao="vetorizar-cabecas" data-slug="${esc(p.slug)}">${p.cabecas ? 'Refazer cabeças' : 'Cabeças'}</button>
        <button class="btn p" data-acao="vetorizar-bracos" data-slug="${esc(p.slug)}">${p.bracos ? 'Refazer braços' : 'Braços'}</button>
        <button class="btn p" data-acao="vetorizar-roupa" data-slug="${esc(p.slug)}">${p.roupa ? 'Refazer roupa' : 'Roupa'}</button>
        ${p.neutro ? `<button class="btn" data-acao="marcar-axilas" data-slug="${esc(p.slug)}" data-neutro="${esc(p.neutro)}" title="Para manga colada no corpo, sem vão">${p.axilas_marcadas ? 'Remarcar axilas' : 'Marcar axilas'}</button>` : ''}</div>`).join('')}</div>
    </div>`);
};
const AXILAS = { slug: '', marcas: {} };
ACOES['marcar-axilas'] = (b) => {
  Object.assign(AXILAS, { slug: b.dataset.slug, marcas: {} });
  Object.assign(GAVETA, { tipo: 'marcar-axilas', id: b.dataset.slug });
  abrirGaveta(`${topoGaveta(`Marcar as axilas · ${esc(b.dataset.slug)}`, '<span class="dica">um clique de cada lado</span>')}
    <div class="gaveta-corpo">
      <p class="dica" style="margin-bottom:10px">Para quem tem a manga colada no corpo, sem vão (moletom). Clique onde a manga encontra o corpo, dos dois lados: no começo da linha preta entre a manga e a roupa. O estúdio desce por essa linha e separa o braço + manga, a roupa e as pernas.</p>
      <div id="axilas-quadro" style="position:relative;max-width:520px;margin:0 auto 14px;cursor:crosshair">
        <img id="axilas-img" alt="desenho neutro" data-acao="axila-clique" style="width:100%;display:block;background:#fff;border-radius:8px"
          src="/api/arquivo/personagens/${encodeURIComponent(b.dataset.slug)}/${encodeURIComponent(b.dataset.neutro)}">
      </div>
      <div class="acoes">
        <button class="btn p" id="axilas-salvar" data-acao="salvar-axilas" disabled>Salvar e separar</button>
        <button class="btn" data-acao="vetorizar-arte">Voltar</button>
        <span class="dica" id="axilas-estado">falta: esquerda e direita</span>
      </div>
    </div>`);
};
ACOES['axila-clique'] = (img, e) => {
  const r = img.getBoundingClientRect();
  const x = Math.round(((e.clientX - r.left) / r.width) * img.naturalWidth);
  const y = Math.round(((e.clientY - r.top) / r.height) * img.naturalHeight);
  AXILAS.marcas[x < img.naturalWidth / 2 ? 'e' : 'd'] = [x, y];
  const quadro = $('#axilas-quadro');
  quadro.querySelectorAll('.marca-axila').forEach((m) => m.remove());
  for (const [lado, [mx, my]] of Object.entries(AXILAS.marcas)) {
    const m = document.createElement('span');
    m.className = 'marca-axila';
    m.title = lado === 'e' ? 'axila esquerda' : 'axila direita';
    m.style.cssText = `position:absolute;left:${(mx / img.naturalWidth) * 100}%;top:${(my / img.naturalHeight) * 100}%;width:14px;height:14px;margin:-7px 0 0 -7px;border-radius:50%;background:#e8402a;border:2px solid #fff;box-shadow:0 0 0 1px #000;pointer-events:none`;
    quadro.appendChild(m);
  }
  const faltam = ['e', 'd'].filter((l) => !AXILAS.marcas[l]).map((l) => (l === 'e' ? 'esquerda' : 'direita'));
  $('#axilas-estado').textContent = faltam.length ? `falta: ${faltam.join(' e ')}` : 'pronto: pode salvar (clique de novo para corrigir)';
  $('#axilas-salvar').disabled = faltam.length > 0;
};
ACOES['salvar-axilas'] = async (b) => {
  const r = await ocupado(b, () => api(`/vetor/arte/${encodeURIComponent(AXILAS.slug)}/axilas`, { metodo: 'POST', corpo: AXILAS.marcas }), 'separando…');
  if (r) {
    avisar(`${r.slug}: braço + manga, roupa${r.pernas ? ' e pernas' : ''} separados pelas axilas marcadas.`, 'bom');
    ACOES['vetorizar-arte'](); if (GLOBAL.rota === 'banco') telaBanco();
  }
};
ACOES['vetorizar-bracos'] = async (b) => {
  const r = await ocupado(b, () => api(`/vetor/arte/${encodeURIComponent(b.dataset.slug)}/bracos`, { metodo: 'POST' }));
  if (r) {
    const sem = Object.values(r.lados).some((l) => l.sem_manga);
    avisar(`${b.dataset.slug}: braço + manga dos dois lados${sem ? ' (sem manga: braço de pele)' : ''}.`, 'bom');
    ACOES['vetorizar-arte'](); if (GLOBAL.rota === 'banco') telaBanco();
  }
};
ACOES['vetorizar-roupa'] = async (b) => {
  const r = await ocupado(b, () => api(`/vetor/arte/${encodeURIComponent(b.dataset.slug)}/roupa`, { metodo: 'POST' }));
  if (r) {
    avisar(`${b.dataset.slug}: roupa completa, sem as mangas${r.pernas ? ', e as duas pernas soltas' : ' (pernas juntas: ficam na roupa)'}.`, 'bom');
    ACOES['vetorizar-arte'](); if (GLOBAL.rota === 'banco') telaBanco();
  }
};
ACOES['vetorizar-cabecas'] = async (b) => {
  avisar(`Vetorizando ${b.dataset.slug}… leva de 10 s a 1 min.`);
  const r = await ocupado(b, () => api(`/vetor/arte/${encodeURIComponent(b.dataset.slug)}/cabecas`, { metodo: 'POST' }));
  if (r) {
    avisar(`${b.dataset.slug}: ${plural(r.cabecas, 'cabeça vetorizada', 'cabeças vetorizadas')}, ${Object.keys(r.descartadas).length} fora.`, 'bom');
    ACOES['vetorizar-arte'](); if (GLOBAL.rota === 'banco') telaBanco();
  }
};

// =========================================================================
// Painel v2 (/v2): menu agrupado e a tela Hoje com desempenho e desenvolvimento.
// O painel antigo continua em "/". As outras telas do v2 ainda são as mesmas.
// =========================================================================
const num = (n) => (n == null ? '–' : n >= 1000 ? `${(n / 1000).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} mil` : String(n));
const pct = (n) => (n == null ? '–' : `${Math.round(n <= 1 ? n * 100 : n)}%`);
function somaPeriodo(videos, campo, de, ate) {
  const vs = videos.filter((v) => { const t = Date.parse(v.publicado_em || ''); return t >= de && t < ate; });
  const vals = vs.map((v) => v[campo]).filter((x) => x != null);
  return vals.length ? vals.reduce((a, b) => a + b, 0) : null;
}
function mediaPeriodo(videos, campo, de, ate) {
  const vs = videos.filter((v) => { const t = Date.parse(v.publicado_em || ''); return t >= de && t < ate; });
  const vals = vs.map((v) => v[campo]).filter((x) => x != null);
  return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
}
function variacao(agora, antes, pontos = false) {
  if (agora == null || antes == null || (!pontos && !antes)) return '<em class="v2-var">sem comparação ainda</em>';
  const d = pontos ? Math.round(((agora <= 1 ? agora * 100 : agora) - (antes <= 1 ? antes * 100 : antes))) : Math.round(((agora - antes) / antes) * 100);
  return `<em class="v2-var ${d >= 0 ? 'sobe' : 'desce'}">${d >= 0 ? '▲' : '▼'} ${Math.abs(d)}${pontos ? ' pts' : '%'} vs 7 dias antes</em>`;
}
function etapaDoEpisodio(e, produzindo) {
  if (e.youtube_id) return 'publicado';
  if (produzindo.has(e.id)) return 'video';
  if (e.status === 'pronto') return 'aprovacao';
  if (e.decisao_ia === 'ideia descartada') return 'descartada';
  if (e.mesa_ao_vivo || e.nota_ia != null) return 'roteiro';
  return 'ideia';
}
const ETAPAS_V2 = [['ideia', '1', 'Ideias'], ['roteiro', '2', 'Roteiro e mesa'], ['video', '3', 'Vídeo no PC'], ['aprovacao', '4', 'Sua aprovação'], ['publicado', '5', 'Publicados']];

async function telaHojeV2() {
  const [d, an, eps, tr] = await Promise.all([api('/painel'), api('/analises').catch(() => ({ videos: [] })),
    api(`/episodios?modelo=${MODELO}`).catch(() => []), api('/trabalhos').catch(() => ({ trabalhos: [] }))]);
  const hora = new Date().getHours();
  const saudacao = hora < 12 ? 'Bom dia' : hora < 18 ? 'Boa tarde' : 'Boa noite';
  const agora = Date.now(), dia = 864e5, semana = agora - 7 * dia, antes = agora - 14 * dia;
  const videos = an.videos || [];
  const notaDe = Object.fromEntries(eps.map((e) => [e.id, e.nota_ia]));
  const trabalhos = tr.trabalhos || [];
  const produzindo = new Set(trabalhos.filter((t) => t.tipo === 'producao' && (t.estado === 'rodando' || t.estado === 'na_fila')).map((t) => t.episodio_id));
  const etapa = Object.fromEntries(eps.map((e) => [e.id, etapaDoEpisodio(e, produzindo)]));
  const conta = (k) => eps.filter((e) => etapa[e.id] === k).length;
  const comNota = eps.filter((e) => e.nota_ia != null);
  const notaMedia = comNota.length ? (comNota.reduce((a, e) => a + e.nota_ia, 0) / comNota.length) : null;
  const minimo = 8;

  const kpi = (nome, valor, extra) => `<div class="v2-kpi"><span>${nome}</span><b>${valor}</b>${extra}</div>`;
  const v7 = somaPeriodo(videos, 'views', semana, agora), v14 = somaPeriodo(videos, 'views', antes, semana);
  const i7 = somaPeriodo(videos, 'inscritos', semana, agora), i14 = somaPeriodo(videos, 'inscritos', antes, semana);
  const r7 = mediaPeriodo(videos, 'continuaram_pct', semana, agora), r14 = mediaPeriodo(videos, 'continuaram_pct', antes, semana);
  const c7 = somaPeriodo(videos, 'comentarios', semana, agora), c14 = somaPeriodo(videos, 'comentarios', antes, semana);

  const pendentes = eps.filter((e) => etapa[e.id] === 'aprovacao');
  const proximos = new Set((d.proximos || []).map((p) => (p.publicar_em || '').slice(0, 10)));
  const dias = Array.from({ length: 7 }, (_, k) => { const dt = new Date(agora + k * dia); return { iso: dt.toISOString().slice(0, 10), nome: dt.toLocaleDateString('pt-BR', { weekday: 'short' }).replace('.', '') }; });
  const recentes = [...videos].sort((a, b) => Date.parse(b.publicado_em || 0) - Date.parse(a.publicado_em || 0)).slice(0, 6);
  const ativos = trabalhos.filter((t) => t.estado === 'rodando' || t.estado === 'na_fila').slice(0, 4);
  const falhas = trabalhos.filter((t) => t.estado === 'erro' && Date.parse(t.criado_em || t.inicio || 0) >= semana).length;

  tela.innerHTML = `
    <header class="cabeca">
      <div><h1>${saudacao}!</h1><p>${esc(d.canal.nome)} · últimos 7 dias · ${plural(conta('aprovacao'), 'vídeo esperando você', 'vídeos esperando você')}</p></div>
      <div class="acoes"><a class="btn" href="/">Painel antigo</a><a class="btn primario" href="#/ideias">${ic('mais')}Ideia nova</a></div>
    </header>
    <div class="v2-kpis">
      ${kpi('Visualizações', num(v7), variacao(v7, v14))}
      ${kpi('Inscritos ganhos', i7 == null ? '–' : `+${num(i7)}`, variacao(i7, i14))}
      ${kpi('Retenção média', pct(r7), variacao(r7, r14, true))}
      ${kpi('Comentários', num(c7), variacao(c7, c14))}
      ${kpi('Nota média da mesa', notaMedia == null ? '–' : notaMedia.toFixed(1).replace('.', ','), `<em class="v2-var">mínimo ${minimo}</em>`)}
      ${kpi('Agendados na fila', `${d.fila.agendados} de ${d.fila.minimo}`, `<em class="v2-var ${d.fila.agendados >= d.fila.minimo ? 'sobe' : 'desce'}">${d.fila.agendados >= d.fila.minimo ? 'fila cheia' : `faltam ${d.fila.minimo - d.fila.agendados} dias`}</em>`)}
    </div>
    <div class="v2-grade">
      <div class="v2-col">
        <section class="cartao v2-voce"><div class="cartao-topo"><h2>Precisa de você</h2><span class="tag amarela">${pendentes.length}</span></div>
          ${pendentes.length ? pendentes.slice(0, 4).map((e) => `<div class="v2-pend"><div><b>${esc(e.titulo || e.tema)}</b>
            <span class="dica">pronto${e.nota_ia != null ? ` · mesa ${String(e.nota_ia).replace('.', ',')}` : ''}</span></div>
            <button class="btn p primario" data-acao="abrir-episodio" data-id="${e.id}" data-aba="publicar">Ver e publicar</button></div>`).join('')
    : '<p class="dica">Nada esperando você agora.</p>'}
        </section>
        <section class="cartao"><div class="cartao-topo"><h2>Fila de postagem</h2><a class="btn p fantasma" href="#/agenda">Agenda</a></div>
          <div class="v2-fila">${dias.map((x) => `<span class="${proximos.has(x.iso) ? 'ok' : 'vazio'}" title="${x.iso}">${esc(x.nome)}</span>`).join('')}</div>
          <p class="dica" style="margin:8px 0 0">Verde tem vídeo agendado; vermelho, ainda não.</p></section>
        <section class="cartao"><div class="cartao-topo"><h2>Saúde</h2><a class="btn p fantasma" href="#/ajustes">Ajustes</a></div>
          <div class="acoes" style="justify-content:flex-start">${etiquetaPC(false)}
            <span class="tag">roteiro: ${esc(d.provedores.roteiro)}</span><span class="tag">voz: ${esc(d.provedores.voz)}</span><span class="tag">desenho: ${esc(d.provedores.imagem)}</span></div></section>
      </div>
      <section class="cartao v2-desempenho"><div class="cartao-topo"><h2>Desempenho dos vídeos</h2><a class="btn p fantasma" href="#/analises">Análises</a></div>
        ${recentes.length ? `<div class="v2-tabela"><table><thead><tr><th>Vídeo</th><th class="n">Views</th><th>Retenção</th><th class="n">Coment.</th><th class="n">Mesa</th></tr></thead><tbody>
          ${recentes.map((v) => { const r = v.continuaram_pct == null ? null : (v.continuaram_pct <= 1 ? v.continuaram_pct * 100 : v.continuaram_pct); const n = notaDe[v.episodio_id];
    return `<tr><td class="v2-tit"><button class="link" data-acao="abrir-episodio" data-id="${v.episodio_id}">${esc(v.titulo)}</button></td><td class="n">${num(v.views)}</td>
            <td>${r == null ? '–' : `<span class="v2-ret"><i style="width:${Math.min(100, r)}%"></i></span> ${Math.round(r)}%`}</td><td class="n">${num(v.comentarios)}</td>
            <td class="n">${n == null ? '–' : String(n).replace('.', ',')}</td></tr>`; }).join('')}</tbody></table></div>
          <p class="dica" style="margin:10px 0 0">A coluna Mesa põe a nota das IAs ao lado do resultado real.</p>`
    : vazio('pulso', 'Nenhum vídeo medido ainda', 'Quando houver vídeos publicados, as views, a retenção e os comentários aparecem aqui ao lado da nota da mesa.', '<a class="btn p" href="#/analises">Ir para Análises</a>')}
      </section>
      <div class="v2-col">
        <section class="cartao"><div class="cartao-topo"><h2>Esteira de produção</h2><span class="dica">agora</span></div>
          <div class="v2-esteira">${ETAPAS_V2.map(([k, n, nome]) => `<div class="v2-et ${k === 'aprovacao' ? 'voce' : ''}"><span class="k">${n}</span><span>${nome}</span><b>${conta(k)}</b></div>`).join('')}</div>
          ${ativos.length ? `<div class="v2-agora">${ativos.map((t) => `<div><span class="tag ${t.estado === 'rodando' ? 'verde' : ''}">${t.estado === 'rodando' ? 'rodando' : 'na fila'}</span>
            <span class="v2-ep">${esc(t.titulo || t.tipo)}</span>${t.progresso != null ? `<span class="dica">${Math.round(t.progresso * 100)}%</span>` : ''}</div>`).join('')}</div>` : '<p class="dica" style="margin:10px 0 0">Nada rodando agora.</p>'}
        </section>
        <section class="cartao"><div class="cartao-topo"><h2>Desenvolvimento</h2></div>
          <div class="v2-qual">
            <div><b>${comNota.length ? `${Math.round((comNota.filter((e) => e.nota_ia >= minimo).length / comNota.length) * 100)}%` : '–'}</b>roteiros com nota ${minimo}+</div>
            <div><b>${conta('descartada')}</b>ideias descartadas pela mesa</div>
            <div><b>${conta('roteiro')}</b>roteiros prontos para produzir</div>
            <div><b>${falhas}</b>produções com erro (7 dias)</div>
          </div></section>
      </div>
    </div>`;
}
// Lições do X: técnicas de engajamento lidas de criadores (xAI), testadas no nosso estilo
const ESTADO_LICAO = { nova: ['nova', ''], testando: ['testando', 'amarela'], aprovada: ['aprovada', 'verde'], descartada: ['descartada', ''] };
async function desenharLicoesX() {
  const caixa = document.getElementById('licoes-x');
  if (!caixa) return;
  const d = await api('/radar/licoes-x').catch(() => null);
  if (!d) { caixa.innerHTML = '<p class="dica">Não consegui ler as lições do X.</p>'; return; }
  const rodando = d.coleta.estado === 'rodando';
  const visiveis = d.licoes.filter((l) => l.estado !== 'descartada');
  caixa.innerHTML = `
    <div class="cartao-topo"><div><h2>Lições do X</h2>
      <p>Posts de quem ensina engajamento. O estúdio tira a técnica e testa no nosso desenho; nunca copia o post. Até ${d.max_teste} em teste por vez.</p></div></div>
    ${d.coleta.estado === 'falhou' ? alerta('erro', 'alerta', esc(d.coleta.erro)) : ''}
    <div class="grade grade-lado" style="margin-bottom:12px">
      <div><label class="dica" for="x-perfis">Perfis que ensinam (até 20)</label>
        <div class="linha-campos"><input id="x-perfis" value="${esc(d.perfis.map((p) => '@' + p).join(', '))}" placeholder="@perfil, @outro ou link do x.com"></div>
        <div class="acoes" style="justify-content:flex-start;margin-top:8px">
          <button class="btn p" data-acao="x-perfis">Salvar</button>
          <button class="btn p primario" data-acao="x-coletar" data-modo="perfis" ${rodando ? 'disabled' : ''}>${ic('radar', 'p')}Ler estes perfis</button></div>
        <p class="dica" style="margin:6px 0 0">Grátis: os posts vêm da FxTwitter (serviço aberto, não é do X) e a IA do estúdio tira as técnicas.</p></div>
      <div><label class="dica" for="x-termos">Pesquisa ampla no X (um assunto por linha)</label>
        <textarea id="x-termos" rows="3">${esc((d.termos || []).join('\n'))}</textarea>
        <div class="acoes" style="justify-content:flex-start;margin-top:8px">
          <button class="btn p" data-acao="x-termos">Salvar</button>
          <button class="btn p primario" data-acao="x-coletar" data-modo="ampla" ${rodando || !d.tem_chave ? 'disabled' : ''}>${ic('busca', 'p')}Pesquisar no X</button></div>
        <p class="dica" style="margin:6px 0 0">${d.tem_chave ? 'Pela xAI: cerca de US$ 5 por mil posts lidos.' : 'Precisa da chave da xAI em <a href="#/ajustes">Ajustes › Chaves</a>: não existe busca grátis no X.'}</p></div>
    </div>
    ${rodando ? `<p class="dica"><span class="girando">${ic('girar', 'p')}</span> lendo o X…</p>` : ''}
    <div class="lista">${visiveis.map((l) => `<div class="lista-item" style="align-items:flex-start">
      <div class="corpo"><strong>${esc(l.tecnica)} <span class="tag ${ESTADO_LICAO[l.estado]?.[1] || ''}">${esc(ESTADO_LICAO[l.estado]?.[0] || l.estado)}</span></strong>
        <span class="dica" style="white-space:normal">${esc(l.como_no_nosso_estilo || l.por_que)}</span>
        <span class="dica">${l.origem === 'ampla' ? 'pesquisa ampla · ' : ''}${l.perfil ? '@' + esc(l.perfil) : ''}${l.link ? ` · <a href="${esc(l.link)}" target="_blank" rel="noopener">post</a>` : ''}</span></div>
      <div class="acoes">${l.estado !== 'testando' ? `<button class="btn p" data-acao="x-estado" data-id="${esc(l.id)}" data-estado="testando">Testar</button>` : ''}
        ${l.estado !== 'aprovada' ? `<button class="btn p" data-acao="x-estado" data-id="${esc(l.id)}" data-estado="aprovada">Aprovar</button>` : ''}
        <button class="btn-icone" data-acao="x-estado" data-id="${esc(l.id)}" data-estado="descartada" aria-label="Descartar">${ic('lixo')}</button></div></div>`).join('')
      || '<p class="dica">Nenhuma lição ainda. Clique em “Ler o X agora”.</p>'}</div>`;
  if (rodando) setTimeout(desenharLicoesX, 4000);
}
ACOES['x-perfis'] = async (b) => {
  const perfis = $('#x-perfis').value.split(/[\s,;]+/).filter(Boolean);
  await ocupado(b, () => api('/radar/licoes-x/perfis', { metodo: 'PUT', corpo: { perfis } }));
  avisar('Perfis salvos.', 'bom'); desenharLicoesX();
};
ACOES['x-termos'] = async (b) => {
  const termos = $('#x-termos').value.split('\n').map((t) => t.trim()).filter(Boolean);
  await ocupado(b, () => api('/radar/licoes-x/perfis', { metodo: 'PUT', corpo: { termos } }));
  avisar('Assuntos salvos.', 'bom'); desenharLicoesX();
};
ACOES['x-coletar'] = async (b) => {
  await ocupado(b, () => api(`/radar/licoes-x/coletar?modo=${b.dataset.modo || 'perfis'}`, { metodo: 'POST' }), 'começando…');
  avisar('Lendo os posts do X (1 a 2 min).'); desenharLicoesX();
};
ACOES['x-estado'] = async (b) => {
  await ocupado(b, () => api(`/radar/licoes-x/${encodeURIComponent(b.dataset.id)}`, { metodo: 'POST', corpo: { estado: b.dataset.estado } }));
  desenharLicoesX();
};

// =========================================================================
// Laboratório do motor de desenho (pena): roda uma cena até ficha, folha,
// teste de 10 s ou prévia, para olhar e corrigir antes de produzir.
// =========================================================================
const LAB = { lid: null, tid: null };
const ETAPAS_LAB = [['ficha', 'Ficha'], ['folha', 'Folha'], ['teste', 'Teste 10 s'], ['previa', 'Prévia']];
const botoesLab = (extra) => `<div class="acoes lab-botoes">${ETAPAS_LAB.map(([e, n]) =>
  `<button class="btn p${e === 'folha' ? ' primario' : ''}" data-acao="lab-render" data-etapa="${e}" ${extra}>${n}</button>`).join('')}</div>`;

async function telaLaboratorio() {
  const { exemplos } = await api('/laboratorio/exemplos');
  tela.innerHTML = `
    <header class="cabeca">
      <div><h1>Laboratório</h1><p>O motor de desenho por código. Rode uma cena até a ficha do elenco, a folha de quadros, um teste de 10 s ou a prévia inteira. O vídeo final sai pela produção, não daqui.</p></div>
    </header>
    <section class="secao">
      <p class="sobre">Cenas de exemplo</p>
      <div class="grade grade-2">${exemplos.map((x) => `
        <div class="cartao lab-exemplo">
          <div class="cartao-topo"><div><h2>${esc(x.titulo)}</h2><p>${x.planos} planos · ~${Math.round(x.segundos_estimados)} s</p></div></div>
          ${botoesLab(`data-exemplo="${esc(x.id)}"`)}
        </div>`).join('') || vazio('varinha', 'Nenhuma cena de exemplo')}</div>
    </section>
    <section class="secao cartao">
      <div class="cartao-topo"><div><h2>Colar uma cena</h2><p>O JSON da cena (elenco, paleta e planos). Ela é conferida antes de entrar na fila.</p></div></div>
      <div class="campo"><textarea id="lab-json" rows="10" spellcheck="false" aria-label="JSON da cena" placeholder='{"titulo": "…", "paleta": […], "elenco": […], "planos": […]}'></textarea></div>
      <div class="acoes" style="justify-content:flex-start"><button class="btn p" data-acao="lab-colar">${ic('check', 'p')}Conferir o JSON</button></div>
      ${botoesLab('data-colada="1"')}
    </section>
    <section class="secao" id="lab-resultado" aria-live="polite"></section>`;
  if (LAB.lid) desenharResultadoLab(LAB.lid);
}

function lerCenaColada() {
  const txt = ($('#lab-json')?.value || '').trim();
  if (!txt) throw new Error('Cole o JSON da cena na caixa.');
  try { return JSON.parse(txt); } catch (e) { throw new Error(`O JSON não abre: ${e.message}`); }
}

function listaAvisosLab(avisos) {
  if (!avisos?.length) return `<div class="alerta" style="background:var(--verde-suave)">${ic('check')}<div>Nenhum aviso: ritmo, enquadramento e voz dentro do combinado.</div></div>`;
  return `<div class="alerta">${ic('alerta')}<div><b>${avisos.length} aviso(s)</b><ul class="lab-avisos">${avisos.map((a) =>
    `<li><span class="tag">plano ${a.plano}</span> <code>${esc(a.codigo)}</code> ${esc(a.texto)}</li>`).join('')}</ul></div></div>`;
}

async function desenharResultadoLab(lid) {
  const caixa = $('#lab-resultado');
  if (!caixa) return;
  const r = await api(`/laboratorio/${lid}`);
  const url = (nome) => `/api/laboratorio/${lid}/arquivo/${nome}?v=${Date.now()}`;
  const a = r.arquivos || {};
  caixa.innerHTML = `<div class="cartao">
    <div class="cartao-topo"><div><h2>Resultado</h2><p>Cena ${esc(lid)}</p></div></div>
    ${listaAvisosLab(r.avisos)}
    ${a.teste || a.previa ? `<div class="lab-videos">${['teste', 'previa'].filter((k) => a[k]).map((k) =>
      `<figure><figcaption>${k === 'teste' ? 'Teste 10 s' : 'Prévia'}</figcaption><video controls playsinline preload="metadata" src="${url(a[k])}"></video></figure>`).join('')}</div>` : ''}
    ${['folha', 'ficha'].filter((k) => a[k]).map((k) =>
      `<figure class="lab-img"><figcaption>${k === 'folha' ? 'Folha de quadros' : 'Ficha do elenco'}</figcaption><a href="${url(a[k])}" target="_blank" rel="noopener"><img src="${url(a[k])}" alt="${k === 'folha' ? 'Folha de quadros da cena' : 'Ficha do elenco da cena'}"></a></figure>`).join('')}
  </div>`;
}

ACOES['lab-colar'] = (b) => {
  try {
    const c = lerCenaColada();
    $('#lab-json').value = JSON.stringify(c, null, 1);
    avisar(`JSON ok: ${(c.planos || []).length} plano(s). A validação completa acontece ao rodar.`, 'bom');
  } catch (e) { avisar(e.message, 'erro'); }
};

ACOES['lab-render'] = async (b) => {
  const caixa = $('#lab-resultado');
  const corpo = { etapa: b.dataset.etapa };
  try {
    if (b.dataset.exemplo) corpo.exemplo = b.dataset.exemplo;
    else corpo.cena = lerCenaColada();
  } catch (e) { avisar(e.message, 'erro'); return; }
  await ocupado(b, async () => {
    let r;
    try {
      r = await api('/laboratorio/render', { metodo: 'POST', corpo });
    } catch (e) {
      const erros = e.detalhes?.erros || [];
      caixa.innerHTML = alerta('erro', 'alerta', `<b>${esc(e.message)}</b>${erros.length ? `<ul class="lab-avisos">${erros.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}`);
      return;
    }
    LAB.lid = r.lid; LAB.tid = r.trabalho.id;
    let t = r.trabalho;
    while (['na_fila', 'rodando'].includes(t.estado) && caixa.isConnected) {
      caixa.innerHTML = cartaoTrabalho(t, { comLink: false });
      await new Promise((res) => setTimeout(res, 2000));
      t = await api(`/trabalhos/${t.id}`);
    }
    if (!caixa.isConnected) return;
    if (t.estado !== 'pronto') { caixa.innerHTML = cartaoTrabalho(t, { comLink: false }); return; }
    await desenharResultadoLab(r.lid);
  }, 'na fila…');
};

const ROTAS = {
  '': V2 ? telaHojeV2 : telaInicio, ideias: telaIdeias, episodios: telaEpisodios, agenda: telaAgenda,
  // integração: contas conectadas e o manual do Grok (/grok)
  integracao: async () => (await import(`./integracao.js?v=${Date.now()}`)).telaIntegracao({ api, esc, ic, alerta, vazio, avisar, tela, quando }),
  // portal de análises: módulo à parte, carregado na hora (sem cache velho)
  analises: async () => (await import(`./analises.js?v=${Date.now()}`)).telaAnalises({ api, esc, ic, alerta, vazio, avisar, tela, quando, modelo: MODELO, modelos: MODELOS.lista }),
  melhorias: telaMelhorias, galeria: telaGaleria, banco: telaBanco, elenco: telaElenco, som: telaSom, monitor: telaMonitor, ajustes: telaAjustes,
  laboratorio: telaLaboratorio,
};

async function navegar() {
  const partes = location.hash.replace(/^#\/?/, '').split('?')[0].split('/');
  const rota = ROTAS[partes[0]] ? partes[0] : '';
  const daUrl = modeloDaUrl();
  if (daUrl && daUrl !== MODELO && escolherModelo(daUrl)) GLOBAL.rota = null;   // link de outro modelo
  const mudouTela = rota !== GLOBAL.rota || !tela.innerHTML;
  // abrir o episódio pela URL (#/episodios/12) sem recarregar a lista
  if (!mudouTela && rota === 'episodios' && partes[1]) {
    if (!(GAVETA.tipo === 'episodio' && GAVETA.id === Number(partes[1]))) abrirEpisodio(Number(partes[1]));
    return;
  }
  if (!mudouTela) return;
  pararRelogios();
  if (GAVETA.tipo) fecharGaveta();
  GLOBAL.rota = rota;
  montarMenu();
  $('#lateral').classList.remove('aberta');
  tela.innerHTML = '<p class="carregando">Carregando…</p>';
  window.scrollTo(0, 0);
  try {
    if (modeloEmConstrucao() && ['', 'ideias', 'episodios'].includes(rota)) telaEmConstrucao(rota);
    else if (rota === 'episodios') await telaEpisodios(partes[1] ? Number(partes[1]) : null);
    else await ROTAS[rota]();
  } catch (e) {
    tela.innerHTML = alerta('erro', 'alerta', `<b>Não consegui abrir esta tela.</b> ${esc(e.message)}<div class="acoes" style="margin-top:10px"><button class="btn p" data-acao="recarregar">Tentar de novo</button></div>`);
  }
}

function recarregarTelaAtual() {
  pararRelogios();
  const fn = ROTAS[GLOBAL.rota] || telaInicio;
  Promise.resolve(fn()).catch((e) => avisar(e.message, 'erro'));
}

// =========================================================================
// Início
// =========================================================================

$('#abrir-menu').innerHTML = ic('menu');
$('#abrir-menu').onclick = () => $('#lateral').classList.toggle('aberta');
aplicarTema();
matchMedia('(prefers-color-scheme: dark)').addEventListener?.('change', aplicarTema);
window.addEventListener('hashchange', navegar);
carregarModelos().then(navegar);

ACOES['modelo-abrir'] = () => { SELETOR_ABERTO = !SELETOR_ABERTO; montarMenu(); };
ACOES['modelo-trocar'] = (b) => {
  SELETOR_ABERTO = false;
  if (!escolherModelo(b.dataset.modelo)) return;
  const rota = GLOBAL.rota || '';
  GLOBAL.rota = null;                      // força redesenhar a tela no modelo novo
  history.replaceState(null, '', `#/${rota}?modelo=${MODELO}`);
  navegar();
};
batimento();
setInterval(batimento, 3000);
