"""Esqueleto 2D da caricatura: ossos, catálogo de poses, transição com mola, respiração e andar.

Convenções: personagem de frente; origem no quadril, y cresce para baixo. Ângulos em graus. Para membros,
0 = apontando para baixo e positivo = para FORA do corpo (lado "d" gira para +x, lado "e" para -x); negativo
cruza na frente do corpo. Cada osso é relativo ao pai (antebraço relativo ao braço, mão ao antebraço…).
O tronco inclina o corpo todo acima do quadril (positivo = para +x).
"""
from __future__ import annotations

import math
import random
from typing import Any

from ..vetor.movimentos import suavizar

Pose = dict[str, float]

OSSOS = ("tronco", "cabeca", "braco_e", "antebraco_e", "mao_e", "braco_d", "antebraco_d", "mao_d",
         "perna_e", "canela_e", "perna_d", "canela_d")
MOLA_S = 0.28

_BASE: Pose = {"tronco": 0.0, "cabeca": 0.0, "braco_e": 10.0, "antebraco_e": -8.0, "mao_e": 0.0,
               "braco_d": 10.0, "antebraco_d": -8.0, "mao_d": 0.0, "perna_e": 4.0, "canela_e": -2.0,
               "perna_d": 4.0, "canela_d": -2.0, "quadril_y": 0.0}


def _p(**v: float) -> Pose:
    return {**_BASE, **{k: float(x) for k, x in v.items()}}


_CINTURA = dict(braco_d=48, antebraco_d=-100, braco_e=48, antebraco_e=-100)

POSES: dict[str, Pose] = {
    "parado": _p(),
    "fala": _p(cabeca=3, braco_d=32, antebraco_d=62, mao_d=10),
    "aponta": _p(tronco=2, braco_d=86, antebraco_d=4),
    "segura": _p(braco_d=22, antebraco_d=-78, mao_d=-10),
    "ergue": _p(tronco=-3, cabeca=-5, braco_d=165, antebraco_d=10),
    "bracos_cruzados": _p(braco_d=22, antebraco_d=-112, braco_e=22, antebraco_e=-118),
    "maos_na_cintura": _p(**_CINTURA),
    "bate_pe": _p(tronco=-2, **_CINTURA, perna_d=14, canela_d=-20),
    "conta_dedos": _p(cabeca=6, braco_d=20, antebraco_d=-98, braco_e=20, antebraco_e=-92),
    "comemora": _p(cabeca=-6, braco_d=158, antebraco_d=18, braco_e=152, antebraco_e=22, quadril_y=-6),
    "susto": _p(cabeca=-4, braco_d=118, antebraco_d=40, braco_e=112, antebraco_e=44, quadril_y=-4),
    "encolhe": _p(tronco=3, cabeca=8, braco_d=14, antebraco_d=-112, braco_e=14, antebraco_e=-108, quadril_y=16,
                  perna_d=22, canela_d=-40, perna_e=22, canela_e=-40),
    "ri": _p(tronco=-4, cabeca=-9, braco_d=20, antebraco_d=-100, braco_e=32, antebraco_e=42),
    "bravo": _p(tronco=4, cabeca=3, braco_d=62, antebraco_d=72, mao_d=-30, braco_e=48, antebraco_e=-100),
    "anda_1": _p(perna_d=10, canela_d=-20, perna_e=2, canela_e=0, braco_d=4, braco_e=20, quadril_y=-2),
    "anda_2": _p(perna_e=10, canela_e=-20, perna_d=2, canela_d=0, braco_e=4, braco_d=20, quadril_y=-2),
}


def _misturar(a: Pose, b: Pose, u: float) -> Pose:
    return {k: a[k] + (b[k] - a[k]) * u for k in a}


def pose_no_tempo(atos: list[dict[str, Any]], t: float) -> Pose:
    """Pose no segundo t. Atos: {"t": seg, "pose": nome}; atos sem "pose" não mexem no corpo."""
    seq = sorted((a for a in atos if a.get("pose")), key=lambda a: a["t"])
    if not seq:
        return dict(POSES["parado"])
    i = max((k for k, a in enumerate(seq) if a["t"] <= t), default=-1)
    if i <= 0:
        return dict(POSES[seq[0]["pose"]])
    alvo = POSES[seq[i]["pose"]]
    p = (t - seq[i]["t"]) / MOLA_S
    if p >= 1:
        return dict(alvo)
    inicio = pose_no_tempo(seq[:i], seq[i]["t"])
    return _misturar(inicio, alvo, suavizar("back", p))


