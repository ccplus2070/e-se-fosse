"""Integração: o que está ligado (YouTube, TikTok, Instagram, Grok) e a biblioteca da API.

A página /grok é o "manual" do Grok num link só: as instruções completas
(docs/*.md convertidos para HTML aqui mesmo, sem dependência nova) e a
biblioteca da API do agente (todas as rotas /api/agente com o que fazem), além
do OpenAPI filtrado em /api/agente/openapi.json para ele ler por programa.
Nenhum documento daqui tem chave ou dado pessoal.
"""
from __future__ import annotations

import html
import re
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[2]

# nome curto -> (arquivo, título, para quê)
DOCUMENTOS = {
    "prompt": ("docs/PROMPT-GROK.md", "Prompt do Grok", "A instrução oficial para colar no começo da conversa com o Grok"),
    "novidades": ("docs/GROK-NOVIDADES.md", "Novidades para o Grok", "O que mudou para o agente, do mais novo para o mais antigo"),
    "grokbot": ("docs/GROKBOT.md", "Guia do Grok", "Como ligar, comandos, o que pode e não pode, análises e gerentes"),
    "regras": ("docs/PROMPT-AGENTES.md", "Regras do canal", "As regras que nenhum agente pode quebrar (seção 2)"),
    "analises": ("docs/ANALISES.md", "Ritmo, conferência e análises", "Metas de vídeo, conferência automática, portal, gerentes"),
    "aceitacao": ("docs/ACEITACAO-GROKBOT.md", "Checklist de aceitação", "Como conferir que a integração do Grok funciona"),
    "implementacoes": ("IMPLEMENTACOES-GROKBOT.md", "Especificação técnica", "Detalhes de cada rota e decisão de projeto"),
}


def documento(nome: str) -> tuple[str, str]:
    if nome not in DOCUMENTOS:
        raise KeyError(nome)
    arq, titulo, _ = DOCUMENTOS[nome]
    caminho = RAIZ / arq
    if not caminho.exists():
        return titulo, f"# {titulo}\n\n(arquivo {arq} não encontrado)"
    texto = caminho.read_text("utf-8")
    if nome == "prompt":                       # texto para colar: mostra como está, sem virar lista
        return titulo, f"# {titulo}\n\nCole no começo da conversa com o Grok.\n\n```\n{texto.strip()}\n```"
    return titulo, texto


LOCAL = "http://127.0.0.1:8810"
SERVIDOR = "http://100.80.78.66:8810"
PUBLICO = "https://estudio.roterizacao.cloud"   # endereço na internet (túnel servidor-24)     # o estúdio oficial (servidor .24, rede do Tailscale)


def prompt_do_grok(base: str = LOCAL) -> str:
    """O prompt oficial (docs/PROMPT-GROK.md), com o endereço por onde o Grok chegou."""
    arq = RAIZ / "docs" / "PROMPT-GROK.md"
    texto = arq.read_text("utf-8").strip() if arq.exists() else ""
    for antigo in (PUBLICO, LOCAL, SERVIDOR):                # o prompt cita o servidor; mostra o endereço por onde o Grok chegou
        if base != antigo:
            texto = texto.replace(antigo, base)
    return texto


def novidades(limite: int = 6) -> list[dict[str, Any]]:
    """Entradas de docs/GROK-NOVIDADES.md: "## data · título" seguido dos itens."""
    arq = RAIZ / "docs" / "GROK-NOVIDADES.md"
    if not arq.exists():
        return []
    saida: list[dict[str, Any]] = []
    for bloco in re.split(r"^## ", arq.read_text("utf-8"), flags=re.M)[1:]:
        linhas = bloco.strip().splitlines()
        data, _, titulo = linhas[0].partition("·")
        itens: list[str] = []
        for l in linhas[1:]:
            if l.startswith("- "):
                itens.append(l[2:].strip())
            elif l.startswith("  ") and itens:
                itens[-1] += " " + l.strip()
        saida.append({"data": data.strip(), "titulo": titulo.strip(), "itens": itens})
    return saida[:limite]


# --------------------------------------------------------------------------- #
# Markdown -> HTML (o básico que os documentos usam)
# --------------------------------------------------------------------------- #

def _inline(t: str) -> str:
    t = html.escape(t, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![*\w])\*([^*\n]+)\*(?!\w)", r"<i>\1</i>", t)
    t = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', t)
    return t


