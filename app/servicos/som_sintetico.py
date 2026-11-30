"""Efeitos sonoros e trilha gerados pelo próprio estúdio.

Enquanto a biblioteca de sons baixados não está montada, o estúdio sintetiza o
que precisa. Vantagem: são sons nossos, sem licença de terceiros e sem risco de
reclamação de direitos autorais. Dá para trocar por arquivos reais depois, é só
pôr o arquivo com o mesmo nome na pasta.
"""
from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np

TAXA = 44100


def _salvar(caminho: Path, onda: np.ndarray, volume: float = 0.8) -> Path:
    onda = np.asarray(onda, dtype=np.float64)
    pico = float(np.max(np.abs(onda))) or 1.0
    dados = (onda / pico * volume * 32767).astype(np.int16)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(caminho), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(TAXA)
        f.writeframes(dados.tobytes())
    return caminho


def _t(dur: float) -> np.ndarray:
    return np.linspace(0, dur, int(TAXA * dur), endpoint=False)


def _env(n: int, ataque=0.01, queda=0.3) -> np.ndarray:
    a = max(1, int(n * ataque))
    q = max(1, int(n * queda))
    e = np.ones(n)
    e[:a] = np.linspace(0, 1, a)
    e[-q:] = np.linspace(1, 0, q)
    return e


def _ruido(dur: float) -> np.ndarray:
    return np.random.default_rng(7).uniform(-1, 1, int(TAXA * dur))


# --------------------------------------------------------------------------- #
# Efeitos
# --------------------------------------------------------------------------- #

def plim(dur=0.45) -> np.ndarray:
    t = _t(dur)
    som = sum(np.sin(2 * np.pi * f * t) * a for f, a in ((1760, 1), (2640, .5), (3520, .25)))
    return som * np.exp(-9 * t)


def boing(dur=0.5) -> np.ndarray:
    t = _t(dur)
    freq = 420 * np.exp(-3.5 * t) + 90
    fase = 2 * np.pi * np.cumsum(freq) / TAXA
    return np.sin(fase + 2.4 * np.sin(2 * np.pi * 7 * t)) * np.exp(-4 * t)


def tombo(dur=0.6) -> np.ndarray:
    t = _t(dur)
    grave = np.sin(2 * np.pi * (110 * np.exp(-6 * t) + 40) * t) * np.exp(-7 * t)
    batida = _ruido(dur) * np.exp(-26 * t) * 0.6
    return grave + batida


def pancada(dur=0.3) -> np.ndarray:
    t = _t(dur)
    return (np.sin(2 * np.pi * 150 * t) + _ruido(dur) * 0.9) * np.exp(-22 * t)


def puf(dur=0.5) -> np.ndarray:
    t = _t(dur)
    n = _ruido(dur)
    corte = np.exp(-5 * t)
    return n * corte * np.sin(2 * np.pi * 3 * t + 0.4)


def susto(dur=0.5) -> np.ndarray:
    t = _t(dur)
    freq = np.linspace(300, 1400, len(t))
    return np.sin(2 * np.pi * np.cumsum(freq) / TAXA) * _env(len(t), 0.05, 0.5)


def clique(dur=0.09) -> np.ndarray:
    t = _t(dur)
    return (np.sin(2 * np.pi * 1200 * t) + _ruido(dur) * 0.4) * np.exp(-55 * t)


def sinal_escola(dur=1.6) -> np.ndarray:
    t = _t(dur)
    base = sum(np.sin(2 * np.pi * f * t) * a for f, a in ((880, 1), (1320, .6), (2200, .3)))
    tremido = 1 + 0.25 * np.sin(2 * np.pi * 9 * t)
    return base * tremido * np.exp(-2.1 * t)


def latido(dur=0.35) -> np.ndarray:
    t = _t(dur)
    freq = 360 * np.exp(-11 * t) + 190
    corpo = np.sin(2 * np.pi * np.cumsum(freq) / TAXA)
    return (corpo + _ruido(dur) * 0.45) * np.exp(-11 * t)


