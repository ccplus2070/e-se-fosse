"""Corpo de frente: proporções por tipo, tronco comprido, braços finos, roupa com padrão, cinto, mãos e sapatos."""
from __future__ import annotations

import math

from . import traco
from .cabeca import _elipse
from .paleta import misturar, tons

Juntas = dict[str, tuple[float, float, float]]

_BASE = {
    "medio": {"tronco": 150, "braco": 82, "antebraco": 76, "mao": 22, "perna": 100, "canela": 95, "ombro": 74,
              "quadril": 56, "largura": 80, "pescoco": 16, "grossura": 1.0},
    "grande": {"tronco": 132, "braco": 76, "antebraco": 70, "mao": 24, "perna": 72, "canela": 68, "ombro": 100,
               "quadril": 92, "largura": 124, "pescoco": 12, "grossura": 1.3},
    "magro": {"tronco": 166, "braco": 92, "antebraco": 86, "mao": 20, "perna": 112, "canela": 106, "ombro": 62,
              "quadril": 42, "largura": 54, "pescoco": 22, "grossura": 0.8},
    "baixo": {"tronco": 120, "braco": 66, "antebraco": 60, "mao": 22, "perna": 70, "canela": 66.5, "ombro": 72,
              "quadril": 58, "largura": 82, "pescoco": 12, "grossura": 1.05},
}
SAPATO_H = 14
CALCA_PADRAO = "#39405e"
CINTO = "#3a2a20"


def proporcao(ficha: dict) -> dict[str, float]:
    p = dict(_BASE[ficha["corpo"]])
    if ficha["idade"] == 0:                       # criança: corpo menor (a cabeça quase não diminui)
        p = {k: (v * 0.7 if k != "grossura" else v * 0.85) for k, v in p.items()}
    return p


def altura_do_quadril(prop: dict[str, float]) -> float:
    return prop["perna"] + prop["canela"] + SAPATO_H


def tubo(pts: list[tuple[float, float]], larguras: list[float]) -> list[tuple[float, float]]:
    """Contorno de um membro (largura em cada junta), para preencher com luz_diagonal."""
    amostras = []
    for i in range(len(pts) - 1):
        (ax, ay), (bx, by) = pts[i], pts[i + 1]
        for k in range(6):
            u = k / 6
            amostras.append((ax + (bx - ax) * u, ay + (by - ay) * u, larguras[i] + (larguras[i + 1] - larguras[i]) * u))
    amostras.append((*pts[-1], larguras[-1]))
    esq, dir_ = [], []
    n = len(amostras)
    for i, (x, y, w) in enumerate(amostras):
        ax, ay, _ = amostras[max(0, i - 1)]
        bx, by, _ = amostras[min(n - 1, i + 1)]
        m = math.hypot(bx - ax, by - ay) or 1.0
        nx, ny = -(by - ay) / m, (bx - ax) / m
        esq.append((x + nx * w / 2, y + ny * w / 2))
        dir_.append((x - nx * w / 2, y - ny * w / 2))
    # pontas arredondadas
    (x0, y0, w0), (x1, y1, w1) = amostras[0], amostras[-1]
    a0 = math.atan2(amostras[1][1] - y0, amostras[1][0] - x0)
    a1 = math.atan2(y1 - amostras[-2][1], x1 - amostras[-2][0])
    fim = [(x1 + math.cos(a1 + t) * w1 / 2, y1 + math.sin(a1 + t) * w1 / 2) for t in (math.pi * 0.25, 0, -math.pi * 0.25)]
    ini = [(x0 + math.cos(a0 + math.pi + t) * w0 / 2, y0 + math.sin(a0 + math.pi + t) * w0 / 2)
           for t in (math.pi * 0.25, 0, -math.pi * 0.25)]
    return esq + fim + dir_[::-1] + ini


def _pano(pts: list[tuple[float, float]], ficha: dict, cor: str, suave: bool = True) -> str:
    """Pedaço de roupa: luz diagonal na cor + o padrão do tecido por cima."""
    r = ficha["roupa"]
    s = traco.luz_diagonal(pts, cor, suave=suave)
    if r["padrao"] != "liso":
        marca = r.get("cor2") or tons(cor)["luz"]
        pid, defs = traco.padrao(r["padrao"], marca, "none", 1.0)
        s += defs + f'<path d="{traco.caminho(pts, True, suave)}" fill="url(#{pid})"/>'
        s += traco._contorno_a_mao(traco.amostrar(pts, fechada=True, suave=suave), 4.0)
    return s


