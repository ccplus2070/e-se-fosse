"""Cenários em camadas (céu/parede, fundo, meio, frente) no mesmo traço, com luz do momento e vida animada.

Tela 1080×1920, chão começando em y = CHAO. As camadas de meio e frente são transparentes fora das peças.
A luz "noite" esfria e escurece todas as cores; o fundo recebe um véu da cor do papel (menos contraste, mais
profundidade). "interior" acende um facho quente vindo da janela.
"""
from __future__ import annotations

import math
import random
import re
import sys
from functools import lru_cache
from pathlib import Path
from typing import Callable

from . import objetos, traco
from .cabeca import _elipse
from .paleta import LINHA_FINA, misturar, validar as validar_paleta

L, A = 1080, 1920
CHAO = 1380
LUZES = ("dia", "noite", "interior")
NOITE = "#22304a"
MADEIRA = "#8a5a34"
_HEX = re.compile(r"(?<=\")#[0-9a-fA-F]{6}(?=\")")   # só valores de atributo, nunca url(#id)


# --------------------------------------------------------------------------- peças

def _torto(pts: list[tuple[float, float]], amp: float, chave: str = "") -> list[tuple[float, float]]:
    """Desalinha os pontos (fixo por posição): o fundo tem o mesmo jeito torto das personagens."""
    rng = random.Random(f"torto:{chave}:{pts[0][0]:.0f}:{pts[0][1]:.0f}:{len(pts)}")
    return [(x + rng.uniform(-amp, amp), y + rng.uniform(-amp, amp)) for x, y in pts]


def _ret(x: float, y: float, w: float, h: float, amp: float | None = None) -> list[tuple[float, float]]:
    """Retângulo torto: cantos desalinhados e um leve tombo para um lado."""
    amp = min(14.0, 0.08 * min(w, h) + 3) if amp is None else amp
    rng = random.Random(f"ret:{x:.0f}:{y:.0f}:{w:.0f}:{h:.0f}")
    tomba = rng.uniform(-0.09, 0.09) * h
    return _torto([(x + tomba, y), (x + w + tomba, y), (x + w, y + h), (x, y + h)], amp, "r")


def _boing(t: float, semente: int) -> float:
    """De vez em quando (a cada 4–7 s) a peça dá um pulinho elástico; no resto do tempo vale 1."""
    rng = random.Random(f"boing:{semente}")
    te, ultimo = rng.uniform(1.0, 4.0), None
    while te <= t:
        ultimo = te
        te += rng.uniform(4.0, 7.0)
    if ultimo is None:
        return 1.0
    u = t - ultimo
    if u >= 0.45:
        return 1.0
    return 1.0 + 0.06 * math.sin(u / 0.45 * math.pi * 3) * (1 - u / 0.45)


def _elastico(svg_txt: str, x: float, base: float, t: float, semente: int, balanco: float = 0.0,
              periodo: float = 3.4) -> str:
    """Peça presa no chão em (x, base): balança (graus) e às vezes dá boing (estica e encolhe)."""
    b = _boing(t, semente)
    fase = random.Random(f"fase:{semente}").uniform(0, 6.28)
    a = balanco * math.sin(2 * math.pi * t / periodo + fase)
    return (f'<g transform="translate({x:.1f},{base:.1f}) rotate({a:.2f}) scale({1 / b:.4f},{b:.4f}) '
            f'translate({-x:.1f},{-base:.1f})">{svg_txt}</g>')


def parede_tabuas(cor: str, y0: float, y1: float, rng: random.Random) -> str:
    s = f'<rect x="0" y="{y0}" width="{L}" height="{y1 - y0}" fill="{cor}"/>'
    x = 0.0
    while x < L:
        x += rng.uniform(70, 120)
        s += traco.linha_fina([(x, y0), (x + rng.uniform(-14, 14), (y0 + y1) / 2), (x + rng.uniform(-10, 10), y1)], 3.0)
        for _ in range(2):           # nós da madeira
            yy = rng.uniform(y0 + 60, y1 - 60)
            s += traco.linha_fina([(x - 30, yy), (x - 22, yy - 4), (x - 14, yy)], 2.0)
    s += traco.forma(_ret(-10, y1 - 34, L + 20, 34), misturar(cor, "#1d1a17", 0.3), contorno=3, suave=False)  # rodapé
    return s