def md_para_html(texto: str) -> str:
    saida: list[str] = []
    linhas = texto.replace("\r\n", "\n").split("\n")
    i = 0
    lista: str | None = None

    def fechar_lista():
        nonlocal lista
        if lista:
            saida.append(f"</{lista}>")
            lista = None

    while i < len(linhas):
        l = linhas[i]
        if l.startswith("```"):
            fechar_lista()
            bloco = []
            i += 1
            while i < len(linhas) and not linhas[i].startswith("```"):
                bloco.append(linhas[i])
                i += 1
            saida.append("<pre><code>" + html.escape("\n".join(bloco)) + "</code></pre>")
            i += 1
            continue
        if l.strip().startswith("|") and i + 1 < len(linhas) and re.match(r"^\s*\|?[\s:-]+\|", linhas[i + 1]):
            fechar_lista()
            cab = [c.strip() for c in l.strip().strip("|").split("|")]
            corpo = []
            i += 2
            while i < len(linhas) and linhas[i].strip().startswith("|"):
                corpo.append([c.strip() for c in linhas[i].strip().strip("|").split("|")])
                i += 1
            saida.append("<table><thead><tr>" + "".join(f"<th>{_inline(c)}</th>" for c in cab) + "</tr></thead><tbody>"
                         + "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in corpo)
                         + "</tbody></table>")
            continue
        m = re.match(r"^(#{1,4})\s+(.*)", l)
        if m:
            fechar_lista()
            n = len(m.group(1))
            ancora = re.sub(r"[^a-z0-9]+", "-", m.group(2).lower()).strip("-")
            saida.append(f'<h{n} id="{ancora}">{_inline(m.group(2))}</h{n}>')
        elif re.match(r"^\s*[-*]\s+", l):
            if lista != "ul":
                fechar_lista()
                saida.append("<ul>")
                lista = "ul"
            saida.append("<li>" + _inline(re.sub(r"^\s*[-*]\s+", "", l)) + "</li>")
        elif re.match(r"^\s*\d+[.)]\s+", l):
            if lista != "ol":
                fechar_lista()
                saida.append("<ol>")
                lista = "ol"
            saida.append("<li>" + _inline(re.sub(r"^\s*\d+[.)]\s+", "", l)) + "</li>")
        elif l.startswith(">"):
            fechar_lista()
            saida.append("<blockquote>" + _inline(l.lstrip("> ")) + "</blockquote>")
        elif not l.strip():
            fechar_lista()
        else:
            if lista and l.startswith("  "):
                saida[-1] = saida[-1][:-5] + " " + _inline(l.strip()) + "</li>"
            else:
                fechar_lista()
                saida.append("<p>" + _inline(l) + "</p>")
        i += 1
    fechar_lista()
    return "\n".join(saida)


# --------------------------------------------------------------------------- #
# Biblioteca da API do agente
# --------------------------------------------------------------------------- #

def biblioteca(esquema: dict[str, Any]) -> list[dict[str, Any]]:
    """Rotas /api/agente agrupadas pelo primeiro trecho do caminho."""
    grupos: dict[str, list[dict[str, Any]]] = {}
    for caminho, ops in sorted(esquema.get("paths", {}).items()):
        if not caminho.startswith("/api/agente"):
            continue
        grupo = (caminho.removeprefix("/api/agente").strip("/").split("/") or [""])[0] or "geral"
        for metodo, op in ops.items():
            grupos.setdefault(grupo, []).append({"metodo": metodo.upper(), "caminho": caminho,
                                                 "resumo": op.get("summary", ""), "id": op.get("operationId", "")})
    return [{"grupo": g, "rotas": r} for g, r in sorted(grupos.items())]


def openapi_do_agente(esquema: dict[str, Any]) -> dict[str, Any]:
    return {**esquema, "paths": {p: o for p, o in esquema.get("paths", {}).items() if p.startswith("/api/agente")}}


# --------------------------------------------------------------------------- #
# Situação das conexões
# --------------------------------------------------------------------------- #

def _pc() -> dict[str, Any]:
    try:
        from . import pc_noturno
        return pc_noturno.estado()
    except Exception:
        return {"ativo": False}


