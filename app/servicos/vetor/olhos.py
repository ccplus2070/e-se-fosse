"""Olhos das cabeças vetorizadas, para a atuação facial chegar na arte do canal.

A cabeça da arte é UM desenho vetorizado inteiro: olhos, sobrancelhas e boca
estão assados no mesmo traço, sem camadas para animar. O que dá para animar
sem recortar a arte é a pupila: aqui a cabeça é rasterizada uma vez, os olhos
são achados pela cor (branco do olho + pupila escura) e o render passa a cobrir
a pupila antiga com a cor do branco e desenhar a nova no lugar do olhar. A tampa
é medida no raster: para no primeiro traço em volta da pupila, então nunca come
o contorno nem os cílios do olho.

Sem par de olhos confiável, o resultado é None e a cabeça fica como está: mexer
num rosto sem saber onde estão os olhos seria pior do que não mexer.
"""
from __future__ import annotations

import io
import math

import numpy as np
from PIL import Image

RASTER = 240            # largura em px da cabeça usada para achar os olhos


def _rgb(cor) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(int(max(0, min(255, c))) for c in cor[:3]))


def _rasterizar(svg: str) -> np.ndarray | None:
    """A cabeça em pixels (RGBA), na largura de RASTER."""
    try:
        import resvg_py
        png = resvg_py.svg_to_bytes(svg_string=svg, width=RASTER)
        return np.array(Image.open(io.BytesIO(bytes(png))).convert("RGBA"))
    except Exception:                     # resvg ou SVG quebrado: sem olhos, sem drama
        return None


def _blob(rot: np.ndarray, k: int) -> tuple[float, float, float, float, int]:
    """(cx, cy, largura, altura, área) de um pedaço rotulado."""
    ys, xs = np.nonzero(rot == k)
    return (float(xs.mean()), float(ys.mean()),
            float(xs.max() - xs.min() + 1), float(ys.max() - ys.min() + 1), int(ys.size))


def _palpebra(im: np.ndarray, ys: np.ndarray, xs: np.ndarray, escala: float, janela: np.ndarray) -> str:
    """Cobre o interior do olho pelo contorno da área branca, preservando armação e cílios."""
    r, g, b = (im[..., i].astype(int) for i in range(3))
    pele = janela & (im[..., 3] > 200) & (r >= 135) & (r - b >= 20) & (g - b >= 6)
    if not pele.any():
        return ""
    cor = _rgb(np.median(im[..., :3][pele], axis=0))
    inicio, fim = int(ys.min()), int(ys.max())
    faixas = [(int(xs[ys == y].min()), int(xs[ys == y].max()) + 1, y)
              for y in range(inicio, fim + 1) if (ys == y).any()]
    esquerda = [(x0, y) for x0, _, y in faixas]
    direita = [(x1, y + 1) for _, x1, y in reversed(faixas)]
    pontos = " ".join(f"{x * escala:.2f},{y * escala:.2f}" for x, y in esquerda + direita)
    x0, x1, y = max(faixas, key=lambda linha: linha[1] - linha[0])
    margem = (x1 - x0) * 0.10
    meio = (x0 + x1) / 2
    return (f'<g data-palpebra-arte=""><polygon points="{pontos}" fill="{cor}"/>'
            f'<path d="M{(x0 + margem) * escala:.2f} {y * escala:.2f} '
            f'Q{meio * escala:.2f} {(y + (fim - inicio) * 0.35) * escala:.2f} '
            f'{(x1 - margem) * escala:.2f} {y * escala:.2f}" '
            f'fill="none" stroke="#211917" stroke-width="{max(1, (x1 - x0) * escala * 0.06):.2f}" '
            'stroke-linecap="round"/></g>')