def miado(dur=0.7) -> np.ndarray:
    t = _t(dur)
    freq = 620 + 240 * np.sin(2 * np.pi * 1.4 * t)
    return np.sin(2 * np.pi * np.cumsum(freq) / TAXA) * _env(len(t), 0.1, 0.45)


def notificacao(dur=0.4) -> np.ndarray:
    t = _t(dur)
    meio = len(t) // 2
    a = np.sin(2 * np.pi * 1318 * t[:meio]) * np.exp(-11 * t[:meio])
    b = np.sin(2 * np.pi * 1760 * t[:len(t) - meio]) * np.exp(-11 * t[:len(t) - meio])
    return np.concatenate([a, b])


def explosao(dur=0.9) -> np.ndarray:
    t = _t(dur)
    return (_ruido(dur) * np.exp(-4 * t) + np.sin(2 * np.pi * 60 * t) * np.exp(-6 * t))


def passos(dur=0.9) -> np.ndarray:
    saida = np.zeros(int(TAXA * dur))
    passo = pancada(0.12)
    for i in range(6):
        ini = int(TAXA * i * 0.14)
        saida[ini:ini + len(passo)] += passo * 0.6
    return saida


def folha(dur=0.4) -> np.ndarray:
    t = _t(dur)
    return _ruido(dur) * np.exp(-9 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 20 * t))


def porta(dur=0.6) -> np.ndarray:
    t = _t(dur)
    range_ = np.sin(2 * np.pi * (320 - 180 * t / dur) * t) * np.exp(-5 * t) * 0.4
    return range_ + pancada(dur) * 0.5


def tambor_piada(dur=1.0) -> np.ndarray:
    saida = np.zeros(int(TAXA * dur))
    for i, atraso in enumerate((0.0, 0.14, 0.3)):
        golpe = pancada(0.2) * (0.6 if i < 2 else 1.0)
        ini = int(TAXA * atraso)
        saida[ini:ini + len(golpe)] += golpe
    t = _t(dur)
    prato = _ruido(dur) * np.exp(-3 * t) * 0.5
    prato[:int(TAXA * 0.3)] = 0
    return saida + prato


def relogio_tic(dur=2.0) -> np.ndarray:
    saida = np.zeros(int(TAXA * dur))
    for i in range(int(dur * 2)):
        tic = clique(0.06)
        ini = int(TAXA * i * 0.5)
        saida[ini:ini + len(tic)] += tic * (1.0 if i % 2 == 0 else 0.7)
    return saida


def riso_plateia(dur=1.4) -> np.ndarray:
    t = _t(dur)
    base = _ruido(dur) * 0.5
    onda = 0.5 + 0.5 * np.sin(2 * np.pi * 5.5 * t)
    corpo = sum(np.sin(2 * np.pi * f * t) * 0.3 for f in (240, 330, 480))
    return (base + corpo) * onda * _env(len(t), 0.08, 0.5)


EFEITOS = {
    "plim": plim, "boing": boing, "tombo": tombo, "pancada": pancada, "puf": puf,
    "susto": susto, "clique": clique, "sinal-escola": sinal_escola, "latido": latido,
    "miado": miado, "notificacao": notificacao, "explosao-cartoon": explosao,
    "passos-rapidos": passos, "folha": folha, "porta": porta,
    "tambor-piada": tambor_piada, "relogio-tic": relogio_tic, "riso-plateia": riso_plateia,
}


# --------------------------------------------------------------------------- #
# Ambientes (camada contínua, bem baixa)
# --------------------------------------------------------------------------- #

def _cama(dur: float, graves: float, agudos: float, pulso: float = 0.0) -> np.ndarray:
    t = _t(dur)
    n = _ruido(dur)
    # filtro simples: média móvel deixa grave, diferença deixa agudo
    janela = 180
    suave = np.convolve(n, np.ones(janela) / janela, mode="same")
    som = suave * graves + (n - suave) * agudos
    if pulso:
        som *= 1 + 0.3 * np.sin(2 * np.pi * pulso * t)
    return som * 0.5


