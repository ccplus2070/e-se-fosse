"""Objetos de cena desenhados no mesmo traço, e a mão que segura.

Cada objeto é desenhado nas próprias coordenadas e tem um ponto de pega (PEGA): é esse ponto que vai parar
exatamente na mão. Objetos "GIRA" acompanham o ângulo da mão (vassoura, lupa, concha); os outros ficam em pé.
"""
from __future__ import annotations

import math
import re
from typing import Callable

from . import traco
from .cabeca import OURO, _elipse
from .paleta import TINTA

Ponto = tuple[float, float]


def _galinha() -> str:
    # gorda feito um barril: corpo quase redondo, cabecinha, crista, bico e pernas finas
    corpo = traco.luz_diagonal([(-62, -10), (-50, -55), (-5, -72), (45, -60), (70, -25), (66, 20), (30, 48), (-30, 48),
                                (-62, 25)], "#f4efe6", contorno=4.2)
    asa = traco.luz_diagonal([(-28, -30), (20, -34), (42, -12), (30, 6), (34, 14), (14, 16), (16, 24), (-8, 20),
                              (-24, 8)], "#e6dfd0", contorno=3.2)
    asa += "".join(traco.linha_fina([(-14 + k * 12, -24 + k * 2), (-2 + k * 12, 10)], 2.2) for k in range(3))
    rabo = traco.luz_diagonal([(-58, -30), (-88, -62), (-82, -20), (-92, -5), (-60, 5)], "#f4efe6", contorno=3.5)
    cabeca = traco.luz_diagonal(_elipse(52, -80, 22, 21, 12), "#f4efe6", contorno=3.6)
    crista = traco.forma([(40, -98), (44, -114), (52, -104), (58, -118), (64, -100), (70, -108), (70, -92)], "#c8323a",
                         contorno=2.6)
    bico = traco.forma([(72, -82), (92, -76), (72, -70)], "#e8a83a", contorno=2.4, suave=False)
    barbela = traco.forma(_elipse(68, -64, 6, 9, 8), "#c8323a", contorno=2.0)
    olho = f'<circle cx="60" cy="-84" r="3.4" fill="{TINTA}"/>'
    pernas = "".join(traco.pena([(x, 45), (x + 2, 72)], 4.5, "#c8862a") + traco.pena([(x - 8, 74), (x + 2, 72), (x + 12, 76)], 3.5, "#c8862a")
                     for x in (-14, 18))
    return pernas + rabo + corpo + asa + cabeca + crista + barbela + bico + olho


def _ovo() -> str:
    return traco.luz_diagonal(_elipse(0, 0, 22, 28, 14), "#f3e6c8", contorno=3.4)


def _coroa() -> str:
    pts = [(-40, 20), (-46, -22), (-24, 0), (0, -32), (24, 0), (46, -22), (40, 20)]
    return traco.luz_diagonal(pts, OURO, suave=False) + traco.forma(_elipse(0, 4, 6, 6, 8), "#b8324a", contorno=1.8)


def _saco() -> str:
    corpo = traco.luz_diagonal([(-50, -20), (-30, -45), (30, -45), (50, -20), (58, 30), (35, 58), (-35, 58), (-58, 30)],
                               "#e9dfc6", contorno=4.0)
    boca = traco.luz_diagonal([(-18, -45), (-30, -78), (0, -66), (30, -78), (18, -45)], "#e9dfc6", contorno=3.4)
    amarra = traco.forma([(-24, -52), (24, -52), (24, -42), (-24, -42)], "#3a7a4a", contorno=2.6, suave=False)
    moeda = traco.forma(_elipse(0, 10, 18, 18, 12), OURO, contorno=3.0) + "".join(
        f'<circle cx="{math.cos(a) * 8:.1f}" cy="{10 + math.sin(a) * 8:.1f}" r="2.4" fill="{TINTA}"/>'
        for a in [k * 2 * math.pi / 6 for k in range(6)])
    return corpo + boca + amarra + moeda


def _carta() -> str:
    return (traco.luz_diagonal([(-42, -28), (42, -28), (42, 28), (-42, 28)], "#f6efdc", suave=False)
            + traco.pena([(-42, -28), (0, 4), (42, -28)], 3.0, suave=False)
            + traco.forma(_elipse(0, 6, 8, 8, 10), "#b8324a", contorno=2.0))


def _xicara() -> str:
    return (traco.luz_diagonal([(-26, -22), (26, -22), (20, 22), (-20, 22)], "#f6efdc", suave=False)
            + traco.pena([(24, -12), (40, -8), (38, 10), (20, 12)], 6)
            + f'<ellipse cx="0" cy="-22" rx="26" ry="5" fill="#6a3d22" stroke="{TINTA}" stroke-width="2.5"/>')


