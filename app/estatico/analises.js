// Portal de análises: o que olhar 48 h depois de postar (aulas da Criadores IA).
// Módulo separado do app.js: recebe os ajudantes do painel em `ctx`.

const pct = (x) => (x == null ? '—' : `${Math.round(x * 100)}%`);
const num = (x) => (x == null ? '—' : Number(x).toLocaleString('pt-BR'));
const idade = (h) => (h == null ? '—' : h < 48 ? `${Math.round(h)} h` : `${Math.round(h / 24)} d`);
const TOM = { aguardar: 'azul', comeco: 'vermelha', meio: 'laranja', acao: 'amarela', bom: 'verde', quase: 'amarela', falta: 'roxa' };
const ROTULO = { aguardar: 'aguardando 48 h', comeco: 'começo fraco', meio: 'queda no meio', acao: 'sem ação', bom: 'bom', quase: 'quase', falta: 'falta número' };
const NIVEL = { alto: 'erro', medio: 'aviso', bom: 'bom', info: 'info' };
// a mesma régua em toda a tela: verde na meta do canal, vermelho abaixo de 70%
const tagCont = (x, meta) => `<span class="tag ${x == null ? '' : x >= meta ? 'verde' : x < 0.7 ? 'vermelha' : 'amarela'}">${pct(x)}</span>`;
const NOME_VAR = {
  tema: 'Tema', gancho: 'Gancho', primeiro_quadro: '1º quadro', titulo: 'Título', capa: 'Capa', ritmo: 'Ritmo',
  final_cta: 'Final / comentário', duracao: 'Duração', horario: 'Horário', voz: 'Voz', personagem: 'Personagem', outra: 'Outra',
};

let ABA = 'youtube';   // submenu de Análises: youtube | tiktok
const ALTURA_CABECA = '96px';   // as duas abas com o mesmo cabeçalho: trocar de aba não mexe no resto

function htmlAbas(ic) {
  return `<div class="abas secao" role="tablist" style="margin-bottom:16px">
    <button role="tab" data-an="aba" data-aba="youtube" aria-selected="${ABA === 'youtube'}">${ic('youtube', 'p')}YouTube</button>
    <button role="tab" data-an="aba" data-aba="tiktok" aria-selected="${ABA === 'tiktok'}">${ic('play', 'p')}TikTok</button>
    <button role="tab" data-an="aba" data-aba="instagram" aria-selected="${ABA === 'instagram'}">${ic('imagem', 'p')}Instagram</button>
    <button role="tab" data-an="aba" data-aba="gerentes" aria-selected="${ABA === 'gerentes'}">${ic('pessoas', 'p')}Gerentes</button>
  </div>`;
}

// Instagram: conta pronta, integração com a Meta ainda não ligada (a aba mostra o que falta).
const PASSOS_INSTAGRAM = [
  ['ok', 'Conta @taesefosse criada, profissional (Criador de conteúdo), com nome, foto e bio'],
  ['ok', 'Páginas públicas da Meta no ar: retorno do login e exclusão de dados'],
  ['falta', 'App no Meta for Developers (tipo Empresa) com "API com login do Instagram"'],
  ['falta', 'Conta @taesefosse como testadora do app (aceitar o convite no Instagram)'],
  ['falta', 'Estúdio: conectar, publicar Reels direto, números de cada Reel e comentários para os pedidos do público'],
];

const SITE = 'https://ccplus2070.github.io/taesefosse-site/';
const LINKS_INSTAGRAM = [
  ['Perfil do canal', 'https://www.instagram.com/taesefosse/'],
  ['Meta for Developers (criar o app)', 'https://developers.facebook.com/apps/'],
  ['Termos de Uso', `${SITE}termos.html`],
  ['Política de Privacidade', `${SITE}privacidade.html`],
  ['Exclusão de dados (exigida pela Meta)', `${SITE}exclusao-de-dados.html`],
  ['Retorno do login (Redirect URI)', `${SITE}instagram-retorno.html`],
  ['Site do app', SITE],
];

async function telaInstagram(ctx) {
  const { ic, tela, esc } = ctx;
  tela.innerHTML = `
    <header class="cabeca" style="min-height:${ALTURA_CABECA}">
      <div><h1>Análises · Instagram</h1><p>Reels publicados direto pela API (depois da sua aprovação), com alcance, reproduções e o texto dos comentários entrando nos pedidos do público.</p></div>
      <div class="acoes"><button class="btn primario" disabled title="Liga quando o app da Meta estiver pronto">${ic('externo', 'p')}Conectar Instagram</button></div>
    </header>
    ${htmlAbas(ic)}
    <section class="cartao secao">
      <div class="cartao-topo"><div><h2>Instagram</h2><p>Conta do canal: <a href="https://www.instagram.com/taesefosse/" target="_blank" rel="noopener">@taesefosse</a></p></div>
        <span class="tag laranja">integração ainda não ligada</span></div>
      <div class="lista">${PASSOS_INSTAGRAM.map(([st, txt]) => `
        <div class="lista-item"><span class="tag ${st === 'ok' ? 'verde' : ''}">${st === 'ok' ? 'pronto' : 'falta'}</span>
          <div class="corpo"><span>${esc(txt)}</span></div></div>`).join('')}</div>
      <p class="sobre" style="margin-top:16px">Links para configurar o app da Meta</p>
      <div class="lista">${LINKS_INSTAGRAM.map(([nome, url]) => `
        <div class="lista-item" style="flex-wrap:wrap"><div class="corpo"><strong>${esc(nome)}</strong>
          <a class="dica" href="${esc(url)}" target="_blank" rel="noopener">${esc(url)}</a></div>
          <button class="btn p" data-copiar="${esc(url)}">${ic('copiar', 'p')}Copiar</button></div>`).join('')}</div>
      <p class="dica" style="margin-top:12px">Para ligar, peça "vamos fazer o Instagram": o app da Meta é criado e configurado pela janela do navegador, e você só faz os logins.</p>
    </section>`;
  tela.onclick = async (ev) => {
    const cp = ev.target.closest('[data-copiar]');
    if (cp) { navigator.clipboard?.writeText(cp.dataset.copiar).then(() => ctx.avisar('Link copiado.', 'bom')); return; }
    const el = ev.target.closest('[data-an="aba"]');
    if (!el) return;
    ABA = el.dataset.aba;
    await telaAnalises(ctx);
  };
}