def achar(svg: str, w: float, h: float) -> list[dict] | None:
    """Olhos da cabeça: [{x, y, r, px, py, pr, branco, pupila}] (coordenadas da arte)."""
    from .arte import rotular

    im = _rasterizar(svg)
    if im is None or not im.size:
        return None
    r, g, b, a = (im[..., i].astype(int) for i in range(4))
    opaco = a > 40
    if not opaco.any():
        return None
    area_cabeca = float(opaco.sum())
    ys, xs = np.nonzero(opaco)
    topo, base = float(ys.min()), float(ys.max())
    altura = max(1.0, base - topo)
    centro_x = float(xs.mean())
    branco = opaco & (r > 225) & (g > 225) & (b > 225)

    rot, n = rotular(branco)
    candidatos = []
    for k in range(1, n + 1):
        cx, cy, lw, lh, area = _blob(rot, k)
        if not (0.0015 * area_cabeca <= area <= 0.11 * area_cabeca):
            continue                                    # inclui olhos grandes atrás de óculos
        if area / max(1.0, lw * lh) < 0.55:             # tem que ser redondo
            continue
        if not (0.45 <= lw / max(1.0, lh) <= 2.2):
            continue
        if cy > topo + 0.66 * altura:                   # o boné pode ocupar o topo
            continue
        candidatos.append({"k": k, "x": cx, "y": cy, "r": (lw + lh) / 4.0, "area": area})

    melhor = None
    for i, um in enumerate(candidatos):
        for outro in candidatos[i + 1:]:
            menor, maior = sorted((um["r"], outro["r"]))
            if menor / max(1e-6, maior) < 0.55:                     # olhos de tamanhos diferentes
                continue
            if abs(um["y"] - outro["y"]) > 0.10 * altura:           # um acima do outro
                continue
            if abs((um["x"] + outro["x"]) / 2 - centro_x) > 0.28 * (xs.max() - xs.min()):
                continue                                            # fora do meio do rosto
            if abs(um["x"] - outro["x"]) < 0.9 * (um["r"] + outro["r"]):
                continue
            total = um["area"] + outro["area"]
            if melhor is None or total > melhor[0]:
                melhor = (total, um, outro)
    if melhor is None:
        return None

    escuro = opaco & (np.maximum(np.maximum(r, g), b) < 110)
    escala = w / float(im.shape[1])
    saida = []
    for olho in sorted(melhor[1:], key=lambda o: o["x"]):
        ys, xs = np.nonzero(rot == olho["k"])
        x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
        cor_branco = [int(np.median(im[..., c][ys, xs])) for c in range(3)]
        caixa = np.zeros_like(escuro)
        folga = max(2, int(0.15 * olho["r"]))
        caixa[max(0, y0 - folga):y1 + folga, max(0, x0 - folga):x1 + folga] = True
        rp, np_ = rotular(escuro & caixa)
        pupila, raio = (olho["x"], olho["y"]), 0.45 * olho["r"]
        cor_pupila = [35, 35, 35]
        if np_:
            pedacos = [(j, *_blob(rp, j)) for j in range(1, np_ + 1)]
            # a pupila tem que caber no olho: quando ela encosta na pálpebra o traço
            # do contorno entra no mesmo pedaço escuro e não é pupila, é o olho todo
            pedacos = [p for p in pedacos if p[5] <= 0.85 * olho["area"]
                       and p[3] <= 1.6 * olho["r"] and p[4] <= 1.6 * olho["r"]]
            if pedacos:
                j, px_, py_, _, _, area_p = max(pedacos, key=lambda p: p[5])
                pupila = (px_, py_)
                raio = min(0.95 * olho["r"], math.sqrt(area_p / math.pi))
                ys_p, xs_p = np.nonzero(rp == j)
                cor_pupila = [int(np.median(im[..., c][ys_p, xs_p])) for c in range(3)]
        # tampa: só até onde ainda é branco do olho. A primeira coisa que não é
        # branco nem pupila (o traço do contorno, os cílios) limita o raio, então
        # encostar a pupila na pálpebra não deixa a tampa passar por cima do traço.
        janela = np.zeros_like(opaco)
        recorte = int(3 * olho["r"]) + 4
        janela[max(0, y0 - recorte):y1 + recorte, max(0, x0 - recorte):x1 + recorte] = True
        ys_t, xs_t = np.nonzero(opaco & ~branco & janela)
        raio_tampa = 1.05 * raio
        if ys_t.size:
            perto = np.hypot(xs_t - pupila[0], ys_t - pupila[1])
            perto = perto[perto > raio + 0.6]          # o borrão da própria pupila não conta
            if perto.size:
                raio_tampa = min(raio_tampa, float(perto.min()) - 0.4)
            else:
                raio_tampa = raio                      # olho justo: a pupila, no tamanho dela
        raio_tampa = max(0.0, raio_tampa)
        saida.append({"x": round(olho["x"] * escala, 2), "y": round(olho["y"] * escala, 2),
                      "r": round(olho["r"] * escala, 2), "branco": _rgb(cor_branco),
                      "px": round(pupila[0] * escala, 2), "py": round(pupila[1] * escala, 2),
                      "pr": round(raio * escala, 2), "tampa": round(raio_tampa * escala, 2),
                      "pupila": _rgb(cor_pupila), "palpebra": _palpebra(im, ys, xs, escala, janela)})
    return saida
