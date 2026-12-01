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
// Console do Grok: ao vivo (pergunta a cada 2 s só pelas linhas novas) + histórico.
const CONSOLE = { ultimo: 0, primeiro: 0, pausado: false, soProblemas: false, busca: '', timer: null,
                  ultimaTarefa: null, temMais: false };
const CORES_CONSOLE = { GET: '#7cb7ff', POST: '#7ee2a8', PUT: '#ffd479', PATCH: '#ffd479', DELETE: '#ff8a8a' };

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
        <span class="tag roxa" style="display:inline-block;width:170px;text-align:center">versão ${esc(d.versao.versao)}</span>
        <span class="dica">atualizado em ${esc(d.versao.atualizado_em)} · o Grok confere em <code>${esc(BASE)}/grok/versao</code></span></div>
      <div style="margin:8px 0"><button class="btn p" data-copiar="${esc(`Leia e siga as instruções de ${BASE}/grok . No começo de cada sessão e uma vez por dia, abra ${BASE}/grok/versao; se a versão mudou, releia o manual.`)}">${ic('copiar', 'p')}Copiar mensagem para o Grok</button></div>
      ${link('OpenAPI do agente (JSON)', d.api.openapi)}
      ${linha(sim(!e.grok.token_exigido, e.grok.token_exigido ? 'pede token' : 'sem token'), e.grok.token_exigido ? 'O agente precisa mandar o cabeçalho X-Estudio-Token.' : 'O painel aceita o agente sem token (só neste PC).')}
    </section>

    <section class="cartao secao" id="credenciais-grok">${htmlCredenciais(null, esc, ic)}</section>

    <section class="cartao secao">
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
        <h2 style="margin:0">Console do Grok</h2><span id="cg-estado"></span></div>
      <p class="dica">Cada chamada do Grok à API, em tempo real, e o histórico. Role para cima e use "Carregar anteriores" para ver o passado.</p>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:8px 0">
        <button class="btn p" data-cg="pausar" id="cg-pausar">Pausar</button>
        <button class="btn p" data-cg="problemas" id="cg-problemas">Só erros e negadas</button>
        <input id="cg-busca" placeholder="filtrar: rota, tarefa ou agente" style="width:260px">
        <button class="btn p" data-cg="limpar">Limpar a tela</button>
      </div>
      <div id="cg-caixa" style="background:#15131b;color:#e9e6f2;font-family:ui-monospace,Consolas,monospace;font-size:12.5px;line-height:1.55;height:380px;overflow:auto;border-radius:10px;padding:10px 12px;text-align:left">
        <div id="cg-antigas" style="margin-bottom:6px"></div><div id="cg-linhas"></div></div>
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

  await iniciarConsole(api, esc);

  const cartaoCred = async (mostrar) => {
    const c = await api(`/integracao/credenciais?mostrar=${mostrar ? 1 : 0}`);
    document.getElementById('credenciais-grok').innerHTML = htmlCredenciais(c, esc, ic, mostrar);
  };

  tela.onclick = async (ev) => {
    const cr = ev.target.closest('[data-cred]');
    if (cr) {
      try {
        const acao = cr.dataset.cred;
        if (acao === 'mostrar') await cartaoCred(true);
        else if (acao === 'ocultar') await cartaoCred(false);
        else if (acao === 'gerar-leitura' || acao === 'gerar-token') {
          const campo = acao === 'gerar-token' ? 'token' : 'leitura';
          const aviso = campo === 'token'
            ? 'Gerar um TOKEN novo para o Grok? O atual para de funcionar na hora: atualize o token-agente.txt do PC e o que o Grok usa.'
            : 'Gerar uma CHAVE DE LEITURA nova? Links com a chave antiga param de funcionar na hora.';
          if (!window.confirm(aviso)) return;
          await api(`/integracao/credenciais/${campo}/gerar`, { metodo: 'POST' });
          ctx.avisar(campo === 'token' ? 'Token novo gerado. Copie e atualize o Grok.' : 'Chave de leitura nova gerada.', 'bom');
          await cartaoCred(true);
        }
      } catch (e) { ctx.avisar(e.message, 'erro'); }
      return;
    }
    const cg = ev.target.closest('[data-cg]');
    if (cg) { await acaoConsole(cg.dataset.cg, api, esc); return; }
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


// ----------------------------------------------------------------- console do Grok
function linhaConsole(l, esc) {
  const t = new Date(l.em).toLocaleTimeString('pt-BR');
  const st = l.status >= 500 ? '#ff6b6b' : l.status === 401 || l.status === 403 ? '#ffb86b' : l.status >= 400 ? '#ffd479' : '#7ee2a8';
  let cab = '';
  if (l.tarefa && l.tarefa !== CONSOLE.ultimaTarefa) {
    cab = `<div style="color:#c9a7ff;margin-top:6px">▶ ${esc(l.tarefa)}${l.agente ? ` <span style="color:#8b8799">(${esc(l.agente)})</span>` : ''}</div>`;
  }
  if (l.tarefa) CONSOLE.ultimaTarefa = l.tarefa;
  return `${cab}<div style="white-space:pre-wrap;word-break:break-all"><span style="color:#8b8799">${t}</span>  `
    + `<span style="display:inline-block;width:52px;color:${CORES_CONSOLE[l.metodo] || '#e9e6f2'}">${esc(l.metodo)}</span>`
    + `<span style="display:inline-block;width:34px;color:${st}">${l.status}</span>`
    + `${esc(l.caminho)} <span style="color:#8b8799">${l.ms} ms · ${esc(l.agente || l.origem || '')}</span></div>`;
}

function filtrosConsole() {
  return `&limite=200&so_problemas=${CONSOLE.soProblemas}&busca=${encodeURIComponent(CONSOLE.busca)}`;
}

function estadoConsole() {
  const el = document.getElementById('cg-estado');
  if (!el) return;
  el.innerHTML = CONSOLE.pausado
    ? '<span class="tag laranja" style="display:inline-block;width:96px;text-align:center">pausado</span>'
    : '<span class="tag verde" style="display:inline-block;width:96px;text-align:center">● ao vivo</span>';
  document.getElementById('cg-pausar').textContent = CONSOLE.pausado ? 'Retomar' : 'Pausar';
  document.getElementById('cg-problemas').classList.toggle('primario', CONSOLE.soProblemas);
}

function botaoAntigas(esc) {
  const el = document.getElementById('cg-antigas');
  if (el) el.innerHTML = CONSOLE.temMais
    ? `<button class="btn p" data-cg="antigas" style="font-family:inherit">Carregar anteriores</button>`
    : '<span style="color:#8b8799">— início do histórico —</span>';
}

async function iniciarConsole(api, esc) {
  clearInterval(CONSOLE.timer);
  CONSOLE.ultimaTarefa = null;
  const d = await api(`/integracao/console?${filtrosConsole().slice(1)}`).catch(() => null);
  const caixa = document.getElementById('cg-caixa');
  const alvo = document.getElementById('cg-linhas');
  if (!d || !alvo) return;
  alvo.innerHTML = d.linhas.length ? d.linhas.map((l) => linhaConsole(l, esc)).join('')
    : '<div style="color:#8b8799">Nenhuma chamada do Grok ainda. Quando ele começar, as linhas aparecem aqui.</div>';
  CONSOLE.ultimo = d.linhas.length ? d.linhas[d.linhas.length - 1].id : d.ultimo_id;
  CONSOLE.primeiro = d.linhas.length ? d.linhas[0].id : 0;
  CONSOLE.temMais = d.tem_mais_antigas;
  botaoAntigas(esc);
  caixa.scrollTop = caixa.scrollHeight;
  estadoConsole();
  const busca = document.getElementById('cg-busca');
  busca.value = CONSOLE.busca;
  busca.onkeydown = async (ev) => { if (ev.key === 'Enter') { CONSOLE.busca = busca.value.trim(); await iniciarConsole(api, esc); } };
  CONSOLE.timer = setInterval(() => novasNoConsole(api, esc), 2000);
}

async function novasNoConsole(api, esc) {
  if (!location.hash.includes('integracao')) { clearInterval(CONSOLE.timer); return; }
  if (CONSOLE.pausado) return;
  const d = await api(`/integracao/console?desde=${CONSOLE.ultimo}${filtrosConsole()}`).catch(() => null);
  const caixa = document.getElementById('cg-caixa');
  const alvo = document.getElementById('cg-linhas');
  if (!d || !alvo || !d.linhas.length) return;
  const noFim = caixa.scrollHeight - caixa.scrollTop - caixa.clientHeight < 40;   // só rola se você está no fim
  if (!CONSOLE.primeiro) alvo.innerHTML = '';
  alvo.insertAdjacentHTML('beforeend', d.linhas.map((l) => linhaConsole(l, esc)).join(''));
  CONSOLE.ultimo = d.linhas[d.linhas.length - 1].id;
  if (!CONSOLE.primeiro) CONSOLE.primeiro = d.linhas[0].id;
  if (noFim) caixa.scrollTop = caixa.scrollHeight;
}

async function acaoConsole(acao, api, esc) {
  if (acao === 'pausar') { CONSOLE.pausado = !CONSOLE.pausado; estadoConsole(); return; }
  if (acao === 'problemas') { CONSOLE.soProblemas = !CONSOLE.soProblemas; await iniciarConsole(api, esc); return; }
  if (acao === 'limpar') { document.getElementById('cg-linhas').innerHTML = ''; CONSOLE.temMais = true; botaoAntigas(esc); return; }
  if (acao === 'antigas') {
    const caixa = document.getElementById('cg-caixa');
    const alvo = document.getElementById('cg-linhas');
    const ref = CONSOLE.primeiro || CONSOLE.ultimo + 1;
    const d = await api(`/integracao/console?antes=${ref}${filtrosConsole()}`).catch(() => null);
    if (!d) return;
    const altura = caixa.scrollHeight;
    const guardada = CONSOLE.ultimaTarefa;
    CONSOLE.ultimaTarefa = null;
    alvo.insertAdjacentHTML('afterbegin', d.linhas.map((l) => linhaConsole(l, esc)).join(''));
    CONSOLE.ultimaTarefa = guardada;
    if (d.linhas.length) CONSOLE.primeiro = d.linhas[0].id;
    CONSOLE.temMais = d.tem_mais_antigas;
    botaoAntigas(esc);
    caixa.scrollTop = caixa.scrollHeight - altura;           // mantém a posição de leitura
  }
}


// ----------------------------------------------------------------- credenciais do Grok (só o Julio)
function htmlCredenciais(c, esc, ic, mostrar = false) {
  const titulo = `<h2>Acesso do Grok</h2>
    <p class="dica">Endereço, chave de leitura e token que o Grok usa. Só você vê e troca isto: o Grok não tem acesso a esta parte.</p>`;
  if (!c) {
    return `${titulo}<div style="margin-top:8px"><button class="btn p" data-cred="mostrar">${ic('externo', 'p')}Mostrar credenciais</button></div>`;
  }
  const copiar = (v, rotulo = 'Copiar') => v ? `<button class="btn p" data-copiar="${esc(v)}">${ic('copiar', 'p')}${rotulo}</button>` : '';
  const linha = (rotulo, conteudo, extra = '') => `<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:8px 0">
      <span class="tag roxa" style="display:inline-block;width:150px;text-align:center">${rotulo}</span>${conteudo}${extra}</div>`;
  const origem = (x) => x.definido ? `<span class="dica">${x.origem === 'painel' ? `gerado no painel${x.gerado_em ? ' em ' + new Date(x.gerado_em).toLocaleString('pt-BR') : ''}` : 'do .env do servidor'}</span>` : '<span class="dica">não definido</span>';
  return `${titulo}
    ${linha('manual (internet)', c.endereco ? `<code>${esc(c.manual)}</code>` : '<span class="dica">sem endereço público configurado</span>', copiar(c.endereco ? c.manual : ''))}
    ${linha('manual (Tailscale)', `<code>${esc(c.rede_tailscale)}</code>`, copiar(c.rede_tailscale))}
    ${linha('chave de leitura', `<code>${esc(c.leitura.valor || '—')}</code>`, `${mostrar ? copiar(c.leitura.valor) : ''}${origem(c.leitura)}`)}
    ${c.exemplo_leitura && mostrar ? linha('exemplo de leitura', `<code style="word-break:break-all">${esc(c.exemplo_leitura)}</code>`, copiar(c.exemplo_leitura)) : ''}
    ${linha('token (ações)', `<code>${esc(c.token.valor || '—')}</code>`, `${mostrar ? copiar(c.token.valor) : ''}${origem(c.token)}`)}
    <p class="dica" style="margin:6px 0">Para ler, o Grok põe <code>?chave=</code> na URL. Para agir, manda o token no cabeçalho <code>X-Estudio-Token</code>. No PC, o token fica em <code>%LOCALAPPDATA%\\e-se-fosse\\token-agente.txt</code>.</p>
    <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:10px">
      ${mostrar ? `<button class="btn p" data-cred="ocultar">Ocultar</button>` : `<button class="btn p" data-cred="mostrar">Mostrar</button>`}
      <button class="btn p" data-cred="gerar-leitura">Gerar nova chave de leitura</button>
      <button class="btn p" data-cred="gerar-token">Gerar novo token do Grok</button>
    </div>`;
}
