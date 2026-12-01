"""Radar: acha o que está bombando e transforma em tema original.

Fontes sem cota de API:
  - RSS oficial de canal: youtube.com/feeds/videos.xml?channel_id=...
  - busca por termo via yt-dlp, só metadados (sem baixar nada)

O radar NUNCA copia vídeo. Ele lê título, views e data, mede o que performou
acima da média do próprio canal, e o roteirista cria uma história nossa com o
mesmo FORMATO.
"""
from __future__ import annotations

import json
import re
import shutil
import statistics
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from .. import config

RSS = "https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
NS = {"a": "http://www.w3.org/2005/Atom",
      "m": "http://search.yahoo.com/mrss/",
      "yt": "http://www.youtube.com/xml/schemas/2015"}

TERMOS_PADRAO = [
    "e se desenho animado br", "animação engraçada escola", "desenho humor brasil",
    "história engraçada escola animada", "paródia animada br",
]


def _arquivo(nome: str) -> Path:
    config.RADAR.mkdir(parents=True, exist_ok=True)
    return config.RADAR / nome


def canais() -> list[dict[str, Any]]:
    alvo = _arquivo("canais.json")
    if not alvo.exists():
        alvo.write_text("[]", "utf-8")
    try:
        return json.loads(alvo.read_text("utf-8"))
    except json.JSONDecodeError:
        return []


def salvar_canais(lista: list[dict[str, Any]]) -> None:
    _arquivo("canais.json").write_text(
        json.dumps(lista, ensure_ascii=False, indent=2), "utf-8")


async def ler_rss(channel_id: str) -> list[dict[str, Any]]:
    """Últimos 15 vídeos de um canal, com views. Grátis e oficial."""
    async with httpx.AsyncClient(timeout=25, headers={"user-agent": "Mozilla/5.0"}) as c:
        r = await c.get(RSS.format(cid=channel_id))
    if r.status_code >= 400:
        return []
    try:
        raiz = ET.fromstring(r.text)
    except ET.ParseError:
        return []
    saida = []
    canal = (raiz.findtext("a:title", default="", namespaces=NS) or "").strip()
    for e in raiz.findall("a:entry", NS):
        grupo = e.find("m:group", NS)
        views = 0
        if grupo is not None:
            est = grupo.find("m:community/m:statistics", NS)
            if est is not None:
                views = int(est.get("views") or 0)
        saida.append({
            "canal": canal, "canal_id": channel_id,
            "video_id": e.findtext("yt:videoId", default="", namespaces=NS),
            "titulo": (e.findtext("a:title", default="", namespaces=NS) or "").strip(),
            "publicado": e.findtext("a:published", default="", namespaces=NS),
            "views": views,
        })
    return saida


_aviso_ytdlp = False


def buscar_por_termo(termo: str, quantos: int = 12) -> list[dict[str, Any]]:
    """Descobre canais novos. Só metadados: nada é baixado."""
    global _aviso_ytdlp
    exe = shutil.which("yt-dlp")
    if not exe:
        # Sem yt-dlp o radar "funcionava" sem achar nada. Agora avisa.
        if not _aviso_ytdlp:
            print("  radar: yt-dlp não encontrado (pip install yt-dlp); "
                  "seguindo só com os canais já vigiados.")
            _aviso_ytdlp = True
        return []
    try:
        r = subprocess.run(
            [exe, f"ytsearch{quantos}:{termo}", "--flat-playlist", "--skip-download",
             "--dump-json", "--no-warnings", "--quiet"],
            capture_output=True, text=True, timeout=120, encoding="utf-8", errors="ignore")
    except subprocess.TimeoutExpired:
        return []
    saida = []
    for linha in (r.stdout or "").splitlines():
        try:
            d = json.loads(linha)
        except json.JSONDecodeError:
            continue
        saida.append({
            "canal": d.get("channel") or d.get("uploader") or "",
            "canal_id": d.get("channel_id") or "",
            "video_id": d.get("id") or "",
            "titulo": d.get("title") or "",
            "views": int(d.get("view_count") or 0),
            "duracao": d.get("duration"),
            "termo": termo,
        })
    return saida


def _idade_dias(publicado: str) -> float:
    try:
        dt = datetime.fromisoformat(publicado.replace("Z", "+00:00"))
    except ValueError:
        return 999.0
    return max(0.1, (datetime.now(timezone.utc) - dt).total_seconds() / 86400)