def _no_tronco(j: Juntas, s: float, w: float) -> tuple[float, float]:
    """Ponto no tronco: s de 0 (quadril) a 1 (pescoço), w lateral (positivo = +x)."""
    qx, qy, tr = j["quadril"]
    px, py, _ = j["pescoco"]
    a = math.radians(tr)
    return qx + (px - qx) * s + w * math.cos(a), qy + (py - qy) * s + w * math.sin(a)


def tronco(ficha: dict, j: Juntas, prop: dict[str, float]) -> str:
    o, q, l = prop["ombro"] / 2, prop["quadril"] / 2, prop["largura"] / 2
    barriga = 1.12 if ficha["corpo"] == "grande" else 1.0
    lado = [(0.0, q * 1.05), (0.18, l * 0.95 * barriga), (0.42, l * barriga), (0.72, (l + o) / 2), (0.9, o * 1.08),
            (1.0, o * 0.45)]
    pts = [_no_tronco(j, s, w) for s, w in lado] + [_no_tronco(j, s, -w) for s, w in reversed(lado)]
    cor = ficha["roupa"]["cor"]
    s = _pano(pts, ficha, cor)
    # gola
    gola = ficha["roupa"]["gola"]
    gx, gy = _no_tronco(j, 0.995, 0)
    if gola == "v":
        s += traco.forma([_no_tronco(j, 1.0, -o * 0.42), _no_tronco(j, 0.8, 0), _no_tronco(j, 1.0, o * 0.42)],
                         ficha["pele"], contorno=3.0, suave=False)
    elif gola == "babado":
        bab = [(gx + math.cos(a) * o * 0.75, gy + 6 + math.sin(a) * 14 + (4 if k % 2 else 0))
               for k, a in enumerate([math.pi * (1 - i / 9) for i in range(10)])]
        s += traco.forma([(gx - o * 0.75, gy - 4)] + bab[::-1] + [(gx + o * 0.75, gy - 4)], "#f4efe3", contorno=2.6)
    else:
        s += traco.pena([(gx - o * 0.45, gy - 2), (gx, gy + 10), (gx + o * 0.45, gy - 2)], 4.0)
    # dobras finas da roupa
    for w in (-0.45, 0.4):
        s += traco.linha_fina([_no_tronco(j, 0.55, l * w), _no_tronco(j, 0.38, l * w * 1.1)], 2.4)
    return f'<g data-parte="tronco">{s}</g>'


def cinto(ficha: dict, j: Juntas, prop: dict[str, float]) -> str:
    """Cinto com fivela: vai por cima do vestido."""
    q, l = prop["quadril"] / 2, prop["largura"] / 2
    barriga = 1.12 if ficha["corpo"] == "grande" else 1.0
    s = ""
    w_cinto = q * 1.05 + (l * barriga - q * 1.05) * 0.5
    c = [_no_tronco(j, 0.06, -w_cinto), _no_tronco(j, 0.06, w_cinto), _no_tronco(j, 0.13, w_cinto * 1.02),
         _no_tronco(j, 0.13, -w_cinto * 1.02)]
    s += traco.forma(c, CINTO, contorno=2.6, suave=False)
    fx, fy = _no_tronco(j, 0.095, 0)
    s += (f'<rect x="{fx - 9:.1f}" y="{fy - 8:.1f}" width="18" height="16" rx="2" fill="none" '
          f'stroke="#d8a838" stroke-width="4"/>')
    return f'<g data-parte="cinto">{s}</g>'


def saia(ficha: dict, j: Juntas, prop: dict[str, float]) -> str:
    if ficha["roupa"]["comprimento"] != "vestido":
        return ""
    q = prop["quadril"] / 2
    cintura = [_no_tronco(j, 0.1, -q * 1.15), _no_tronco(j, 0.1, q * 1.15)]
    fundo_y = j["quadril"][1] + prop["perna"] + prop["canela"] * 0.62
    pts = [cintura[0], cintura[1], (q * 1.55, fundo_y), (q * 0.5, fundo_y + 4), (-q * 0.5, fundo_y + 4), (-q * 1.55, fundo_y)]
    return f'<g data-parte="vestido">{_pano(pts, ficha, ficha["roupa"]["cor"])}</g>'


