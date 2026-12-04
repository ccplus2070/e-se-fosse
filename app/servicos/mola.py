"""Como um objeto entra na cena: as curvas de mola, quique e "boing".

`objeto(acao, p)` recebe o progresso 0..1 da entrada e devolve:
  p        quanto do caminho x/y -> x_final/y_final já andou (0..1)
  escala_x, escala_y   multiplicadores do tamanho (achatar/esticar)
  giro     graus a somar ao giro do roteiro
  dy       deslocamento vertical em fração da altura da tela (negativo = para cima)
No fim (p >= 1) tudo volta ao neutro: o objeto para exatamente onde o roteiro mandou.
Os mesmos números servem o 2D (Pillow) e o 2,5D (motor.js tem a cópia das fórmulas).
"""
from __future__ import annotations

import math

from .vetor.movimentos import suavizar

ACOES = ("surge", "pulo", "gira", "cai", "desliza")
NEUTRO = {"p": 1.0, "escala_x": 1.0, "escala_y": 1.0, "giro": 0.0, "dy": 0.0}

# pulo: três arcos que diminuem (fim de cada um em p, altura em fração da tela)
_ARCOS = ((0.5, 0.14), (0.8, 0.06), (1.0, 0.02))


def normalizar(acao) -> str:
    a = str(acao or "").strip().lower()
    return a if a in ACOES else "surge"


def _boing(k: float, forca: float) -> float:
    """Achatamento que balança e some (k de 0 a 1 depois da batida)."""
    return forca * math.exp(-3.0 * k) * math.cos(k * 2 * math.pi)


def objeto(acao: str, p: float) -> dict:
    acao = normalizar(acao)
    if p >= 1.0:
        return dict(NEUTRO)
    p = max(0.0, p)
    r = {"p": suavizar("inOut", p), "escala_x": 1.0, "escala_y": 1.0, "giro": 0.0, "dy": 0.0}
    if acao == "surge":
        e = max(0.01, suavizar("back", p))
        r.update(p=suavizar("out", p), escala_x=e, escala_y=e)
    elif acao == "gira":
        e = max(0.05, suavizar("back", min(1.0, p * 1.4)))
        r.update(p=suavizar("out", p), escala_x=e, escala_y=e, giro=360.0 * (1 - suavizar("out", p)))
    elif acao == "pulo":
        ini = 0.0
        for fim, altura in _ARCOS:
            if p < fim:
                k = (p - ini) / (fim - ini)
                r["dy"] = -altura * math.sin(math.pi * k)
                if k < 0.15 and ini > 0:          # acabou de bater no chão: achata
                    a = 0.18 * (1 - k / 0.15)
                    r.update(escala_y=1 - a, escala_x=1 + a * 0.6)
                break
            ini = fim
        r["p"] = p
    elif acao == "cai":
        batida = 0.7
        if p < batida:
            k = suavizar("in", p / batida)
            r.update(p=1.0, dy=-(0.6 * (1 - k)), escala_y=1 + 0.12 * k, escala_x=1 - 0.06 * k)
        else:
            a = _boing((p - batida) / (1 - batida), 0.32)
            r.update(p=1.0, escala_y=1 - a, escala_x=1 + a * 0.7)
    return r
