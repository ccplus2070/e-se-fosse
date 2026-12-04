"""Conferências antes do render: avisos (não erros) sobre o que deixa o vídeo pior.

Cada aviso é {"codigo", "plano" (1..n), "texto"} em português simples, para o painel mostrar.
"""
from __future__ import annotations

from . import quadro

BORDA = 0.02                 # caixa a menos de 2% da borda conta como cortada
PLANO_PARADO_S = 1.2
IMAGEM_PARADA_S = 2.5
REACAO_MIN = 0.25
VOZ_MIN, VOZ_MAX = 2.4, 3.6
_MEXE_DEPOIS_S = 0.05        # ato no próprio corte não conta como movimento dentro do plano


def _aviso(codigo: str, plano: int, texto: str) -> dict:
    return {"codigo": codigo, "plano": plano + 1, "texto": texto}


def _cortada(c: tuple[float, float, float, float], w: float, h: float) -> bool:
    x, y, cw, ch = c
    return x < BORDA * w or y < BORDA * h or x + cw > (1 - BORDA) * w or y + ch > (1 - BORDA) * h


def _movimentos(p: dict) -> list[float]:
    """Instantes (absolutos) em que algo mexe dentro do plano, além do corte."""
    ts = []
    for a in p["atores"]:
        ts += [ato["t"] for ato in a.get("atos", []) if ato.get("pose") and ato["t"] > p["inicio"] + _MEXE_DEPOIS_S]
        if a.get("andar"):
            ts += [p["inicio"] + _MEXE_DEPOIS_S * 2, (p["inicio"] + p["fim"]) / 2]
    ts += [o["entra_t"] for o in p.get("objetos", []) if o["entra_t"] > p["inicio"] + _MEXE_DEPOIS_S]
    return sorted(t for t in ts if t < p["fim"])


def _cortes(cena_r: dict) -> list[dict]:
    av = []
    w, h = quadro.L, quadro.A
    for i, p in enumerate(cena_r["planos"]):
        t = (p["inicio"] + p["fim"]) / 2
        info = quadro.svg_do_quadro(cena_r, t, w)[3]
        if any(_cortada(r, w, h) for r in info["rostos"]):
            av.append(_aviso("ROSTO_CORTADO", i, "Um rosto fica cortado na borda da tela. Mude o x do ator ou o "
                                                 "enquadramento."))
        if any(_cortada(o, w, h) for o in info["objetos"]):
            av.append(_aviso("OBJETO_CORTADO", i, "Um objeto fica cortado na borda da tela. Mude o x/y ou o "
                                                  "enquadramento."))
    return av


def _ritmo(cena_r: dict) -> list[dict]:
    av = []
    planos = cena_r["planos"]
    for i in range(1, len(planos)):
        a, b = planos[i - 1], planos[i]
        if a["enquadramento"] == b["enquadramento"] and a.get("foco") == b.get("foco"):
            av.append(_aviso("ENQUADRAMENTO_REPETIDO", i, f"Mesmo enquadramento ({b['enquadramento']}) e mesmo foco "
                                                          "do plano anterior: o corte quase não se vê."))
    eventos = [0.0]
    for i, p in enumerate(planos):
        mov = _movimentos(p)
        if p["fim"] - p["inicio"] > PLANO_PARADO_S and not mov:
            av.append(_aviso("PLANO_PARADO", i, "Ninguém muda de pose neste plano. Ponha um ato no meio da fala."))
        eventos += [p["inicio"]] + mov
    eventos.append(planos[-1]["fim"] if planos else 0.0)
    eventos.sort()
    for a, b in zip(eventos, eventos[1:]):
        if b - a > IMAGEM_PARADA_S:
            i, _ = quadro.plano_no_tempo(cena_r, a)
            av.append(_aviso("IMAGEM_PARADA", i, f"{b - a:.1f} s sem corte nem troca de pose. Corte o plano ou "
                                                 "ponha uma reação."))
            break
    return av


def _reacao(cena_r: dict) -> list[dict]:
    planos = cena_r["planos"]
    if len(cena_r["fichas"]) < 2 or not planos:
        return []
    com = 0
    for p in planos:
        quem = p["fala"].get("quem", "narrador")
        if any(a["id"] != quem and a.get("atos") for a in p["atores"]):
            com += 1
    if com / len(planos) < REACAO_MIN:
        return [_aviso("POUCA_REACAO", 0, f"Só {com} de {len(planos)} planos têm alguém reagindo. Dê atos a quem "
                                          "escuta (susto, risada, encolher).")]
    return []


def _voz(cena_r: dict, palavras_por_s: float | None) -> list[dict]:
    if palavras_por_s is None:
        n = sum(len(p["palavras"]) for p in cena_r["planos"])
        # do começo da 1ª palavra ao fim da última: o silêncio que a voz põe nas pontas não conta
        dur = sum(p["palavras"][-1][1] - p["palavras"][0][0] for p in cena_r["planos"] if p["palavras"])
        if not dur:
            return []
        palavras_por_s = n / dur
    if palavras_por_s > VOZ_MAX:
        return [_aviso("VOZ_RAPIDA", 0, f"Voz rápida demais ({palavras_por_s:.1f} palavras/s; o bom é até {VOZ_MAX}).")]
    if palavras_por_s < VOZ_MIN:
        return [_aviso("VOZ_LENTA", 0, f"Voz lenta demais ({palavras_por_s:.1f} palavras/s; o bom é de {VOZ_MIN}).")]
    return []


def avisos(cena_r: dict, palavras_por_s: float | None = None) -> list[dict]:
    """Todos os avisos da cena resolvida. `palavras_por_s` medido de fora (whisper) tem prioridade."""
    av = _cortes(cena_r) + _ritmo(cena_r) + _reacao(cena_r) + _voz(cena_r, palavras_por_s)
    return sorted(av, key=lambda a: a["plano"])
