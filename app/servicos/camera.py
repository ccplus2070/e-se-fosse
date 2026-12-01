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


# --------------------------------------------------------------------------- #
# Ritmo de corte (aulas Criadores IA: ~13 coisas novas a cada 10 s, rosto em
# close de 1/3 a 1/2 do tempo). Cada cena vira uma lista de TOMADAS curtas:
# corta em toda fala nova e, dentro de uma fala longa, a cada ~1 s.
# --------------------------------------------------------------------------- #

TROCA_ALVO = 0.95       # segundos entre trocas de imagem
TROCA_MAX = 1.35        # trecho maior que isso ganha corte no meio
TROCA_MIN = 0.45        # nunca um plano menor que isso (vira pisca-pisca)


@dataclass
class Tomada:
    """Um plano com começo e fim no relógio do vídeo."""
    inicio: float
    fim: float
    plano: Plano
    tipo: str               # "fala" (close em quem fala), "medio", "aberto"
    foco: str | None = None  # nome de quem fica sozinho no close

    def p(self, t: float) -> float:
        return max(0.0, min(1.0, (t - self.inicio) / max(0.001, self.fim - self.inicio)))


def _variante(tipo: str, k: int, vertical: bool | None = None) -> Plano:
    """Plano do tipo pedido, variando zoom e lado a cada tomada (nunca o mesmo quadro duas vezes).

    O campo muda com a tela: no Short (9:16, estreito) a câmera fecha mais, porque
    personagem pequeno some no celular; no longo (16:9, largo) abre mais, porque cabe
    a cena inteira e rosto gigante numa tela larga cansa. None = o comportamento antigo."""
    lado = 1 if k % 2 else -1
    if vertical is True:
        if tipo == "fala":
            z = 1.36 + 0.05 * (k % 3)
            return Plano(z, z + 0.06, 0.48 + 0.02 * lado, 0.48 + 0.035 * lado, 0.94, 0.5)
        if tipo == "aberto":
            return Plano(1.08, 1.13, 0.48 - 0.06 * lado, 0.48 + 0.03 * lado, 0.56, 0.5)
        z = 1.12 + 0.05 * (k % 3)
        return Plano(z, z + 0.05, 0.48 + 0.03 * lado, 0.48 + 0.05 * lado, 0.72, 0.6)
    if vertical is False:
        if tipo == "fala":
            z = 1.22 + 0.04 * (k % 3)
            return Plano(z, z + 0.05, 0.50 + 0.03 * lado, 0.50 + 0.045 * lado, 0.82, 0.5)
        if tipo == "aberto":
            return Plano(1.00, 1.05, 0.5 - 0.10 * lado, 0.5 + 0.05 * lado, 0.44, 0.5)
        z = 1.04 + 0.04 * (k % 3)
        return Plano(z, z + 0.05, 0.5 + 0.05 * lado, 0.5 + 0.07 * lado, 0.58, 0.6)
    if tipo == "fala":
        z = 1.30 + 0.05 * (k % 3)
        return Plano(z, z + 0.06, 0.50 + 0.02 * lado, 0.50 + 0.035 * lado, 0.90 + 0.02 * (k % 2), 0.5)
    if tipo == "aberto":
        return Plano(1.03, 1.08, 0.5 - 0.08 * lado, 0.5 + 0.04 * lado, 0.47, 0.5)
    z = 1.06 + 0.05 * (k % 3)
    return Plano(z, z + 0.05, 0.5 + 0.04 * lado, 0.5 + 0.06 * lado, 0.63, 0.6)


def _fatiar(ini: float, fim: float) -> list[tuple[float, float]]:
    """Corta um trecho em pedaços de ~TROCA_ALVO segundos (o último absorve a sobra)."""
    dur = fim - ini
    if dur <= TROCA_MAX:
        return [(ini, fim)]
    n = max(2, round(dur / TROCA_ALVO))
    passo = dur / n
    return [(ini + i * passo, ini + (i + 1) * passo) for i in range(n)]


