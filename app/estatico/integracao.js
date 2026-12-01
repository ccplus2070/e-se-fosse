// Integração: o que está conectado (YouTube, TikTok, Instagram) e o Grok com a
// biblioteca da API e as instruções completas num link só (/grok).
// Layout: tudo alinhado à esquerda, um bloco embaixo do outro.

const BASE = `${location.origin}`;
const sim = (ok, texto) => `<span class="tag ${ok ? 'verde' : 'laranja'}" style="display:inline-block;width:120px;text-align:center">${texto}</span>`;

export async function telaIntegracao(ctx) {
  const { api, esc, ic, tela } = ctx;
  const d = await api('/integracao');
  const e = d.estado;
  const linha = (etiqueta, texto) => `<div style="display:flex;gap:8px;align-items:center;margin:6px 0">${etiqueta}<span>${texto}</span></div>`;
  const link = (rotulo, url) => `<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:6px 0">
      <a class="btn p" href="${esc(url)}" target="_blank" rel="noopener">${ic('externo', 'p')}${esc(rotulo)}</a>
      <code>${esc(BASE + url)}</code>
      <button class="btn p" data-copiar="${esc(BASE + url)}">${ic('copiar', 'p')}Copiar</button></div>`;

  tela.innerHTML = `
    <header class="cabeca" style="min-height:96px">
      <div><h1>Integração</h1><p>As contas conectadas ao estúdio e o manual do Grok: instruções completas e a biblioteca da API num link só.</p></div>
    </header>

    <section class="cartao secao">
      <h2>Grok (agente)</h2>
      <p class="dica">Mande este link para o Grok: ali estão o guia, as regras, as metas e todas as ${d.api.rotas} rotas da API, em ${d.api.grupos} grupos. Ele só funciona neste PC (127.0.0.1).</p>
      ${link('Manual do Grok', d.api.manual)}
      ${link('OpenAPI do agente (JSON)', d.api.openapi)}
      ${linha(sim(!e.grok.token_exigido, e.grok.token_exigido ? 'pede token' : 'sem token'), e.grok.token_exigido ? 'O agente precisa mandar o cabeçalho X-Estudio-Token.' : 'O painel aceita o agente sem token (só neste PC).')}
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

  tela.onclick = (ev) => {
    const b = ev.target.closest('[data-copiar]');
    if (!b) return;
    navigator.clipboard?.writeText(b.dataset.copiar).then(() => ctx.avisar('Link copiado.', 'bom'));
  };
}
