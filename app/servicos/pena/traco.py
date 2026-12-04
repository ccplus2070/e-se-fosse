"""Traço de pena, formas chapadas, luz dura em diagonal, texturas e padrões de tecido (SVG).

Tudo devolve pedaços de SVG (strings). A pena é uma forma preenchida (contorno de ida e volta), larga no meio
e fina nas pontas; contornos fechados são feitos de 3 traços que se sobrepõem um pouco, como à mão.
"""
from __future__ import annotations

import hashlib
import io
import math
import random
import re
import sys
from pathlib import Path

from PIL import Image

from .paleta import LINHA_FINA, OPACIDADE_FINA, TINTA, tons

Ponto = tuple[float, float]
_AMOSTRAS = 10          # amostras por trecho de curva


def _f(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".") if abs(v) >= 0.05 else "0"


def _id(*partes: object) -> str:
    return hashlib.md5(repr(partes).encode()).hexdigest()[:10]


# --------------------------------------------------------------------------- curvas

def _controles(pts: list[Ponto], fechada: bool) -> list[tuple[Ponto, Ponto, Ponto, Ponto]]:
    """Trechos de Bézier cúbica (p1, c1, c2, p2) de uma Catmull-Rom pelos pontos."""
    n = len(pts)
    trechos = []
    ultimo = n if fechada else n - 1
    for i in range(ultimo):
        p0 = pts[(i - 1) % n] if (fechada or i > 0) else pts[i]
        p1, p2 = pts[i], pts[(i + 1) % n]
        p3 = pts[(i + 2) % n] if (fechada or i + 2 < n) else p2
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        trechos.append((p1, c1, c2, p2))
    return trechos


def caminho(pontos: list[Ponto], fechada: bool = True, suave: bool = True) -> str:
    """O atributo d de um caminho pelos pontos (suave = curva passando por eles)."""
    if not suave or len(pontos) < 3:
        d = "M" + " L".join(f"{_f(x)} {_f(y)}" for x, y in pontos)
        return d + (" Z" if fechada else "")
    tr = _controles(pontos, fechada)
    d = f"M{_f(tr[0][0][0])} {_f(tr[0][0][1])}"
    for _, c1, c2, p2 in tr:
        d += f" C{_f(c1[0])} {_f(c1[1])} {_f(c2[0])} {_f(c2[1])} {_f(p2[0])} {_f(p2[1])}"
    return d + (" Z" if fechada else "")


def amostrar(pontos: list[Ponto], fechada: bool = False, suave: bool = True) -> list[Ponto]:
    """Pontos ao longo da curva (a mesma que `caminho` desenha)."""
    if len(pontos) < 2:
        return list(pontos)
    if not suave or len(pontos) < 3:
        seq = pontos + ([pontos[0]] if fechada else [])
        saida: list[Ponto] = []
        for a, b in zip(seq, seq[1:]):
            for k in range(_AMOSTRAS):
                u = k / _AMOSTRAS
                saida.append((a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u))
        saida.append(seq[-1])
        return saida
    saida = []
    for p1, c1, c2, p2 in _controles(pontos, fechada):
        for k in range(_AMOSTRAS):
            u = k / _AMOSTRAS
            a, b, c, d = (1 - u) ** 3, 3 * u * (1 - u) ** 2, 3 * u * u * (1 - u), u ** 3
            saida.append((a * p1[0] + b * c1[0] + c * c2[0] + d * p2[0],
                          a * p1[1] + b * c1[1] + c * c2[1] + d * p2[1]))
    saida.append(_controles(pontos, fechada)[-1][3])
    return saida


# --------------------------------------------------------------------------- pena

def _larguras(n: int, largura: float) -> list[float]:
    """Largura ao longo de n amostras: cheia no meio, 15% nas pontas."""
    if n == 1:
        return [largura]
    return [largura * max(0.15, max(0.0, math.sin(math.pi * i / (n - 1))) ** 0.6) for i in range(n)]


def _contorno_pena(pts: list[Ponto], largura: float) -> str:
    n = len(pts)
    larg = _larguras(n, largura)
    esq, dir_ = [], []
    for i, (x, y) in enumerate(pts):
        ax, ay = pts[max(0, i - 1)]
        bx, by = pts[min(n - 1, i + 1)]
        dx, dy = bx - ax, by - ay
        m = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / m, dx / m
        h = larg[i] / 2
        esq.append((x + nx * h, y + ny * h))
        dir_.append((x - nx * h, y - ny * h))
    return caminho(esq + dir_[::-1], fechada=True, suave=False)


def pena(pontos: list[Ponto], largura: float, cor: str = TINTA, opacidade: float = 1.0,
         suave: bool = True) -> str:
    """Um traço de pena pelos pontos."""
    pts = amostrar(pontos, fechada=False, suave=suave)
    if len(pts) < 2:
        return ""
    op = "" if opacidade >= 1 else f' opacity="{opacidade:.2f}"'
    return f'<path d="{_contorno_pena(pts, largura)}" fill="{cor}"{op}/>'