def tomadas_da_cena(cena: dict[str, Any], inicio: float, fim: float,
                    falas: list[dict[str, Any]], encenada: bool, n_personagens: int,
                    reacoes: list[dict[str, Any]] | None = None,
                    vertical: bool | None = None) -> list[Tomada]:
    """Planos curtos da cena inteira.

    Short (vertical): close em 2 de cada 3 tomadas da fala e plano médio no lugar do
    aberto (no celular, o rosto é o que prende). Longo (horizontal): close só na 1ª
    tomada da fala; depois alterna médio e aberto (a tela larga mostra a reação de todos).

    - Toda fala nova é um corte. Fala longa ganha corte a cada ~1 s.
    - Quem fala aparece em close (sozinho) em metade das tomadas da fala; a outra
      metade é o plano médio, para quem assiste ver a reação dos outros.
    - Batida de reação (ninguém falando) ganha close em quem vai reagir: é a cara
      que segura a piada antes da fala seguinte.
    - Na cena encenada, intercala a expressão de quem fala com o plano da ação.
    """
    reacoes = reacoes or []
    marcos = sorted({inicio, fim}
                    | {fa["inicio"] for fa in falas if inicio < fa["inicio"] < fim}
                    | {fa["fim"] for fa in falas if inicio < fa["fim"] < fim}
                    | {r["inicio"] for r in reacoes if inicio < r["inicio"] < fim}
                    | {r["fim"] for r in reacoes if inicio < r["fim"] < fim})
    trechos: list[tuple[float, float, dict | None, dict | None]] = []
    for a, b in zip(marcos, marcos[1:]):
        if b - a < 0.05:
            continue
        falante = next((fa for fa in falas if fa["inicio"] <= a + 0.01 < fa["fim"]), None)
        reacao = next((r for r in reacoes if r["inicio"] <= a + 0.01 < r["fim"]), None)
        if reacao is not None:
            falante = None          # ninguém está falando: o plano é da cara de quem ouve
        for x, y in _fatiar(a, b):
            trechos.append((x, y, falante, reacao))
    # pedaço curto demais gruda no anterior
    juntos: list[list] = []
    for x, y, fa, re in trechos:
        if juntos and (y - x) < TROCA_MIN:
            juntos[-1][1] = y
        elif juntos and (juntos[-1][1] - juntos[-1][0]) < TROCA_MIN:
            # o pedaço anterior era curto (respiro antes da 1ª fala): vira parte deste
            juntos[-1] = [juntos[-1][0], y, fa, re]
        else:
            juntos.append([x, y, fa, re])

    presentes = {p.get("nome") if isinstance(p, dict) else p for p in cena.get("personagens", [])}
    # Preserve o plano de conjunto enquanto alguém atravessa o quadro.
    travessias = [a for a in cena.get("acoes", []) if isinstance(a, dict)
                  and (a.get("dx") or a.get("dy"))]
    for obj in cena.get("objetos_cena", []):
        if isinstance(obj, dict) and any(
            eixo + "_final" in obj and obj[eixo + "_final"] != obj.get(eixo)
            for eixo in ("x", "y")
        ):
            travessias.append(obj)
    primeiro = cena.get("camera", "medio")
    tomadas: list[Tomada] = []
    k_por_fala: dict[int, int] = {}
    for k, (x, y, fa, re) in enumerate(juntos):
        foco = None
        if any(x < inicio + a.get("fim", 1) * (fim - inicio)
               and y > inicio + a.get("inicio", 0) * (fim - inicio) for a in travessias):
            tipo = "aberto"
        elif re is not None:
            tipo = "fala"
            foco = re.get("personagem") if n_personagens > 1 else None
        elif k == 0 and primeiro in ("aberto", "medio") and fa is None:
            tipo = primeiro
        elif fa is not None and (not presentes or fa["personagem"] in presentes):
            j = k_por_fala.get(id(fa), 0)
            k_por_fala[id(fa)] = j + 1
            # a 1ª tomada de cada fala é o close; depois alterna médio e close
            if vertical is True:
                tipo = "fala" if j % 3 != 2 else "medio"
            elif vertical is False:
                tipo = "fala" if j == 0 else ("aberto" if (encenada or j % 2 == 0) else "medio")
            else:
                tipo = "fala" if j % 2 == 0 else ("aberto" if encenada else "medio")
            if tipo == "fala" and n_personagens > 1:
                foco = fa["personagem"]
        else:
            tipo = "medio" if (k % 2 == 0 or vertical is True) else "aberto"
        tomadas.append(Tomada(x, y, _variante(tipo, k, vertical), tipo, foco))
    return tomadas or [Tomada(inicio, fim, _variante("medio", 0, vertical), "medio")]


def tomada_em(tomadas: list[Tomada], t: float) -> tuple[Tomada, int]:
    for i, tm in enumerate(tomadas):
        if t < tm.fim:
            return tm, i
    return tomadas[-1], len(tomadas) - 1


def pulso(t: float, inicio: float, duracao: float = 0.35) -> float:
    """0→1→0 rápido a partir de `inicio` (zoom de impacto na palavra forte)."""
    x = (t - inicio) / duracao
    if x < 0 or x > 1:
        return 0.0
    if x < 0.15:                      # entra seco
        return x / 0.15
    if x < 0.6:                       # segura
        return 1.0
    return 1.0 - _suave((x - 0.6) / 0.4)   # solta devagar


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

# No Short, os 20% da direita ficam embaixo dos botões do app (curtir, comentar):
# ninguém fica ali. No máximo 3 no quadro (a 4ª pessoa sairia minúscula).
POSICOES_VERTICAL = {1: [0.42], 2: [0.27, 0.60], 3: [0.17, 0.41, 0.65]}
MAX_NO_QUADRO_VERTICAL = 3


def posicao_ator(i: int, total: int, acao: str, p: float, vertical: bool = False) -> dict[str, float]:
    """Onde o ator está e como ele mexe, no ponto p da cena."""
    # Composição fora do centro: o quadro fica mais vivo e sobra lugar
    # para a legenda. A marca no chão é fixa na troca de falante.
    base = {1: [0.42], 2: [0.30, 0.68], 3: [0.20, 0.47, 0.76],
            4: [0.16, 0.38, 0.62, 0.84]}
    if vertical:
        base = POSICOES_VERTICAL
    xs = base.get(total, base[3])
    x = xs[i] if i < len(xs) else 0.5

    # no Short, o pé sobe um pouco: o rodapé (título e canal) cobre os 16% de baixo
    y = 0.94 if vertical else 0.98
    escala = 1.0
    giro = 0.0

    if acao == "atravessa":
        # entra por um lado e sai pelo outro, mas devagar: dá tempo de ler a cena
        lado = -1 if i % 2 else 1
        x = (0.42 if vertical else 0.5) + lado * (0.34 - 0.68 * p)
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