async function telaTiktok(ctx) {
  const { ic, tela } = ctx;
  tela.innerHTML = `
    <header class="cabeca" style="min-height:${ALTURA_CABECA}">
      <div><h1>Análises · TikTok</h1><p>Envio dos Shorts como rascunho para o app e os números de cada vídeo publicado: views, curtidas, comentários e compartilhamentos, comparados com o normal do perfil.</p></div>
      <div class="acoes"><button class="btn primario" data-an="tt-atualizar">${ic('girar', 'p')}Atualizar números</button></div>
    </header>
    ${htmlAbas(ic)}
    <section class="cartao secao" id="an-tiktok"><p class="carregando">Lendo…</p></section>
    <div id="an-tiktok-numeros"></div>`;
  tela.onclick = async (ev) => {
    const el = ev.target.closest('[data-an]');
    if (!el) return;
    try {
      if (el.dataset.an === 'aba') { ABA = el.dataset.aba; await telaAnalises(ctx); }
      else if (el.dataset.an === 'tt-atualizar') { el.disabled = true; try { await secaoTiktok(ctx); await secaoTiktokNumeros(ctx); } finally { el.disabled = false; } }
      else if (el.dataset.an.startsWith('tt-')) await acaoTiktok(ctx, el);
    } catch (e) { ctx.avisar(e.message, 'erro'); }
  };
  await secaoTiktok(ctx);
  await secaoTiktokNumeros(ctx);
}

// filtro por modelo de vídeo: começa no modelo escolhido na barra lateral; "todos" mostra o canal inteiro
let FILTRO_MODELO = null;
function chipsModelo(ctx) {
  const lista = ctx.modelos || [];
  if (lista.length < 2) return '';
  const atual = FILTRO_MODELO || ctx.modelo || 'todos';
  return `<div class="acoes secao" style="justify-content:flex-start;flex-wrap:wrap;gap:6px;margin-bottom:12px">
    ${[['todos', 'Todos os modelos'], ...lista.map((m) => [m.id, m.nome])].map(([id, nome]) =>
      `<button class="btn p ${atual === id ? 'primario' : 'fantasma'}" data-an="modelo" data-m="${ctx.esc(id)}">${ctx.esc(nome)}</button>`).join('')}
  </div>`;
}