def linha_fina(pontos: list[Ponto], largura: float = 2.0, suave: bool = True) -> str:
    """Detalhe fino (ruga, dobra de roupa): tom quente e meio transparente."""
    return pena(pontos, largura, LINHA_FINA, OPACIDADE_FINA, suave)


def _contorno_a_mao(contorno_pts: list[Ponto], largura: float, cor: str = TINTA) -> str:
    """Contorno fechado em 3 traços que se sobrepõem (nunca uma linha de largura igual)."""
    n = len(contorno_pts)
    if n < 4 or largura <= 0:
        return ""
    pecas = []
    passo = n / 3
    sobra = max(2, n // 18)
    for k in range(3):
        a = int(k * passo)
        b = int((k + 1) * passo) + sobra
        seq = [contorno_pts[i % n] for i in range(a, b + 1)]
        pecas.append(f'<path d="{_contorno_pena(seq, largura)}" fill="{cor}"/>')
    return "".join(pecas)


def forma(pontos: list[Ponto], cor: str, contorno: float = 4.0, fechada: bool = True,
          suave: bool = True, extra: str = "") -> str:
    """Forma de cor chapada com contorno de pena."""
    d = caminho(pontos, fechada, suave)
    corpo = f'<path d="{d}" fill="{cor}"{extra}/>'
    return corpo + _contorno_a_mao(amostrar(pontos, fechada=True, suave=suave), contorno)


def luz_diagonal(pontos: list[Ponto], cor: str, angulo: float = 35.0, contorno: float = 4.0,
                 suave: bool = True, luz_da_esquerda: bool = True) -> str:
    """Forma em dois tons: a parte de cima/esquerda em cor base, o resto em sombra, divididas por uma reta."""
    t = tons(cor)
    d = caminho(pontos, True, suave)
    cid = "c" + _id(tuple(pontos), cor, angulo, luz_da_esquerda)
    xs, ys = [p[0] for p in pontos], [p[1] for p in pontos]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    r = math.hypot(max(xs) - min(xs), max(ys) - min(ys)) + 10
    a = math.radians(angulo)
    ux, uy = (math.cos(a), math.sin(a)) if luz_da_esquerda else (-math.cos(a), math.sin(a))
    nx, ny = (uy, -ux) if luz_da_esquerda else (-uy, ux)     # normal para o lado da luz (para cima)
    if ny > 0:
        nx, ny = -nx, -ny
    ox, oy = cx - nx * r * 0.12, cy - ny * r * 0.12            # luz pega um pouco mais da metade
    pol = [(ox - ux * 2 * r, oy - uy * 2 * r), (ox + ux * 2 * r, oy + uy * 2 * r),
           (ox + ux * 2 * r + nx * 2 * r, oy + uy * 2 * r + ny * 2 * r),
           (ox - ux * 2 * r + nx * 2 * r, oy - uy * 2 * r + ny * 2 * r)]
    pts_pol = " ".join(f"{_f(x)},{_f(y)}" for x, y in pol)
    return (f'<defs><clipPath id="{cid}"><path d="{d}"/></clipPath></defs>'
            f'<path d="{d}" fill="{t["sombra"]}"/>'
            f'<g clip-path="url(#{cid})"><polygon points="{pts_pol}" fill="{t["base"]}"/></g>'
            + _contorno_a_mao(amostrar(pontos, fechada=True, suave=suave), contorno))


# --------------------------------------------------------------------------- texturas e padrões

TEXTURAS = ("risquinhos", "pontos", "fileiras")
_MARCA = re.compile(r"M(-?[\d.]+) (-?[\d.]+) L(-?[\d.]+) (-?[\d.]+)")


def textura(caixa: tuple[float, float, float, float], tipo: str, cor: str, semente: int,
            densidade: float = 1.0) -> str:
    """Marcas curtas (≤ 12 px) dentro da caixa: nunca hachura longa."""
    if tipo not in TEXTURAS:
        raise ValueError(f"Textura '{tipo}' não existe. Use: {', '.join(TEXTURAS)}.")
    x, y, w, h = caixa
    rng = random.Random(semente)
    n = max(3, int(w * h / 900 * densidade))
    marcas = []
    for _ in range(n):
        px, py = x + rng.random() * w, y + rng.random() * h
        if tipo == "risquinhos":
            c = rng.uniform(4, 9)
            a = math.radians(-35 + rng.uniform(-12, 12))
            marcas.append((px, py, px + math.cos(a) * c, py + math.sin(a) * c))
        elif tipo == "pontos":
            marcas.append((px, py, px + 0.1, py))
        else:
            c = rng.uniform(5, 8)
            for k in range(3):
                marcas.append((px + k * 3.2, py, px + k * 3.2 + 1.2, py + c))
    d = " ".join(f"M{a:.1f} {b:.1f} L{c:.1f} {e:.1f}" for a, b, c, e in marcas)
    larg = 2.4 if tipo == "pontos" else 1.4
    return (f'<path d="{d}" stroke="{cor}" stroke-width="{larg}" stroke-linecap="round" fill="none" '
            f'opacity="{OPACIDADE_FINA}" data-textura="{tipo}"/>')


def _comprimentos(svg_textura: str) -> list[float]:
    return [math.hypot(float(c) - float(a), float(d) - float(b)) for a, b, c, d in _MARCA.findall(svg_textura)]


PADROES = ("listras", "bolinhas", "xadrez", "flores")


def padrao(tipo: str, cor: str, fundo: str, escala: float = 1.0) -> tuple[str, str]:
    """(id, <defs> com o <pattern>) de um tecido; use fill="url(#id)"."""
    if tipo not in PADROES:
        raise ValueError(f"Padrão '{tipo}' não existe. Use: {', '.join(PADROES)}.")
    s = 26 * escala
    pid = f"p{tipo[:3]}{_id(tipo, cor, fundo, round(escala, 2))}"
    base = f'<rect width="{_f(s)}" height="{_f(s)}" fill="{fundo}"/>'
    if tipo == "listras":
        miolo = f'<rect width="{_f(s / 3)}" height="{_f(s)}" fill="{cor}"/>'
        extra = ' patternTransform="rotate(30)"'
    elif tipo == "bolinhas":
        miolo = (f'<circle cx="{_f(s / 4)}" cy="{_f(s / 4)}" r="{_f(s / 9)}" fill="{cor}"/>'
                 f'<circle cx="{_f(3 * s / 4)}" cy="{_f(3 * s / 4)}" r="{_f(s / 9)}" fill="{cor}"/>')
        extra = ""
    elif tipo == "xadrez":
        miolo = (f'<rect width="{_f(s / 2)}" height="{_f(s)}" fill="{cor}" opacity="0.55"/>'
                 f'<rect width="{_f(s)}" height="{_f(s / 2)}" fill="{cor}" opacity="0.55"/>')
        extra = ""
    else:
        cx, cy, r = s / 2, s / 2, s / 9
        petalas = "".join(
            f'<circle cx="{_f(cx + math.cos(k * 2 * math.pi / 5) * r * 1.3)}" '
            f'cy="{_f(cy + math.sin(k * 2 * math.pi / 5) * r * 1.3)}" r="{_f(r)}" fill="{cor}"/>' for k in range(5))
        miolo = petalas + f'<circle cx="{_f(cx)}" cy="{_f(cy)}" r="{_f(r * 0.8)}" fill="{tons(cor)["luz"]}"/>'
        extra = ""
    defs = (f'<defs><pattern id="{pid}" width="{_f(s)}" height="{_f(s)}" patternUnits="userSpaceOnUse"{extra}>'
            f'{base}{miolo}</pattern></defs>')
    return pid, defs


# --------------------------------------------------------------------------- documento e raster

def svg(conteudo: str, largura: int, altura: int,
        viewbox: tuple[float, float, float, float] | None = None) -> str:
    vb = " ".join(_f(v) for v in (viewbox or (0, 0, largura, altura)))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{largura}" height="{altura}" '
            f'viewBox="{vb}">{conteudo}</svg>')


