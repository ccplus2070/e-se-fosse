"""O céu passando o tempo: um tom de luz que segue o relógio do episódio (8h30 -> 18h).

Manhã fria e clara, meio-dia neutro, tarde dourada, fim de tarde laranja-rosado. A força é baixa
(no máximo 18%) para o cenário da IA continuar reconhecível. Cena de noite não ganha tom de dia.
O 2D aplica com `aplicar`; o 2,5D recebe os mesmos números no pacote e faz o mesmo "multiplicar".
"""
from __future__ import annotations

import numpy as np
from PIL import Image

FORCA_MAX = 0.18
RELOGIO_INI, RELOGIO_FIM = 8 * 60 + 30, 18 * 60     # o mesmo relógio que aparece na tela


def minutos_do_bloco(linha: list[dict], bloco: dict) -> float:
    """O horário que o relógio da tela mostra neste bloco (ele anda de cena em cena)."""
    return RELOGIO_INI + (RELOGIO_FIM - RELOGIO_INI) * (linha.index(bloco) / max(1, len(linha) - 1))


def cor_hex(t: tuple[int, int, int, float]) -> str:
    return "#%02x%02x%02x" % t[:3]
# (minutos do dia, cor, força)
PONTOS = (
    (8 * 60 + 30, (196, 220, 255), 0.14),
    (12 * 60, (255, 255, 255), 0.0),
    (15 * 60, (255, 214, 150), 0.14),
    (18 * 60, (255, 168, 140), 0.18),
)


def tom(minutos: float, hora: str | None) -> tuple[int, int, int, float]:
    if str(hora or "dia") == "noite":
        return (255, 255, 255, 0.0)
    if minutos <= PONTOS[0][0]:
        m, cor, f = PONTOS[0]
        return (*cor, f)
    for (m0, c0, f0), (m1, c1, f1) in zip(PONTOS, PONTOS[1:]):
        if minutos <= m1:
            k = (minutos - m0) / (m1 - m0)
            cor = tuple(round(a + (b - a) * k) for a, b in zip(c0, c1))
            return (*cor, round(min(FORCA_MAX, f0 + (f1 - f0) * k), 4))
    m, cor, f = PONTOS[-1]
    return (*cor, f)


def aplicar(img: Image.Image, t: tuple[int, int, int, float]) -> Image.Image:
    """Multiplica pela cor com a força dada (o mesmo que o canvas faz com 'multiply' e alpha)."""
    *cor, forca = t
    if forca <= 0:
        return img
    fator = np.array([round(256 * (1 - forca + forca * c / 255)) for c in cor], dtype=np.uint16)
    arr = np.asarray(img.convert("RGB"), dtype=np.uint16)
    return Image.fromarray(((arr * fator) >> 8).astype(np.uint8), "RGB")
