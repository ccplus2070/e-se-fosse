"""Chave das melhorias do motor no E se fosse? (vida no fundo, céu, objeto em ação, sons pela voz).

Desligada, o vídeo sai igual ao de antes. O roteiro pode mandar por cima do Ajuste (é o que o
"comparar" usa para fazer a mesma cena dos dois jeitos).
"""
from __future__ import annotations

from .. import config


def ligadas(roteiro: dict | None) -> bool:
    valor = (roteiro or {}).get("melhorias_motor")
    if isinstance(valor, bool):
        return valor
    return bool((config.carregar().get("video") or {}).get("melhorias_motor", False))
