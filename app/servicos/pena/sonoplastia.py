"""Sonoplastia: sons de voz feitos pela própria voz da personagem, e efeitos sintéticos, mixados abaixo da fala.

Pedido explícito num ato (`"som": "risada"`) sempre entra. Expressão forte sem som pedido ganha um som automático
(raiva → resmungo, alegria → risada), no máximo 1 a cada 4 s contando qualquer som de qualquer personagem.
Nenhum som de voz cai em cima da fala da própria personagem: vai para logo depois dela.
"""
from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path

import numpy as np

from .. import som_sintetico
from ..elenco_audio import ajustar_por_emocao
from . import tempos

# som -> (texto que a personagem fala, emoção da entonação)
SONS: dict[str, tuple[str, str]] = {
    "risada": ("Ha ha ha ha!", "alegria"), "resmungo": ("Argh!", "raiva"), "grito": ("Aaah!", "medo"),
    "suspiro": ("Aaai...", "tristeza"), "hmpf": ("Hmpf!", "raiva"), "ufa": ("Ufa!", "alegria"), "ai": ("Ai!", "choque"),
}
AUTO = {"raiva": "resmungo", "alegria": "risada"}
INTERVALO_AUTO_S = 4.0
GANHO_DB = -6.0
EFEITOS = {"baque": som_sintetico.tombo, "pancada": som_sintetico.pancada, "plim": som_sintetico.plim,
           "boing": som_sintetico.boing, "puf": som_sintetico.puf, "susto": som_sintetico.susto,
           "tambor": som_sintetico.tambor_piada}
_EMOCAO_DA_VOZ = {"alegria": "feliz", "raiva": "bravo", "medo": "panico", "tristeza": "triste", "choque": "surpresa"}


def _fora_da_fala(t: float, quem: str, plano: dict) -> float | None:
    if plano["fala"].get("quem", "narrador") != quem:
        return t
    ini, fim = plano["fala_inicio"], plano["fala_inicio"] + plano["fala_dur"]
    if t < ini or t > fim:
        return t
    depois = fim + 0.05
    return depois if depois < plano["fim"] + 0.5 else None


def eventos(cena_r: dict) -> list[dict]:
    """Sons de voz da cena: {"t", "quem", "som", "auto"} em ordem de tempo."""
    candidatos = []
    for p in cena_r["planos"]:
        for a in p.get("atores", []):
            for ato in a.get("atos", []):
                som, auto = ato.get("som"), False
                if not som and ato.get("expressao") in AUTO:
                    som, auto = AUTO[ato["expressao"]], True
                if som:
                    t = _fora_da_fala(ato["t"], a["id"], p)
                    if t is not None:
                        candidatos.append({"t": round(t, 3), "quem": a["id"], "som": som, "auto": auto})
    candidatos.sort(key=lambda e: (e["t"], e["auto"]))
    saida: list[dict] = []
    ultimo = -1e9
    for e in candidatos:
        if e["auto"] and e["t"] - ultimo < INTERVALO_AUTO_S:
            continue
        saida.append(e)
        ultimo = e["t"]
    return saida


async def gerar(evs: list[dict], elenco: dict[str, dict], pasta: Path) -> list[dict]:
    """Gera (com cache) o áudio de cada som na voz da personagem; cada evento ganha `arquivo`."""
    feitos: dict[str, Path] = {}
    saida = []
    for e in evs:
        ficha = elenco[e["quem"]]
        texto, emocao = SONS[e["som"]]
        perfil = ajustar_por_emocao(tempos.perfil_da_ficha(ficha), _EMOCAO_DA_VOZ.get(emocao, "neutro"))
        chave = hashlib.sha1(repr((texto, perfil.como_dict())).encode()).hexdigest()[:12]
        destino = pasta / "sons" / f"{e['som']}-{chave}.mp3"
        if chave not in feitos and not destino.exists():
            await tempos.falar_com_tempos(texto, perfil, destino)
        feitos[chave] = destino
        saida.append({**e, "arquivo": destino})
    return saida


def _somar(faixas: list[tuple[float, np.ndarray, float]], duracao: float, taxa: int) -> np.ndarray:
    """Soma faixas (início em s, amostras, ganho em dB) num buffer da duração pedida."""
    n = int(round(duracao * taxa))
    mix = np.zeros(n)
    for t, dados, ganho in faixas:
        ini = int(round(t * taxa))
        if ini >= n or len(dados) == 0:
            continue
        pedaco = dados[: n - ini] * (10 ** (ganho / 20))
        mix[ini: ini + len(pedaco)] += pedaco
    return mix


def mixar(falas: list[tuple[float, Path]], sons: list[tuple[float, Path]], efeitos: list[tuple[float, str]],
          duracao: float, destino: Path) -> Path:
    """Fala + sons de voz (−6 dB) + efeitos, normalizado a −14 LUFS em `destino` (wav)."""
    from .. import montagem
    taxa = montagem.TAXA
    faixas = []
    with tempfile.TemporaryDirectory() as tmp:
        for grupo, ganho in ((falas, 0.0), (sons, GANHO_DB)):
            for k, (t, arq) in enumerate(grupo):
                wav = Path(tmp) / f"{ganho}-{k}.wav"
                montagem.mp3_para_wav(Path(arq), wav)
                faixas.append((t, montagem._ler_wav(wav), ganho))
    for t, nome in efeitos:
        faixas.append((t, np.asarray(EFEITOS[nome](), dtype=np.float64) * 0.5, GANHO_DB - 2))
    mix = _somar(faixas, duracao, taxa)
    pico = float(np.max(np.abs(mix))) or 1.0
    if pico > 0.98:
        mix = mix / pico * 0.98
    destino.parent.mkdir(parents=True, exist_ok=True)
    bruto = destino.with_suffix(".bruto.wav")
    som_sintetico._salvar(bruto, mix, volume=min(0.98, pico))
    montagem.normalizar_audio(bruto, destino, -14.0)
    bruto.unlink(missing_ok=True)
    return destino