export async function telaAnalises(ctx) {
  const { api, esc, ic, alerta, vazio, tela } = ctx;
  if (ABA === 'tiktok') return telaTiktok(ctx);
  if (ABA === 'instagram') return telaInstagram(ctx);
  if (ABA === 'gerentes') return telaGerentes(ctx);
  const [a, eps, pub] = await Promise.all([api('/analises'), api('/episodios').catch(() => []),
    api('/publico/pedidos').catch(() => null)]);
  const c = a.canal;
  const filtro = FILTRO_MODELO || ctx.modelo || 'todos';
  const modeloDe = Object.fromEntries(eps.map((e) => [e.id, e.modelo || 'e-se-fosse']));
  const doFiltro = (id) => filtro === 'todos' || (modeloDe[id] || 'e-se-fosse') === filtro;
  const vids = a.videos.filter((v) => doFiltro(v.episodio_id));
  const recentes = eps.filter((e) => e.status !== 'rascunho' && doFiltro(e.id)).slice(0, 8);

  tela.innerHTML = `
    <header class="cabeca" style="min-height:${ALTURA_CABECA}">
      <div><h1>Análises · YouTube</h1><p>O que decide um Short: <b>continuaram assistindo</b> (meta 80%), o segundo em que as pessoas saem, e o tema. Compare sempre com o normal do próprio canal.</p></div>
      <div class="acoes"><button class="btn primario" data-an="sincronizar">${ic('girar', 'p')}Coletar do YouTube</button></div>
    </header>
    ${htmlAbas(ic)}
    ${chipsModelo(ctx)}
    <div id="an-aviso"></div>

    <section class="grade grade-4">
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('pulso')}Normal do canal</span>
        <span class="kpi-valor">${num(c.normal_views)}<small> views</small></span><span class="kpi-nota">mediana dos Shorts com 48 h+</span></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('check')}Continuaram assistindo</span>
        <span class="kpi-valor">${pct(c.mediana_continuaram)}<small> / meta ${pct(c.meta_continuaram)}</small></span>
        <div class="barra ${c.mediana_continuaram >= c.meta_continuaram ? 'verde' : ''}"><i style="width:${Math.min(100, 100 * (c.mediana_continuaram || 0) / c.meta_continuaram)}%"></i></div></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('calendario')}Últimos 30 dias</span>
        <span class="kpi-valor">${c.cadencia.ultimos_30_dias}<small> Shorts</small></span>
        <span class="kpi-nota">${c.cadencia.dias_com_mais_de_um ? `${c.cadencia.dias_com_mais_de_um} dia(s) com mais de 1` : '1 por dia, sem canibalizar'}</span></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('dinheiro')}Bônus de Shorts · ${esc(c.bonus.mes)}</span>
        <span class="kpi-valor">${c.bonus.shorts_publicos}<small> públicos</small></span><span class="kpi-nota">${esc(c.bonus.lembrete)}</span></div>
    </section>

    ${a.alertas.length ? `<section class="secao">${a.alertas.map((al) => alerta(NIVEL[al.nivel] || 'info', al.nivel === 'bom' ? 'check' : 'alerta',
      `<b>${esc(al.titulo)}</b> ${esc(al.texto)}`)).join('')}</section>` : ''}

    ${secaoPedidos(ctx, pub)}

    <section class="cartao secao">
      <div class="cartao-topo"><div><h2>Vídeos publicados</h2><p>Digite os números do Studio em D+2 (Shorts › Engajamento: "continuaram assistindo" e a curva). O resto vem da coleta.</p></div></div>
      ${vids.length ? `<div class="tabela-caixa"><table>
        <thead><tr><th>Vídeo</th><th class="num">No ar</th><th class="num">Views</th><th class="num">× normal</th>
          <th class="num">Continuaram</th><th class="num">Duração</th><th class="num">Coment./mil</th><th class="num">Inscr./mil</th><th>Diagnóstico</th><th></th></tr></thead>
        <tbody>${vids.map((v) => `
          <tr>
            <td><strong>${esc(v.titulo)}</strong><br><span class="dica">${esc(v.pilar || '')} · ${esc(v.faixa)}</span>
              ${v.experimento ? `<br><span class="tag roxa" title="${esc(v.experimento.hipotese)}">testando: ${esc(NOME_VAR[v.experimento.variavel] || v.experimento.variavel)}</span>` : ''}</td>
            <td class="num">${idade(v.idade_h)}</td>
            <td class="num">${num(v.views)}</td>
            <td class="num">${v.multiplicador == null ? '—' : `<span class="tag ${v.multiplicador >= 3 ? 'verde' : v.multiplicador < 0.5 ? 'vermelha' : ''}">${v.multiplicador}×</span>`}</td>
            <td class="num">${v.continuaram_pct == null ? '—' : `<span class="tag ${v.continuaram_pct >= 0.8 ? 'verde' : v.continuaram_pct < 0.7 ? 'vermelha' : 'amarela'}">${pct(v.continuaram_pct)}</span>`}</td>
            <td class="num">${pct(v.duracao_media_pct)}</td>
            <td class="num">${v.comentarios_por_mil ?? '—'}</td>
            <td class="num">${v.inscritos_por_mil ?? '—'}</td>
            <td style="min-width:240px"><span class="tag ${TOM[v.diagnostico.tipo] || ''}">${esc(ROTULO[v.diagnostico.tipo] || v.diagnostico.tipo)}</span> ${esc(v.diagnostico.texto)}
              <br><span class="dica">${esc(v.diagnostico.acao)}</span>
              ${v.degrau ? `<br><span class="dica">Degrau: ${v.degrau.segundo} s (${pct(v.degrau.de)} → ${pct(v.degrau.para)})${v.degrau.na_tela ? ` · ${esc(v.degrau.na_tela)}` : ''}</span>` : ''}</td>
            <td><div style="display:flex;flex-direction:column;gap:4px">
              <button class="btn-icone" data-an="numeros" data-id="${v.episodio_id}" title="Digitar os números do Studio" aria-label="Números">${ic('lapis')}</button>
              <button class="btn-icone" data-an="ficha" data-id="${v.episodio_id}" title="Ficha do experimento" aria-label="Ficha do experimento">${ic('livro')}</button>
              <button class="btn-icone" data-an="curva" data-id="${v.episodio_id}" title="Curva de retenção" aria-label="Curva de retenção">${ic('pulso')}</button>
            </div></td>
          </tr>
          <tr class="an-form" id="an-form-${v.episodio_id}" hidden><td colspan="10"></td></tr>`).join('')}
        </tbody></table></div>` : vazio('pulso', 'Nenhum vídeo publicado ainda', 'Quando um episódio tiver youtube_id, ele aparece aqui.')}
    </section>

    <div class="grade grade-2 secao">
      <section class="cartao">
        <div class="cartao-topo"><div><h2>Por tema</h2><p>As aulas: a edição resolvida, quem decide é o tema. Família e lugar trazem alcance; "você com um poder" traz inscritos.</p></div></div>
        ${a.temas.length ? `<table><thead><tr><th>Tema</th><th class="num">Vídeos</th><th class="num">Views (mediana)</th><th class="num">Continuaram</th><th class="num">Inscr./mil</th></tr></thead>
          <tbody>${a.temas.map((t) => `<tr><td>${esc(t.tema)}</td><td class="num">${t.videos}</td><td class="num">${num(t.mediana_views)}</td>
            <td class="num">${pct(t.mediana_continuaram)}</td><td class="num">${t.inscritos_por_mil ?? '—'}</td></tr>`).join('')}</tbody></table>`
          : '<p class="dica">Aparece quando houver vídeos com 48 h.</p>'}
      </section>
      <section class="cartao">
        <div class="cartao-topo"><div><h2>Vizinhos</h2><p>Dois vídeos lado a lado: o que um tem e o outro não?</p></div></div>
        ${vids.length >= 2 ? `<div class="acoes" style="flex-wrap:wrap;gap:8px">
            <select id="an-viz-a">${vids.map((v) => `<option value="${v.episodio_id}">${esc(v.titulo)}</option>`).join('')}</select>
            <select id="an-viz-b">${vids.map((v, i) => `<option value="${v.episodio_id}" ${i === 1 ? 'selected' : ''}>${esc(v.titulo)}</option>`).join('')}</select>
            <button class="btn p" data-an="vizinhos">Comparar</button></div><div id="an-viz"></div>`
          : '<p class="dica">Precisa de pelo menos 2 vídeos publicados.</p>'}
      </section>
    </div>

    <div class="grade grade-2 secao">
      <section class="cartao">
        <div class="cartao-topo"><div><h2>Por formato</h2><p>Sketch × novelinha, mediana dos vídeos com 48 h+. O sketch é o normal do canal: a novelinha só se paga se passar dele.</p></div></div>
        ${a.formatos.length ? `<table><thead><tr><th>Formato</th><th class="num">Episódios</th><th class="num">Views (mediana)</th><th class="num">Continuaram</th><th class="num">Inscr./mil</th></tr></thead>
          <tbody>${a.formatos.map((f) => `<tr><td>${esc(f.formato)}</td><td class="num">${f.episodios}</td>
            <td class="num">${num(f.mediana_views)}</td>
            <td class="num">${tagCont(f.mediana_continuaram, c.meta_continuaram)}</td>
            <td class="num">${f.inscritos_por_mil ?? '—'}</td></tr>`).join('')}</tbody></table>`
          : '<p class="dica">Aparece quando houver vídeos com 48 h.</p>'}
      </section>
      <section class="cartao">
        <div class="cartao-topo"><div><h2>Por série</h2><p>Episódio por episódio. Do 2º em diante, compare com o 1º: se a retenção cai, o gancho está prometendo o que o episódio seguinte não entrega.</p></div></div>
        ${a.series.length ? a.series.map((s) => `<div style="margin-bottom:14px">
            <h3 style="margin:0 0 2px">${esc(s.serie)}</h3>
            <p class="dica" style="margin:0 0 8px">${s.episodios === 1 ? '1 episódio publicado' : `${s.episodios} episódios publicados`} · mediana ${num(s.mediana_views)} views · continuaram ${pct(s.mediana_continuaram)}</p>
            <table><thead><tr><th>Episódio</th><th class="num">Views</th><th class="num">× normal</th><th class="num">Continuaram</th></tr></thead>
              <tbody>${s.por_episodio.map((e) => `<tr>
                <td>${e.numero ? `Ep. ${e.numero} · ` : ''}${esc(e.titulo)}</td>
                <td class="num">${num(e.views)}</td>
                <td class="num">${e.multiplicador == null ? '—' : `${e.multiplicador}×`}</td>
                <td class="num">${tagCont(e.continuaram_pct, c.meta_continuaram)}</td></tr>`).join('')}</tbody></table>
          </div>`).join('')
          : '<p class="dica">Quando os episódios de uma novelinha forem publicados, eles aparecem aqui, na ordem.</p>'}
      </section>
    </div>

    <section class="cartao secao">
      <div class="cartao-topo"><div><h2>Conferência dos últimos vídeos</h2><p>Medida automática de cada render, antes da prévia: trocas de imagem a cada 10 s (meta ~13), rosto em close, tela parada, buraco de som e volume.</p></div></div>
      <div id="an-conf">${recentes.length ? '<p class="carregando">Lendo…</p>' : '<p class="dica">Nenhum episódio produzido ainda.</p>'}</div>
    </section>`;

  // conferência de cada episódio recente
  if (recentes.length) {
    const laudos = await Promise.all(recentes.map((e) => api(`/episodios/${e.id}/conferencia`).then((r) => [e, r.conferencia]).catch(() => [e, null])));
    const com = laudos.filter(([, l]) => l);
    document.getElementById('an-conf').innerHTML = com.length ? `<div class="tabela-caixa"><table>
      <thead><tr><th>Episódio</th><th class="num">Trocas/10 s</th><th class="num">Close</th><th class="num">Sem troca</th><th>Avisos</th></tr></thead>
      <tbody>${com.map(([e, l]) => `<tr><td>${esc(e.titulo)}</td>
        <td class="num"><span class="tag ${l.ritmo.trocas_por_10s >= 10 ? 'verde' : 'vermelha'}">${l.ritmo.trocas_por_10s}</span></td>
        <td class="num">${pct(l.ritmo.pct_close)}</td><td class="num">${l.ritmo.maior_sem_troca_s} s</td>
        <td>${l.itens.filter((i) => i.status === 'aviso').map((i) => `<span class="tag laranja" title="${esc(i.dica)}">${esc(i.nome)}: ${esc(i.valor)}</span>`).join(' ') || '<span class="tag verde">tudo dentro da meta</span>'}</td></tr>`).join('')}
      </tbody></table></div>` : '<p class="dica">Os renders antigos não têm conferência. Ela é gravada a cada produção nova.</p>';
  }

  tela.onclick = async (ev) => {
    const el = ev.target.closest('[data-an]');
    if (!el) return;
    const id = Number(el.dataset.id);
    try {
      if (el.dataset.an === 'modelo') { FILTRO_MODELO = el.dataset.m; return telaAnalises(ctx); }
      if (el.dataset.an === 'sincronizar') await sincronizar(ctx, el);
      else if (el.dataset.an === 'numeros') abrirForm(ctx, id, formNumeros(ctx, vids.find((v) => v.episodio_id === id)));
      else if (el.dataset.an === 'ficha') abrirForm(ctx, id, await formFicha(ctx, id, a.variaveis));
      else if (el.dataset.an === 'curva') abrirForm(ctx, id, formCurva(ctx, id));
      else if (el.dataset.an === 'salvar-numeros') await salvarNumeros(ctx, id);
      else if (el.dataset.an === 'salvar-ficha') await salvarFicha(ctx, id);
      else if (el.dataset.an === 'salvar-curva') await salvarCurva(ctx, id);
      else if (el.dataset.an === 'vizinhos') await compararVizinhos(ctx);
      else if (el.dataset.an === 'aba') { ABA = el.dataset.aba; await telaAnalises(ctx); }
      else if (el.dataset.an === 'pub-coletar') await coletarPedidos(ctx, el);
      else if (el.dataset.an === 'pub-abrir') abrirPedido(ctx, Number(el.dataset.i), pub);
      else if (el.dataset.an === 'pub-aprovar') await aprovarPedido(ctx, Number(el.dataset.i), pub);
      else if (el.dataset.an === 'pub-descartar') await descartarPedido(ctx, Number(el.dataset.i), pub);
    } catch (e) {
      ctx.avisar(e.message, 'erro');
    }
  };
}

