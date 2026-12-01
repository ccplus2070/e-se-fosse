"""Métricas do YouTube por vídeo e dia: insumo para escolher o próximo tema.

Hoje a entrada é manual (o agente lê o Studio e envia). A coleta automática
fica para metricas_youtube.py (YouTube Analytics API), com a mesma tabela.
"""
from __future__ import annotations

from typing import Any

from .. import banco
from ..erros import ErroEstudio
from . import eventos

CAMPOS = ("views", "horas_assistidas", "retencao_media", "ctr", "likes", "comentarios",
          "inscritos_ganhos")


def registrar(itens: list[dict[str, Any]], fonte: str = "manual") -> int:
    if fonte not in ("manual", "youtube_analytics"):
        raise ErroEstudio(400, "FONTE_INVALIDA", f"Fonte '{fonte}' não existe.",
                          "Use manual ou youtube_analytics.")
    gravados = 0
    with banco.conectar() as con:
        por_video = {r["youtube_id"]: r["id"] for r in con.execute(
            "SELECT id, youtube_id FROM episodio WHERE youtube_id != ''").fetchall()}
        for it in itens:
            vid, data = str(it.get("video_id") or ""), str(it.get("data") or "")[:10]
            if not vid or len(data) != 10:
                raise ErroEstudio(400, "METRICA_INVALIDA", f"Item sem video_id ou data: {it}",
                                  "Cada item precisa de video_id e data (AAAA-MM-DD).")
            for campo in ("retencao_media", "ctr"):
                if it.get(campo) is not None and not 0 <= float(it[campo]) <= 1:
                    raise ErroEstudio(400, "METRICA_INVALIDA", f"{campo} vai de 0 a 1 (ex.: 0.64).",
                                      "Mande fração, não porcentagem.")
            valores = [it.get(c) for c in CAMPOS]
            con.execute(
                "INSERT INTO metrica (video_id, episodio_id, data, " + ", ".join(CAMPOS) +
                ", fonte, coletado_em) VALUES (?,?,?," + ",".join("?" * len(CAMPOS)) + ",?,?) "
                "ON CONFLICT(video_id, data) DO UPDATE SET " +
                ", ".join(f"{c}=excluded.{c}" for c in CAMPOS) +
                ", episodio_id=excluded.episodio_id, fonte=excluded.fonte, coletado_em=excluded.coletado_em",
                (vid, it.get("episodio_id") or por_video.get(vid), data, *valores, fonte,
                 eventos.agora_iso()))
            gravados += 1
    return gravados


def consultar(episodio_id: int | None = None, desde: str = "", ate: str = "") -> dict[str, Any]:
    sql = ("SELECT m.*, e.titulo, e.pilar, e.formato FROM metrica m "
           "LEFT JOIN episodio e ON e.id = m.episodio_id WHERE 1=1")
    valores: list[Any] = []
    if episodio_id:
        sql += " AND m.episodio_id = ?"
        valores.append(episodio_id)
    if desde:
        sql += " AND m.data >= ?"
        valores.append(desde[:10])
    if ate:
        sql += " AND m.data <= ?"
        valores.append(ate[:10])
    with banco.conectar() as con:
        serie = banco.dics(con.execute(sql + " ORDER BY m.data", valores).fetchall())

    def media(linhas: list[dict[str, Any]], campo: str) -> float | None:
        v = [l[campo] for l in linhas if l.get(campo) is not None]
        return round(sum(v) / len(v), 4) if v else None

    por_ep: dict[Any, list[dict[str, Any]]] = {}
    por_pilar: dict[str, list[dict[str, Any]]] = {}
    por_formato: dict[str, list[dict[str, Any]]] = {}
    for l in serie:
        por_ep.setdefault(l["episodio_id"] or l["video_id"], []).append(l)
        por_pilar.setdefault(l.get("pilar") or "sem pilar", []).append(l)
        # sketch e novelinha têm públicos diferentes: comparar os dois é o que
        # diz se o formato pegou, antes de produzir mais cinco no escuro.
        por_formato.setdefault(l.get("formato") or "sketch", []).append(l)
    episodios = [{"episodio_id": k if isinstance(k, int) else None, "video_id": v[0]["video_id"],
                  "titulo": v[0].get("titulo"), "pilar": v[0].get("pilar"),
                  "views": sum(x.get("views") or 0 for x in v),
                  "retencao_media": media(v, "retencao_media"), "ctr": media(v, "ctr")}
                 for k, v in por_ep.items()]
    pilares = [{"pilar": k, "episodios": len({x["video_id"] for x in v}),
                "views": sum(x.get("views") or 0 for x in v),
                "retencao_media": media(v, "retencao_media"), "ctr": media(v, "ctr")}
               for k, v in por_pilar.items()]
    formatos = [{"formato": k, "episodios": len({x["video_id"] for x in v}),
                 "views": sum(x.get("views") or 0 for x in v),
                 "retencao_media": media(v, "retencao_media"), "ctr": media(v, "ctr")}
                for k, v in por_formato.items()]
    return {"serie": serie, "por_episodio": episodios, "por_pilar": pilares,
            "por_formato": formatos,
            "top5": sorted(episodios, key=lambda e: e["views"], reverse=True)[:5]}
