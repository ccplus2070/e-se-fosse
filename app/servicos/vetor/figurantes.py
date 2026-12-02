"""Figurantes do grupo: gente ao fundo gerada por código, sem desenho de IA.

Cada figurante é uma ficha no mesmo formato do elenco fixo (personagens.ELENCO),
com o esqueleto humano comum: qualquer movimento do catálogo vale para ele.
O nome codifica a semente ("~fig:<semente>:<i>"), então não há estado guardado:
o mesmo episódio sempre veste o grupo do mesmo jeito, e cada episódio de outro.

As cores são mais apagadas que as do elenco, para não roubar o olhar.
"""
from __future__ import annotations

import io
import random
from collections import OrderedDict
from typing import Any

from PIL import Image

PREFIXO = "~fig:"
PELES = ("#F6CFA0", "#E9B58A", "#D6A06E", "#B07A4F", "#8A5A3B", "#F2D3B6")
CABELOS = ("#3A2E26", "#1D1B18", "#6B4226", "#8C6A45", "#A9A9A9", "#C8C8C8")
GRISALHOS = ("#BDBDBD", "#D8D8D8", "#9E9E9E")
ESTILOS = ("curto", "curto", "careca", "coque", "baguncado", "chiquinhas")
ROUPAS = ("#8FA6B8", "#B59C8A", "#9AAE8C", "#B48A8A", "#A79BBF", "#C2B07E", "#8E9AA8", "#B8A0A8")
CALCAS = ("#4E5A6E", "#5C5248", "#4A5A4A", "#3F4654", "#6B6258")
SAPATOS = ("#2B2B2B", "#5A3A22", "#DADADA", "#4A4A5A")
# porte → fração da altura de um adulto
PORTES = {"adulto": 1.0, "idoso": 0.95, "crianca": 0.72}
GESTOS = ("olhar_de_lado", "assentir", "dar_de_ombros", "acenar")
PERIODO_GESTO = 4.0       # segundos entre dois gestos do mesmo figurante
# Figurante é fundo: 10 quadros por segundo bastam e poupam o render
FPS_FIGURANTE = 10
_LIMITE_CACHE = 400
_cache: "OrderedDict[tuple, Image.Image]" = OrderedDict()


def nome(semente: int, i: int) -> str:
    return f"{PREFIXO}{int(semente)}:{int(i)}"


def eh_figurante(nome_: str) -> bool:
    return str(nome_).startswith(PREFIXO)


def ficha(nome_: str) -> dict[str, Any] | None:
    """Ficha vetorial do figurante (None se o nome não é de figurante)."""
    if not eh_figurante(nome_):
        return None
    try:
        semente, i = (int(x) for x in nome_[len(PREFIXO):].split(":"))
    except ValueError:
        return None
    rng = random.Random(f"{semente}:{i}")
    porte = rng.choices(list(PORTES), weights=(6, 2, 2))[0]
    estilo = rng.choice(ESTILOS)
    return {"nome": nome_, "esqueleto": "humano", "origem": "figurante", "porte": porte,
            "pele": rng.choice(PELES),
            "cabelo": rng.choice(GRISALHOS if porte == "idoso" else CABELOS),
            "estilo_cabelo": estilo, "oculos": porte == "idoso" and rng.random() < 0.5,
            "roupa": rng.choice(ROUPAS), "calca": rng.choice(CALCAS), "sapato": rng.choice(SAPATOS)}


def movimento_em(i: int, t: float, acao: str) -> tuple[str, float]:
    """(movimento, segundos) do figurante i no instante t: respira e, de tempos
    em tempos, faz um gesto curto. Cada um tem a sua fase."""
    if acao == "passando":
        return "andar", t + i * 0.37
    from . import movimentos
    fase = t + i * 1.3
    ciclo = fase % PERIODO_GESTO
    gesto = GESTOS[(int(fase // PERIODO_GESTO) + i) % len(GESTOS)]
    if acao != "plateia" and ciclo < movimentos.MOVIMENTOS[gesto]["duracao"]:
        return gesto, ciclo
    return "parado", t + i * 0.7


# Lugares candidatos por ação: (x_rel, y_rel). y menor = mais ao fundo.
_LUGARES = {
    "fila": [(0.86, 0.70), (0.74, 0.705), (0.26, 0.705), (0.14, 0.70), (0.95, 0.695), (0.05, 0.695)],
    "plateia": [(0.08, 0.69), (0.2, 0.695), (0.32, 0.69), (0.44, 0.695), (0.56, 0.69),
                (0.68, 0.695), (0.8, 0.69), (0.92, 0.695)],
    "parados": [(0.1, 0.70), (0.9, 0.70), (0.24, 0.695), (0.76, 0.695)],
    "conversando": [(0.1, 0.70), (0.22, 0.70), (0.78, 0.70), (0.9, 0.70)],
}
DISTANCIA_DO_ELENCO = 0.12


def posicoes(acao: str, quantidade: int, ocupados_x: list[float], dentro: float) -> list[dict]:
    """Onde ficam os figurantes. Ninguém a menos de 0,12 de um personagem do elenco
    (quem passa andando pode cruzar atrás dele)."""
    quantidade = max(0, int(quantidade))
    if acao == "passando":
        saida = []
        for i in range(quantidade):
            ida = i % 2 == 0
            x0 = -0.1 - 0.18 * i if ida else 1.1 + 0.18 * i
            x = x0 + (1.2 + 0.36 * i) * dentro * (1 if ida else -1)
            saida.append({"x_rel": x, "y_rel": 0.70, "escala": 1.0, "espelhar": not ida})
        return saida
    livres = [(x, y) for x, y in _LUGARES.get(acao, _LUGARES["parados"])
              if all(abs(x - o) >= DISTANCIA_DO_ELENCO for o in ocupados_x)]
    if acao == "plateia" and quantidade < len(livres):
        passo = len(livres) / quantidade
        livres = [livres[int(k * passo)] for k in range(quantidade)]
    return [{"x_rel": x, "y_rel": y, "escala": 1.0, "espelhar": x > 0.5 and acao == "conversando"}
            for x, y in livres[:quantidade]]


def imagem(nome_: str, movimento: str, segundos: float, altura: int) -> Image.Image:
    """PNG RGBA do figurante, com cache próprio (não disputa o do elenco)."""
    import resvg_py

    from . import movimentos, render
    gesto = movimentos.MOVIMENTOS[movimentos.nome_do_movimento(movimento)]
    duracao = gesto["duracao"]
    tempo = segundos % duracao if gesto["loop"] else min(duracao, max(0.0, segundos))
    tempo = round(tempo * FPS_FIGURANTE) / FPS_FIGURANTE
    chave = (nome_, movimento, tempo, altura)
    img = _cache.get(chave)
    if img is None:
        texto = render.svg(nome_, movimento, tempo, "neutro")
        img = Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=texto, height=altura))))
        img = img.convert("RGBA")
        _cache[chave] = img
        if len(_cache) > _LIMITE_CACHE:
            _cache.popitem(last=False)
    else:
        _cache.move_to_end(chave)
    return img