def parede_azulejo(cor: str, y0: float, y1: float) -> str:
    s = f'<rect x="0" y="{y0}" width="{L}" height="{y1 - y0}" fill="{cor}"/>'
    lado = 90
    for i in range(int((y1 - y0) // lado) + 1):
        s += traco.linha_fina([(0, y0 + i * lado), (L, y0 + i * lado)], 2.2, suave=False)
    for k in range(L // lado + 1):
        s += traco.linha_fina([(k * lado, y0), (k * lado, y1)], 2.2, suave=False)
    return s


def piso_tabuas(cor: str, y0: float = CHAO) -> str:
    s = traco.forma(_ret(-10, y0, L + 20, A - y0 + 10), cor, contorno=4, suave=False)
    for k in range(-6, 7):           # tábuas em perspectiva até um ponto de fuga acima da tela
        s += traco.linha_fina([(L / 2 + k * 40, y0), (L / 2 + k * 260, A)], 2.6, suave=False)
    for i, dy in enumerate((60, 150, 280, 460)):
        s += traco.linha_fina([(0, y0 + dy), (L, y0 + dy)], 2.0 + i * 0.3, suave=False)
    return s


def chao_terra(cor: str, y0: float = CHAO, rng: random.Random | None = None) -> str:
    s = traco.forma([(-10, y0 + 20), (300, y0 - 10), (700, y0 + 15), (L + 10, y0 - 5), (L + 10, A + 10), (-10, A + 10)],
                    cor, contorno=4)
    if rng:
        s += traco.textura((40, y0 + 80, L - 80, A - y0 - 120), "pontos", LINHA_FINA, rng.randrange(1 << 30), 0.6)
    return s


def janela(x: float, y: float, w: float, h: float, moldura: str, vidro: str) -> str:
    s = traco.forma(_ret(x - 14, y - 14, w + 28, h + 28), moldura, contorno=4, suave=False)
    s += traco.forma(_ret(x, y, w, h), vidro, contorno=3, suave=False)
    s += traco.pena([(x + w / 2, y), (x + w / 2, y + h)], 7, moldura, suave=False)
    s += traco.pena([(x, y + h / 2), (x + w, y + h / 2)], 7, moldura, suave=False)
    s += traco.forma(_ret(x - 26, y + h + 10, w + 52, 18), moldura, contorno=3, suave=False)
    return s


def facho(x: float, y: float, w: float, h: float, chao: float = CHAO) -> str:
    """Luz quente que entra pela janela e bate no chão."""
    pts = [(x, y), (x + w, y), (x + w + 260, chao + 240), (x + 120, chao + 240)]
    return (f'<path d="{traco.caminho(pts, True, False)}" fill="#fff0c2" opacity="0.18"/>'
            f'<path d="{traco.caminho([(x + 90, chao + 40), (x + w + 200, chao + 40), (x + w + 300, chao + 250), (x + 140, chao + 250)], True, False)}" '
            f'fill="#fff0c2" opacity="0.22"/>')


def porta(x: float, y: float, w: float, h: float, cor: str) -> str:
    s = traco.luz_diagonal([(x, y + 40), (x + w / 2, y), (x + w, y + 40), (x + w, y + h), (x, y + h)], cor)
    s += f'<circle cx="{x + w * 0.8:.0f}" cy="{y + h * 0.55:.0f}" r="7" fill="#d8a838" stroke="#1d1a17" stroke-width="2"/>'
    return s


def prateleira(x: float, y: float, w: float, cores: list[str], rng: random.Random) -> str:
    s = ""
    cx = x + 20
    while cx < x + w - 50:
        alt, larg = rng.uniform(40, 95), rng.uniform(28, 48)
        cor = rng.choice(cores)
        if rng.random() < 0.5:   # pote redondo
            s += traco.luz_diagonal(_elipse(cx + larg / 2, y - alt / 2, larg / 2, alt / 2, 10), cor, contorno=3)
        else:                    # garrafa
            s += traco.luz_diagonal([(cx, y), (cx, y - alt * 0.6), (cx + larg * 0.35, y - alt * 0.75),
                                     (cx + larg * 0.35, y - alt), (cx + larg * 0.65, y - alt),
                                     (cx + larg * 0.65, y - alt * 0.75), (cx + larg, y - alt * 0.6), (cx + larg, y)],
                                    cor, contorno=3, suave=False)
        cx += larg + rng.uniform(10, 26)
    s += traco.forma(_ret(x, y, w, 16), MADEIRA, contorno=3, suave=False)
    return s


def quadro_parede(x: float, y: float, w: float, h: float, moldura: str, dentro: str) -> str:
    return (traco.forma(_ret(x, y, w, h), moldura, contorno=4, suave=False)
            + traco.forma(_ret(x + 14, y + 14, w - 28, h - 28), dentro, contorno=2.5, suave=False)
            + traco.linha_fina([(x + 30, y + h - 40), (x + w / 2, y + h / 2), (x + w - 30, y + h - 50)], 3))


def cofre(x: float, y: float, r: float, cor: str) -> str:
    s = traco.luz_diagonal(_elipse(x, y, r, r, 24), cor, contorno=5)
    s += traco.forma(_elipse(x, y, r * 0.7, r * 0.7, 20), misturar(cor, "#1d1a17", 0.15), contorno=3)
    for k in range(6):
        a = k * math.pi / 3
        s += traco.pena([(x, y), (x + math.cos(a) * r * 0.55, y + math.sin(a) * r * 0.55)], 9)
    s += traco.forma(_elipse(x, y, r * 0.16, r * 0.16, 10), "#d8a838", contorno=3)
    return s


def mesa(x: float, y: float, w: float, cor: str) -> str:
    s = traco.luz_diagonal(_ret(x, y, w, 30), cor, suave=False)
    for px in (x + 20, x + w - 44):
        s += traco.luz_diagonal(_ret(px, y + 30, 24, 150), misturar(cor, "#1d1a17", 0.2), suave=False)
    return s


def trono(x: float, y: float, cor: str, estofado: str) -> str:
    s = traco.luz_diagonal([(x - 110, y), (x - 120, y - 330), (x - 60, y - 400), (x, y - 360), (x + 60, y - 400),
                            (x + 120, y - 330), (x + 110, y)], cor)
    s += traco.luz_diagonal([(x - 70, y - 40), (x - 76, y - 290), (x + 76, y - 290), (x + 70, y - 40)], estofado)
    s += traco.luz_diagonal(_ret(x - 130, y - 60, 260, 60), cor, suave=False)
    return s


def casa(x: float, base: float, w: float, h: float, parede: str, telhado: str) -> str:
    rng = random.Random(f"casa:{x:.0f}:{h:.0f}")
    tomba = rng.uniform(0.08, 0.17) * h * rng.choice((-1, 1))     # casas tortas, cada uma para um lado
    bar = rng.uniform(10, 26)                                       # parede barriguda
    corpo = _torto([(x + tomba, base - h), (x + w / 2 + tomba * 0.9, base - h - rng.uniform(-14, 14)),
                    (x + w + tomba, base - h), (x + w + tomba * 0.5 + bar, base - h / 2), (x + w, base),
                    (x + w / 2, base + 4), (x, base), (x + tomba * 0.5 - bar, base - h / 2)], 8, "casa")
    s = traco.luz_diagonal(corpo, parede)
    pico = (x + w / 2 + tomba * 1.3 + rng.uniform(-20, 20), base - h - w * rng.uniform(0.35, 0.6))
    s += traco.luz_diagonal(_torto([(x - 24 + tomba, base - h + 6), pico, (x + w + 24 + tomba, base - h + 6)], 5, "tel"),
                            telhado, suave=False)
    s += traco.forma(_ret(x + w * 0.2, base - h * 0.62, w * 0.25, h * 0.25), "#f2e2a8", contorno=3, suave=False)
    s += traco.forma(_ret(x + w * 0.58, base - h * 0.45, w * 0.24, h * 0.45), misturar(parede, "#1d1a17", 0.35),
                     contorno=3, suave=False)
    return s


def colina(y: float, cor: str, rng: random.Random, amp: float = 60) -> str:
    pts = [(-20, A)] + [(x, y + math.sin(x / 210 + rng.random()) * amp + rng.uniform(-25, 25)) for x in range(-20, L + 60, 90)] + [(L + 20, A)]
    return traco.luz_diagonal(pts, cor)


def arvore(x: float, base: float, esc: float, copa: str, tronco_cor: str = MADEIRA) -> str:
    curva = random.Random(f"arv:{x:.0f}").uniform(-30, 30) * esc
    s = traco.luz_diagonal([(x - 16 * esc, base), (x - 10 * esc + curva * 0.5, base - 90 * esc), (x - 8 * esc + curva, base - 170 * esc),
                            (x + 8 * esc + curva, base - 170 * esc), (x + 10 * esc + curva * 0.5, base - 90 * esc),
                            (x + 16 * esc, base)], tronco_cor)
    x += curva
    rq = random.Random(f"copa:{x:.0f}")
    pts = [(x + math.cos(a) * 95 * esc * rq.uniform(0.75, 1.25), base - 230 * esc + math.sin(a) * 85 * esc * rq.uniform(0.8, 1.2))
           for a in [k * 2 * math.pi / 12 for k in range(12)]]
    return s + traco.luz_diagonal(pts, copa)


def cerca(y: float, cor: str, x0: float = 0, x1: float = L) -> str:
    s = traco.forma(_ret(x0, y - 70, x1 - x0, 14), cor, contorno=3, suave=False)
    s += traco.forma(_ret(x0, y - 30, x1 - x0, 14), cor, contorno=3, suave=False)
    x = x0 + 10
    rng = random.Random(f"cerca:{y:.0f}:{x0:.0f}")
    while x < x1:
        alt, tomba = rng.uniform(85, 125), rng.uniform(-9, 9)
        s += traco.luz_diagonal([(x, y), (x + tomba, y - alt), (x + 14 + tomba, y - alt - 16), (x + 28 + tomba, y - alt),
                                 (x + 28, y)], cor, contorno=3, suave=False)
        x += rng.uniform(52, 72)
    return s


def sol(x: float, y: float, r: float) -> str:
    return (f'<circle cx="{x}" cy="{y}" r="{r * 1.6:.0f}" fill="#fff4c8" opacity="0.35"/>'
            + traco.forma(_elipse(x, y, r, r, 20), "#f3d06a", contorno=3.5))


def lua(x: float, y: float, r: float) -> str:
    return (f'<circle cx="{x}" cy="{y}" r="{r * 2.2:.0f}" fill="#f4ecd0" opacity="0.12"/>'
            f'<circle cx="{x}" cy="{y}" r="{r * 1.5:.0f}" fill="#f4ecd0" opacity="0.18"/>'
            + traco.forma(_elipse(x, y, r, r, 20), "#f1e8c8", contorno=3)
            + "".join(f'<circle cx="{x + dx}" cy="{y + dy}" r="{rr}" fill="#d9cfa8"/>' for dx, dy, rr in
                      ((-12, -8, 9), (14, 10, 6), (4, -18, 4))))


def nuvem(x: float, y: float, esc: float, cor: str = "#fbf6ea") -> str:
    pts = [(x - 120 * esc, y + 20 * esc), (x - 100 * esc, y - 20 * esc), (x - 40 * esc, y - 40 * esc), (x + 20 * esc, y - 55 * esc),
           (x + 90 * esc, y - 30 * esc), (x + 130 * esc, y + 15 * esc), (x + 60 * esc, y + 30 * esc), (x - 50 * esc, y + 32 * esc)]
    return traco.forma(pts, cor, contorno=3)


def fogao(x: float, y: float, cor: str) -> str:
    s = traco.luz_diagonal(_ret(x, y - 220, 260, 220), cor, suave=False)
    s += traco.forma(_ret(x + 30, y - 150, 200, 110), misturar(cor, "#1d1a17", 0.45), contorno=3, suave=False)
    s += traco.luz_diagonal(_ret(x + 90, y - 900, 80, 680), misturar(cor, "#1d1a17", 0.1), suave=False)   # chaminé
    s += objetos.solto("panela", x + 196, y - 236, 0.9)
    return s


def bancada(x: float, y: float, w: float, cor: str) -> str:
    s = traco.luz_diagonal(_ret(x, y - 40, w, 40), cor, suave=False)
    s += traco.luz_diagonal(_ret(x + 20, y, w - 40, 200), misturar(cor, "#1d1a17", 0.2), suave=False)
    for k in range(int(w // 140)):
        s += traco.forma(_ret(x + 40 + k * 140, y + 30, 100, 60), misturar(cor, "#f6efe0", 0.25), contorno=2.5, suave=False)
    return s


def frascos(x: float, y: float, cores: list[str]) -> str:
    s = ""
    for k, cor in enumerate(cores):
        cx = x + k * 70
        s += traco.forma([(cx - 8, y - 80), (cx + 8, y - 80), (cx + 8, y - 50), (cx + 28, y), (cx - 28, y), (cx - 8, y - 50)],
                         "#e8f1f2", contorno=3, suave=False)
        s += traco.forma([(cx - 16, y - 24), (cx + 16, y - 24), (cx + 26, y - 2), (cx - 26, y - 2)], cor, contorno=0, suave=False)
    return s


def lousa(x: float, y: float, w: float, h: float, rng: random.Random) -> str:
    s = traco.forma(_ret(x - 16, y - 16, w + 32, h + 32), MADEIRA, contorno=4, suave=False)
    s += traco.forma(_ret(x, y, w, h), "#2f4a40", contorno=3, suave=False)
    for i in range(5):            # rabiscos de giz
        yy = y + 40 + i * (h - 80) / 4
        pts = [(x + 30 + k * 40, yy + rng.uniform(-8, 8)) for k in range(int(rng.uniform(4, (w - 60) / 40)))]
        if len(pts) >= 2:
            s += traco.pena(pts, 3, "#e8e4d6", 0.8)
    return s


def arbusto(x: float, y: float, esc: float, cor: str) -> str:
    pts = [(x + math.cos(a) * 160 * esc * (1 + 0.15 * math.sin(a * 6)), y + math.sin(a) * 90 * esc)
           for a in [k * 2 * math.pi / 16 for k in range(16)]]
    return traco.luz_diagonal(pts, cor)


def vaso_planta(x: float, y: float, esc: float, cor_vaso: str, folha: str) -> str:
    s = ""
    for k in range(5):
        a = math.radians(-150 + k * 30)
        s += traco.luz_diagonal([(x, y - 120 * esc), (x + math.cos(a) * 160 * esc, y - 120 * esc + math.sin(a) * 200 * esc),
                                 (x + math.cos(a + 0.25) * 90 * esc, y - 120 * esc + math.sin(a + 0.25) * 110 * esc)], folha)
    s += traco.luz_diagonal([(x - 80 * esc, y - 130 * esc), (x + 80 * esc, y - 130 * esc), (x + 60 * esc, y), (x - 60 * esc, y)],
                            cor_vaso, suave=False)
    return s


def tapete(cor: str, borda: str) -> str:
    pts = [(L / 2 - 120, CHAO), (L / 2 + 120, CHAO), (L / 2 + 330, A), (L / 2 - 330, A)]
    return traco.forma(pts, borda, contorno=3, suave=False) + traco.forma(
        [(L / 2 - 100, CHAO + 10), (L / 2 + 100, CHAO + 10), (L / 2 + 290, A), (L / 2 - 290, A)], cor, contorno=0, suave=False)


# --------------------------------------------------------------------------- receitas

Receita = Callable[[list[str], str, random.Random], dict]


def _estandarte(x: float, cor: str, t: float, fase: float) -> str:
    onda = 10 * math.sin(t * 2.2 + fase)
    return traco.luz_diagonal([(x, 200), (x + 90, 200), (x + 90 + onda, 560), (x + 45 + onda * 0.6, 515),
                               (x + onda, 560)], cor, suave=False)


def _pendurado(nome: str, x: float, y: float, esc: float, t: float, fase: float) -> str:
    """Objeto pendurado num prego, balançando de leve."""
    a = 6 * math.sin(t * 1.8 + fase)
    prego = f'<circle cx="{x:.0f}" cy="{y:.0f}" r="5" fill="#1d1a17"/>'
    return prego + f'<g transform="rotate({a:.2f} {x:.0f} {y:.0f})">{objetos.solto(nome, x, y, esc)}</g>'


def _sala_trono(p: list[str], luz: str, rng: random.Random) -> dict:
    jan = (110, 420, 230, 330)
    ceu = parede_tabuas(p[0], 0, CHAO, rng)
    fundo = janela(*jan, MADEIRA, "#dfe9ee" if luz != "noite" else "#2a3858")
    fundo += quadro_parede(680, 330, 250, 200, p[1], p[2])
    fundo += piso_tabuas(misturar(p[3], MADEIRA, 0.35))
    meio = trono(560, CHAO + 40, p[1], misturar(p[2], "#b8324a", 0.4)) + tapete("#a8323a", p[1])
    if luz == "interior":
        meio = facho(*jan) + meio
    sp = rng.randrange(1 << 30)
    vaso = vaso_planta(90, A + 40, 1.4, p[1], p[2])
    anim = [("fundo", lambda t: _estandarte(420, p[2], t, 0.0) + _estandarte(900, p[2], t, 1.7)),
            ("frente", lambda t: _elastico(vaso, 90, A + 40, t, sp, balanco=2.0))]
    return {"ceu": ceu, "fundo": fundo, "meio": meio, "frente": "", "anim": anim}


def _cozinha(p: list[str], luz: str, rng: random.Random) -> dict:
    jan = (640, 360, 240, 300)
    ceu = parede_azulejo(misturar(p[4], p[2], 0.25), 0, CHAO)
    fundo = janela(*jan, MADEIRA, "#dfe9ee" if luz != "noite" else "#2a3858")
    fundo += prateleira(80, 520, 440, [p[0], p[1], p[2], "#f4efe3"], rng)
    fundo += prateleira(80, 820, 440, [p[1], p[2], p[0]], rng)
    fundo += piso_tabuas(misturar(p[3], MADEIRA, 0.3))
    meio = fogao(90, CHAO + 30, misturar(p[0], "#5a5f66", 0.5)) + mesa(700, CHAO + 70, 330, MADEIRA)
    if luz == "interior":
        meio = facho(*jan) + meio
    frente = traco.luz_diagonal(_ret(780, A - 150, 320, 160), misturar(MADEIRA, p[1], 0.2), suave=False)
    anim = [("fundo", lambda t: _pendurado("concha", 960, 760, 1.2, t, 0.4) + _pendurado("panela", 590, 980, 0.8, t, 2.0))]
    return {"ceu": ceu, "fundo": fundo, "meio": meio, "frente": frente, "anim": anim}


def _quintal(p: list[str], luz: str, rng: random.Random) -> dict:
    noite = luz == "noite"
    ceu = f'<rect width="{L}" height="{A}" fill="{misturar(p[4], "#bcd8e8", 0.45) if not noite else "#1e2a44"}"/>'
    ceu += lua(840, 300, 70) if noite else sol(840, 300, 80)
    if not noite:
        ceu += nuvem(260, 380, 1.1) + nuvem(700, 560, 0.8)
    fundo = colina(CHAO - 260, misturar(p[2], p[4], 0.35), rng, 50)
    meio = chao_terra(misturar(p[3], p[2], 0.25), CHAO, rng) + cerca(CHAO + 20, misturar(p[4], MADEIRA, 0.2), 450, L)
    sc, sa, sb = (rng.randrange(1 << 30) for _ in range(3))
    casa_s = casa(120, CHAO - 40, 300, 260, p[3], p[0])
    arv = arvore(820, CHAO - 30, 1.3, p[2])
    arb = arbusto(130, A + 20, 1.3, misturar(p[2], "#1d1a17", 0.1))
    anim = [("fundo", lambda t: _elastico(casa_s, 270, CHAO - 40, t, sc) + _elastico(arv, 820, CHAO - 30, t, sa, balanco=2.5)),
            ("frente", lambda t: _elastico(arb, 130, A + 20, t, sb, balanco=1.5))]
    return {"ceu": ceu, "fundo": fundo, "meio": meio, "frente": "", "anim": anim}


def _rua_vila(p: list[str], luz: str, rng: random.Random) -> dict:
    noite = luz == "noite"
    ceu = f'<rect width="{L}" height="{A}" fill="{misturar(p[4], "#bcd8e8", 0.35) if not noite else "#1e2a44"}"/>'
    ceu += lua(180, 260, 60) if noite else nuvem(250, 300, 1.0) + nuvem(800, 420, 0.9)
    casas = []
    x, k = -40.0, 0
    while x < L:
        w = rng.uniform(220, 300)
        casas.append((x, w, casa(x, CHAO - 10, w, rng.uniform(300, 460), [p[3], p[0], p[4], p[1]][k % 4],
                                 [p[2], p[0], p[2], p[1]][(k + 1) % 4])))
        x += w + 30
        k += 1
    pula = rng.randrange(len(casas))
    fundo = "".join(c for i, (_, _, c) in enumerate(casas) if i != pula)
    meio = chao_terra(misturar(p[3], "#9a8f80", 0.4), CHAO)
    meio += traco.forma([(-10, CHAO + 180), (L + 10, CHAO + 120), (L + 10, CHAO + 210), (-10, CHAO + 270)],
                        misturar(p[3], "#7a7068", 0.45), contorno=3)
    poste = (traco.luz_diagonal(_ret(950, 700, 26, A - 700), "#3a3f4a", suave=False)
             + traco.luz_diagonal(_ret(912, 640, 100, 80), "#3a3f4a", suave=False)
             + f'<circle cx="962" cy="700" r="30" fill="#f6e08a" opacity="{0.9 if noite else 0.4}"/>')
    sc, sp = rng.randrange(1 << 30), rng.randrange(1 << 30)
    px, pw, pc = casas[pula]
    anim = [("fundo", lambda t: _elastico(pc, px + pw / 2, CHAO - 10, t, sc)),
            ("frente", lambda t: _elastico(poste, 962, A, t, sp, balanco=0.8))]
    return {"ceu": ceu, "fundo": fundo, "meio": meio, "frente": "", "anim": anim}


def _campo_noite(p: list[str], luz: str, rng: random.Random) -> dict:
    escuro = luz == "noite"
    ceu = f'<rect width="{L}" height="{A}" fill="{"#1c2742" if escuro else misturar(p[4], "#bcd8e8", 0.4)}"/>'
    ceu += lua(760, 330, 85) if escuro else sol(760, 330, 85)
    fundo = colina(CHAO - 300, misturar(p[2], p[0], 0.4), rng, 70) + colina(CHAO - 160, p[2], rng, 40)
    meio = chao_terra(misturar(p[2], p[3], 0.3), CHAO, rng) + cerca(CHAO + 10, misturar(p[4], MADEIRA, 0.3), 0, 560)
    a1 = arvore(180, CHAO - 120, 1.0, misturar(p[2], "#1d1a17", 0.2))
    a2 = arvore(980, CHAO - 90, 1.2, p[2])
    arb = arbusto(980, A + 40, 1.4, misturar(p[2], "#1d1a17", 0.25))
    s1, s2, s3 = (rng.randrange(1 << 30) for _ in range(3))
    anim = [("fundo", lambda t: _elastico(a1, 180, CHAO - 120, t, s1, 2.0) + _elastico(a2, 980, CHAO - 90, t, s2, 2.5)),
            ("frente", lambda t: _elastico(arb, 980, A + 40, t, s3, 1.5))]
    return {"ceu": ceu, "fundo": fundo, "meio": meio, "frente": "", "anim": anim}


def _oficina(p: list[str], luz: str, rng: random.Random) -> dict:
    jan = (700, 380, 230, 280)
    ceu = parede_tabuas(misturar(p[0], MADEIRA, 0.4), 0, CHAO, rng)
    fundo = janela(*jan, MADEIRA, "#dfe9ee" if luz != "noite" else "#2a3858")
    fundo += prateleira(60, 560, 520, ["#9aa1a8", p[1], p[2]], rng)
    fundo += piso_tabuas(misturar(p[3], "#5a5f66", 0.35))
    meio = bancada(560, CHAO + 60, 480, MADEIRA) + objetos.solto("lupa", 800, CHAO - 20, 1.0, -70)
    if luz == "interior":
        meio = facho(*jan) + meio
    anim = [("fundo", lambda t: objetos.solto("peca_engrenagem", 200, 340, 1.4, t * 30)
             + objetos.solto("peca_engrenagem", 318, 290, 0.9, -t * 47 + 11)),
            ("frente", lambda t: objetos.solto("peca_engrenagem", 90, A - 60, 3.2, t * 12))]
    return {"ceu": ceu, "fundo": fundo, "meio": meio, "frente": "", "anim": anim}


def _laboratorio_branco(p: list[str], luz: str, rng: random.Random) -> dict:
    jan = (760, 360, 220, 300)
    ceu = parede_azulejo(misturar(p[4], "#ffffff", 0.4), 0, CHAO)
    fundo = janela(*jan, "#c9c4b8", "#dfe9ee" if luz != "noite" else "#2a3858")
    fundo += lousa(70, 330, 560, 360, rng)
    fundo += piso_tabuas(misturar(p[4], "#9aa1a8", 0.35))
    meio = bancada(40, CHAO + 60, 600, "#c9c4b8")
    if luz == "interior":
        meio = facho(*jan) + meio
    s1, s2 = rng.randrange(1 << 30), rng.randrange(1 << 30)
    fr = frascos(110, CHAO + 20, [p[0], p[1], p[2], "#7aa95c"])
    fr2 = frascos(880, A - 30, [p[1], p[2]])
    anim = [("meio", lambda t: _elastico(fr, 215, CHAO + 20, t, s1) + _bolhas(110, CHAO - 4, t)),
            ("frente", lambda t: _elastico(fr2, 915, A - 30, t, s2))]
    return {"ceu": ceu, "fundo": fundo, "meio": meio, "frente": "", "anim": anim}


def _bolhas(x: float, y: float, t: float) -> str:
    s = ""
    for k in range(4):
        cx = x + k * 70
        for j in range(3):
            fase = (t * 0.9 + j / 3 + k * 0.17) % 1.0
            s += (f'<circle cx="{cx + math.sin(fase * 9 + k) * 5:.1f}" cy="{y - 60 - fase * 90:.1f}" r="{3 + 4 * fase:.1f}" '
                  f'fill="none" stroke="#1d1a17" stroke-width="1.6" opacity="{0.8 * (1 - fase):.2f}"/>')
    return s


CENARIOS: dict[str, dict] = {
    "sala_trono": {"receita": _sala_trono, "tipo": "interior", "janela": (110, 420, 230, 330)},
    "cozinha": {"receita": _cozinha, "tipo": "interior", "janela": (640, 360, 240, 300), "fumaca": (286, 480)},
    "quintal": {"receita": _quintal, "tipo": "exterior"},
    "rua_vila": {"receita": _rua_vila, "tipo": "exterior"},
    "campo_noite": {"receita": _campo_noite, "tipo": "exterior"},
    "oficina": {"receita": _oficina, "tipo": "interior", "janela": (700, 380, 230, 280)},
    "laboratorio_branco": {"receita": _laboratorio_branco, "tipo": "interior", "janela": (760, 360, 220, 300)},
}


def _validar(nome: str, luz: str) -> dict:
    if nome not in CENARIOS:
        raise ValueError(f"O cenário '{nome}' não existe. Use: {', '.join(CENARIOS)}.")
    if luz not in LUZES:
        raise ValueError(f"A luz '{luz}' não existe. Use: {', '.join(LUZES)}.")
    return CENARIOS[nome]


def _tingir(svg_txt: str, alvo: str, quanto: float) -> str:
    return _HEX.sub(lambda m: misturar(m.group(0), alvo, quanto), svg_txt)


@lru_cache(maxsize=32)
def _estatico(nome: str, luz: str, pal: tuple[str, ...], semente: int) -> tuple[dict[str, str], list, str]:
    rng = random.Random(f"cenario:{nome}:{semente}")
    c = CENARIOS[nome]["receita"](list(pal), luz, rng)
    anim = c.pop("anim", [])
    papel = pal[4] if len(pal) > 4 else "#f2e6cc"
    c["fundo"] = _tingir(c["fundo"], papel, 0.16)            # véu: o fundo recua
    c["ceu"] = _tingir(c["ceu"], papel, 0.10)
    if luz == "noite":
        c = {k: _tingir(v, NOITE, 0.38) for k, v in c.items()}
    return c, anim, papel


def camadas(nome: str, luz: str, paleta: list[str], semente: int, t: float = 0.0) -> dict[str, str]:
    """As 4 camadas no segundo t (peças animadas balançam e às vezes dão boing)."""
    _validar(nome, luz)
    pal = tuple(validar_paleta(paleta))
    est, anim, papel = _estatico(nome, luz, pal, semente)
    c = dict(est)
    for camada, fn in anim:
        txt = fn(t)
        if camada == "fundo":
            txt = _tingir(txt, papel, 0.16)
        if luz == "noite":
            txt = _tingir(txt, NOITE, 0.38)
        c[camada] += txt
    return c


# --------------------------------------------------------------------------- vida

def _vidas(nome: str, luz: str) -> list[str]:
    rec = CENARIOS[nome]
    v: list[str] = []
    if rec["tipo"] == "interior":
        if luz == "interior":
            v.append("poeira")
        if luz == "noite":
            v.append("poeira")
    else:
        v += ["estrelas"] if luz == "noite" else ["passaros"]
        if nome in ("quintal", "campo_noite") and luz != "noite":
            v.append("folhas")
    if "fumaca" in rec:
        v.append("fumaca")
    return v


def vida(nome: str, luz: str, t: float, semente: int) -> str:
    """Elementos animados do cenário no segundo t (determinístico)."""
    rec = _validar(nome, luz)
    rng = random.Random(f"vida:{nome}:{semente}")
    s = ""
    for tipo in _vidas(nome, luz):
        if tipo == "poeira":
            x0, y0, w, _ = rec.get("janela", (300, 400, 300, 300))
            for _ in range(26):
                bx, by = x0 + rng.uniform(0, w + 240), rng.uniform(y0, CHAO + 200)
                vx, ph = rng.uniform(-6, 6), rng.uniform(0, 6.28)
                x = bx + vx * t + math.sin(t * 0.7 + ph) * 14
                y = by - 9 * t % 300 + math.cos(t * 0.5 + ph) * 10
                s += f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rng.uniform(1.5, 3.2):.1f}" fill="#fff6d8" opacity="0.65"/>'
        elif tipo == "passaros":
            for _ in range(3):
                x0, y0, v = rng.uniform(0, L), rng.uniform(220, 640), rng.uniform(40, 80)
                x = (x0 + v * t) % (L + 200) - 100
                asa = 14 * math.sin(t * 9 + x0)
                s += traco.pena([(x - 18, y0 - asa), (x, y0), (x + 18, y0 - asa)], 4.0, suave=False)
        elif tipo == "estrelas":
            for _ in range(42):
                x, y = rng.uniform(0, L), rng.uniform(0, CHAO - 380)
                w, ph = rng.uniform(1.5, 4), rng.uniform(0, 6.28)
                op = 0.35 + 0.65 * abs(math.sin(t * w + ph))
                r = rng.uniform(1.6, 3.4)
                s += f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="#fbf3d0" opacity="{op:.2f}"/>'
        elif tipo == "fumaca":
            fx, fy = rec["fumaca"]
            for k in range(5):
                fase = (t / 3.0 + k / 5) % 1.0
                r = 18 + 50 * fase
                s += (f'<circle cx="{fx + math.sin(fase * 6 + k) * 20:.1f}" cy="{fy - fase * 380:.1f}" r="{r:.1f}" '
                      f'fill="#efe9e0" opacity="{0.55 * (1 - fase):.2f}"/>')
        elif tipo == "folhas":
            for _ in range(6):
                x0, ph, v = rng.uniform(0, L), rng.uniform(0, 6.28), rng.uniform(50, 90)
                y = (rng.uniform(0, A) + v * t) % (CHAO + 200) - 100
                x = x0 + math.sin(t * 1.3 + ph) * 40
                a = math.sin(t * 2 + ph) * 0.8
                s += traco.forma([(x, y), (x + 14 * math.cos(a), y + 6 + 14 * math.sin(a)), (x + 2, y + 18)], "#c8853a",
                                 contorno=1.8)
    return s


# --------------------------------------------------------------------------- amostra

def amostra(destino: Path | None = None) -> Path:
    pal = ["#5b4b8a", "#e0b23a", "#3a7a6a", "#d9c9a3", "#f2e6cc"]
    nomes = list(CENARIOS)
    combos = [(n, "interior" if CENARIOS[n]["tipo"] == "interior" else "dia") for n in nomes] + [("quintal", "noite"),
                                                                                                    ("sala_trono", "noite")]
    esc = 0.25
    cw, ch = int(L * esc), int(A * esc)
    partes = []
    for i, (n, luz) in enumerate(combos):
        c = camadas(n, luz, pal, 1, 1.0)
        conteudo = c["ceu"] + c["fundo"] + vida(n, luz, 1.0, 1) + c["meio"] + c["frente"]
        partes.append(f'<g transform="translate({(i % 5) * cw},{(i // 5) * ch}) scale({esc})">'
                      f'<svg width="{L}" height="{A}" viewBox="0 0 {L} {A}">{conteudo}</svg></g>')
    linhas = (len(combos) + 4) // 5
    destino = destino or traco.pasta_amostras() / "cenarios.png"
    traco.raster(traco.svg("".join(partes), cw * 5, ch * linhas), cw * 5).save(destino)
    return destino


if __name__ == "__main__" and sys.argv[1:] == ["amostra"]:
    print(amostra())