function abrirForm(ctx, id, html) {
  document.querySelectorAll('.an-form').forEach((tr) => { if (tr.id !== `an-form-${id}`) tr.hidden = true; });
  const tr = document.getElementById(`an-form-${id}`);
  tr.querySelector('td').innerHTML = html;
  tr.hidden = false;
}

function campo(id, rotulo, valor, dica = '') {
  return `<label style="display:flex;flex-direction:column;gap:4px;min-width:140px"><span class="dica">${rotulo}</span>
    <input id="${id}" value="${valor ?? ''}" inputmode="decimal" placeholder="${dica}"></label>`;
}

function formNumeros(ctx, v) {
  const p = (x) => (x == null ? '' : Math.round(x * 1000) / 10);
  return `<div style="display:flex;flex-wrap:wrap;gap:12px;align-items:flex-end;padding:8px 0">
    ${campo('an-n-views', 'Views', v.views || '')}
    ${campo('an-n-cont', 'Continuaram assistindo %', p(v.continuaram_pct), 'ex.: 81.6')}
    ${campo('an-n-dur', 'Duração média %', p(v.duracao_media_pct), 'ex.: 97')}
    ${campo('an-n-com', 'Comentários', v.comentarios ?? '')}
    ${campo('an-n-ins', 'Inscritos do vídeo', v.inscritos ?? '')}
    ${campo('an-n-comp', 'Compartilhamentos', v.compartilhamentos ?? '')}
    ${campo('an-n-feed', '% do feed de Shorts', p(v.trafego_feed_pct), 'ex.: 92')}
    <button class="btn primario" data-an="salvar-numeros" data-id="${v.episodio_id}">Salvar</button></div>`;
}

async function salvarNumeros(ctx, id) {
  const val = (k) => { const s = document.getElementById(k).value.trim().replace(',', '.'); return s === '' ? null : Number(s); };
  await ctx.api('/analises/metricas', { metodo: 'POST', corpo: {
    episodio_id: id, views: val('an-n-views'), continuaram_pct: val('an-n-cont'), duracao_media_pct: val('an-n-dur'),
    comentarios: val('an-n-com'), inscritos: val('an-n-ins'), compartilhamentos: val('an-n-comp'), trafego_feed_pct: val('an-n-feed'),
  } });
  ctx.avisar('Números salvos.', 'bom');
  await telaAnalises(ctx);
}

async function formFicha(ctx, id, variaveis) {
  const { esc } = ctx;
  const { experimento: e } = await ctx.api(`/analises/experimento/${id}`);
  const x = e || {};
  return `<div style="display:grid;gap:10px;padding:8px 0;max-width:760px">
    <p class="dica"><b>Uma coisa por vídeo.</b> Escreva ANTES de postar o que está testando; depois anote só o número que responde ao teste.</p>
    <label><span class="dica">O que estou testando</span><select id="an-f-var">${variaveis.map((k) => `<option value="${k}" ${x.variavel === k ? 'selected' : ''}>${esc(NOME_VAR[k] || k)}</option>`).join('')}</select></label>
    <label><span class="dica">Hipótese</span><input id="an-f-hip" value="${esc(x.hipotese || '')}" placeholder="abrir com a mãe no 1º quadro sobe o continuaram para 80%"></label>
    <label><span class="dica">Resultado em D+2</span><input id="an-f-d2" value="${esc(x.resultado_d2 || '')}" placeholder="continuaram 78%"></label>
    <label><span class="dica">Resultado em D+7</span><input id="an-f-d7" value="${esc(x.resultado_d7 || '')}"></label>
    <label><span class="dica">Próximo teste</span><input id="an-f-prox" value="${esc(x.proximo_teste || '')}"></label>
    <div><button class="btn primario" data-an="salvar-ficha" data-id="${id}">Salvar ficha</button></div></div>`;
}

async function salvarFicha(ctx, id) {
  const v = (k) => document.getElementById(k).value.trim();
  await ctx.api(`/analises/experimento/${id}`, { metodo: 'POST', corpo: {
    variavel: v('an-f-var'), hipotese: v('an-f-hip'), resultado_d2: v('an-f-d2'), resultado_d7: v('an-f-d7'), proximo_teste: v('an-f-prox'),
  } });
  ctx.avisar('Ficha salva.', 'bom');
  await telaAnalises(ctx);
}

