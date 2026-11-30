"""Coleta automática das métricas pela YouTube Analytics API — AINDA NÃO FEITO.

Interface combinada (para não mudar quem chama quando for implementada):

    coletar(desde: str, ate: str) -> list[dict]
        Um item por vídeo e dia, no formato de metricas.registrar():
        {"video_id", "data", "views", "horas_assistidas", "retencao_media",
         "ctr", "likes", "comentarios", "inscritos_ganhos"}

TODO (quando o projeto do Google passar na auditoria):
  1. Pedir também o escopo https://www.googleapis.com/auth/yt-analytics.readonly
     no mesmo OAuth do publicar.py (o token atual só tem youtube.upload; será
     preciso autorizar de novo uma vez).
  2. youtubeAnalytics.reports.query(ids="channel==MINE", startDate, endDate,
     metrics="views,estimatedMinutesWatched,averageViewPercentage,likes,comments,
     subscribersGained", dimensions="video,day").
  3. CTR de impressões não vem por esta API para Shorts: deixe None.
  4. Chamar metricas.registrar(itens, fonte="youtube_analytics") numa rotina diária.
"""
from __future__ import annotations

from typing import Any


class NaoImplementado(RuntimeError):
    pass


def coletar(desde: str, ate: str) -> list[dict[str, Any]]:
    raise NaoImplementado(
        "A coleta automática pela YouTube Analytics API ainda não existe. Por enquanto, "
        "registre as métricas com POST /api/agente/metricas (fonte manual).")
