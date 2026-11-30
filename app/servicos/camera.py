"""Câmera e movimento de cena.

O que o vídeo de referência faz, e que faltava aqui:

  - a câmera ANDA pelo cenário (pan), em vez de o fundo ficar parado;
  - a câmera dá ZOOM dentro do mesmo plano;
  - a cena CORTA entre plano aberto e close, sem trocar de cenário;
  - os personagens ATRAVESSAM o quadro, não ficam colados no centro;
  - objetos cruzam a tela (ônibus, bando de cachorro);
  - o fundo anda mais devagar que a frente (profundidade).

Tudo é calculado por tempo, então a montagem só pergunta "como está a câmera
no segundo t?" e desenha.
"""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from PIL import Image


def _suave(x: float) -> float:
    """Entrada e saída macias: a câmera não começa nem para no susto."""
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def _normalizar(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


# --------------------------------------------------------------------------- #
# Plano de câmera
# --------------------------------------------------------------------------- #

@dataclass
class Plano:
    """Um movimento de câmera contínuo dentro de uma cena."""
    zoom_ini: float = 1.0
    zoom_fim: float = 1.0
    pan_ini: float = 0.5       # 0 = esquerda do cenário, 1 = direita
    pan_fim: float = 0.5
    enquadramento: float = 0.62  # altura do personagem na tela
    tremida: float = 1.0

    def em(self, p: float) -> tuple[float, float, float]:
        """zoom, pan e enquadramento no ponto p (0 a 1) do plano."""
        s = _suave(p)
        return (self.zoom_ini + (self.zoom_fim - self.zoom_ini) * s,
                self.pan_ini + (self.pan_fim - self.pan_ini) * s,
                self.enquadramento)


# Como cada tipo de plano se move. A câmera nunca fica totalmente parada.
MOVIMENTOS: dict[str, list[Plano]] = {
    "aberto": [
        Plano(1.02, 1.08, 0.38, 0.60, 0.46, 0.5),   # varre devagar e aproxima
        Plano(1.09, 1.02, 0.60, 0.40, 0.50, 0.5),   # afasta devagar
    ],
    "medio": [
        Plano(1.04, 1.12, 0.47, 0.53, 0.64, 0.6),
        Plano(1.12, 1.05, 0.53, 0.47, 0.62, 0.6),
    ],
    "close": [
        Plano(1.28, 1.40, 0.50, 0.54, 0.86, 0.8),
        Plano(1.40, 1.30, 0.52, 0.49, 0.84, 0.8),
    ],
    # plano novo: o rosto de quem está falando enche a tela
    "fala": [
        Plano(1.34, 1.42, 0.50, 0.52, 0.92, 0.5),
        Plano(1.42, 1.34, 0.52, 0.50, 0.90, 0.5),
    ],
}

# Verbos na descrição da cena -> o que se move na tela.
ACOES = [
    (["corre", "correndo", "foge", "dispara", "sai voando", "persegue"], "atravessa"),
    (["anda", "andando", "caminha", "passa", "chega", "entra"], "caminha"),
    (["pula", "pulo", "salta", "quica"], "pula"),
    (["cai", "despenca", "tomba", "escorrega"], "cai"),
    (["treme", "tremendo", "balança", "sacode"], "treme"),
    (["aponta", "mostra", "indica"], "aponta"),
    (["levanta o braço", "ergue", "braços pra cima", "comemora"], "ergue"),
    (["susto", "assusta", "pula pra tras", "recua"], "susto"),
]

# Ação -> sequência de desenhos que o estúdio deve usar, quando existir.
SEQUENCIA_DA_ACAO = {
    "caminha": "andar", "atravessa": "andar", "pula": "pular",
    "aponta": "apontar", "ergue": "erguer-braco", "susto": "levar-susto",
}


def acao_da_cena(cena: dict[str, Any]) -> str:
    texto = _normalizar(" ".join(str(cena.get(c, "")) for c in
                                 ("descricao_visual", "acao", "camera")))
    for pistas, acao in ACOES:
        if any(_normalizar(p) in texto for p in pistas):
            return acao
    return "parado"


def planos_da_cena(cena: dict[str, Any], indice: int, duracao: float) -> list[Plano]:
    """Divide a cena em 1 ou 2 planos. Cena longa ganha corte, como no vídeo bom."""
    tipo = cena.get("camera", "medio")
    opcoes = MOVIMENTOS.get(tipo, MOVIMENTOS["medio"])
    primeiro = opcoes[indice % len(opcoes)]

    if duracao < 5.0:
        return [primeiro]

    # cena longa: corta do plano atual para o oposto (aberto -> close, close -> aberto)
    oposto = "close" if tipo != "close" else "aberto"
    segundo = MOVIMENTOS[oposto][(indice + 1) % 2]
    return [primeiro, segundo]


def estado(planos: list[Plano], dentro: float) -> tuple[Plano, float, int]:
    """Qual plano está no ar e em que ponto dele estamos."""
    n = len(planos)
    fatia = 1.0 / n
    i = min(n - 1, int(dentro / fatia))
    return planos[i], (dentro - i * fatia) / fatia, i


# --------------------------------------------------------------------------- #
# Recorte do cenário
# --------------------------------------------------------------------------- #

# Redimensionar o cenário a cada quadro custava caro: são ~870 quadros por
# vídeo, cada um com um LANCZOS de imagem grande. Agora o zoom é arredondado em
# passos e a imagem redimensionada fica guardada; por quadro sobra só o recorte,
# que é barato. A diferença na tela é nenhuma.
PASSO_ZOOM = 0.02
_cache_fundo: dict[tuple, Image.Image] = {}


def recortar(fundo: Image.Image, largura: int, altura: int,
             zoom: float, pan: float, deriva: float = 0.0) -> Image.Image:
    """Recorta o cenário conforme a câmera. O fundo é sempre maior que o quadro,
    então sobra margem para andar e dar zoom sem aparecer borda."""
    passo = max(1, round(zoom / PASSO_ZOOM))
    chave = (id(fundo), largura, altura, passo)
    nova = _cache_fundo.get(chave)
    if nova is not None:
        folga_x = max(0, nova.width - largura)
        folga_y = max(0, nova.height - altura)
        x = int(folga_x * max(0.0, min(1.0, pan)))
        y = max(0, min(folga_y, int(folga_y * (0.5 + deriva))))
        return nova.crop((x, y, x + largura, y + altura))

    escala = max(largura / fundo.width, altura / fundo.height) * (passo * PASSO_ZOOM)
    nova = fundo.resize((max(largura, int(fundo.width * escala)),
                         max(altura, int(fundo.height * escala))), Image.LANCZOS)
    if len(_cache_fundo) > 150:
        _cache_fundo.clear()
    _cache_fundo[chave] = nova
    folga_x = max(0, nova.width - largura)
    folga_y = max(0, nova.height - altura)
    x = int(folga_x * max(0.0, min(1.0, pan)))
    y = int(folga_y * (0.5 + deriva))
    y = max(0, min(folga_y, y))
    return nova.crop((x, y, x + largura, y + altura))


# --------------------------------------------------------------------------- #
# Movimento dos personagens
# --------------------------------------------------------------------------- #

def posicao_ator(i: int, total: int, acao: str, p: float, falando: bool) -> dict[str, float]:
    """Onde o ator está e como ele mexe, no ponto p da cena."""
    # Composição fora do centro: o quadro fica mais vivo e sobra lugar
    # para a legenda. Quem fala ganha o lado de maior peso.
    base = {1: [0.42], 2: [0.30, 0.68], 3: [0.20, 0.47, 0.76],
            4: [0.16, 0.38, 0.62, 0.84]}
    xs = base.get(total, base[3])
    x = xs[i] if i < len(xs) else 0.5
    if falando and total > 1:
        x += 0.05 if x < 0.5 else -0.05

    y = 0.98
    escala = 1.0
    giro = 0.0

    if acao == "atravessa":
        # entra por um lado e sai pelo outro, mas devagar: dá tempo de ler a cena
        lado = -1 if i % 2 else 1
        x = 0.5 + lado * (0.34 - 0.68 * p) * (0.9 if falando else 1.0)
    elif acao == "caminha":
        x += math.sin(p * math.pi) * (0.05 if i % 2 == 0 else -0.05)
    elif acao == "pula":
        # um pulo só na cena inteira, não um pula-pula
        y = 0.98 - abs(math.sin(p * math.pi)) * 0.10
        escala = 1.0 + abs(math.sin(p * math.pi)) * 0.04
    elif acao == "cai":
        y = 0.98 - max(0.0, 0.16 * (1 - p * 2))
        giro = -14 * min(1.0, p * 2)
    elif acao == "treme":
        x += math.sin(p * 26) * 0.008

    if falando:
        escala *= 1.05
    return {"x_rel": max(-0.25, min(1.25, x)), "y_rel": y,
            "escala": escala, "giro": giro}


# --------------------------------------------------------------------------- #
# Objetos que cruzam a tela
# --------------------------------------------------------------------------- #

@dataclass
class Travessia:
    """Algo que entra de um lado e sai do outro durante a cena."""
    tipo: str
    inicio: float = 0.2
    fim: float = 0.8
    altura_rel: float = 0.18
    y_rel: float = 0.92
    direita_para_esquerda: bool = False

    def visivel(self, p: float) -> bool:
        return self.inicio <= p <= self.fim

    def x(self, p: float) -> float:
        a = (p - self.inicio) / max(0.001, self.fim - self.inicio)
        return (1.3 - 2.6 * a) if self.direita_para_esquerda else (-0.3 + 2.6 * a)


TRAVESSIAS = [
    (["onibus", "ônibus", "busao"], "onibus"),
    (["carro", "caminhao", "caminhão"], "carro"),
    (["bando", "varios cachorros", "trezentos", "multidao", "multidão"], "bando"),
    (["pombo", "passaro", "pássaro", "ave voando"], "pombo"),
    (["bola", "chuta"], "bola"),
]


def travessias_da_cena(cena: dict[str, Any]) -> list[Travessia]:
    texto = _normalizar(" ".join(str(cena.get(c, "")) for c in
                                 ("descricao_visual", "acao")))
    achadas = []
    for pistas, tipo in TRAVESSIAS:
        if any(_normalizar(p) in texto for p in pistas):
            achadas.append(Travessia(tipo=tipo,
                                     altura_rel=0.26 if tipo in ("onibus", "carro") else 0.14,
                                     y_rel=0.93 if tipo != "pombo" else 0.35,
                                     direita_para_esquerda=tipo == "pombo"))
    return achadas[:2]