function formCurva(ctx, id) {
  return `<div style="display:grid;gap:8px;padding:8px 0;max-width:760px">
    <p class="dica">Cole a curva de retenção: uma linha por ponto, "segundo;%" ou "fração;%" (ex.: <code>21;72</code> e <code>23;30</code>). A coleta automática preenche sozinha quando estiver autorizada.</p>
    <textarea id="an-c-txt" rows="6" placeholder="0;100&#10;5;88&#10;21;72&#10;23;30&#10;49;28"></textarea>
    <label><span class="dica">Duração do vídeo (s), se colou em segundos</span><input id="an-c-dur" inputmode="decimal" style="max-width:140px"></label>
    <div><button class="btn primario" data-an="salvar-curva" data-id="${id}">Salvar curva</button></div></div>`;
}

async function salvarCurva(ctx, id) {
  const dur = Number(document.getElementById('an-c-dur').value.replace(',', '.')) || 0;
  const pontos = document.getElementById('an-c-txt').value.split(/\n+/).map((l) => l.trim()).filter(Boolean).map((l) => {
    const [a, b] = l.split(/[;\t ]+/).map((s) => Number(s.replace(',', '.').replace('%', '')));
    const x = a > 1 ? (dur ? a / dur : NaN) : a;
    return [x, b];
  }).filter(([x, y]) => Number.isFinite(x) && Number.isFinite(y));
  if (pontos.length < 5) throw new Error('Cole pelo menos 5 pontos (e a duração, se usou segundos).');
  await ctx.api('/analises/curva', { metodo: 'POST', corpo: { episodio_id: id, pontos } });
  ctx.avisar('Curva salva.', 'bom');
  await telaAnalises(ctx);
}

async function compararVizinhos(ctx) {
  const { esc } = ctx;
  const a = document.getElementById('an-viz-a').value;
  const b = document.getElementById('an-viz-b').value;
  const r = await ctx.api(`/analises/vizinhos?a=${a}&b=${b}`);
  const linhas = [['Views', 'views', num], ['× normal', 'multiplicador', (x) => (x == null ? '—' : `${x}×`)],
    ['Continuaram', 'continuaram_pct', pct], ['Duração média', 'duracao_media_pct', pct],
    ['Comentários/mil', 'comentarios_por_mil', (x) => x ?? '—'], ['Inscritos/mil', 'inscritos_por_mil', (x) => x ?? '—'],
    ['Publicado', 'publicado_em', (x) => esc(String(x || '—').replace('T', ' '))], ['Tema', 'pilar', (x) => esc(x || '—')]];
  document.getElementById('an-viz').innerHTML = `<table style="margin-top:10px;table-layout:fixed;word-break:break-word"><thead><tr><th></th><th>${esc(r.a.titulo)}</th><th>${esc(r.b.titulo)}</th></tr></thead>
    <tbody>${linhas.map(([n, k, f]) => `<tr><td>${n}</td><td>${f(r.a[k])}</td><td>${f(r.b[k])}</td></tr>`).join('')}</tbody></table>`;
}

async function sincronizar(ctx, botao) {
  botao.disabled = true;
  try {
    const r = await ctx.api('/analises/sincronizar', { metodo: 'POST' });
    ctx.avisar(`Coletado: ${r.dias} dia(s) de métricas, ${r.curvas} curva(s).`, 'bom');
    await telaAnalises(ctx);
  } catch (e) {
    document.getElementById('an-aviso').innerHTML = ctx.alerta('aviso', 'info',
      `<b>A coleta automática ainda não está autorizada.</b> Rode uma vez no PC: <code>.\\.venv\\Scripts\\python.exe -m app.servicos.metricas_youtube autorizar</code> (abre o navegador para dar acesso só de leitura). Enquanto isso, digite os números em "Números". <br><span class="dica">${ctx.esc(e.message)}</span>`);
  } finally {
    botao.disabled = false;
  }
}

// ---------------------------------------------------------------- pedidos do público
// Os comentários sugerem; quem decide o que vira vídeo é o Julio (botão "Virar episódio").
const PILARES = ['Escola', 'Família', 'Jogo', 'Brasil', 'Sátira'];

function secaoPedidos(ctx, pub) {
  const { esc, ic, alerta } = ctx;
  if (!pub) return '';
  const aviso = pub.leitura_autorizada ? '' : alerta('info', 'info',
    '<b>Para ler os comentários, refaça uma vez o login do YouTube</b> (agora com leitura do canal): '
    + '<code>.\.venv\Scripts\python.exe -m app.servicos.metricas_youtube autorizar</code>');
  const ideias = pub.ideias.slice(0, 15);
  return `<section class="cartao secao">
    <div class="cartao-topo"><div><h2>Pedidos do público</h2><p>Comentários com "e se…" viram ideias, juntadas quando são parecidas. Você decide quais viram episódio. Marca, dinheiro, link e palavrão ficam de fora sozinhos${pub.bloqueados ? ` (${pub.bloqueados} bloqueado(s))` : ''}.</p></div>
      <div class="acoes"><button class="btn" data-an="pub-coletar">${ic('girar', 'p')}Ler comentários</button></div></div>
    ${aviso}
    ${ideias.length ? `<div class="lista">${ideias.map((g, i) => `
      <div class="lista-item" style="display:block">
        <strong style="display:block">${esc(g.ideia)}</strong>
        <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:6px 0">
          <span class="tag ${g.peso >= 20 ? 'verde' : ''}">peso ${g.peso}</span>
          <span class="dica">${g.pedidos} pedido(s) · ${g.curtidas} curtida(s) · mais curtido: ${esc(g.autor_principal)}</span></div>
        <div style="display:flex;gap:6px;margin-top:8px">
          <button class="btn p primario" data-an="pub-abrir" data-i="${i}">${ic('varinha', 'p')}Virar episódio</button>
          <button class="btn p" data-an="pub-descartar" data-i="${i}">Descartar</button></div>
        <div id="pub-form-${i}" hidden></div>
      </div>`).join('')}</div>` : '<p class="dica">Nenhum pedido novo. Quando os vídeos tiverem comentários com "e se…", eles aparecem aqui.</p>'}
    ${pub.votos.length ? `<div style="margin-top:14px"><p class="sobre">Votos do fim dos episódios</p>${pub.votos.map((e) => `
      <div class="lista-item"><div class="corpo"><strong>${esc(e.titulo || `Episódio ${e.episodio_id}`)}</strong>
        <span class="dica">${e.votos.map((v) => `${esc(v.palavra)}: ${v.comentarios}`).join(' · ')}</span></div>
        <span class="tag verde">vencedora: ${esc(e.vencedora)}</span></div>`).join('')}</div>` : ''}
  </section>`;
}

