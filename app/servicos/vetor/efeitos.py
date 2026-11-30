"""Biblioteca de efeitos animados (explosão, fumaça, poeira, estrelas…), em vetor, no traço do canal.

Desenhados por código, como os movimentos: custo zero, sempre iguais, servem para todo
personagem e todo episódio. O roteiro pede em cada fala ("efeito": "explosao"); o efeito
aparece junto do personagem que fala, no ponto certo do corpo (cabeça, corpo, pés, acima), e o
som combinando entra sozinho.

Cada efeito desenha em unidades da altura do personagem (100 = a altura toda), centrado
no ponto de âncora. p vai de 0 a 1 no tempo do efeito.
"""
from __future__ import annotations

from functools import lru_cache
from io import BytesIO

import math
from typing import Any, Callable

CONTORNO = 'stroke="#1a1a1a" stroke-width="1.6" stroke-linejoin="round"'


def _estrela(cx: float, cy: float, r: float, pontas: int = 5, interno: float = 0.45, giro: float = 0) -> str:
    pts = []
    for i in range(pontas * 2):
        a = giro + math.pi * i / pontas - math.pi / 2
        rr = r if i % 2 == 0 else r * interno
        pts.append(f"{cx + rr * math.cos(a):.2f},{cy + rr * math.sin(a):.2f}")
    return " ".join(pts)


def _explosao(p: float) -> str:
    s = 0.25 + 1.0 * (1 - (1 - min(1, p / 0.45)) ** 3)          # cresce rápido
    alfa = 1.0 if p < 0.6 else max(0.0, 1 - (p - 0.6) / 0.4)
    camadas = [(34, "#ff4b1f", 12, 0.55), (25, "#ff9d1c", 10, 0.5), (15, "#ffe14a", 9, 0.45)]
    corpo = "".join(f'<polygon points="{_estrela(0, 0, r * s, n, i, p * 0.6)}" fill="{c}" {CONTORNO}/>'
                    for r, c, n, i in camadas)
    fumaca = "".join(f'<circle cx="{math.cos(a) * 30 * s:.1f}" cy="{math.sin(a) * 26 * s:.1f}" '
                     f'r="{7 * s:.1f}" fill="#9a9a9a" {CONTORNO}/>'
                     for a in (0.3, 1.5, 2.7, 3.9, 5.1)) if p > 0.35 else ""
    return f'<g opacity="{alfa:.2f}">{fumaca}{corpo}</g>'


def _fumaca(p: float) -> str:
    out = ""
    for i in range(4):
        q = (p + i / 4) % 1
        out += (f'<circle cx="{math.sin(q * 6 + i) * 6:.1f}" cy="{-q * 40:.1f}" r="{5 + q * 9:.1f}" '
                f'fill="#b9b9b9" opacity="{(1 - q) * 0.9:.2f}" {CONTORNO}/>')
    return out


def _poeira(p: float) -> str:
    out, alfa = "", max(0.0, 1 - p)
    for lado in (-1, 1):
        for i in range(3):
            d = (6 + i * 7) * (0.4 + p)
            out += (f'<circle cx="{lado * d:.1f}" cy="{-2 - i * 2.5 - p * 4:.1f}" r="{(4 + i) * (0.6 + p):.1f}" '
                    f'fill="#d8c3a0" opacity="{alfa:.2f}" {CONTORNO}/>')
    return out


def _estrelas(p: float) -> str:
    out = ""
    for i in range(4):
        a = 2 * math.pi * (p + i / 4)
        out += (f'<polygon points="{_estrela(math.cos(a) * 16, math.sin(a) * 5 - 3, 4.5, giro=a)}" '
                f'fill="#ffd93b" {CONTORNO}/>')
    return out


def _suor(p: float) -> str:
    out = ""
    for i, (dx, atraso) in enumerate(((12, 0.0), (17, 0.45))):
        q = (p + atraso) % 1
        y = -6 + q * 14
        out += (f'<path d="M{dx},{y - 4} Q{dx + 3},{y + 1} {dx},{y + 2.5} Q{dx - 3},{y + 1} {dx},{y - 4} Z" '
                f'fill="#6fc3ff" opacity="{1 - q * 0.8:.2f}" {CONTORNO}/>')
    return out


def _coracao(p: float) -> str:
    out = ""
    for i in range(3):
        q = (p + i / 3) % 1
        x, y, s = (i - 1) * 9 + math.sin(q * 6) * 2, -q * 22, 0.6 + 0.5 * math.sin(q * math.pi)
        out += (f'<path transform="translate({x:.1f},{y:.1f}) scale({s:.2f})" '
                f'd="M0,4 C-8,-2 -5,-9 0,-4 C5,-9 8,-2 0,4 Z" fill="#ff4f7b" opacity="{1 - q:.2f}" {CONTORNO}/>')
    return out


