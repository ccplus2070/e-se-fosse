"""Marcas registradas: uma lista só, usada no tema, no roteiro e na arte.

Antes havia duas listas (20 obras em producao.py e 3 em roteirista.py), então
um roteiro escrito à mão citando "Pokémon" passava na conferência. Agora o
tema, a conferência e o prompt de imagem leem daqui.
"""
from __future__ import annotations

import re
import unicodedata

# Obra registrada -> clichê que a paródia pode usar sem risco de bloqueio.
MARCAS: dict[str, str] = {
    "harry potter": "uma escola de magia",
    "hogwarts": "uma escola de magia",
    "roblox": "um jogo de blocos online",
    "minecraft": "um jogo de blocos",
    "fortnite": "um jogo de batalha online",
    "free fire": "um jogo de batalha online",
    "pokemon": "um jogo de monstrinhos de bolso",
    "among us": "um jogo de impostor na nave",
    "naruto": "um anime de ninja",
    "dragon ball": "um anime de luta",
    "marvel": "um filme de super-herói",
    "vingadores": "um time de super-heróis",
    "batman": "um herói morcego",
    "homem-aranha": "um herói que escala parede",
    "spider-man": "um herói que escala parede",
    "star wars": "uma guerra nas estrelas",
    "jurassic park": "um parque de dinossauro",
    "stranger things": "uma cidade com um mundo ao contrário",
    "disney": "um castelo de princesa",
    "frozen": "uma rainha do gelo",
    "pixar": "um estúdio de animação",
    # "Mário" é nome comum no Brasil: só a obra completa entra na lista.
    "super mario": "um encanador de videogame",
    "sonic": "um ouriço veloz",
    "tiktok": "um app de vídeo curto",
    "robux": "moedas de jogo",
    "v-bucks": "moedas de jogo",
}


def sem_acento(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in texto if not unicodedata.combining(c)).lower()


def _padrao(marca: str) -> re.Pattern[str]:
    # Palavra inteira: "marvel" não pode casar dentro de "maravilha", nem
    # "mario" dentro de "Mariozinho" passar batido (casa a palavra exata).
    return re.compile(rf"(?<![a-z0-9]){re.escape(sem_acento(marca))}(?![a-z0-9])")


def achar(texto: str) -> list[str]:
    """Marcas citadas no texto (sem acento e sem diferenciar maiúscula)."""
    base = sem_acento(texto)
    return sorted({m for m in MARCAS if _padrao(m).search(base)})


_ACENTOS = {"a": "[aáàâã]", "e": "[eéê]", "i": "[ií]", "o": "[oóôõ]", "u": "[uúü]", "c": "[cç]"}


def _padrao_original(marca: str) -> re.Pattern[str]:
    """Casa a marca no texto ORIGINAL, aceitando acento em qualquer vogal."""
    corpo = "".join(_ACENTOS.get(c, re.escape(c)) for c in sem_acento(marca))
    return re.compile(rf"(?<![\wÀ-ÿ]){corpo}(?![\wÀ-ÿ])", re.IGNORECASE)


def trocar(texto: str, por: str | None = None) -> str:
    """Troca cada marca pelo clichê (ou pelo texto em `por`)."""
    saida = texto or ""
    for marca in achar(saida):
        saida = _padrao_original(marca).sub(por if por is not None else MARCAS[marca], saida)
    return saida
