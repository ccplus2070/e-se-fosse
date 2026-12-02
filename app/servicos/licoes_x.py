"""Lições do X: lê posts de criadores que ensinam engajamento e tira a TÉCNICA, nunca o conteúdo.

Dois caminhos (decisão do Julio, 02/12/2026):
- PERFIS: grátis. Os posts recentes de cada perfil vêm da FxTwitter (api.fxtwitter.com, projeto
  aberto FxEmbed, sem chave; não é do X e pode mudar ou cair). Os de mais engajamento vão para
  a IA do próprio estúdio (a mesma do roteiro, com reserva), que tira as técnicas.
- PESQUISA AMPLA: a FxTwitter não busca por assunto (devolve 503), então vai pela API da xAI,
  ferramenta `x_search` (~US$ 5 por mil posts + texto, anotado no `gastos.registrar_gasto`).

Cada lição tem um estado: nova → testando → aprovada | descartada. As que estão "testando"
entram no prompt do roteirista (no máximo 3) e o roteiro guarda quais usou em
`tecnicas_teste`, para comparar o desempenho depois. Nunca copiamos frase, piada ou vídeo
de quem ensinou: só a técnica, adaptada ao nosso desenho (10 a 16 anos).
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import date, datetime, timedelta
from typing import Any

from .. import config

URL = "https://api.x.ai/v1/responses"
FX = "https://api.fxtwitter.com/2/profile/{perfil}/statuses"
MAX_POSTS_IA = 15
MODELO_PADRAO = "grok-4.3"
PERFIS_PADRAO = ["CelticMatheus"]
TERMOS_PADRAO = ["dicas de engajamento em Shorts", "como prender a atenção nos primeiros segundos",
                 "retenção em vídeo curto", "gancho para viralizar no TikTok", "animação curta viral"]
MODOS = ("perfis", "ampla")
ESTADOS = ("nova", "testando", "aprovada", "descartada")
MAX_EM_TESTE = 3
# preço da xAI (dez/2026): US$ 5 / mil posts; texto do grok-4.3: 1,25 entrada / 2,50 saída por milhão
PRECO_POST = 0.005
PRECO_ENTRADA = 1.25 / 1_000_000
PRECO_SAIDA = 2.50 / 1_000_000


class ErroX(RuntimeError):
    pass


def _arquivo():
    return config.RADAR / "licoes-x.json"


def _cfg() -> dict[str, Any]:
    return config.carregar().get("radar", {}) or {}


def perfis() -> list[str]:
    lista = _cfg().get("x_perfis")
    return [p for p in (lista if isinstance(lista, list) else PERFIS_PADRAO) if p][:20]


def limpar_perfil(texto: str) -> str:
    texto = (texto or "").strip()
    m = re.search(r"(?:x\.com|twitter\.com)/([A-Za-z0-9_]{1,15})", texto)
    nome = m.group(1) if m else texto.lstrip("@")
    return nome if re.fullmatch(r"[A-Za-z0-9_]{1,15}", nome) else ""


def termos() -> list[str]:
    lista = _cfg().get("x_termos")
    return [t for t in (lista if isinstance(lista, list) else TERMOS_PADRAO) if t][:10]


def salvar_termos(lista: list[str]) -> list[str]:
    limpos = list(dict.fromkeys(t.strip()[:80] for t in lista if t and t.strip()))[:10]
    cfg = config.carregar()
    cfg.setdefault("radar", {})["x_termos"] = limpos
    config.salvar(cfg)
    return limpos


def salvar_perfis(lista: list[str]) -> list[str]:
    limpos = list(dict.fromkeys(p for p in (limpar_perfil(x) for x in lista) if p))[:20]
    cfg = config.carregar()
    cfg.setdefault("radar", {})["x_perfis"] = limpos
    config.salvar(cfg)
    return limpos


def listar() -> list[dict[str, Any]]:
    try:
        dados = json.loads(_arquivo().read_text("utf-8"))
    except (OSError, ValueError):
        return []
    return dados if isinstance(dados, list) else []


def _gravar(licoes: list[dict[str, Any]]) -> None:
    _arquivo().parent.mkdir(parents=True, exist_ok=True)
    config.gravar_json(_arquivo(), licoes, ensure_ascii=False, indent=2)


def mudar_estado(lid: str, estado: str) -> dict[str, Any]:
    if estado not in ESTADOS:
        raise ErroX(f"Estado inválido: use {', '.join(ESTADOS)}.")
    licoes = listar()
    alvo = next((x for x in licoes if x.get("id") == lid), None)
    if alvo is None:
        raise ErroX("Lição não encontrada.")
    if estado == "testando" and alvo.get("estado") != "testando" and \
            sum(1 for x in licoes if x.get("estado") == "testando") >= MAX_EM_TESTE:
        raise ErroX(f"Já há {MAX_EM_TESTE} técnicas em teste. Aprove ou descarte uma antes.")
    alvo["estado"] = estado
    alvo["mudou_em"] = datetime.now().astimezone().isoformat(timespec="seconds")
    _gravar(licoes)
    return alvo


def em_teste() -> list[dict[str, Any]]:
    return [x for x in listar() if x.get("estado") == "testando"][:MAX_EM_TESTE]


def bloco_prompt() -> str:
    """O trecho do prompt do roteirista com as técnicas em teste (vazio se não houver)."""
    lista = em_teste() + [x for x in listar() if x.get("estado") == "aprovada"][:3]
    if not lista:
        return ""
    linhas = "\n".join(f"- {x['tecnica']}: {x.get('como_no_nosso_estilo') or x.get('por_que', '')}"
                       for x in lista)
    return ("TÉCNICAS DE ENGAJAMENTO (lidas de criadores no X; use a técnica no NOSSO desenho, "
            "nunca a frase, a piada ou o vídeo de quem ensinou):\n" + linhas + "\n")


def ids_em_teste() -> list[str]:
    return [x["id"] for x in em_teste()]


def _engajamento(p: dict[str, Any]) -> float:
    return float(p.get("likes") or 0) + 3 * float(p.get("replies") or 0) + 2 * float(p.get("reposts") or 0)


async def posts_do_perfil(cliente: Any, perfil: str, dias: int, agora: datetime | None = None) -> list[dict[str, Any]]:
    """Os posts recentes de um perfil pela FxTwitter (sem respostas). Perfil inexistente: ErroX."""
    desde = int(((agora or datetime.now().astimezone()) - timedelta(days=dias)).timestamp())
    # A FxTwitter oscila: a mesma conta às vezes volta 404 e no pedido seguinte vem. Sem o "since"
    # ela respondeu melhor; a data é filtrada aqui. Até 3 tentativas, com pausa curta.
    import asyncio
    dados: dict[str, Any] = {}
    status = 0
    for tentativa in range(3):
        r = await cliente.get(FX.format(perfil=perfil), params={"count": 40})
        status = r.status_code
        try:
            dados = r.json()
        except ValueError:
            dados = {}
        if status < 400 and dados.get("code") in (200, None):
            break
        if tentativa < 2:
            await asyncio.sleep(1.5 * (tentativa + 1))
    else:
        raise ErroX(f"@{perfil}: {dados.get('message') or 'não encontrado'} (FxTwitter {status})")
    saida = []
    for p in dados.get("results") or []:
        if not isinstance(p, dict) or p.get("type") != "status" or not str(p.get("text") or "").strip():
            continue
        quando = p.get("created_timestamp")
        if isinstance(quando, (int, float)) and quando < desde:
            continue
        saida.append({"perfil": perfil, "link": p.get("url") or "", "texto": str(p["text"])[:600],
                      "likes": p.get("likes") or 0, "replies": p.get("replies") or 0,
                      "reposts": p.get("reposts") or 0, "views": p.get("views")})
    return saida


def pedido_dos_posts(posts: list[dict[str, Any]]) -> str:
    lista = "\n".join(f"[{i}] @{p['perfil']} ({p['likes']} curtidas, {p['replies']} respostas) {p['link']}\n"
                      f"{p['texto']}" for i, p in enumerate(posts, 1))
    return ("Estes são posts recentes do X de criadores que falam de engajamento e vídeo curto, os de "
            "mais engajamento primeiro. Tire de 3 a 8 TÉCNICAS concretas e reaplicáveis que eles ensinam "
            "(gancho, ritmo, final, comentário, título, capa, série, repetição...). Ignore post que não "
            "ensina nada. Para cada técnica, diga como usar num canal brasileiro de DESENHO ANIMADO de "
            "humor para 10 a 16 anos, histórias 'E se…?' de 35 a 60 s, sem copiar frase nem ideia do autor.\n\n"
            f"POSTS:\n{lista}\n\n"
            "Responda SOMENTE com JSON: {\"licoes\": [{\"tecnica\": \"nome curto\", \"por_que\": "
            "\"o que o autor explica, em 1 frase\", \"como_no_nosso_estilo\": \"como aplicar no nosso "
            "desenho, em 1 frase\", \"perfil\": \"handle\", \"link\": \"url do post\"}]}")


def montar_pedido(lista_perfis: list[str], dias: int, hoje: date | None = None,
                  lista_termos: list[str] | None = None) -> dict[str, Any]:
    """Com perfis: só os posts deles. Sem perfis (pesquisa ampla): busca no X inteiro pelos termos,
    dando preferência a posts com muito engajamento."""
    hoje = hoje or date.today()
    if lista_perfis:
        onde = ("Leia os posts recentes destes perfis do X que ensinam o que dá engajamento, retenção e "
                "viralização em vídeos curtos (Shorts, Reels, TikTok). ")
    else:
        onde = ("Pesquise no X inteiro, em português e em inglês, posts recentes de criadores que ensinam "
                "o que dá engajamento, retenção e viralização em vídeos curtos (Shorts, Reels, TikTok). "
                "Prefira posts com muitas curtidas e respostas. Busque por: "
                + "; ".join(lista_termos or TERMOS_PADRAO) + ". ")
    pedido = (
        onde + "Tire de 3 a 8 TÉCNICAS concretas e "
        "reaplicáveis (gancho, ritmo, final, comentário, título, capa, série, repetição...). "
        "Ignore posts que não ensinam nada. Para cada técnica, diga como usar num canal brasileiro "
        "de DESENHO ANIMADO de humor para 10 a 16 anos, histórias 'E se…?' de 35 a 60 s, sem copiar "
        "frase nem ideia do autor.\n"
        "Responda SOMENTE com JSON: {\"licoes\": [{\"tecnica\": \"nome curto\", \"por_que\": "
        "\"o que o autor explica, em 1 frase\", \"como_no_nosso_estilo\": \"como aplicar no nosso "
        "desenho, em 1 frase\", \"perfil\": \"handle\", \"link\": \"url do post\"}]}")
    return {
        "model": _cfg().get("x_modelo") or MODELO_PADRAO,
        "input": [{"role": "user", "content": pedido}],
        "tools": [{"type": "x_search",
                   **({"allowed_x_handles": lista_perfis} if lista_perfis else {}),
                   "from_date": (hoje - timedelta(days=dias)).isoformat(),
                   "to_date": (hoje + timedelta(days=1)).isoformat()}],
        "max_turns": 3,
        "include": ["no_inline_citations"],
    }


def _texto_da_resposta(dados: dict[str, Any]) -> str:
    partes = []
    for item in dados.get("output") or []:
        if item.get("type") == "message":
            for c in item.get("content") or []:
                if c.get("type") == "output_text":
                    partes.append(c.get("text") or "")
    return "".join(partes) or str(dados.get("output_text") or "")


def _custo(dados: dict[str, Any]) -> float:
    uso = dados.get("usage") or {}
    det = uso.get("server_side_tool_usage_details") or {}
    return (int(det.get("x_posts_fetched") or 0) * PRECO_POST
            + int(uso.get("input_tokens") or 0) * PRECO_ENTRADA
            + int(uso.get("output_tokens") or 0) * PRECO_SAIDA)


def interpretar(dados: dict[str, Any]) -> list[dict[str, Any]]:
    texto = _texto_da_resposta(dados).strip()
    if texto.startswith("```"):
        texto = re.sub(r"^```[a-zA-Z]*\n?|\n?```$", "", texto).strip()
    ini, fim = texto.find("{"), texto.rfind("}")
    if ini < 0 or fim <= ini:
        raise ErroX(f"A xAI não devolveu JSON: {texto[:160]}")
    try:
        brutas = json.loads(texto[ini:fim + 1]).get("licoes") or []
    except ValueError as erro:
        raise ErroX(f"JSON inválido da xAI: {erro}") from erro
    saida = []
    for b in brutas:
        if not isinstance(b, dict) or not str(b.get("tecnica") or "").strip():
            continue
        saida.append({"tecnica": str(b["tecnica"]).strip()[:80],
                      "por_que": str(b.get("por_que") or "").strip()[:300],
                      "como_no_nosso_estilo": str(b.get("como_no_nosso_estilo") or "").strip()[:300],
                      "perfil": limpar_perfil(str(b.get("perfil") or "")),
                      "link": str(b.get("link") or "").strip()[:200]})
    return saida


async def coletar(dias: int = 14, modo: str = "perfis") -> dict[str, Any]:
    """Uma rodada: busca no X (perfis escolhidos ou pesquisa ampla), grava as lições novas
    (sem repetir técnica) e anota o gasto."""
    if modo not in MODOS:
        raise ErroX("Modo inválido: perfis ou ampla.")
    if modo == "perfis":
        return await _coletar_perfis(dias)
    chave = config.segredo("xai")
    if not chave:
        raise ErroX("A pesquisa ampla precisa da chave da xAI. Guarde em Ajustes › Chaves (xAI / Grok).")
    lista: list[str] = []
    import httpx
    async with httpx.AsyncClient(timeout=240) as cliente:
        r = await cliente.post(URL, json=montar_pedido(lista, dias, lista_termos=termos()),
                               headers={"Authorization": f"Bearer {chave}"})
    if r.status_code >= 400:
        raise ErroX(f"A xAI respondeu {r.status_code}: {r.text[:200]}")
    dados = r.json()
    from . import gastos
    custo = _custo(dados)
    gastos.registrar_gasto("xai", str(dados.get("model") or MODELO_PADRAO), custo,
                           detalhe=f"lições do X ({modo}): {', '.join(lista or termos())[:80]}")
    novas = interpretar(dados)
    return {**_guardar(novas, modo), "custo_usd": round(custo, 4), "perfis": lista, "modo": modo}


async def _coletar_perfis(dias: int) -> dict[str, Any]:
    lista = perfis()
    if not lista:
        raise ErroX("Nenhum perfil do X para ler. Adicione um no Radar › X.")
    import httpx
    posts: list[dict[str, Any]] = []
    avisos: list[str] = []
    async with httpx.AsyncClient(timeout=30, headers={"User-Agent": "estudio-radar/1.0"}) as cliente:
        for perfil in lista:
            try:
                posts += await posts_do_perfil(cliente, perfil, dias)
            except (ErroX, httpx.HTTPError) as erro:
                avisos.append(str(erro)[:160])
    if not posts:
        raise ErroX("Nenhum post lido. " + ("; ".join(avisos) or f"Nada nos últimos {dias} dias."))
    posts.sort(key=_engajamento, reverse=True)
    from .roteirista import _pedir_autor
    bruto, _quem = await _pedir_autor(pedido_dos_posts(posts[:MAX_POSTS_IA]))
    novas = interpretar({"output_text": json.dumps(bruto, ensure_ascii=False)})
    return {**_guardar(novas, "perfis"), "custo_usd": 0.0, "perfis": lista, "modo": "perfis",
            "posts_lidos": len(posts), "avisos": avisos}


def _guardar(novas: list[dict[str, Any]], modo: str) -> dict[str, Any]:
    licoes = listar()
    conhecidas = {x["tecnica"].casefold() for x in licoes}
    agora = datetime.now().astimezone().isoformat(timespec="seconds")
    entradas = [{**n, "id": uuid.uuid4().hex[:10], "estado": "nova", "criado_em": agora, "origem": modo}
                for n in novas if n["tecnica"].casefold() not in conhecidas]
    _gravar(entradas + licoes)
    return {"novas": len(entradas), "lidas": len(novas)}
