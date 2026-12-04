"""Vida no fundo do E se fosse? 2D: pássaros, nuvens, folhas, poeira, estrelas e fumaça.

Desenhado no estilo limpo do canal (formas simples, sem traço retrô), por cima do cenário e
ATRÁS dos atores (o produtor chama antes de compor o quadro), então nunca cobre um rosto.
Tudo vem de `semente(i)` e do tempo: o mesmo quadro sai sempre igual.
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw

EXTERNOS = ("recreio", "rua", "praca", "patio", "quadra", "parque", "jardim", "campo", "praia", "floresta",
            "quintal")


TRACO = (24, 24, 28, 255)


def semente(i: float) -> float:
    x = math.sin(i * 127.1 + 311.7) * 43758.5453
    return x - math.floor(x)


def externo(cena: dict) -> bool:
    cid = str(cena.get("cenario") or "")
    return any(x in cid for x in EXTERNOS) or str(cena.get("ambiente_sonoro") or "") in ("recreio", "rua", "praca")


def _nuvens(d: ImageDraw.ImageDraw, w: int, h: int, t: float) -> None:
    faixa = w * 1.6
    for i in range(3):
        cx = (semente(i + 9) * faixa + t * w * (0.012 + semente(i) * 0.01)) % faixa - w * 0.3
        cy = h * (0.04 + semente(i + 3) * 0.10)
        r = w * (0.07 + semente(i + 5) * 0.04)
        bolas = ((-1.1, 0.25, 0.75), (0, 0, 1.0), (1.1, 0.2, 0.8), (0.5, 0.35, 0.7))
        traco = max(2, w // 240)
        for cor, folga in ((TRACO, traco), ((255, 255, 255, 255), 0)):   # contorno escuro como a arte do canal
            for dx, dy, k in bolas:
                rr = r * k + folga
                d.ellipse((cx + dx * r - rr, cy + dy * r - rr * 0.7 - folga * 0.3,
                           cx + dx * r + rr, cy + dy * r + rr * 0.7 + folga * 0.3), fill=cor)


def _passaros(d: ImageDraw.ImageDraw, w: int, h: int, t: float) -> None:
    for i in range(3):
        ciclo = 9 + i * 2.3
        k = ((t + i * 3.1) % ciclo) / ciclo
        x = -0.1 * w + k * 1.2 * w
        y = h * (0.08 + i * 0.03) + math.sin(k * 6 + i) * h * 0.01
        asa = w * 0.03
        bate = (0.3 + abs(math.sin(t * 9 + i)) * 0.7) * asa * 0.6
        d.line((x - asa, y - bate, x, y, x + asa, y - bate), fill=(30, 30, 36, 220), width=max(2, w // 220),
               joint="curve")


def _folhas(d: ImageDraw.ImageDraw, w: int, h: int, t: float) -> None:
    for i in range(10):
        queda = (t * (0.06 + semente(i) * 0.05) + semente(i + 7)) % 1.0
        x = semente(i + 1) * w + math.sin(t * 1.3 + i) * w * 0.03
        y = -0.05 * h + queda * 1.1 * h
        r = w * (0.012 + semente(i + 4) * 0.007)
        achata = 0.4 + 0.3 * abs(math.sin(t * 2 + i))
        cor = ((214, 120, 40, 235), (120, 170, 60, 235), (230, 170, 50, 235))[i % 3]
        d.ellipse((x - r, y - r * achata, x + r, y + r * achata), fill=cor, outline=TRACO,
                  width=max(1, w // 400))


def _poeira(d: ImageDraw.ImageDraw, w: int, h: int, t: float) -> None:
    for i in range(30):
        x = semente(i) * w + math.sin(t * 0.3 + i) * w * 0.02
        y = h * (0.15 + ((semente(i + 4) * 0.7 + t * (0.004 + semente(i + 2) * 0.006)) % 0.7))
        r = max(1.0, w * 0.0035)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 250, 225, 80))


def _estrelas(d: ImageDraw.ImageDraw, w: int, h: int, t: float) -> None:
    for i in range(25):
        x, y = semente(i) * w, semente(i + 11) * h * 0.35
        brilho = int(90 + 110 * (0.5 + 0.5 * math.sin(t * (1.5 + semente(i + 3) * 2) + i * 2)))
        r = max(1.0, w * (0.002 + semente(i + 6) * 0.002))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 230, brilho))


def _fumaca(d: ImageDraw.ImageDraw, w: int, h: int, t: float) -> None:
    for i in range(6):
        k = ((t * 0.35 + i / 6) % 1.0)
        x = w * 0.78 + math.sin(t * 1.1 + i) * w * 0.02 * (1 + k * 2)
        y = h * (0.55 - k * 0.3)
        r = w * (0.02 + k * 0.05)
        d.ellipse((x - r, y - r, x + r, y + r), fill=(235, 235, 235, int(110 * (1 - k))))


def desenhar(img: Image.Image, cena: dict, t: float) -> Image.Image:
    w, h = img.size
    camada = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(camada)
    noite = str(cena.get("hora") or "dia") == "noite"
    if externo(cena):
        if noite:
            _estrelas(d, w, h, t)
        else:
            _nuvens(d, w, h, t)
            _passaros(d, w, h, t)
        _folhas(d, w, h, t)
    else:
        _poeira(d, w, h, t)
    if "cozinha" in str(cena.get("cenario") or ""):
        _fumaca(d, w, h, t)
    base = img.convert("RGBA")
    base.alpha_composite(camada)
    return base.convert("RGB")
