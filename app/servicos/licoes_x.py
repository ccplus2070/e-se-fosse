"""Lições do X: lê posts de criadores que ensinam engajamento e tira a TÉCNICA, nunca o conteúdo.

Caminho (decisão do Julio, 02/12/2026): API da xAI, ferramenta `x_search` da Responses API,
filtrando pelos perfis escolhidos (`radar.x_perfis`). Custo: ~US$ 5 por mil posts lidos + texto;
cada coleta passa pelo `gastos.registrar_gasto`.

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
MODELO_PADRAO = "grok-4.3"
PERFIS_PADRAO = ["CelticMatheus"]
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


def montar_pedido(lista_perfis: list[str], dias: int, hoje: date | None = None) -> dict[str, Any]:
    hoje = hoje or date.today()
    pedido = (
        "Leia os posts recentes destes perfis do X que ensinam o que dá engajamento, retenção e "
        "viralização em vídeos curtos (Shorts, Reels, TikTok). Tire de 3 a 8 TÉCNICAS concretas e "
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
        "tools": [{"type": "x_search", "allowed_x_handles": lista_perfis,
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


async def coletar(dias: int = 14) -> dict[str, Any]:
    """Uma rodada: busca no X, grava as lições novas (sem repetir técnica) e anota o gasto."""
    chave = config.segredo("xai")
    if not chave:
        raise ErroX("Falta a chave da xAI. Guarde em Ajustes › Chaves (xAI / Grok).")
    lista = perfis()
    if not lista:
        raise ErroX("Nenhum perfil do X para ler. Adicione um no Radar.")
    import httpx
    async with httpx.AsyncClient(timeout=240) as cliente:
        r = await cliente.post(URL, json=montar_pedido(lista, dias),
                               headers={"Authorization": f"Bearer {chave}"})
    if r.status_code >= 400:
        raise ErroX(f"A xAI respondeu {r.status_code}: {r.text[:200]}")
    dados = r.json()
    from . import gastos
    custo = _custo(dados)
    gastos.registrar_gasto("xai", str(dados.get("model") or MODELO_PADRAO), custo,
                           detalhe=f"lições do X: {', '.join(lista)[:80]}")
    novas = interpretar(dados)
    licoes = listar()
    conhecidas = {x["tecnica"].casefold() for x in licoes}
    agora = datetime.now().astimezone().isoformat(timespec="seconds")
    entradas = [{**n, "id": uuid.uuid4().hex[:10], "estado": "nova", "criado_em": agora}
                for n in novas if n["tecnica"].casefold() not in conhecidas]
    _gravar(entradas + licoes)
    return {"novas": len(entradas), "lidas": len(novas), "custo_usd": round(custo, 4), "perfis": lista}