def respirar(pose: Pose, t: float, semente: int) -> Pose:
    fase = random.Random(semente).random() * 2 * math.pi
    s = math.sin(2 * math.pi * t / 3.2 + fase)
    p = dict(pose)
    p["tronco"] += 1.2 * s
    p["quadril_y"] += 1.5 * s
    p["braco_d"] -= 1.0 * s
    p["braco_e"] += 1.0 * s
    return p


def andar(t: float, passo_s: float = 0.5) -> Pose:
    """Ciclo de andar: as pernas alternam; o quadril desce no contato e sobe na passagem."""
    fase = (t / passo_s) % 2.0
    a, b = (POSES["anda_1"], POSES["anda_2"]) if fase < 1 else (POSES["anda_2"], POSES["anda_1"])
    frac = fase % 1.0
    p = _misturar(a, b, suavizar("inOut", frac))
    p["quadril_y"] = -3.0 + 7.0 * math.cos(math.pi * frac) ** 2
    return p


def _dir(ang: float) -> tuple[float, float]:
    r = math.radians(ang)
    return math.sin(r), math.cos(r)


def juntas(pose: Pose, proporcao: dict[str, float]) -> dict[str, tuple[float, float, float]]:
    """Posição (x, y) e ângulo absoluto (0 = para baixo, positivo = para +x) de cada junta; origem no quadril."""
    pr = proporcao
    j: dict[str, tuple[float, float, float]] = {}
    qy = pose["quadril_y"]
    tr = pose["tronco"]
    j["quadril"] = (0.0, qy, tr)
    dx, dy = _dir(tr + 180)                               # o tronco aponta para cima
    px, py = dx * pr["tronco"], qy + dy * pr["tronco"]
    j["pescoco"] = (px, py, tr)
    j["cabeca"] = (px, py, tr + pose["cabeca"])
    ax, ay = _dir(tr + 90)                                # eixo dos ombros
    bx, by = px - dx * pr["tronco"] * 0.08, py - dy * pr["tronco"] * 0.08
    for lado, sinal in (("e", -1), ("d", 1)):
        ox, oy = bx + ax * sinal * pr["ombro"] / 2, by + ay * sinal * pr["ombro"] / 2
        a1 = tr + sinal * pose[f"braco_{lado}"]
        ux, uy = _dir(a1)
        cx, cy = ox + ux * pr["braco"], oy + uy * pr["braco"]
        a2 = a1 + sinal * pose[f"antebraco_{lado}"]
        ux, uy = _dir(a2)
        wx, wy = cx + ux * pr["antebraco"], cy + uy * pr["antebraco"]
        a3 = a2 + sinal * pose[f"mao_{lado}"]
        ux, uy = _dir(a3)
        j[f"ombro_{lado}"] = (ox, oy, a1)
        j[f"cotovelo_{lado}"] = (cx, cy, a2)
        j[f"pulso_{lado}"] = (wx, wy, a3)
        j[f"mao_{lado}"] = (wx + ux * pr["mao"] / 2, wy + uy * pr["mao"] / 2, a3)
        hx = sinal * pr["quadril"] / 2 * 0.62
        a4 = sinal * pose[f"perna_{lado}"]
        ux, uy = _dir(a4)
        kx, ky = hx + ux * pr["perna"], qy + uy * pr["perna"]
        a5 = a4 + sinal * pose[f"canela_{lado}"]
        ux, uy = _dir(a5)
        j[f"quadril_{lado}"] = (hx, qy, a4)
        j[f"joelho_{lado}"] = (kx, ky, a5)
        j[f"tornozelo_{lado}"] = (kx + ux * pr["canela"], ky + uy * pr["canela"], a5)
    return j


def mao(pose: Pose, proporcao: dict[str, float], lado: str) -> tuple[float, float, float]:
    return juntas(pose, proporcao)[f"mao_{lado}"]
