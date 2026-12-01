"""Validação de pilar novo: vale a pena testar esse assunto no YouTube?

Ideia adaptada do "niche-validator" do TubeLabHQ/youtube-research-skills (MIT),
com dados grátis: busca do YouTube via yt-dlp (só metadados, nada é baixado).

Três notas de 0 a 10:
  demanda  - quanto os vídeos desse assunto costumam ter de views (mediana)
  abertura - quantos canais diferentes aparecem e quanto os 3 maiores concentram
  curto    - quanto do assunto já vive em vídeo curto (Shorts), o nosso formato
A nota geral pesa 45/35/20. É um termômetro para o Julio decidir, não uma ordem.
"""
from __future__ import annotations

import math
import re
import statistics
from datetime import datetime
from typing import Any, Callable

RESULTADOS_POR_TERMO = 15
PESOS = {"demanda": 0.45, "abertura": 0.35, "curto": 0.20}


def termos_do_pilar(nome: str, descricao: str = "", termos: list[str] | None = None) -> list[str]:
    """As buscas que um fã faria. Usa as dos gerentes quando vêm; senão monta a partir do nome."""
    limpos = [" ".join(str(t).split())[:80] for t in (termos or []) if str(t).strip()]
    if limpos:
        return limpos[:3]
    base = re.sub(r"^\s*sátira\s*>\s*", "", nome, flags=re.I).strip() or nome.strip()
    return [base, f"{base} animação", f"e se {base}"][:3]


def _limitar(x: float) -> float:
    return round(max(0.0, min(10.0, x)), 1)


def notas(videos: list[dict[str, Any]]) -> dict[str, Any]:
    """As três notas e a geral a partir dos resultados da busca."""
    if not videos:
        return {"demanda": 0.0, "abertura": 0.0, "curto": 0.0, "nota": 0.0, "veredito": "sem dados",
                "numeros": {"videos": 0}}
    views = [int(v.get("views") or 0) for v in videos]
    mediana = statistics.median(views)
    # 1 mil views de mediana = 0; 1 milhão = 10 (escala log)
    demanda = _limitar((math.log10(max(mediana, 1)) - 3) / 3 * 10)
    por_canal: dict[str, int] = {}
    for v in videos:
        chave = v.get("canal_id") or v.get("canal") or "?"
        por_canal[chave] = por_canal.get(chave, 0) + int(v.get("views") or 0)
    total = sum(por_canal.values()) or 1
    dominio = sum(sorted(por_canal.values(), reverse=True)[:3]) / total
    variedade = len(por_canal) / len(videos)
    abertura = _limitar(5 * variedade + 5 * (1 - dominio) / 0.7)   # 3 canais com <30% das views já é aberto
    com_duracao = [v for v in videos if v.get("duracao")]
    curtos = [v for v in com_duracao if float(v["duracao"]) <= 70]
    curto = _limitar(10 * len(curtos) / len(com_duracao)) if com_duracao else 5.0
    nota = _limitar(PESOS["demanda"] * demanda + PESOS["abertura"] * abertura + PESOS["curto"] * curto)
    veredito = ("vale testar" if nota >= 6.5 else "testar com 1 episódio" if nota >= 4.5
                else "fraco: rever o recorte")
    return {"demanda": demanda, "abertura": abertura, "curto": curto, "nota": nota, "veredito": veredito,
            "numeros": {"videos": len(videos), "mediana_views": int(mediana), "maior_views": max(views),
                        "canais": len(por_canal), "tres_maiores_pct": round(dominio * 100),
                        "curtos_pct": round(100 * len(curtos) / len(com_duracao)) if com_duracao else None}}


def validar(nome: str, descricao: str = "", termos: list[str] | None = None,
            buscar: Callable[[str, int], list[dict[str, Any]]] | None = None) -> dict[str, Any]:
    """Busca os termos no YouTube e devolve as notas, os termos usados e os 5 maiores exemplos."""
    if buscar is None:
        from .radar import buscar_por_termo as buscar
    usados = termos_do_pilar(nome, descricao, termos)
    vistos: set[str] = set()
    videos: list[dict[str, Any]] = []
    for t in usados:
        for v in buscar(t, RESULTADOS_POR_TERMO):
            vid = v.get("video_id")
            if vid and vid not in vistos:
                vistos.add(vid)
                videos.append(v)
    resultado = notas(videos)
    exemplos = sorted(videos, key=lambda v: -int(v.get("views") or 0))[:5]
    return {**resultado, "pilar": nome, "termos": usados,
            "exemplos": [{k: v.get(k) for k in ("titulo", "canal", "views", "video_id", "duracao")} for v in exemplos],
            "validado_em": datetime.now().isoformat(timespec="minutes")}
