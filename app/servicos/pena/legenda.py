"""Legenda: 1 a 3 palavras por vez, amarela com contorno, centrada a 80% da altura e fora dos rostos."""
from __future__ import annotations

from PIL import Image, ImageDraw

AMARELO = (255, 216, 74)
CONTORNO = (29, 26, 23)
CENTRO = 0.80
TOPO_MIN = 0.55
_FECHA = (".", "!", "?", ",", ";", ":", "…")


def grupos(palavras: list[tuple[float, float, str]], max_palavras: int = 3,
           max_s: float = 1.1) -> list[tuple[float, float, str]]:
    """Agrupa as palavras faladas em legendas curtas; a pontuação fecha o grupo."""
    saida: list[tuple[float, float, str]] = []
    atual: list[tuple[float, float, str]] = []
    for w in palavras:
        if atual and (len(atual) >= max_palavras or w[1] - atual[0][0] > max_s):
            saida.append((atual[0][0], atual[-1][1], " ".join(x[2] for x in atual)))
            atual = []
        atual.append(w)
        if w[2].endswith(_FECHA):
            saida.append((atual[0][0], atual[-1][1], " ".join(x[2] for x in atual)))
            atual = []
    if atual:
        saida.append((atual[0][0], atual[-1][1], " ".join(x[2] for x in atual)))
    return saida


def posicao(altura: int, caixa_texto_h: int, rostos: list[tuple[float, float, float, float]]) -> int:
    """y do topo do texto: centro a 80%; sobe para cima de rosto no caminho; nunca acima de 55%."""
    y = CENTRO * altura - caixa_texto_h / 2
    for _ in range(len(rostos) + 1):
        bate = [r for r in rostos if r[1] < y + caixa_texto_h and r[1] + r[3] > y]
        if not bate:
            break
        y = min(r[1] for r in bate) - caixa_texto_h - 0.004 * altura
    return int(round(max(y, TOPO_MIN * altura)))


def desenhar(img: Image.Image, texto: str, rostos: list[tuple[float, float, float, float]]) -> Image.Image:
    from ..montagem import _fonte_que_cabe, _texto_contornado
    w, h = img.size
    d = ImageDraw.Draw(img)
    fonte = _fonte_que_cabe(d, texto, int(w * 0.075), int(w * 0.88))
    caixa = d.textbbox((0, 0), texto, font=fonte, stroke_width=int(w * 0.0065))
    alt = caixa[3] - caixa[1]
    y = posicao(h, alt, rostos)
    _texto_contornado(d, (w / 2, y), texto, fonte, AMARELO, CONTORNO, max(2, int(w * 0.0065)), "mt")
    return img