def pontuar(videos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Outlier = views do vídeo ÷ mediana do canal. É o que separa viral de canal grande."""
    por_canal: dict[str, list[int]] = {}
    for v in videos:
        por_canal.setdefault(v.get("canal_id") or v.get("canal", ""), []).append(v.get("views", 0))

    saida = []
    for v in videos:
        chave = v.get("canal_id") or v.get("canal", "")
        base = [x for x in por_canal.get(chave, []) if x > 0]
        mediana = statistics.median(base) if base else 0
        outlier = round(v["views"] / mediana, 2) if mediana else 0.0
        dias = _idade_dias(v.get("publicado", ""))
        saida.append({**v, "mediana_canal": int(mediana), "outlier": outlier,
                      "views_por_dia": int(v["views"] / dias) if dias else 0})
    # Aulas: "uma vez pode ser sorte, quatro vezes é formato". Canal com 2+
    # vídeos acima de 5x o próprio normal tem um formato provado.
    estouros: dict[str, int] = {}
    for v in saida:
        if v["outlier"] >= 5:
            chave = v.get("canal_id") or v.get("canal", "")
            estouros[chave] = estouros.get(chave, 0) + 1
    for v in saida:
        n = estouros.get(v.get("canal_id") or v.get("canal", ""), 0)
        v["estouros_do_canal"] = n
        v["formato_provado"] = n >= 2
        v["nivel"] = "forte" if v["outlier"] >= 10 else "outlier" if v["outlier"] >= 5 else ""
    saida.sort(key=lambda x: (x["outlier"], x["views_por_dia"]), reverse=True)
    return saida


async def coletar(termos: list[str] | None = None, descobrir: bool = True) -> dict[str, Any]:
    """Uma rodada do radar: lê os canais vigiados e, se pedido, procura novos."""
    vigiados = canais()
    videos: list[dict[str, Any]] = []
    for c in vigiados:
        if c.get("channel_id"):
            videos.extend(await ler_rss(c["channel_id"]))

    descobertos: list[dict[str, Any]] = []
    if descobrir:
        # termos: os do pedido > os de Ajustes (radar.termos) > os padrão
        for termo in (termos or config.carregar().get("radar", {}).get("termos") or TERMOS_PADRAO):
            descobertos.extend(buscar_por_termo(termo))
        # canal novo com vídeo forte entra na lista de vigiados
        conhecidos = {c.get("channel_id") for c in vigiados}
        for v in descobertos:
            cid = v.get("canal_id")
            if cid and cid not in conhecidos and v.get("views", 0) > 50_000:
                vigiados.append({"channel_id": cid, "nome": v.get("canal", ""),
                                 "achado_em": datetime.now(timezone.utc).isoformat(timespec="seconds")})
                conhecidos.add(cid)
        salvar_canais(vigiados)

    ranking = pontuar(videos + descobertos)
    hoje = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    (config.RADAR / "ranking").mkdir(parents=True, exist_ok=True)
    (config.RADAR / "ranking" / f"{hoje}.json").write_text(
        json.dumps(ranking[:60], ensure_ascii=False, indent=2), "utf-8")
    return {"vigiados": len(vigiados), "videos": len(videos),
            "descobertos": len(descobertos), "ranking": ranking[:30]}


def ultimo_ranking() -> list[dict[str, Any]]:
    pasta = config.RADAR / "ranking"
    if not pasta.exists():
        return []
    arquivos = sorted(pasta.glob("*.json"))
    if not arquivos:
        return []
    try:
        return json.loads(arquivos[-1].read_text("utf-8"))
    except json.JSONDecodeError:
        return []


async def temas_do_radar(personagens: list[dict[str, Any]], quantos: int = 5) -> list[dict[str, Any]]:
    """Transforma os virais do dia em temas ORIGINAIS nossos."""
    from .roteirista import _pedir

    ranking = ultimo_ranking()[:12]
    if not ranking:
        return []
    lista = "\n".join(f"- \"{v['titulo']}\" ({v['views']:,} views, {v['outlier']}x a média do canal)"
                      for v in ranking)
    from .moldes import para_o_contexto
    moldes = para_o_contexto(6)
    estrutura = ("\nJá quebramos o roteiro de alguns deles (use o MOLDE, nunca o conteúdo):\n"
                 + "\n".join(f"- \"{m['origem']}\": {m['molde']} Gancho: {m['gancho']}. Não copiar: {m['nao_copiar']}"
                              for m in moldes) + "\n") if moldes else ""
    prompt = (
        "Estes vídeos estão performando acima da média dos próprios canais, no público jovem:\n"
        f"{lista}\n{estrutura}\n"
        "Você é o roteirista do canal \"E Se Fosse?\" (desenho de humor, 10 a 16 anos, "
        f"elenco: {', '.join(p['nome'] for p in personagens)}).\n\n"
        "Para cada um, extraia o FORMATO que funcionou (a premissa, o gancho, a estrutura) "
        "e proponha um tema NOVO nosso com esse formato.\n"
        "Proibido: copiar o vídeo, usar o mesmo título, citar marca registrada, "
        "usar personagem de outra obra.\n"
        "O tema tem de passar no teste: se saísse em outro canal, ninguém notaria? "
        "Então descarte.\n\n"
        f"Responda só um JSON: {{\"temas\": [{{\"tema\": \"E se ...?\", "
        f"\"pilar\": \"Escola|Família|Jogo|Brasil|Sátira\", \"formato\": \"o que copiamos\", "
        f"\"origem\": \"título do vídeo que inspirou\"}}]}} com {quantos} itens.")
    dados = await _pedir(prompt)
    temas = dados.get("temas", [])[:quantos]
    hoje = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    (config.RADAR / "ideias").mkdir(parents=True, exist_ok=True)
    (config.RADAR / "ideias" / f"{hoje}.json").write_text(
        json.dumps(temas, ensure_ascii=False, indent=2), "utf-8")
    return temas
