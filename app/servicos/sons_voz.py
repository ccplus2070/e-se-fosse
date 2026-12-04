"""Sons pela voz da personagem: "Argh!", risada, "Ai!", "Uau!" na batida de reação.

A batida de reação é o instante em que quem vai falar reage, calado, antes de abrir a boca
(`linha[...]["reacoes"]`). O som cabe ali dentro: nunca em cima da fala da própria personagem.
No máximo um a cada 4 s no vídeo todo, 6 dB abaixo da fala. Se a voz falhar, o som é pulado.
Também marca as batidas dos objetos que caem ou pulam ("tombo", "boing").
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

from . import elenco_audio, encenacao, montagem, voz
from .vetor import objetos as biblioteca

INTERVALO_S = 4.0
GANHO = 0.5                      # −6 dB em relação à fala
TEXTOS = {"argh": "Argh!", "risada": "Ha ha ha!", "ai": "Ai!", "uau": "Uau!"}
TIPO_DA_EMOCAO = {
    "bravo": "argh", "irritado": "argh", "raiva": "argh",
    "feliz": "risada", "empolgado": "risada", "alegria": "risada",
    "panico": "ai", "susto": "ai", "medo": "ai", "dor": "ai",
    "surpresa": "uau", "choque": "uau",
}
# onde cada ação bate no chão (fração da entrada do objeto) e o som da batida
BATIDAS = {"cai": ((0.7, "tombo"),), "pulo": ((0.5, "boing"), (0.8, "boing"))}


def eventos(linha: list[dict]) -> list[dict]:
    saida: list[dict] = []
    ultimo = -1e9
    reacoes = sorted((r for b in linha if b.get("tipo") == "cena" for r in b.get("reacoes") or []),
                     key=lambda r: r["inicio"])
    for r in reacoes:
        tipo = TIPO_DA_EMOCAO.get(str(r.get("emocao") or "").lower())
        if not tipo or r["inicio"] - ultimo < INTERVALO_S:
            continue
        saida.append({"t": r["inicio"], "fim": r["fim"], "personagem": r["personagem"],
                      "emocao": r.get("emocao"), "tipo": tipo, "texto": TEXTOS[tipo]})
        ultimo = r["inicio"]
    return saida


def batidas(linha: list[dict]) -> list[tuple[float, str]]:
    saida = []
    for b in linha:
        if b.get("tipo") != "cena":
            continue
        dur = b["fim"] - b["inicio"]
        for o in encenacao.preparar(b.get("cena") or {})[1]:
            if biblioteca.carregar(o["objeto"]) is None:        # sem desenho, o 2D nem mostra: sem som
                continue
            ini, fim = o["inicio"], o["fim"]
            for p, som in BATIDAS.get(o["acao"], ()):
                saida.append((b["inicio"] + (ini + p * (fim - ini)) * dur, som))
    return sorted(saida)


def recortar(onda: np.ndarray, segundos: float) -> np.ndarray:
    """Tira o silêncio do começo (a voz põe ~0,15 s), corta na janela e some no fim (40 ms),
    para não emendar na fala seguinte."""
    audivel = np.flatnonzero(np.abs(onda) > 0.02)
    onda = onda[audivel[0]:] if len(audivel) else onda
    n = max(1, int(montagem.TAXA * segundos))
    parte = np.array(onda[:n], dtype=float)
    rampa = min(len(parte), int(montagem.TAXA * 0.04))
    if rampa:
        parte[-rampa:] *= np.linspace(1.0, 0.0, rampa)
    return parte


async def preparar(linha: list[dict], personagens: dict[str, dict], pasta: Path,
                   provedor: str = "edge", narrador: bool = False) -> list[dict]:
    """Gera (ou reaproveita) o wav de cada som. Devolve [{t, fim, arquivo}] só dos que deram certo.

    `provedor` é o que falou as falas do episódio e `narrador` diz se o Narrador entrou no elenco
    delas: com os dois iguais, cada personagem sai com a mesma voz e o mesmo timbre das falas.
    """
    evs = eventos(linha)
    if not evs:
        return []
    pasta.mkdir(parents=True, exist_ok=True)
    escolha = {"provedor": provedor}
    elenco = dict(personagens)
    if narrador and "Narrador" not in elenco:
        elenco["Narrador"] = {"nome": "Narrador", "papel": "narrador"}
    vozes = voz.vozes_do_elenco(elenco)
    tons = voz.tons_do_elenco(vozes)
    saida = []
    for ev in evs:
        nome = ev["personagem"]
        try:
            perfil = elenco_audio.ajustar_por_emocao(
                elenco_audio.escolher_perfil(personagens.get(nome, {"nome": nome})), ev["emocao"] or "neutro")
            if escolha.get("provedor") == "edge" and vozes.get(nome):
                perfil.voz_edge = vozes[nome]          # a mesma voz e o mesmo timbre das falas
                perfil.altura = round(perfil.altura + tons.get(nome, 0.0), 2)
            texto = ev["texto"]
            if perfil.especie != "humano":
                texto = elenco_audio.fala_de_animal(texto, perfil.especie)["texto"]
            chave = hashlib.sha256(json.dumps([texto, perfil.como_dict(), escolha.get("provedor")],
                                              sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
            wav = pasta / f"{chave}.wav"
            if not wav.exists():
                mp3 = wav.with_suffix(".mp3")
                await voz.falar(texto, perfil, mp3, provedor=provedor, cair_para_edge=False)
                montagem.mp3_para_wav(mp3, wav)
            saida.append({"t": ev["t"], "fim": ev["fim"], "arquivo": wav})
        except Exception as erro:          # um som a menos não derruba o episódio
            print(f"    som de reação de {nome} pulado ({str(erro)[:60]})")
    return saida