def _vassoura() -> str:
    cabo = traco.forma([(-4, -90), (4, -90), (4, 40), (-4, 40)], "#a8743a", contorno=3.0, suave=False)
    palha = traco.luz_diagonal([(-10, 36), (10, 36), (30, 100), (-30, 100)], "#d9b45a", suave=False)
    fios = "".join(traco.linha_fina([(x * 0.4, 44), (x, 96)], 2.0) for x in (-20, -10, 0, 10, 20))
    return cabo + palha + fios


def _livro() -> str:
    return (traco.luz_diagonal([(-34, -44), (34, -44), (34, 44), (-34, 44)], "#7a3b6e", suave=False)
            + traco.forma([(-34, 36), (34, 36), (34, 44), (-34, 44)], "#f6efdc", contorno=2.4, suave=False))


def _engrenagem() -> str:
    pts: list[Ponto] = []
    for k in range(16):
        a = k * 2 * math.pi / 16
        r = 40 if k % 2 == 0 else 30
        pts += [(math.cos(a - 0.12) * r, math.sin(a - 0.12) * r), (math.cos(a + 0.12) * r, math.sin(a + 0.12) * r)]
    return traco.luz_diagonal(pts, "#9aa1a8", suave=False) + traco.forma(_elipse(0, 0, 11, 11, 10), "#f6efe0", contorno=3)


def _asa() -> str:
    s = traco.luz_diagonal([(0, 0), (40, -40), (100, -50), (90, -20), (110, -10), (80, 10), (95, 30), (50, 30)],
                           "#8a5a34", contorno=3.6)
    return s + "".join(traco.linha_fina([(30 + k * 15, 5), (60 + k * 15, -25)], 2.2) for k in range(3))


def _pena() -> str:
    return (traco.luz_diagonal([(0, 40), (-14, 0), (-8, -40), (0, -60), (10, -38), (14, 2)], "#8a5a34", contorno=3)
            + traco.pena([(0, 50), (0, -55)], 2.4))


def _lupa() -> str:
    return (traco.forma([(-5, 0), (5, 0), (5, 60), (-5, 60)], "#6a3d22", contorno=3, suave=False)
            + traco.forma(_elipse(0, -26, 28, 28, 16), "#cfe6ef", contorno=5.0)
            + f'<path d="M-14 -36 Q-8 -46 4 -48" stroke="#ffffff" stroke-width="4" fill="none" stroke-linecap="round"/>')


def _concha() -> str:
    return (traco.forma([(-3, -70), (3, -70), (3, 20), (-3, 20)], "#9aa1a8", contorno=2.6, suave=False)
            + traco.luz_diagonal([(-24, 16), (24, 16), (18, 40), (0, 46), (-18, 40)], "#9aa1a8", contorno=3.4))


def _panela() -> str:
    return (traco.luz_diagonal([(-50, -20), (50, -20), (44, 34), (-44, 34)], "#5a5f66", suave=False)
            + traco.pena([(-50, -12), (-70, -14)], 8) + traco.pena([(50, -12), (70, -14)], 8)
            + f'<ellipse cx="0" cy="-20" rx="50" ry="8" fill="#c8a24a" stroke="{TINTA}" stroke-width="3"/>')


def _aguia() -> str:
    # de frente, asas abertas e tortas: cabeça branca, bico amarelo de gancho, olhar bravo
    asa_e = traco.luz_diagonal([(-30, -20), (-80, -70), (-140, -90), (-175, -70), (-160, -50), (-185, -35), (-160, -22),
                                (-178, -5), (-140, 0), (-150, 14), (-100, 10), (-40, 20)], "#6b4426", contorno=4.0)
    asa_d = f'<g transform="scale(-1,1)">{asa_e}</g>'
    penas = "".join(traco.linha_fina([(-60 - k * 25, -40 + k * 4), (-80 - k * 25, 6)], 2.4) for k in range(4))
    penas += f'<g transform="scale(-1,1)">{penas}</g>'
    corpo = traco.luz_diagonal([(-34, -30), (0, -44), (34, -30), (40, 30), (20, 70), (-20, 70), (-40, 30)],
                               "#7a4e2c", contorno=4.0)
    rabo = traco.luz_diagonal([(-22, 62), (22, 62), (34, 100), (0, 92), (-34, 100)], "#efe8da", contorno=3.4)
    cabeca = traco.luz_diagonal(_elipse(0, -60, 26, 24, 12), "#f3eee2", contorno=3.8)
    bico = traco.forma([(-10, -56), (10, -56), (8, -40), (0, -30), (-4, -40)], "#e8b23a", contorno=2.6)
    olhos = "".join(f'<circle cx="{x}" cy="-66" r="4" fill="{TINTA}"/>' for x in (-10, 10))
    sobr = traco.pena([(-20, -76), (-4, -70)], 4) + traco.pena([(20, -76), (4, -70)], 4)
    pes = "".join(traco.pena([(x, 70), (x, 84)], 4.5, "#e8b23a") + traco.pena([(x - 8, 88), (x, 84), (x + 8, 88)], 3.5, "#e8b23a")
                  for x in (-12, 12))
    return asa_e + asa_d + penas + rabo + pes + corpo + cabeca + bico + olhos + sobr