def estado() -> dict[str, Any]:
    from .. import config
    yt_upload = (config.DADOS / "youtube-token.json").exists()
    try:
        from . import metricas_youtube
        yt_analytics = (config.DADOS / "youtube-analytics-token.json").exists()
        yt_leitura = metricas_youtube.tem_leitura_do_canal()
    except Exception:
        yt_analytics, yt_leitura = False, False
    try:
        from . import tiktok
        tt = tiktok.estado()
    except Exception:
        tt = {"chaves": False, "conectado": False}
    import os
    return {
        "youtube": {"publicacao": yt_upload, "analytics": yt_analytics, "leitura_do_canal": yt_leitura,
                    "canal": "@taesefosse"},
        "tiktok": {**tt, "canal": "@ta.esefosse"},
        "instagram": {"conectado": False, "canal": "@taesefosse", "situacao": "integração ainda não ligada"},
        "pc_noturno": _pc(),
        "grok": {"token_exigido": bool(os.environ.get("ESTUDIO_TOKEN")), "manual": "/grok",
                 "openapi": "/api/agente/openapi.json"},
    }


ESTILO = """<style>
body{font-family:system-ui,Segoe UI,Arial,sans-serif;max-width:960px;margin:32px auto;padding:0 20px;line-height:1.55;color:#1a1a1a}
h1{color:#6c3ec4}h2{margin-top:28px;border-bottom:1px solid #eee;padding-bottom:4px}
code{background:#f3f0fa;padding:1px 5px;border-radius:4px}pre{background:#1e1b26;color:#eee;padding:12px;border-radius:8px;overflow:auto}
pre code{background:none;color:inherit}table{border-collapse:collapse;width:100%;margin:10px 0}
th,td{border-bottom:1px solid #e5e5e5;text-align:left;padding:6px 8px;vertical-align:top;font-size:14px}
.m{display:inline-block;width:56px;text-align:center;border-radius:6px;font-size:12px;font-weight:700;padding:2px 0}
.GET{background:#e3f0ff;color:#1d5fbf}.POST{background:#e6f7ec;color:#17803d}.PUT,.PATCH{background:#fff4dc;color:#9a6700}.DELETE{background:#fde8e8;color:#b42318}
nav a{margin-right:14px;color:#6c3ec4}.dica{color:#666;font-size:14px}
</style>"""


def pagina(titulo: str, corpo: str) -> str:
    return (f"<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><meta name='viewport' "
            f"content='width=device-width, initial-scale=1'><title>{html.escape(titulo)}</title>{ESTILO}</head><body>"
            "<nav><a href='/grok'>Manual do Grok</a><a href='/api/agente/openapi.json'>OpenAPI (JSON)</a>"
            "<a href='/#/integracao'>Voltar ao painel</a></nav>" + corpo + "</body></html>")


def versao(esquema: dict[str, Any]) -> dict[str, Any]:
    """Assinatura do que o Grok precisa saber: muda quando o prompt, as novidades ou as rotas mudam."""
    import hashlib
    rotas = sorted(f"{m.upper()} {p}" for p, ops in esquema.get("paths", {}).items()
                   if p.startswith("/api/agente") for m in ops)
    novas = novidades(3)
    base = prompt_do_grok() + "\n" + "\n".join(rotas) + "\n" + repr(novidades(50))
    return {"versao": hashlib.sha256(base.encode("utf-8")).hexdigest()[:12],
            "atualizado_em": novas[0]["data"] if novas else "",
            "ultimas_novidades": [f"{n['data']} · {n['titulo']}" for n in novas],
            "rotas": len(rotas), "manual": "/grok", "manual_texto": "/grok.md",
            "como_usar": "Guarde 'versao'. Se mudar, releia /grok (ou /grok.md) antes de continuar."}


def manual_texto(esquema: dict[str, Any], base: str = LOCAL) -> str:
    """O manual inteiro em Markdown simples: o jeito mais fácil de um agente ler."""
    v = versao(esquema)
    partes = [f"# Manual do Grok · Tá, E Se Fosse! (versão {v['versao']}, atualizado em {v['atualizado_em']})", "",
              "## Suas instruções", "", prompt_do_grok(base), "",
              "## Como se manter atualizado", "",
              "- No começo de cada sessão e uma vez por dia: GET " + base + "/grok/versao.",
              "- Se o campo 'versao' mudou desde a última vez, releia este manual inteiro antes de continuar.", "",
              "## Novidades recentes", ""]
    for n in novidades(5):
        partes.append(f"### {n['data']} · {n['titulo']}")
        partes += [f"- {i}" for i in n["itens"]]
        partes.append("")
    partes += ["## Documentos completos", ""]
    partes += [f"- {t}: {base}/grok/doc/{n} — {d}" for n, (_, t, d) in DOCUMENTOS.items()]
    partes += ["", f"## Biblioteca da API ({v['rotas']} rotas; esquema em /api/agente/openapi.json)", ""]
    for g in biblioteca(esquema):
        partes.append(f"### {g['grupo']}")
        partes += [f"- {r['metodo']} {r['caminho']} — {r['resumo']}" for r in g["rotas"]]
        partes.append("")
    return "\n".join(partes)


