// Integração: o Grok (prompt, novidades, manual e o que ele está fazendo na API)
// e as contas conectadas (YouTube, TikTok, Instagram).
// Layout: tudo alinhado à esquerda, um bloco embaixo do outro; etiquetas de mesmo
// tamanho no começo da linha.

const BASE = `${location.origin}`;
const sim = (ok, texto) => `<span class="tag ${ok ? 'verde' : 'laranja'}" style="display:inline-block;width:120px;text-align:center">${texto}</span>`;
const etq = (texto, cor = '', largura = 72) => `<span class="tag ${cor}" style="display:inline-block;width:${largura}px;text-align:center">${texto}</span>`;
const COR_METODO = { GET: 'azul', POST: 'verde', PUT: 'amarela', PATCH: 'amarela', DELETE: 'vermelha' };
const corStatus = (s) => (s >= 500 ? 'vermelha' : s === 401 || s === 403 ? 'laranja' : s >= 400 ? 'amarela' : 'verde');
const PERIODO = { horas: 24 };
let relogioAtividade = null;

export async function telaIntegracao(ctx) {
  const { api, esc, ic, tela } = ctx;
  const [d, at] = await Promise.all([api('/integracao'), api(`/integracao/atividade?horas=${PERIODO.horas}`)]);
  const e = d.estado;
  const linha = (etiqueta, texto) => `<div style="display:flex;gap:8px;align-items:center;margin:6px 0">${etiqueta}<span>${texto}</span></div>`;
  const link = (rotulo, url) => `<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:6px 0">
      <a class="btn p" href="${esc(url)}" target="_blank" rel="noopener">${ic('externo', 'p')}${esc(rotulo)}</a>
      <code>${esc(BASE + url)}</code>
      <button class="btn p" data-copiar="${esc(BASE + url)}">${ic('copiar', 'p')}Copiar</button></div>`;
  const hora = (iso) => (iso ? new Date(iso).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'medium' }) : '—');

  tela.innerHTML = `
    <header class="cabeca" style="min-height:96px">
      <div><h1>Integração</h1><p>O Grok (prompt, novidades, manual e o que ele está fazendo na API) e as contas conectadas ao estúdio.</p></div>
    </header>

    <section class="cartao secao">
      <h2>Grok (agente)</h2>
      <p class="dica">Mande <b>só este link</b> para o Grok. Ali estão as instruções completas, as novidades, as regras e todas as ${d.api.rotas} rotas da API. Ele confere sozinho, no começo de cada sessão e uma vez por dia, se algo mudou. Só funciona neste PC (127.0.0.1).</p>
      ${link('Manual do Grok', d.api.manual)}
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:6px 0">
        <span class="tag roxa" style="display:inline-block;width:120px;text-align:center">versão ${esc(d.versao.versao)}</span>
        <span class="dica">atualizado em ${esc(d.versao.atualizado_em)} · o Grok confere em <code>${esc(BASE)}/grok/versao</code></span></div>
      <div style="margin:8px 0"><button class="btn p" data-copiar="${esc(`Leia e siga as instruções de ${BASE}/grok . No começo de cada sessão e uma vez por dia, abra ${BASE}/grok/versao; se a versão mudou, releia o manual.`)}">${ic('copiar', 'p')}Copiar mensagem para o Grok</button></div>
      ${link('OpenAPI do agente (JSON)', d.api.openapi)}
      ${linha(sim(!e.grok.token_exigido, e.grok.token_exigido ? 'pede token' : 'sem token'), e.grok.token_exigido ? 'O agente precisa mandar o cabeçalho X-Estudio-Token.' : 'O painel aceita o agente sem token (só neste PC).')}
    </section>

    <section class="cartao secao" id="atividade-grok">${htmlAtividade(at, esc, hora)}</section>

    <section class="cartao secao">
      <h2>Prompt do Grok</h2>
      <p class="dica">Cole no começo da conversa com o Grok. Sempre que algo muda para o agente, este texto e as novidades abaixo são atualizados.</p>
      <div style="margin:8px 0"><button class="btn p primario" data-copiar-prompt="1">${ic('copiar', 'p')}Copiar prompt</button></div>
      <textarea id="prompt-grok" rows="14" readonly style="width:100%;font-family:ui-monospace,Consolas,monospace;font-size:13px">${esc(d.prompt || '')}</textarea>
    </section>

    <section class="cartao secao">
      <h2>Novidades para o Grok</h2>
      ${(d.novidades || []).map((n) => `<div style="margin:10px 0">
        <div style="display:flex;gap:8px;align-items:center">${etq(esc(n.data), 'roxa', 104)}<b>${esc(n.titulo)}</b></div>
        <ul style="margin:6px 0 0 18px;padding:0">${n.itens.map((i) => `<li>${esc(i).replace(/`([^`]+)`/g, '<code>$1</code>')}</li>`).join('')}</ul></div>`).join('') || '<p class="dica">Nenhuma novidade registrada.</p>'}
      <p class="sobre" style="margin-top:14px">Instruções completas</p>
      ${d.documentos.map((doc) => `<div style="margin:8px 0">
        <a href="${esc(doc.url)}" target="_blank" rel="noopener"><b>${esc(doc.titulo)}</b></a>
        <span class="dica" style="display:block">${esc(doc.descricao)}</span></div>`).join('')}
    </section>

    <section class="cartao secao">
      <h2>YouTube · ${esc(e.youtube.canal)}</h2>
      ${linha(sim(e.youtube.analytics, e.youtube.analytics ? 'conectado' : 'falta login'), 'Estatísticas (YouTube Analytics)')}
      ${linha(sim(e.youtube.leitura_do_canal, e.youtube.leitura_do_canal ? 'conectado' : 'falta login'), 'Leitura do canal (comentários e vídeos)')}
      ${linha(sim(e.youtube.publicacao, e.youtube.publicacao ? 'conectado' : 'falta login'), 'Envio de vídeos (sobe como privado até a auditoria do Google)')}
    </section>

    <section class="cartao secao">
      <h2>TikTok · ${esc(e.tiktok.canal)}</h2>
      ${linha(sim(e.tiktok.chaves, e.tiktok.chaves ? 'chaves ok' : 'sem chaves'), 'App do Sandbox (Client Key e Secret)')}
      ${linha(sim(e.tiktok.conectado, e.tiktok.conectado ? 'conectado' : 'desconectado'), `Conta ${esc(e.tiktok.conta || '')} · envio de rascunho e estatísticas`)}
      <div style="margin-top:8px"><a class="btn p" href="#/analises">Abrir Análises › TikTok</a></div>
    </section>

    <section class="cartao secao">
      <h2>Instagram · ${esc(e.instagram.canal)}</h2>
      ${linha(sim(false, 'não ligado'), esc(e.instagram.situacao))}
      <div style="margin-top:8px"><a class="btn p" href="#/analises">Abrir Análises › Instagram</a></div>
    </section>`;

  const redesenharAtividade = async () => {
    if (!location.hash.includes('integracao')) { clearInterval(relogioAtividade); relogioAtividade = null; return; }
    const novo = await api(`/integracao/atividade?horas=${PERIODO.horas}`).catch(() => null);
    const alvo = document.getElementById('atividade-grok');
    if (novo && alvo) alvo.innerHTML = htmlAtividade(novo, esc, hora);
  };
  clearInterval(relogioAtividade);
  relogioAtividade = setInterval(redesenharAtividade, 15000);      // acompanha ao vivo enquanto a tela está aberta

  tela.onclick = async (ev) => {
    const per = ev.target.closest('[data-periodo]');
    if (per) { PERIODO.horas = Number(per.dataset.periodo); await redesenharAtividade(); return; }
    if (ev.target.closest('[data-atualizar-atividade]')) { await redesenharAtividade(); return; }
    if (ev.target.closest('[data-copiar-prompt]')) {
      navigator.clipboard?.writeText(document.getElementById('prompt-grok').value).then(() => ctx.avisar('Prompt copiado.', 'bom'));
      return;
    }
    const b = ev.target.closest('[data-copiar]');
    if (!b) return;
    navigator.clipboard?.writeText(b.dataset.copiar).then(() => ctx.avisar('Link copiado.', 'bom'));
  };
}

function htmlAtividade(a, esc, hora) {
  const periodos = [[1, '1 h'], [24, '24 h'], [168, '7 dias']];
  const botoes = periodos.map(([h, r]) => `<button class="btn p ${a.horas === h ? 'primario' : ''}" data-periodo="${h}">${r}</button>`).join('');
  const resumo = `<div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:8px 0">
      ${etq(`${a.total} chamadas`, 'azul', 120)}${etq(`${a.leituras} leituras`, '', 120)}${etq(`${a.escritas} ações`, 'roxa', 120)}
      ${etq(`${a.erros} erros`, a.erros ? 'vermelha' : 'verde', 120)}${etq(`${a.negadas} negadas`, a.negadas ? 'laranja' : 'verde', 120)}</div>
    <p class="dica" style="margin:4px 0">Última chamada: <b>${hora(a.ultima_chamada)}</b>${a.agentes.length ? ` · agente: ${esc(a.agentes.join(', '))}` : ''}${a.origens.length ? ` · origem: ${esc(a.origens.join(', '))}` : ''}</p>`;
  const grupos = Object.entries(a.por_grupo || {}).map(([g, n]) => `${esc(g)} <b>${n}</b>`).join(' · ');
  const tarefas = (a.tarefas || []).map((t) => `<div style="display:flex;gap:8px;align-items:center;margin:4px 0">
      ${etq(`${t.chamadas}×`, 'roxa')}<span><b>${esc(t.tarefa)}</b> <span class="dica">${hora(t.inicio)} → ${hora(t.fim)}</span></span></div>`).join('');
  const rotas = (a.rotas || []).slice(0, 12).map((r) => `<div style="display:flex;gap:8px;align-items:center;margin:4px 0">
      ${etq(esc(r.metodo), COR_METODO[r.metodo] || '')}${etq(`${r.chamadas}×`)}
      <code>${esc(r.rota)}</code><span class="dica">${r.ms_medio} ms${r.erros ? ` · ${r.erros} erro(s)` : ''}${r.negadas ? ` · ${r.negadas} negada(s)` : ''}</span></div>`).join('');
  const ultimas = (a.ultimas || []).slice(0, 30).map((l) => `<div style="display:flex;gap:8px;align-items:center;margin:3px 0;flex-wrap:wrap">
      ${etq(new Date(l.em).toLocaleTimeString('pt-BR'), '', 80)}${etq(esc(l.metodo), COR_METODO[l.metodo] || '')}${etq(String(l.status), corStatus(l.status), 56)}
      <code>${esc(l.caminho)}</code><span class="dica">${l.ms} ms${l.tarefa ? ` · ${esc(l.tarefa)}` : ''}</span></div>`).join('');
  return `<h2>Atividade do Grok</h2>
    <p class="dica">Cada chamada do agente à API, inclusive as que a segurança negou. Atualiza sozinho a cada 15 s enquanto esta tela está aberta.</p>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin:8px 0">${botoes}<button class="btn p" data-atualizar-atividade="1">Atualizar</button></div>
    ${a.total ? `${resumo}
      ${grupos ? `<p class="dica" style="margin:4px 0">Por área: ${grupos}</p>` : ''}
      ${tarefas ? `<p class="sobre" style="margin-top:12px">O que ele disse que estava fazendo</p>${tarefas}` : '<p class="dica">O Grok ainda não mandou a intenção (cabeçalho X-Estudio-Tarefa).</p>'}
      <p class="sobre" style="margin-top:12px">Rotas mais usadas</p>${rotas}
      <p class="sobre" style="margin-top:12px">Últimas chamadas</p>${ultimas}`
    : `<p class="dica">Nenhuma chamada do agente neste período.</p>`}`;
}