function abrirPedido(ctx, i, pub) {
  const { esc } = ctx;
  const g = pub.ideias[i];
  const caixa = document.getElementById(`pub-form-${i}`);
  caixa.hidden = false;
  caixa.innerHTML = `<div style="display:grid;gap:8px;padding:8px 0;max-width:760px">
    <label><span class="dica">Tema do episódio (ajuste com as suas palavras)</span><input id="pub-tema-${i}" value="${esc(g.ideia)}"></label>
    <label><span class="dica">Pilar</span><select id="pub-pilar-${i}">${PILARES.map((p) => `<option>${p}</option>`).join('')}</select></label>
    <details><summary class="dica">Ver os ${g.comentarios.length} comentário(s)</summary>${g.comentarios.map((c) => `<p class="dica">${esc(c.autor)} (${c.curtidas} ♥): ${esc(c.texto)}</p>`).join('')}</details>
    <div><button class="btn primario" data-an="pub-aprovar" data-i="${i}">Criar episódio com este tema</button></div></div>`;
}

async function aprovarPedido(ctx, i, pub) {
  const g = pub.ideias[i];
  const r = await ctx.api('/publico/aprovar', { metodo: 'POST', corpo: {
    ids: g.ids, tema: document.getElementById(`pub-tema-${i}`).value, pilar: document.getElementById(`pub-pilar-${i}`).value } });
  ctx.avisar(`Episódio criado: ${r.episodio.titulo}. Comentário para fixar quando sair: ${r.comentario_fixado_sugerido}`, 'bom');
  await telaAnalises(ctx);
}

async function descartarPedido(ctx, i, pub) {
  await ctx.api('/publico/descartar', { metodo: 'POST', corpo: { ids: pub.ideias[i].ids } });
  await telaAnalises(ctx);
}

async function coletarPedidos(ctx, botao) {
  botao.disabled = true;
  try {
    const r = await ctx.api('/publico/coletar', { metodo: 'POST' });
    ctx.avisar(`Lidos ${r.comentarios_lidos} comentário(s); ${r.pedidos_novos} pedido(s) novo(s)${r.videos_ligados.length ? `; ${r.videos_ligados.length} vídeo(s) ligado(s) a episódios` : ''}.`, 'bom');
    await telaAnalises(ctx);
  } catch (e) {
    ctx.avisar(e.message, 'erro');
  } finally {
    botao.disabled = false;
  }
}

// ---------------------------------------------------------------- TikTok (rascunho)
export async function secaoTiktok(ctx) {
  const { api, esc, ic, alerta } = ctx;
  const caixa = document.getElementById('an-tiktok');
  if (!caixa) return;
  let e;
  try { e = await api('/tiktok/estado'); } catch { caixa.innerHTML = ''; return; }
  const eps = (await api('/episodios').catch(() => [])).filter((x) => x.status === 'pronto' || x.youtube_id);
  caixa.innerHTML = `<div class="cartao-topo"><div><h2>TikTok</h2><p>O estúdio manda o Short como <b>rascunho</b> para a caixa de entrada do TikTok. Você abre o app, cola a legenda e publica.</p></div>
      <span class="tag ${e.conectado ? 'verde' : 'laranja'}">${e.conectado ? `conectado${e.conta ? ` · ${esc(e.conta)}` : ''}` : 'não conectado'}</span></div>
    ${!e.chaves ? `<div style="display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end">
        <label style="flex:1;min-width:220px"><span class="dica">Client Key (Sandbox)</span><input id="tt-key" type="password" autocomplete="off"></label>
        <label style="flex:1;min-width:220px"><span class="dica">Client Secret (Sandbox)</span><input id="tt-secret" type="password" autocomplete="off"></label>
        <button class="btn primario" data-an="tt-chaves">Salvar chaves</button></div>
        <p class="dica">As chaves vão para a pasta de chaves fora do projeto, como as outras. Nunca cole no chat.</p>`
      : !e.conectado ? `<button class="btn primario" data-an="tt-conectar">${ic('externo', 'p')}Conectar TikTok</button>
        <p class="dica">Abre o TikTok para autorizar. Ao aceitar, ele volta para o estúdio sozinho.</p>`
      : `<div style="display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end">
        <label style="flex:1;min-width:260px"><span class="dica">Episódio</span><select id="tt-ep">${eps.map((x) => `<option value="${x.id}">${esc(x.titulo)}</option>`).join('')}</select></label>
        <button class="btn primario" data-an="tt-enviar" ${eps.length ? '' : 'disabled'}>${ic('enviar', 'p')}Enviar como rascunho</button></div>
        <div id="tt-res"></div>`}`;
}

export async function acaoTiktok(ctx, el) {
  const { api, esc, avisar } = ctx;
  if (el.dataset.an === 'tt-chaves') {
    const k = document.getElementById('tt-key').value.trim(), s = document.getElementById('tt-secret').value.trim();
    if (!k || !s) throw new Error('Cole as duas chaves.');
    await api('/ajustes/segredo', { metodo: 'PUT', corpo: { nome: 'tiktok_client_key', valor: k } });
    await api('/ajustes/segredo', { metodo: 'PUT', corpo: { nome: 'tiktok_client_secret', valor: s } });
    avisar('Chaves do TikTok salvas.', 'bom');
  } else if (el.dataset.an === 'tt-conectar') {
    const { url } = await api('/tiktok/conectar');
    window.open(url, '_blank', 'noopener');
    avisar('Autorize no TikTok. Depois volte aqui e atualize a página.', '');
    return;
  } else if (el.dataset.an === 'tt-enviar') {
    el.disabled = true;
    try {
      const r = await api(`/tiktok/enviar/${document.getElementById('tt-ep').value}`, { metodo: 'POST' });
      document.getElementById('tt-res').innerHTML = `<p class="dica" style="margin-top:10px">${esc(r.proximo_passo)}</p>
        <textarea rows="5" readonly onclick="this.select()">${esc(r.legenda)}</textarea>`;
      avisar('Enviado como rascunho para o TikTok.', 'bom');
    } finally { el.disabled = false; }
    return;
  }
  await secaoTiktok(ctx);
}

