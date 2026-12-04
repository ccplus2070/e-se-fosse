"""Voz de cada fala com o tempo de cada palavra (marcas do Edge), ou estimado quando não há marcas."""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

from ..elenco_audio import PerfilVoz
from ..vetor import fala
from ..voz import ErroVoz, tom_edge_hz, voz_edge_do_perfil

Marca = tuple[float, float, str]
_PALAVRA = re.compile(r"[\wÀ-ÿ'-]+")
_IDADE = {0: "crianca", 1: "jovem", 2: "adulto", 3: "idoso"}

__all__ = ["ErroVoz", "falar_com_tempos", "estimar", "perfil_da_ficha", "palavras"]


def palavras(texto: str) -> list[str]:
    return _PALAVRA.findall(texto or "")


def perfil_da_ficha(ficha: dict) -> PerfilVoz:
    v = ficha.get("voz") or {}
    return PerfilVoz(rotulo=ficha.get("nome") or ficha["id"], sexo="feminino" if ficha.get("sexo") == "f" else "masculino",
                     idade=_IDADE.get(ficha.get("idade", 1), "jovem"), altura=float(v.get("altura", 0.0)),
                     velocidade=float(v.get("velocidade", 1.0)), voz_edge=v.get("edge") or "")


def _comunicar(texto: str, voz: str, taxa: str, tom: str):
    import edge_tts
    try:
        return edge_tts.Communicate(texto, voz, rate=taxa, pitch=tom, boundary="WordBoundary")
    except TypeError:            # edge-tts antigo: já manda WordBoundary por padrão
        return edge_tts.Communicate(texto, voz, rate=taxa, pitch=tom)


async def falar_com_tempos(texto: str, perfil: PerfilVoz, destino: Path) -> list[Marca]:
    """Grava o mp3 da fala em `destino` e devolve [(início, fim, palavra)] em segundos."""
    taxa = f"{int(round((perfil.velocidade - 1) * 100)):+d}%"
    tom = f"{tom_edge_hz(perfil.altura):+d}Hz"
    com = _comunicar(texto, voz_edge_do_perfil(perfil), taxa, tom)
    audio = bytearray()
    marcas: list[Marca] = []

    async def ler() -> None:
        async for c in com.stream():
            if c.get("type") == "audio":
                audio.extend(c["data"])
            elif c.get("type") == "WordBoundary":
                ini = c["offset"] / 1e7
                marcas.append((round(ini, 3), round(ini + c["duration"] / 1e7, 3), c["text"]))

    try:
        await asyncio.wait_for(ler(), timeout=40)
    except Exception as erro:
        raise ErroVoz("O Edge TTS não conseguiu gerar a fala. Verifique a conexão e tente de novo.") from erro
    if not audio:
        raise ErroVoz("O Edge TTS não devolveu áudio para essa fala.")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(bytes(audio))
    destino.with_suffix(".tempos.json").write_text(json.dumps(marcas, ensure_ascii=False), encoding="utf-8")
    return marcas


def estimar(texto: str, duracao: float) -> list[Marca]:
    """Sem marcas: reparte a duração pelas palavras, pelo peso das bocas de cada uma."""
    ps = palavras(texto)
    if not ps or duracao <= 0:
        return []
    pesos = [sum(p for _, p in fala._letras(w)) or 1.0 for w in ps]
    folga = fala.ESPACO
    total = sum(pesos) + folga * (len(ps) - 1)
    escala = duracao / total
    saida, t = [], 0.0
    for i, (w, p) in enumerate(zip(ps, pesos)):
        ini, fim = t, t + p * escala
        saida.append((round(ini, 3), round(fim, 3), w))
        t = fim + (folga * escala if i < len(ps) - 1 else 0)
    saida[-1] = (saida[-1][0], round(duracao, 3), saida[-1][2])
    return saida
