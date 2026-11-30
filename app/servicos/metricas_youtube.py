"""Coleta automática das métricas pela YouTube Analytics API (só leitura).

Usa um token PRÓPRIO (dados/youtube-analytics-token.json) com o escopo
yt-analytics.readonly, para não invalidar o token de upload do publicar.py.
Autorize uma vez com:

    .\\.venv\\Scripts\\python.exe -m app.servicos.metricas_youtube autorizar

(o navegador abre; no Docker o link aparece no registro, como no publicar.py).

O que vem da API, por vídeo publicado (episodio.youtube_id):
  - por dia: views, minutos assistidos, duração média, % média assistida,
    likes, comentários, compartilhamentos, inscritos e views engajadas
    (quando o canal tiver a métrica) -> metricas.registrar + analises.registrar_extra
  - curva de retenção (audienceWatchRatio por elapsedVideoTimeRatio) -> analises.registrar_curva
  - fonte de tráfego (% do feed de Shorts e da busca) -> analises.registrar_extra

O que NÃO vem pela API: o "continuaram assistindo" (viewed vs swiped away) dos
Shorts e o CTR de impressões dos Shorts. Esses continuam digitados no portal.
"""
from __future__ import annotations

import os
import sys
from datetime import date, timedelta
from typing import Any

from .. import banco, config

ESCOPOS = ["https://www.googleapis.com/auth/yt-analytics.readonly",
           "https://www.googleapis.com/auth/youtube.readonly"]
METRICAS_DIA = ["views", "estimatedMinutesWatched", "averageViewDuration", "averageViewPercentage",
                "likes", "comments", "shares", "subscribersGained"]


class NaoImplementado(RuntimeError):
    """Mantido por compatibilidade: hoje significa "sem autorização ainda"."""


class SemAutorizacao(NaoImplementado):
    pass


def _token():
    return config.DADOS / "youtube-analytics-token.json"


LEITURA_CANAL = "https://www.googleapis.com/auth/youtube.readonly"


def _escopos_do_token() -> set[str]:
    try:
        import json
        return set(json.loads(_token().read_text("utf-8")).get("scopes") or [])
    except (OSError, ValueError):
        return set()


def tem_leitura_do_canal() -> bool:
    """O token também lê o canal (vídeos e comentários)? Tokens antigos só têm o Analytics."""
    return LEITURA_CANAL in _escopos_do_token()


def credenciais(interativo: bool = False):
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
    except ImportError as erro:
        raise SemAutorizacao("Faltam as bibliotecas do Google: pip install google-api-python-client "
                             "google-auth-oauthlib") from erro
    token = _token()
    # Sem forçar os escopos: o token antigo (só Analytics) continua valendo para o Analytics.
    cred = Credentials.from_authorized_user_file(str(token)) if token.exists() else None
    if interativo and cred and not tem_leitura_do_canal():
        cred = None                  # pede de novo, agora com a leitura do canal
    if cred and not cred.valid and cred.expired and cred.refresh_token:
        cred.refresh(Request())
        token.write_text(cred.to_json(), "utf-8")
    if not cred or not cred.valid:
        if not interativo:
            raise SemAutorizacao(
                "A coleta automática ainda não foi autorizada. Rode uma vez: "
                ".\\.venv\\Scripts\\python.exe -m app.servicos.metricas_youtube autorizar")
        from google_auth_oauthlib.flow import InstalledAppFlow
        cliente = config.DADOS / "youtube-client.json"
        if not cliente.exists():
            raise SemAutorizacao(f"Não achei {cliente} (o mesmo JSON de OAuth do publicar.py).")
        fluxo = InstalledAppFlow.from_client_secrets_file(str(cliente), ESCOPOS)
        no_docker = os.environ.get("ESTUDIO_DENTRO_DOCKER") == "1"
        cred = fluxo.run_local_server(host="localhost", port=8812 if no_docker else 0,
                                      bind_addr="0.0.0.0" if no_docker else None,
                                      open_browser=not no_docker)
        token.write_text(cred.to_json(), "utf-8")
    return cred


def servico(interativo: bool = False):
    from googleapiclient.discovery import build
    return build("youtubeAnalytics", "v2", credentials=credenciais(interativo), cache_discovery=False)


def servico_canal():
    """YouTube Data API só leitura (vídeos e comentários do canal). Precisa do token novo."""
    from googleapiclient.discovery import build
    if not tem_leitura_do_canal():
        raise SemAutorizacao(
            "Falta a permissão de ler o canal (comentários e vídeos). Rode uma vez: "
            ".\\.venv\\Scripts\\python.exe -m app.servicos.metricas_youtube autorizar")
    return build("youtube", "v3", credentials=credenciais(), cache_discovery=False)


def _linhas(resposta: dict[str, Any]) -> list[dict[str, Any]]:
    nomes = [c["name"] for c in resposta.get("columnHeaders", [])]
    return [dict(zip(nomes, r)) for r in resposta.get("rows", []) or []]


def _consultar(yt, **kw) -> list[dict[str, Any]]:
    return _linhas(yt.reports().query(ids="channel==MINE", **kw).execute())


def _videos() -> list[dict[str, Any]]:
    with banco.conectar() as con:
        return banco.dics(con.execute(
            "SELECT id, youtube_id FROM episodio WHERE youtube_id != ''").fetchall())


