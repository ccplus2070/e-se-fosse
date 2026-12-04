"""Paleta travada por vídeo (4 ou 5 cores) e os tons de luz e sombra derivados de cada cor."""
from __future__ import annotations

import colorsys
import re

TINTA = "#1d1a17"          # tinta de pena: quase preta, nunca preto puro
LINHA_FINA = "#5a4636"     # risquinhos e detalhes, mais quente e meio transparente
OPACIDADE_FINA = 0.55
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def hex_valido(cor: str) -> bool:
    return isinstance(cor, str) and bool(_HEX.match(cor))


def validar(cores: list[str]) -> list[str]:
    if not isinstance(cores, list) or not 4 <= len(cores) <= 5:
        raise ValueError("A paleta precisa de 4 ou 5 cores.")
    ruins = [c for c in cores if not hex_valido(c)]
    if ruins:
        raise ValueError(f"Cor inválida na paleta: {ruins[0]!r} (use #rrggbb).")
    return [c.lower() for c in cores]


def _rgb(cor: str) -> tuple[float, float, float]:
    return tuple(int(cor[i:i + 2], 16) / 255 for i in (1, 3, 5))  # type: ignore[return-value]


def _hex(r: float, g: float, b: float) -> str:
    return "#" + "".join(f"{max(0, min(255, round(v * 255))):02x}" for v in (r, g, b))


def _desloca_matiz(h: float, alvo: float, quanto: float) -> float:
    d = ((alvo - h + 0.5) % 1.0) - 0.5
    return (h + d * quanto) % 1.0


def misturar(a: str, b: str, quanto: float) -> str:
    ra, rb = _rgb(a), _rgb(b)
    return _hex(*(x + (y - x) * quanto for x, y in zip(ra, rb)))


def tons(cor: str) -> dict[str, str]:
    """base; sombra mais escura e um pouco mais fria; luz mais clara e um pouco mais quente."""
    h, l, s = colorsys.rgb_to_hls(*_rgb(cor))
    hs = _desloca_matiz(h, 0.66, 0.08)                       # puxa para o azul
    sombra = _hex(*colorsys.hls_to_rgb(hs, max(0.04, l * 0.74), s * 0.82))
    hl = _desloca_matiz(h, 0.13, 0.10)                       # puxa para o amarelo
    luz = _hex(*colorsys.hls_to_rgb(hl, min(0.97, l + (1 - l) * 0.38), s * 0.95))
    return {"base": cor.lower(), "sombra": sombra, "luz": luz}


def luminancia(cor: str) -> float:
    r, g, b = _rgb(cor)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