AMBIENTES = {
    "corredor-escola": lambda d=8.0: _cama(d, 0.7, 0.25, 0.12),
    "sala-de-aula": lambda d=8.0: _cama(d, 0.5, 0.12, 0.05),
    "patio": lambda d=8.0: _cama(d, 0.6, 0.45, 0.22),
    "rua-bairro": lambda d=8.0: _cama(d, 0.9, 0.18, 0.07),
    "sala-de-casa": lambda d=8.0: _cama(d, 0.45, 0.08),
    "praca": lambda d=8.0: _cama(d, 0.5, 0.3, 0.15),
    "quarto": lambda d=8.0: _cama(d, 0.35, 0.06),
    "noite": lambda d=8.0: _cama(d, 0.3, 0.4, 0.9),
}


# --------------------------------------------------------------------------- #
# Músicas
# --------------------------------------------------------------------------- #

ESCALAS = {
    "bagunca-feliz": ([0, 2, 4, 7, 9], 128, "maior"),
    "correria": ([0, 3, 5, 7, 10], 152, "menor"),
    "conta-regressiva": ([0, 2, 3, 7, 8], 112, "menor"),
    "triunfo": ([0, 4, 7, 11, 12], 140, "maior"),
    "coracao": ([0, 4, 7, 9, 12], 92, "maior"),
}


def musica(nome: str, dur: float = 20.0) -> np.ndarray:
    graus, bpm, modo = ESCALAS.get(nome, ESCALAS["bagunca-feliz"])
    rng = np.random.default_rng(abs(hash(nome)) % 9999)
    batida = 60.0 / bpm
    saida = np.zeros(int(TAXA * dur))
    base = 220.0 if modo == "maior" else 196.0
    passo = 0
    tempo = 0.0
    while tempo < dur - batida:
        grau = graus[(passo * 3 + rng.integers(0, 2)) % len(graus)]
        oitava = 1 if passo % 8 < 6 else 2
        freq = base * (2 ** (grau / 12)) * oitava
        d = batida * (1 if passo % 4 else 2)
        t = _t(min(d, dur - tempo))
        nota = (np.sin(2 * np.pi * freq * t) * 0.6
                + np.sign(np.sin(2 * np.pi * freq * t)) * 0.12) * _env(len(t), 0.02, 0.6)
        ini = int(TAXA * tempo)
        saida[ini:ini + len(nota)] += nota
        # baixo
        tb = _t(min(batida, dur - tempo))
        baixo = np.sin(2 * np.pi * (base / 2) * tb) * _env(len(tb), 0.02, 0.7) * 0.5
        saida[ini:ini + len(baixo)] += baixo
        tempo += d
        passo += 1
    return saida * 0.5


# --------------------------------------------------------------------------- #
# Geração da biblioteca
# --------------------------------------------------------------------------- #

def gerar_tudo(pasta_trilhas: Path, forcar: bool = False) -> dict[str, int]:
    """Cria todos os arquivos que faltam. Devolve quantos foram feitos."""
    feitos = {"efeitos": 0, "ambientes": 0, "musicas": 0}
    for nome, func in EFEITOS.items():
        alvo = pasta_trilhas / "efeitos" / f"{nome}.wav"
        if forcar or not alvo.exists():
            _salvar(alvo, func())
            feitos["efeitos"] += 1
    for nome, func in AMBIENTES.items():
        alvo = pasta_trilhas / "ambientes" / f"{nome}.wav"
        if forcar or not alvo.exists():
            _salvar(alvo, func(), volume=0.5)
            feitos["ambientes"] += 1
    for nome in ESCALAS:
        alvo = pasta_trilhas / "musicas" / f"{nome}.wav"
        if forcar or not alvo.exists():
            _salvar(alvo, musica(nome), volume=0.65)
            feitos["musicas"] += 1
    return feitos