def pagina_manual(esquema: dict[str, Any], base: str = LOCAL) -> str:
    docs = "".join(f"<li><a href='/grok/doc/{n}'><b>{html.escape(t)}</b></a> — {html.escape(d)}</li>"
                   for n, (_, t, d) in DOCUMENTOS.items())
    bib = biblioteca(esquema)
    total = sum(len(g["rotas"]) for g in bib)
    tabela = "".join(
        f"<h3 id='api-{g['grupo']}'>{html.escape(g['grupo'])}</h3><table>" + "".join(
            f"<tr><td style='width:64px'><span class='m {r['metodo']}'>{r['metodo']}</span></td>"
            f"<td><code>{html.escape(r['caminho'])}</code></td><td>{html.escape(r['resumo'])}</td></tr>"
            for r in g["rotas"]) + "</table>" for g in bib)
    v = versao(esquema)
    corpo = (
        "<h1>Manual do Grok · Tá, E Se Fosse! Estúdio</h1>"
        f"<p class='dica'>Versão <code>{v['versao']}</code> · atualizado em {html.escape(v['atualizado_em'])}. "
        "Confira <a href='/grok/versao'>/grok/versao</a> no começo de cada sessão e uma vez por dia: se a versão mudou, "
        "releia esta página. Versão em texto: <a href='/grok.md'>/grok.md</a>.</p>"
        "<h2>Suas instruções</h2><pre><code>" + html.escape(prompt_do_grok(base)) + "</code></pre>"
        "<h2>Novidades recentes</h2>" + "".join(
            f"<h3>{html.escape(n['data'])} · {html.escape(n['titulo'])}</h3><ul>"
            + "".join(f"<li>{_inline(i)}</li>" for i in n["itens"]) + "</ul>" for n in novidades(3)) +
        "<p class='dica'>Tudo o que o agente precisa para trabalhar no painel: instruções e a biblioteca da API. "
        f"O estúdio responde em <code>{html.escape(base)}</code>. Toda rota do agente começa com "
        "<code>/api/agente</code>; com <code>ESTUDIO_TOKEN</code> ligado, mande o cabeçalho <code>X-Estudio-Token</code>.</p>"
        "<h2>Comece por aqui</h2><ol>"
        "<li>Siga o <a href='/grok/doc/prompt'>Prompt do Grok</a> e veja as <a href='/grok/doc/novidades'>Novidades</a>.</li>"
        "<li>Identifique-se em toda chamada: <code>X-Estudio-Agente: grok</code> e <code>X-Estudio-Tarefa: o que está fazendo</code> "
        "(no estudio.ps1: <code>$env:ESTUDIO_AGENTE</code> e <code>$env:ESTUDIO_TAREFA</code>). O Julio acompanha em Integração.</li>"
        "<li>Leia o <a href='/grok/doc/grokbot'>Guia do Grok</a> e as <a href='/grok/doc/regras'>Regras do canal</a>.</li>"
        "<li>Rode <code>GET /api/agente/diagnostico</code> antes de qualquer trabalho.</li>"
        "<li>Para propor melhorias: <code>GET /api/agente/consultoria/papeis</code> → <code>/consultoria/contexto</code> → "
        "<code>POST /consultoria/relatorios</code>.</li>"
        "<li>Aprovar, publicar e enviar ao TikTok é sempre do Julio, no painel.</li></ol>"
        f"<h2>Instruções completas</h2><ul>{docs}</ul>"
        f"<h2>Biblioteca da API ({total} rotas)</h2>"
        "<p class='dica'>Esquema completo para ler por programa: <a href='/api/agente/openapi.json'>/api/agente/openapi.json</a>.</p>"
        + tabela)
    return pagina("Manual do Grok", corpo)