CATALOGO: dict[str, Callable[[], str]] = {
    "galinha": _galinha, "ovo": _ovo, "coroa": _coroa, "saco": _saco, "carta": _carta, "xicara": _xicara,
    "vassoura": _vassoura, "livro": _livro, "peca_engrenagem": _engrenagem, "asa": _asa, "pena": _pena,
    "lupa": _lupa, "concha": _concha, "panela": _panela, "aguia": _aguia,
}
PEGA: dict[str, Ponto] = {
    "galinha": (-30, -45), "ovo": (0, 0), "coroa": (0, 20), "saco": (0, -52), "carta": (-30, 10), "xicara": (34, 0),
    "vassoura": (0, -40), "livro": (-30, 0), "peca_engrenagem": (0, 0), "asa": (0, 0), "pena": (0, 40),
    "lupa": (0, 45), "concha": (0, -55), "panela": (-66, -14), "aguia": (0, 0),
}
GIRA = {"vassoura", "lupa", "concha", "pena"}
ESCALA_NA_MAO = {"galinha": 0.72, "saco": 0.8, "panela": 0.8}


def desenhar(nome: str) -> str:
    if nome not in CATALOGO:
        raise ValueError(f"O objeto '{nome}' não existe. Use: {', '.join(CATALOGO)}.")
    return CATALOGO[nome]()


_CAIXAS: dict[str, tuple[float, float, float, float]] = {}
_NUM_PAR = re.compile(r"(-?\d+(?:\.\d+)?)[ ,](-?\d+(?:\.\d+)?)")


def caixa(nome: str) -> tuple[float, float, float, float]:
    """Caixa (x, y, largura, altura) do desenho, relativa ao ponto de pega e sem escala."""
    if nome not in _CAIXAS:
        txt = desenhar(nome)
        pts = [(float(a), float(b)) for d in re.findall(r'<path d="([^"]+)"', txt) for a, b in _NUM_PAR.findall(d)]
        px, py = PEGA[nome]
        x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
        y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
        _CAIXAS[nome] = (x0 - px, y0 - py, x1 - x0, y1 - y0)
    return _CAIXAS[nome]


def na_mao(nome: str, mao: tuple[float, float, float], ajuste: tuple[float, float, float] = (0, 0, 0),
           escala: float = 1.0) -> str:
    """O objeto com o ponto de pega exatamente na mão; gira com a mão se for de girar."""
    desenho = desenhar(nome)
    mx, my, ang = mao
    px, py = PEGA[nome]
    rot = ajuste[2] + (-ang if nome in GIRA else 0.0)
    return (f'<g data-objeto="{nome}" transform="translate({mx + ajuste[0]:.2f},{my + ajuste[1]:.2f}) '
            f'rotate({rot:.2f}) scale({escala:.3f}) translate({-px:.2f},{-py:.2f})">{desenho}</g>')


def solto(nome: str, x: float, y: float, escala: float = 1.0, rot: float = 0.0) -> str:
    """Objeto parado no cenário, com o ponto de pega em (x, y)."""
    return na_mao(nome, (x, y, 0.0), (0, 0, rot), escala)


_TRANSF = re.compile(r'transform="translate\(([-\d.]+),([-\d.]+)\) rotate\(([-\d.]+)\) scale\(([-\d.]+)\) '
                     r'translate\(([-\d.]+),([-\d.]+)\)"')


def _ponto_de_pega_transformado(g: str, nome: str) -> Ponto:
    """Para conferência: onde o ponto de pega do objeto foi parar depois da transformação."""
    tx, ty, rot, esc, ux, uy = (float(v) for v in _TRANSF.search(g).groups())
    px, py = PEGA[nome]
    x, y = (px + ux) * esc, (py + uy) * esc
    a = math.radians(rot)
    return tx + x * math.cos(a) - y * math.sin(a), ty + x * math.sin(a) + y * math.cos(a)