def perna(ficha: dict, j: Juntas, prop: dict[str, float], lado: str) -> str:
    g = prop["grossura"]
    pts = [j[f"quadril_{lado}"][:2], j[f"joelho_{lado}"][:2], j[f"tornozelo_{lado}"][:2]]
    vestido = ficha["roupa"]["comprimento"] == "vestido"
    cor = misturar(ficha["pele"], "#3a2a2a", 0.15) if vestido else (ficha["roupa"].get("cor2") or CALCA_PADRAO)
    larg = [30 * g, 24 * g, 18 * g] if not vestido else [20 * g, 17 * g, 14 * g]
    s = traco.luz_diagonal(tubo(pts, larg), cor, contorno=3.6, suave=False)
    tx, ty, _ = j[f"tornozelo_{lado}"]
    sinal = 1 if lado == "d" else -1
    sapato = [(tx - sinal * 8, ty - 4), (tx + sinal * 16, ty - 6), (tx + sinal * 26, ty + 4), (tx + sinal * 22, ty + SAPATO_H),
              (tx - sinal * 12, ty + SAPATO_H), (tx - sinal * 14, ty + 4)]
    s += traco.luz_diagonal(sapato, "#2e2420", contorno=3.2)
    return f'<g data-parte="perna_{lado}">{s}</g>'


def braco(ficha: dict, j: Juntas, prop: dict[str, float], lado: str) -> str:
    g = prop["grossura"]
    pts = [j[f"ombro_{lado}"][:2], j[f"cotovelo_{lado}"][:2], j[f"pulso_{lado}"][:2]]
    larg = [24 * g, 19 * g, 15 * g]
    cor = ficha["roupa"]["cor"]
    if ficha["roupa"]["comprimento"] == "curto":
        manga = tubo([pts[0], ((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2)], [larg[0] * 1.15, larg[0] * 1.1])
        s = traco.luz_diagonal(tubo(pts, larg), ficha["pele"], contorno=3.4, suave=False)
        s += _pano(manga, ficha, cor, suave=False)
    else:
        s = _pano(tubo(pts, larg), ficha, cor, suave=False)
        wx, wy, a = j[f"pulso_{lado}"]
        ux, uy = math.sin(math.radians(a)), math.cos(math.radians(a))
        s += traco.pena([(wx - uy * larg[2] * 0.6 - ux * 3, wy + ux * larg[2] * 0.6 - uy * 3),
                         (wx + uy * larg[2] * 0.6 - ux * 3, wy - ux * larg[2] * 0.6 - uy * 3)], 3.2)   # punho
    return f'<g data-parte="braco_{lado}">{s}</g>'


def mao(ficha: dict, j: Juntas, prop: dict[str, float], lado: str) -> str:
    """Mãozinha de punho fechado, com nós dos dedos."""
    mx, my, a = j[f"mao_{lado}"]
    r = prop["mao"] * 0.62
    pele = misturar(ficha["pele"], "#7a4a32", 0.18)
    s = traco.luz_diagonal(_elipse(mx, my, r, r * 1.1, 11), pele, contorno=3.2)
    ux, uy = math.sin(math.radians(a)), math.cos(math.radians(a))
    for k in (-1, 0, 1):          # nós dos dedos
        cx, cy = mx + ux * r * 0.45 + uy * k * r * 0.45, my + uy * r * 0.45 - ux * k * r * 0.45
        s += traco.linha_fina([(cx - ux * 3, cy - uy * 3), (cx + ux * 3, cy + uy * 3)], 2.2)
    sinal = 1 if lado == "d" else -1
    s += traco.luz_diagonal(_elipse(mx - sinal * r * 0.8, my - r * 0.2, r * 0.38, r * 0.5, 8), pele, contorno=2.6)  # polegar
    return f'<g data-parte="mao_{lado}">{s}</g>'


def pescoco(ficha: dict, j: Juntas, prop: dict[str, float]) -> str:
    px, py, tr = j["pescoco"]
    a = math.radians(tr)
    topo = (px + math.sin(a) * prop["pescoco"], py - math.cos(a) * prop["pescoco"] - 6)
    w = 22 * prop["grossura"]
    return traco.luz_diagonal(tubo([(px, py + 6), topo], [w, w * 0.95]), ficha["pele"], contorno=3.2, suave=False)

