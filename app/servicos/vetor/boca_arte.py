"""Localiza o traço da boca para animá-lo na própria cabeça da expressão."""
from __future__ import annotations

import numpy as np

from . import olhos
from .arte import rotular


def achar(svg: str, largura: float, altura: float, par: list[dict] | None) -> dict | None:
    im = olhos._rasterizar(svg)
    if im is None:
        return None
    h, w = im.shape[:2]
    sx, sy = largura / w, altura / h
    yy, xx = np.indices((h, w))
    if par:
        centro = sum(o["x"] for o in par) / (2 * sx)
        raio = sum(o["r"] for o in par) / (2 * sy)
        olhos_y = sum(o["y"] for o in par) / (2 * sy)
        comeco = max(h * 0.55, olhos_y + raio * 0.88)
    else:
        centro, comeco = w * 0.56, h * 0.61
    rgb = im[..., :3].astype(int)
    escuro = (rgb.max(axis=2) < 105) & (im[..., 3] >= 180)
    regio = (abs(xx - centro) < w * 0.29) & (yy >= comeco) & (yy < h * 0.92)
    rot, total = rotular(escuro & regio)
    opaco = im[..., 3] >= 180
    pele = (rgb[..., 0] > 135) & (rgb[..., 0] - rgb[..., 2] >= 23) & opaco
    candidatos = []
    for i in range(1, total + 1):
        ys, xs = np.nonzero(rot == i)
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        larg, alt = x1 - x0 + 1, y1 - y0 + 1
        if not (w * 0.075 <= larg <= w * 0.46 and 2 <= alt <= h * 0.22):
            continue
        if not regio[y0, x0] or y0 < comeco + 1 or y1 >= h * 0.91:
            continue
        folga = 3
        y0, y1 = y0 - folga, y1 + folga + 1
        x0, x1 = x0 - folga, x1 + folga + 1
        if x0 < 1 or x1 >= w or y0 < 1 or y1 >= h:
            continue
        borda = np.zeros((y1 - y0, x1 - x0), bool)
        borda[[0, -1], :] = True
        borda[:, [0, -1]] = True
        vizinha = pele[y0:y1, x0:x1] & borda
        if vizinha.sum() < borda.sum() * 0.66 or not opaco[y0:y1, x0:x1].all():
            continue
        cor = olhos._rgb(np.median(rgb[y0:y1, x0:x1][vizinha], axis=0))
        pontos = larg - abs((x0 + x1) / 2 - centro) * 0.4
        candidatos.append((pontos, {"x": float(x0 * sx), "y": float(y0 * sy),
                                    "w": float((x1 - x0) * sx), "h": float((y1 - y0) * sy),
                                    "pele": cor}))
    return max(candidatos, key=lambda c: c[0])[1] if candidatos else None


def desenhar(boca: dict | None, forma: str | None, expressao: str) -> str:
    if boca is None or forma not in {"A", "E", "O", "M", "X"}:
        return ""
    x, y, w, h = (boca[k] for k in ("x", "y", "w", "h"))
    cx, cy = x + w / 2, y + h / 2
    # Caixinha só cobre o traço da boca. A expressão permanece nos olhos e nas sobrancelhas.
    fundo = f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" fill="{boca["pele"]}"/>'
    contorno = 'stroke="#191216" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"'
    if forma in {"M", "X"}:
        curvatura = -5 if expressao in {"panico", "triste", "bravo"} else 5
        desenho = f'<path d="M-13 0 Q0 {curvatura} 13 0" fill="none" {contorno}/>'
    elif forma == "O":
        desenho = f'<ellipse cx="0" cy="0" rx="7" ry="9" fill="#49242a" {contorno}/>'
    else:
        abertura = 7 if forma == "E" else 14
        desenho = (f'<path d="M-15 -3 Q0 -9 15 -3 Q0 {abertura} -15 -3Z" '
                   f'fill="#49242a" {contorno}/>')
    escala = w / 42
    return f'<g data-boca-falada="">{fundo}<g transform="translate({cx:.2f} {cy:.2f}) scale({escala:.3f})">{desenho}</g></g>'
