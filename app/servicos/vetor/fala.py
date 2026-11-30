"""Boca seguindo os fonemas da fala (e o áudio, quando alinhado).

Cada letra do texto vira uma forma de boca (as mesmas que personagens._boca
desenha) e ocupa um tempo proporcional ao seu peso na frase: vogais seguram
mais, oclusivas (m, b, p) fecham a boca, as outras consoantes entreabrem e a
pontuação é uma pausa de boca fechada. É a mesma ideia do Rhubarb, só que
derivada do próprio roteiro em vez de um programa à parte — a boca "diz" a
frase, em vez de abrir e fechar no ritmo de uma senoide.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Iterable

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


# --------------------------------------------------------------------------- #
# Alinhamento de verdade (Rhubarb), quando o áudio foi analisado
# --------------------------------------------------------------------------- #

# Rhubarb: A/B = boca fechada, C/E = entreaberta, D/F = aberta, G/H = redonda,
# X = parada. Vira as mesmas formas que o personagens._boca desenha.
FORMAS_RHUBARB = {"A": "X", "B": "X", "C": "E", "D": "A", "E": "E",
                  "F": "A", "G": "O", "H": "O", "X": "X"}
TEMPO_RHUBARB = 180          # o Rhubarb decodifica o áudio inteiro; a fila não pode parar


def alinhamento(caminho: Path) -> tuple[tuple[float, float, str], ...] | None:
    """Lê o `mouthCues` do Rhubarb (arquivo .json ao lado do áudio).

    Devolve None quando o arquivo não existe ou não é um alinhamento válido — aí
    a boca volta a seguir o texto do roteiro. Não é erro: o Rhubarb é opcional.
    """
    try:
        dados = json.loads(Path(caminho).read_text("utf-8"))
        cues = dados["mouthCues"]
        if not isinstance(cues, list):
            return None
        saida = []
        for c in cues:
            inicio, fim = float(c["start"]), float(c["end"])
            forma = FORMAS_RHUBARB.get(str(c.get("value", "X")).strip().upper()[:1], "X")
            saida.append((round(inicio, 3), round(fim, 3), forma))
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return tuple(saida) or None


def boca_do_alinhamento(cues: Iterable[tuple[float, float, str]], t: float) -> str:
    """Forma da boca no segundo `t`, direto do alinhamento do áudio."""
    for inicio, fim, forma in cues:
        if inicio <= t < fim:
            return forma
    return "X"


def gerar(audio: Path, destino: Path | None = None) -> tuple[tuple[float, float, str], ...] | None:
    """Roda o Rhubarb (se estiver instalado) e grava o .json ao lado do áudio.

    Sem o binário, devolve None e o vídeo segue com os visemas do texto. O prazo
    é o mesmo cuidado das outras chamadas externas: um Rhubarb pendurado não
    pode segurar a fila.
    """
    exe = next((c for c in (shutil.which("rhubarb"), shutil.which("rhubarb-lip-sync")) if c), None)
    if not exe:
        return None
    destino = destino or Path(audio).with_suffix(".json")
    try:
        subprocess.run([exe, "-f", "json", "-o", str(destino), str(audio)],
                       timeout=TEMPO_RHUBARB, check=True, capture_output=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return alinhamento(destino)
