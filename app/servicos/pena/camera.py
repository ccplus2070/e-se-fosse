"""Câmera por plano: enquadramento, empurrão contínuo (nunca para), soco de zoom numa palavra e borrão no corte."""
from __future__ import annotations

import math

L, A = 1080, 1920
ENQUADRAMENTOS = {"aberto": {"zoom": 1.0, "desfoque": 0}, "medio": {"zoom": 1.45, "desfoque": 2},
                  "close": {"zoom": 2.3, "desfoque": 5}, "reacao": {"zoom": 2.0, "desfoque": 4},
                  "objeto": {"zoom": 2.6, "desfoque": 6}}
EMPURRAO_POR_S = 0.012
SOCO = {"zoom": 0.12, "dur": 0.22}
TRANSICAO_S = 0.18


def _soco(u: float) -> float:
    if u < 0 or u > SOCO["dur"]:
        return 0.0
    return SOCO["zoom"] * math.sin(math.pi * (u / SOCO["dur"]) ** 0.6)


def estado(plano: dict, t: float, foco: tuple[float, float]) -> dict:
    cfg = ENQUADRAMENTOS[plano["enquadramento"]]
    dt = max(0.0, t - plano["inicio"])
    zoom = cfg["zoom"] + EMPURRAO_POR_S * dt
    soco_t = (plano.get("camera") or {}).get("soco_t")
    if soco_t is not None:
        zoom += _soco(t - soco_t)
    peso = min(1.0, max(0.0, (zoom - 1.0) / 0.8))
    cx = L / 2 + (foco[0] - L / 2) * peso + math.sin(dt * 0.6) * 6 * peso     # leve deriva lateral
    cy = A / 2 + (foco[1] - A / 2) * peso
    meia = TRANSICAO_S / 2
    borrao = 0.0
    if plano["fim"] - t < meia:
        borrao = 1 - max(0.0, plano["fim"] - t) / meia
    elif t - plano["inicio"] < meia:
        borrao = 1 - max(0.0, t - plano["inicio"]) / meia
    return {"zoom": zoom, "cx": cx, "cy": cy, "desfoque_fundo": cfg["desfoque"], "borrao": round(borrao, 4)}


def enquadrar(e: dict, largura: int = L, altura: int = A) -> tuple[float, float, float, float]:
    """viewBox (x, y, w, h) da cena 1080×1920 para esse estado, sem mostrar fora da cena."""
    vw, vh = L / e["zoom"], A / e["zoom"]
    vx = min(max(0.0, e["cx"] - vw / 2), L - vw)
    vy = min(max(0.0, e["cy"] - vh / 2), A - vh)
    return (vx, vy, vw, vh)
