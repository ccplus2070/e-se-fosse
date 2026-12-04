"""Motor pena: sonoplastia pela voz da personagem, limite dos automáticos e mixagem."""
from __future__ import annotations

import asyncio

import numpy as np
import pytest

from app.servicos.pena import sonoplastia

ELENCO = {"rainha": {"id": "rainha", "sexo": "f", "voz": {"edge": "pt-BR-FranciscaNeural", "altura": 0, "velocidade": 1}},
          "mordomo": {"id": "mordomo", "sexo": "m", "voz": {"edge": "pt-BR-AntonioNeural", "altura": 0, "velocidade": 1}},
          "narrador": {"id": "narrador", "sexo": "m", "voz": {"edge": "pt-BR-AntonioNeural"}}}


def _cena(atos, quem_fala="narrador", fala=(0.1, 0.5)):
    """Um plano longo (0..20 s) onde o narrador fala; atos = (ator, t, expressao[, som])."""
    atores = {}
    for a in atos:
        ator = atores.setdefault(a[0], {"id": a[0], "atos": []})
        ato = {"t": a[1], "expressao": a[2]}
        if len(a) > 3:
            ato["som"] = a[3]
        ator["atos"].append(ato)
    return {"planos": [{"inicio": 0.0, "fim": 20.0, "fala_inicio": fala[0], "fala_dur": fala[1] - fala[0],
                        "fala": {"quem": quem_fala, "texto": "x"}, "atores": list(atores.values())}],
            "fichas": ELENCO, "narrador": ELENCO["narrador"]}


def test_auto_respeita_intervalo_global():
    ev = sonoplastia.eventos(_cena([("rainha", 1.0, "alegria"), ("mordomo", 2.0, "alegria"), ("rainha", 5.5, "raiva")]))
    assert [(e["t"], e["som"]) for e in ev if e["auto"]] == [(1.0, "risada"), (5.5, "resmungo")]


def test_pedido_explicito_sempre_entra():
    ev = sonoplastia.eventos(_cena([("rainha", 1.0, "neutro", "hmpf"), ("mordomo", 1.5, "neutro", "ai")]))
    assert [(e["t"], e["som"], e["auto"]) for e in ev] == [(1.0, "hmpf", False), (1.5, "ai", False)]


def test_explicito_conta_no_intervalo_dos_automaticos():
    ev = sonoplastia.eventos(_cena([("rainha", 1.0, "neutro", "hmpf"), ("mordomo", 3.0, "alegria")]))
    assert [e["som"] for e in ev] == ["hmpf"]


def test_som_nao_cai_em_cima_da_propria_fala():
    ev = sonoplastia.eventos(_cena([("rainha", 1.0, "alegria")], quem_fala="rainha", fala=(0.5, 2.0)))
    assert ev and ev[0]["t"] >= 2.0


def test_som_usa_a_voz_da_personagem(monkeypatch, tmp_path):
    vistas = []

    async def falso(texto, perfil, destino):
        vistas.append((texto, perfil.voz_edge))
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(b"x")
        return []

    monkeypatch.setattr(sonoplastia.tempos, "falar_com_tempos", falso)
    ev = asyncio.run(sonoplastia.gerar([{"t": 1, "quem": "rainha", "som": "risada", "auto": False},
                                        {"t": 9, "quem": "rainha", "som": "risada", "auto": True}], ELENCO, tmp_path))
    assert vistas == [("Ha ha ha ha!", "pt-BR-FranciscaNeural")]          # o segundo veio do cache
    assert all(e["arquivo"].exists() for e in ev)


def test_mix_som_abaixo_da_fala():
    taxa = 1000
    fala = np.full(1000, 0.5)
    som = np.full(1000, 0.5)
    mix = sonoplastia._somar([(0.0, fala, 0.0), (2.0, som, sonoplastia.GANHO_DB)], 3.0, taxa)
    rms_f = np.sqrt(np.mean(mix[:1000] ** 2))
    rms_s = np.sqrt(np.mean(mix[2000:3000] ** 2))
    assert 20 * np.log10(rms_s / rms_f) == pytest.approx(-6.0, abs=0.5)
    assert len(mix) == 3000
