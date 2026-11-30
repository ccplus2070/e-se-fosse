"""Boca seguindo os fonemas da fala, sem binário externo.

Cada letra do texto vira uma forma de boca (as mesmas que personagens._boca
desenha) e ocupa um tempo proporcional ao seu peso na frase: vogais seguram
mais, oclusivas (m, b, p) fecham a boca, as outras consoantes entreabrem e a
pontuação é uma pausa de boca fechada. É a mesma ideia do Rhubarb, só que
derivada do próprio roteiro em vez de um programa à parte — a boca "diz" a
frase, em vez de abrir e fechar no ritmo de uma senoide.
"""
from __future__ import annotations

import unicodedata
from functools import lru_cache

# letra sem acento → forma da boca (X fechada, M lábios juntos, E entreaberta,
# A aberta, O redonda)
FORMAS = {
    "a": "A", "e": "E", "i": "E", "o": "O", "u": "O",
    "m": "M", "b": "M", "p": "M",
}
PESOS = {"A": 2.0, "O": 1.7, "E": 1.2, "M": 0.9, "X": 0.8}
PAUSAS = {",": 1.4, ";": 1.4, ":": 1.4, "…": 2.0, ".": 2.0, "!": 2.0, "?": 2.0, "-": 0.9}
ESPACO = 0.5
MINIMO = 1 / 30          # um quadro do vídeo: abaixo disso, junta com a anterior


def _sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower())
                   if not unicodedata.combining(c))


def _letras(texto: str) -> list[tuple[str, float]]:
    saida = []
    for c in _sem_acento(texto or ""):
        if c in PAUSAS:
            saida.append(("X", PAUSAS[c]))
        elif c.isalpha():
            forma = FORMAS.get(c, "E")
            saida.append((forma, PESOS[forma]))
        elif c.isspace():
            saida.append(("X", ESPACO))
    return saida


@lru_cache(maxsize=256)
def visemas(texto: str, duracao: float) -> tuple[tuple[float, float, str], ...]:
    """(início, fim, forma) de cada boca ao longo da fala, em segundos."""
    letras = _letras(texto)
    if not letras or duracao <= 0:
        return ()
    passo = duracao / sum(peso for _, peso in letras)
    lista: list[list] = []                       # [duração, forma]
    for forma, peso in letras:
        dur = max(MINIMO, peso * passo)
        if lista and (lista[-1][1] == forma or lista[-1][0] < MINIMO):
            lista[-1][0] += dur                  # mesma boca, ou curta demais: segura
        else:
            lista.append([dur, forma])
    total = sum(dur for dur, _ in lista) or 1.0
    escala = duracao / total
    saida, t = [], 0.0
    for dur, forma in lista:
        inicio, t = t, t + dur * escala
        saida.append((round(inicio, 3), round(t, 3), forma))
    return tuple(saida)


def boca(texto: str, duracao: float, t: float) -> str:
    """Forma da boca no segundo `t` (a partir do começo da fala)."""
    if not texto or duracao <= 0 or t < 0:
        return "X"
    for inicio, fim, forma in visemas(texto, round(float(duracao), 3)):
        if inicio <= t < fim:
            return forma
    return "X"