// ---------------------------------------------------------------- estatísticas do TikTok
async function secaoTiktokNumeros(ctx) {
  const { api, esc, ic, alerta, vazio } = ctx;
  const caixa = document.getElementById('an-tiktok-numeros');
  if (!caixa) return;
  let d;
  try {
    d = await api('/tiktok/estatisticas');
  } catch (e) {
    caixa.innerHTML = alerta('info', 'info', `<b>Números do TikTok:</b> ${esc(e.message)}`
      + ' <button class="btn p" data-an="tt-conectar" style="margin-left:8px">Conectar de novo</button>');
    return;
  }
  const p = d.perfil || {};
  const data = (s) => (s ? new Date(s * 1000).toLocaleDateString('pt-BR') : '—');
  caixa.innerHTML = `
    <section class="grade grade-4 secao">
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('pessoas')}Seguidores</span><span class="kpi-valor">${num(p.follower_count)}</span></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('check')}Curtidas no perfil</span><span class="kpi-valor">${num(p.likes_count)}</span></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('filme')}Vídeos públicos</span><span class="kpi-valor">${num(p.video_count)}</span></div>
      <div class="cartao kpi"><span class="kpi-rotulo">${ic('pulso')}Normal do perfil</span><span class="kpi-valor">${num(d.normal_views)}<small> views</small></span><span class="kpi-nota">mediana dos vídeos</span></div>
    </section>
    <section class="cartao secao">
      <div class="cartao-topo"><div><h2>Vídeos no TikTok</h2><p>A API do TikTok entrega a <b>contagem</b> de comentários, não o texto. As ideias do público vêm dos comentários do YouTube.</p></div></div>
      ${d.videos.length ? `<div class="tabela-caixa"><table><thead><tr><th>Vídeo</th><th class="num">Postado</th><th class="num">Views</th><th class="num">× normal</th>
        <th class="num">Curtidas</th><th class="num">Coment.</th><th class="num">Compart.</th><th class="num">Engajamento</th></tr></thead>
        <tbody>${d.videos.map((v) => `<tr>
          <td>${v.share_url ? `<a href="${esc(v.share_url)}" target="_blank" rel="noopener">${esc(v.title || v.video_description || v.id)}</a>` : esc(v.title || v.id)}</td>
          <td class="num">${data(v.create_time)}</td><td class="num">${num(v.view_count)}</td>
          <td class="num">${v.multiplicador == null ? '—' : `<span class="tag ${v.multiplicador >= 3 ? 'verde' : v.multiplicador < 0.5 ? 'vermelha' : ''}">${v.multiplicador}×</span>`}</td>
          <td class="num">${num(v.like_count)}</td><td class="num">${num(v.comment_count)}</td><td class="num">${num(v.share_count)}</td>
          <td class="num">${v.engajamento_pct == null ? '—' : `${v.engajamento_pct}%`}</td></tr>`).join('')}</tbody></table></div>`
        : vazio('filme', 'Nenhum vídeo público ainda', 'Os rascunhos não contam: os números aparecem quando o vídeo for publicado no app.')}
    </section>`;
}


// ---------------------------------------------------------------- gerentes do estúdio
const TIPO_PROPOSTA = { acao: 'Ação', ajuste: 'Ajuste', tema: 'Oportunidade', novo_pilar: 'Pilar novo' };
const PAPEL_CURTO = { qualidade: 'Qualidade', estudio: 'Estúdio' };
const STATUS_PROPOSTA = { pendente: 'Pendente', aprovada: 'A fazer', feita: 'Feita', recusada: 'Recusada' };
// etiquetas do começo da linha: todas do mesmo tamanho, para a lista ficar alinhada
const etiqueta = (texto, cor = '') => `<span class="tag ${cor}" style="display:inline-block;width:104px;text-align:center">${texto}</span>`;
const COR_PRIORIDADE = { alta: 'vermelha', media: 'amarela', baixa: '' };
const quandoBr = (iso) => (iso ? new Date(iso).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }) : '—');

// Validação do pilar novo no YouTube (demanda, abertura, curto): etiquetas no começo, à esquerda.
const COR_NOTA = (n) => (n >= 6.5 ? 'verde' : n >= 4.5 ? 'amarela' : 'vermelha');
function htmlValidacao(p) {
  const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const v = p.dados.validacao;
  if (!v) return `<div style="margin-top:6px"><button class="btn p" data-gr="validar" data-id="${p.id}">Validar no YouTube</button>
    <span class="dica">busca o assunto e dá nota de demanda, abertura e vídeo curto (grátis)</span></div>`;
  const n = v.numeros || {};
  return `<div style="margin-top:8px">
    <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center">
      ${etiqueta(`nota ${v.nota}`, COR_NOTA(v.nota))}${etiqueta(`demanda ${v.demanda}`)}${etiqueta(`abertura ${v.abertura}`)}${etiqueta(`curto ${v.curto}`)}
      <b>${esc(v.veredito)}</b></div>
    <span class="dica" style="display:block;margin-top:4px">${n.videos || 0} vídeos · mediana ${Number(n.mediana_views || 0).toLocaleString('pt-BR')} views · ${n.canais || 0} canais · 3 maiores com ${n.tres_maiores_pct ?? '?'}% das views · ${n.curtos_pct ?? '?'}% curtos · buscas: ${esc((v.termos || []).join(' | '))}</span>
    ${(v.exemplos || []).length ? `<span class="dica" style="display:block">Maiores: ${v.exemplos.slice(0, 3).map((e) => `<a href="https://youtube.com/watch?v=${esc(e.video_id)}" target="_blank" rel="noopener">${esc(e.titulo)}</a> (${Number(e.views || 0).toLocaleString('pt-BR')})`).join(' · ')}</span>` : ''}
    <button class="btn p" style="margin-top:6px" data-gr="validar" data-id="${p.id}">Validar de novo</button></div>`;
}

