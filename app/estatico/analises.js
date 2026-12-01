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

export async function telaAnalises(ctx) {
  const { api, esc, ic, alerta, vazio, tela } = ctx;
  const [a, eps] = await Promise.all([api('/analises'), api('/episodios').catch(() => [])]);
  const c = a.canal;
  const vids = a.videos;
  const recentes = eps.filter((e) => e.status !== 'rascunho').slice(0, 8);

  tela.innerHTML = `
    <header class="cabeca">
      <div><h1>Análises</h1><p>O que decide um Short: <b>continuaram assistindo</b> (meta 80%), o segundo em que as pessoas saem, e o tema. Compare sempre com o normal do próprio canal.</p></div>
      <div class="acoes"><button class="btn primario" data-an="sincronizar">${ic('girar', 'p')}Coletar do YouTube</button></div>
    </header>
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
      if (el.dataset.an === 'sincronizar') await sincronizar(ctx, el);
      else if (el.dataset.an === 'numeros') abrirForm(ctx, id, formNumeros(ctx, vids.find((v) => v.episodio_id === id)));
      else if (el.dataset.an === 'ficha') abrirForm(ctx, id, await formFicha(ctx, id, a.variaveis));
      else if (el.dataset.an === 'curva') abrirForm(ctx, id, formCurva(ctx, id));
      else if (el.dataset.an === 'salvar-numeros') await salvarNumeros(ctx, id);
      else if (el.dataset.an === 'salvar-ficha') await salvarFicha(ctx, id);
      else if (el.dataset.an === 'salvar-curva') await salvarCurva(ctx, id);
      else if (el.dataset.an === 'vizinhos') await compararVizinhos(ctx);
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