def _raio(p: float) -> str:
    aceso = 1.0 if (p * 4) % 1 < 0.6 else 0.25
    return (f'<polygon points="2,-16 -6,1 0,1 -3,15 8,-3 2,-3 6,-16" fill="#ffe14a" '
            f'opacity="{aceso:.2f}" {CONTORNO}/>')


def _splash(p: float) -> str:
    out, alfa = "", max(0.0, 1 - p)
    for i in range(6):
        a = math.pi * (0.15 + 0.7 * i / 5)
        d = 6 + p * 22
        x, y = -math.cos(a) * d, -math.sin(a) * d + p * p * 14
        out += f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{3.2 - p * 1.5:.1f}" fill="#4aa8ff" opacity="{alfa:.2f}" {CONTORNO}/>'
    return out


def _brilho(p: float) -> str:
    out = ""
    for i, (x, y) in enumerate(((-14, -6), (13, -12), (4, 10), (-8, 14))):
        q = math.sin(math.pi * ((p + i / 4) % 1))
        out += (f'<polygon points="{_estrela(x, y, 2 + q * 4, 4, 0.3)}" fill="#fff6a8" opacity="{q:.2f}" '
                f'stroke="#c9a400" stroke-width="0.5" stroke-linejoin="round"/>')
    return out


# nome: desenho, duração (s), repete?, âncora no corpo, tamanho (x altura), som da biblioteca
EFEITOS: dict[str, dict[str, Any]] = {
    "explosao": {"desenho": _explosao, "duracao": 0.9, "loop": False, "ancora": "corpo", "escala": 1.1,
                 "som": "explosao-cartoon"},
    "fumaca": {"desenho": _fumaca, "duracao": 1.6, "loop": True, "ancora": "acima", "escala": 1.0, "som": None},
    "poeira": {"desenho": _poeira, "duracao": 0.7, "loop": False, "ancora": "pes", "escala": 1.0, "som": "puf"},
    "estrelas": {"desenho": _estrelas, "duracao": 1.1, "loop": True, "ancora": "acima", "escala": 1.0, "som": None},
    "suor": {"desenho": _suor, "duracao": 0.9, "loop": True, "ancora": "cabeca", "escala": 1.6, "som": None},
    "coracao": {"desenho": _coracao, "duracao": 1.3, "loop": True, "ancora": "acima", "escala": 1.0, "som": None},
    "raio": {"desenho": _raio, "duracao": 0.6, "loop": True, "ancora": "acima", "escala": 1.0, "som": None},
    "splash": {"desenho": _splash, "duracao": 0.8, "loop": False, "ancora": "pes", "escala": 1.0, "som": None},
    "brilho": {"desenho": _brilho, "duracao": 1.0, "loop": True, "ancora": "corpo", "escala": 1.9, "som": "plim"},
}
APELIDOS = {"explosão": "explosao", "bum": "explosao", "fumaça": "fumaca", "estrelinhas": "estrelas",
            "tonto": "estrelas", "gota": "suor", "suando": "suor", "coração": "coracao", "amor": "coracao",
            "choque": "raio", "agua": "splash", "água": "splash", "brilhos": "brilho"}


def nome_do_efeito(nome: str | None) -> str | None:
    if not nome:
        return None
    n = str(nome).strip().lower()
    n = APELIDOS.get(n, n)
    return n if n in EFEITOS else None


def progresso(nome: str, segundos: float) -> float | None:
    """p (0..1) do efeito em `segundos` desde que começou; None se já acabou (efeito único)."""
    e = EFEITOS[nome]
    if segundos < 0:
        return None
    if e["loop"]:
        return (segundos % e["duracao"]) / e["duracao"]
    return segundos / e["duracao"] if segundos <= e["duracao"] else None


def desenhar(nome: str, p: float, x: float, y: float, altura: float) -> str:
    """O efeito no ponto (x, y) de um personagem de `altura` (unidades do desenho)."""
    e = EFEITOS[nome]
    s = altura / 100 * e["escala"]
    corpo: Callable[[float], str] = e["desenho"]
    return f'<g transform="translate({x:.1f},{y:.1f}) scale({s:.4f})">{corpo(max(0.0, min(1.0, p)))}</g>'


def previa_svg(nome: str, p: float = 0.4) -> str:
    """Miniatura do efeito (Banco de imagens)."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-60 -60 120 120" width="240" height="240">'
            f'{desenhar(nome, p, 0, 0, 100 / max(1.0, EFEITOS[nome]["escala"]) * 1.0)}</svg>')

@lru_cache(maxsize=96)
def quadro(nome: str, passo: int):
    """Camada transparente para personagens desenhados em imagem."""
    import resvg_py
    from PIL import Image

    png = resvg_py.svg_to_bytes(svg_string=previa_svg(nome, passo / 30))
    return Image.open(BytesIO(bytes(png))).convert("RGBA")