async function telaGerentes(ctx) {
  const { api, esc, ic, vazio, tela } = ctx;
  const c = await api('/consultoria');
  const aj = c.ajustes;
  const porPapel = (papel) => c.relatorios.find((r) => r.papel === papel);
  const cartaoRelatorio = (papel, nome) => {
    const r = porPapel(papel);
    const fontes = r && r.fontes.length
      ? `<p class="dica">Fontes: ${r.fontes.map((f) => `<a href="${esc(f.url)}" target="_blank" rel="noopener">${esc(f.titulo)}</a>`).join(' · ')}</p>` : '';
    return `<section class="cartao"><div class="cartao-topo"><div><h2>${esc(nome)}</h2>
      <p>${r ? `${esc(r.autor)} · ${quandoBr(r.criado_em)}` : 'Ainda não analisou.'}</p></div></div>
      ${r ? `<p>${esc(r.resumo)}</p>${fontes}` : '<p class="dica">Clique em "Analisar agora" ou espere a próxima rodada.</p>'}</section>`;
  };
  // Tudo alinhado à esquerda, um bloco embaixo do outro (preferência do Julio):
  // título, etiquetas e autor, detalhe, botões. Nada flutuando à direita.
  // Tudo alinhado à esquerda (preferência do Julio): etiquetas de mesmo tamanho no
  // começo (quem propôs, o que é, prioridade), depois título, detalhe e botões.
  const linhaProposta = (p, acoes) => `<div class="lista-item" style="display:block">
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:6px">
        ${etiqueta(esc(PAPEL_CURTO[p.papel] || p.papel), 'azul')}${etiqueta(esc(TIPO_PROPOSTA[p.tipo] || p.tipo), 'roxa')}${etiqueta(esc(p.prioridade), COR_PRIORIDADE[p.prioridade] || '')}
        <span class="dica">${esc(p.autor)}</span></div>
      <strong style="display:block">${esc(p.titulo)}</strong>
      ${p.motivo ? `<span class="dica" style="display:block">Por quê: ${esc(p.motivo)}</span>` : ''}
      ${p.detalhe ? `<span style="display:block;white-space:pre-line;margin-top:4px">${esc(p.detalhe)}</span>` : ''}
      ${p.dados.pilar ? `<span class="dica" style="display:block">Pilar: <b>${esc(p.dados.pilar.nome)}</b> — ${esc(p.dados.pilar.descricao || '')}</span>` : ''}
      ${p.tipo === 'novo_pilar' ? htmlValidacao(p) : ''}
      ${p.dados.tema ? `<span class="dica" style="display:block">Tema: <b>${esc(p.dados.tema)}</b></span>` : ''}
      ${p.dados.fonte ? `<a class="dica" style="display:block" href="${esc(p.dados.fonte)}" target="_blank" rel="noopener">fonte</a>` : ''}
      <div style="margin-top:10px">${acoes}</div></div>`;
  // lista compacta de todas as melhorias (uma linha cada, etiquetas alinhadas)
  const linhaCompacta = (p) => `<div class="lista-item" style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
      ${etiqueta(esc(PAPEL_CURTO[p.papel] || p.papel), 'azul')}${etiqueta(esc(TIPO_PROPOSTA[p.tipo] || p.tipo), 'roxa')}${etiqueta(esc(STATUS_PROPOSTA[p.status] || p.status), p.status === 'feita' ? 'verde' : p.status === 'recusada' ? '' : 'laranja')}
      <span>${esc(p.titulo)}</span></div>`;
  const botoesDecidir = (p) => `<div style="display:flex;gap:6px;justify-content:flex-start"><button class="btn p primario" data-gr="aprovar" data-id="${p.id}">Aprovar</button>
      <button class="btn p" data-gr="recusar" data-id="${p.id}">Recusar</button></div>`;
  tela.innerHTML = `
    <header class="cabeca" style="min-height:${ALTURA_CABECA}">
      <div><h1>Análises · Gerentes</h1><p>O Gerente de Qualidade e o Gerente de Estúdio leem o painel a cada ${aj.intervalo_horas} h e propõem ações. Nada muda sem a sua aprovação. O Grok também pode assumir esses papéis e propor por aqui.</p></div>
      <div class="acoes"><button class="btn primario" data-gr="rodar">${ic('varinha', 'p')}Analisar agora</button></div>
    </header>
    ${htmlAbas(ic)}
    <section class="grade grade-2 secao">${cartaoRelatorio('qualidade', c.papeis.qualidade)}${cartaoRelatorio('estudio', c.papeis.estudio)}</section>
    <section class="cartao secao"><div class="cartao-topo"><div><h2>Propostas para você decidir</h2>
      <p><span class="tag ${c.pendentes.length ? 'laranja' : 'verde'}">${c.pendentes.length} pendente(s)</span>
      Pilar novo aprovado entra na lista de pilares; tema aprovado vira episódio; ação aprovada vai para "a fazer".</p></div></div>
      ${c.pendentes.length ? `<div class="lista">${c.pendentes.map((p) => linhaProposta(p, botoesDecidir(p))).join('')}</div>`
        : vazio('check', 'Nenhuma proposta pendente', 'As próximas chegam na próxima rodada dos gerentes.')}
    </section>
    <section class="cartao secao"><div class="cartao-topo"><div><h2>Aprovadas, a fazer</h2></div></div>
      ${c.a_fazer.length ? `<div class="lista">${c.a_fazer.map((p) => linhaProposta(p,
        `<button class="btn p" data-gr="feita" data-id="${p.id}">${ic('check', 'p')}Feita</button>`)).join('')}</div>`
        : '<p class="dica">Nada aprovado esperando.</p>'}
    </section>
    <section class="cartao secao"><div class="cartao-topo"><div><h2>Todas as melhorias</h2>
      <p>Propostas e ações dos gerentes e do Grok, das mais novas para as mais antigas.</p></div></div>
      ${c.todas.length ? `<div class="lista">${c.todas.map(linhaCompacta).join('')}</div>` : '<p class="dica">Nenhuma proposta ainda.</p>'}
    </section>
    <section class="cartao secao"><div class="cartao-topo"><div><h2>Rodada automática</h2>
      <p>Última: ${quandoBr(c.ultima_rodada)} · próxima: ${aj.ligada ? quandoBr(c.proxima_rodada) : 'desligada'}. Usa a chave do Gemini (centavos por rodada).</p></div></div>
      <div style="display:flex;gap:14px;flex-wrap:wrap;align-items:flex-end">
        <label><span class="dica">Rodar sozinho</span><select id="gr-ligada"><option value="1" ${aj.ligada ? 'selected' : ''}>Sim</option><option value="0" ${aj.ligada ? '' : 'selected'}>Não</option></select></label>
        <label><span class="dica">A cada (horas)</span><input id="gr-horas" type="number" min="12" max="168" value="${aj.intervalo_horas}" style="width:100px"></label>
        <label><span class="dica">Pesquisar na internet</span><select id="gr-web"><option value="1" ${aj.busca_web ? 'selected' : ''}>Sim</option><option value="0" ${aj.busca_web ? '' : 'selected'}>Não</option></select></label>
        <button class="btn" data-gr="ajustes">Salvar</button></div>
    </section>`;
  tela.onclick = async (ev) => {
    const aba = ev.target.closest('[data-an="aba"]');
    if (aba) { ABA = aba.dataset.aba; await telaAnalises(ctx); return; }
    const el = ev.target.closest('[data-gr]');
    if (!el) return;
    try {
      el.disabled = true;
      const g = el.dataset.gr;
      if (g === 'rodar') {
        ctx.avisar('Os gerentes estão lendo o painel (leva uns segundos)…', '');
        await api('/consultoria/rodar', { metodo: 'POST' });
      } else if (g === 'validar') {
        ctx.avisar('Buscando o assunto no YouTube (uns 20 s)…', '');
        const r = await api(`/consultoria/validar/${el.dataset.id}`, { metodo: 'POST' });
        ctx.avisar(`Nota ${r.validacao.nota}: ${r.validacao.veredito}.`, 'bom');
      } else if (g === 'ajustes') {
        await api('/consultoria/ajustes', { metodo: 'POST', corpo: {
          ligada: document.getElementById('gr-ligada').value === '1',
          intervalo_horas: Number(document.getElementById('gr-horas').value) || 48,
          busca_web: document.getElementById('gr-web').value === '1' } });
      } else {
        const r = await api(`/consultoria/propostas/${el.dataset.id}/${g}`, { metodo: 'POST', corpo: { nota: '' } });
        if (r.pilar) ctx.avisar(`Pilar novo: ${r.pilar.nome}. Já aparece em "Criar episódio".`, 'bom');
        if (r.episodio) ctx.avisar(`Episódio criado: ${r.episodio.titulo}`, 'bom');
      }
      await telaGerentes(ctx);
    } catch (e) { ctx.avisar(e.message, 'erro'); el.disabled = false; }
  };
}