def coletar(desde: str, ate: str, yt=None) -> list[dict[str, Any]]:
    """Um item por vídeo e dia no formato de metricas.registrar (com os extras juntos)."""
    yt = yt or servico()
    itens: list[dict[str, Any]] = []
    for ep in _videos():
        vid = ep["youtube_id"]
        metricas = METRICAS_DIA + ["engagedViews"]
        try:
            linhas = _consultar(yt, startDate=desde, endDate=ate, metrics=",".join(metricas),
                                dimensions="day", filters=f"video=={vid}")
        except Exception:
            # canal sem "views engajadas" (ou API antiga): pede sem ela
            linhas = _consultar(yt, startDate=desde, endDate=ate, metrics=",".join(METRICAS_DIA),
                                dimensions="day", filters=f"video=={vid}")
        for r in linhas:
            itens.append({
                "video_id": vid, "episodio_id": ep["id"], "data": r["day"],
                "views": int(r.get("views") or 0),
                "horas_assistidas": round(float(r.get("estimatedMinutesWatched") or 0) / 60, 3),
                "retencao_media": min(1.0, float(r.get("averageViewPercentage") or 0) / 100) or None,
                "ctr": None, "likes": int(r.get("likes") or 0), "comentarios": int(r.get("comments") or 0),
                "inscritos_ganhos": int(r.get("subscribersGained") or 0),
                # extras (analises.registrar_extra)
                "duracao_media_s": float(r.get("averageViewDuration") or 0) or None,
                "duracao_media_pct": (float(r["averageViewPercentage"]) / 100
                                      if r.get("averageViewPercentage") is not None else None),
                "compartilhamentos": int(r.get("shares") or 0),
                "views_engajadas": int(r["engagedViews"]) if r.get("engagedViews") is not None else None,
            })
    return itens


def curva(vid: str, desde: str, ate: str, yt=None) -> list[list[float]]:
    yt = yt or servico()
    linhas = _consultar(yt, startDate=desde, endDate=ate, metrics="audienceWatchRatio",
                        dimensions="elapsedVideoTimeRatio", filters=f"video=={vid}")
    return [[float(r["elapsedVideoTimeRatio"]), float(r["audienceWatchRatio"])] for r in linhas]


def trafego(vid: str, desde: str, ate: str, yt=None) -> dict[str, float]:
    yt = yt or servico()
    linhas = _consultar(yt, startDate=desde, endDate=ate, metrics="views",
                        dimensions="insightTrafficSourceType", filters=f"video=={vid}")
    total = sum(float(r.get("views") or 0) for r in linhas) or 0.0
    if not total:
        return {}
    por = {r["insightTrafficSourceType"]: float(r.get("views") or 0) for r in linhas}
    return {"trafego_feed_pct": round(por.get("SHORTS", 0.0) / total, 4),
            "trafego_busca_pct": round(por.get("YT_SEARCH", 0.0) / total, 4)}


def sincronizar(dias: int = 28, yt=None) -> dict[str, Any]:
    """Coleta tudo e grava. Chamado pela rotina diária e pelo botão do portal."""
    from . import analises, metricas
    yt = yt or servico()
    ate = date.today().isoformat()
    desde = (date.today() - timedelta(days=dias)).isoformat()
    itens = coletar(desde, ate, yt)
    base = [{k: it[k] for k in ("video_id", "episodio_id", "data", "views", "horas_assistidas",
                                "retencao_media", "ctr", "likes", "comentarios", "inscritos_ganhos")}
            for it in itens]
    gravados = metricas.registrar(base, fonte="youtube_analytics") if base else 0
    curvas = 0
    for ep in _videos():
        vid = ep["youtube_id"]
        # um RETRATO por vídeo (totais do período), como o Julio digita no portal
        dias = [it for it in itens if it["video_id"] == vid]
        views = sum(it["views"] for it in dias) or 0
        retrato: dict[str, Any] = {"video_id": vid, "data": ate}
        if dias:
            retrato["compartilhamentos"] = sum(it["compartilhamentos"] or 0 for it in dias)
            engajadas = [it["views_engajadas"] for it in dias if it["views_engajadas"] is not None]
            retrato["views_engajadas"] = sum(engajadas) if engajadas else None
            if views:
                for campo in ("duracao_media_s", "duracao_media_pct"):
                    pares = [(it[campo], it["views"]) for it in dias if it[campo] is not None]
                    if pares:
                        retrato[campo] = sum(v * p for v, p in pares) / max(1, sum(p for _, p in pares))
        try:
            pontos = curva(vid, desde, ate, yt)
            if len(pontos) >= 5:
                analises.registrar_curva(vid, pontos, fonte="youtube_analytics")
                curvas += 1
            retrato.update(trafego(vid, desde, ate, yt))
        except Exception as erro:  # um vídeo sem dados não para os outros
            print(f"    analytics: {vid} sem curva/tráfego ({str(erro)[:80]})")
        if len(retrato) > 2:
            analises.registrar_extra([retrato], fonte="youtube_analytics")
    return {"dias": gravados, "curvas": curvas, "desde": desde, "ate": ate}


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "autorizar":
        banco.iniciar()
        servico(interativo=True)
        try:
            canal = servico_canal().channels().list(part="snippet,statistics", mine=True).execute()["items"][0]
            print(f"Autorizado no canal: {canal['snippet']['title']} "
                  f"({canal['statistics'].get('videoCount', '?')} vídeos). Coletando…")
        except Exception as erro:
            print(f"Autorizado (não consegui ler o nome do canal: {str(erro)[:80]}). Coletando…")
        print(sincronizar())
    else:
        banco.iniciar()
        print(sincronizar())