def raster(documento: str, largura: int) -> Image.Image:
    import resvg_py
    png = resvg_py.svg_to_bytes(svg_string=documento, width=int(largura))
    return Image.open(io.BytesIO(bytes(png))).convert("RGBA")


def pasta_amostras() -> Path:
    from ... import config
    p = config.DADOS / "laboratorio" / "_amostras"
    p.mkdir(parents=True, exist_ok=True)
    return p


def amostra(destino: Path | None = None) -> Path:
    """Folha de conferência visual do traço."""
    pal = ["#c8553d", "#f2d0a4", "#2d6a8e", "#7aa95c", "#f6efe0"]
    partes = [f'<rect width="1200" height="800" fill="{pal[4]}"/>']
    partes.append(pena([(60, 80), (360, 80)], 9))
    partes.append(pena([(60, 160), (160, 110), (260, 200), (360, 140)], 9))
    partes.append(linha_fina([(60, 230), (200, 210), (360, 240)], 3))
    blob = [(0, -90), (70, -60), (95, 10), (60, 80), (-10, 95), (-80, 50), (-90, -30)]
    for i, cor in enumerate(pal[:3]):
        ox, oy = 520 + i * 230, 170
        partes.append(luz_diagonal([(x + ox, y + oy) for x, y in blob], cor))
    for i, tipo in enumerate(TEXTURAS):
        ox = 60 + i * 230
        partes.append(forma([(ox, 360), (ox + 200, 360), (ox + 200, 560), (ox, 560)], pal[1], suave=False))
        partes.append(textura((ox + 10, 370, 180, 180), tipo, LINHA_FINA, semente=i))
    for i, tipo in enumerate(PADROES):
        pid, defs = padrao(tipo, pal[0], pal[1])
        ox = 60 + i * 280
        partes.append(defs + forma([(ox, 600), (ox + 240, 600), (ox + 240, 770), (ox, 770)], f"url(#{pid})", suave=False))
    destino = destino or pasta_amostras() / "traco.png"
    raster(svg("".join(partes), 1200, 800), 1200).save(destino)
    return destino


if __name__ == "__main__" and sys.argv[1:] == ["amostra"]:
    print(amostra())
