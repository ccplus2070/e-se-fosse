"""Contato com o chão: pé pregado quando não há passo e sombra que acompanha a altura.

Sem passo, o quadril pode balançar, girar ou descer — quem se ajusta é a perna
(IK), e o tornozelo continua no lugar. A sombra no chão encolhe e clareia
conforme o corpo sobe.
"""
from __future__ import annotations

import math
import re

import pytest

from app.servicos.vetor import movimentos

CHAO = {"x": 200.0, "y": 587.0, "raio": 91.0, "perna": movimentos.PERNA, "escala": 1.0}


def tornozelo(pose: dict, osso: str = "perna_e") -> tuple[float, float]:
    """Tornozelo em relação ao quadril em repouso, com a corrente do render

    (perna gira/encolhe dentro do quadril; o quadril gira e anda por cima).
    Em repouso o tornozelo fica em (0, PERNA).
    """
    raiz = {**movimentos.PADRAO, **(pose.get("raiz") or {})}
    perna = {**movimentos.PADRAO, **(pose.get(osso) or {})}
    ang = math.radians(perna["r"])
    comp = movimentos.PERNA * raiz["sy"] * perna["sy"]
    x, y = comp * math.sin(ang), comp * math.cos(ang)
    giro = math.radians(raiz["r"])
    x, y = x * math.cos(giro) - y * math.sin(giro), x * math.sin(giro) + y * math.cos(giro)
    return x + raiz["x"], y + raiz["y"]


def test_pe_nao_escorrega_quando_o_quadril_balanca():
    for t in (0.0, 0.2, 0.42, 0.5, 0.77, 0.99):
        x, y = tornozelo(movimentos.pose("dancar", t))
        assert abs(x) < 1.0, f"dancar em {t}s escorregou {x:.2f}"
        assert abs(y - movimentos.PERNA) < 2.0, f"dancar em {t}s saiu do chão {y:.2f}"


def test_pe_fica_no_lugar_no_cambalear_e_no_tremer():
    for nome in ("cambalear", "tremer", "empurrar"):
        for t in (0.1, 0.35, 0.62):
            x, y = tornozelo(movimentos.pose(nome, t))
            assert abs(x) < 1.0, nome
            assert abs(y - movimentos.PERNA) < 3.0, nome


def test_agachar_estica_a_perna_para_nao_afundar_no_chao():
    pose = movimentos.pose("esconder", 0.0)          # quadril 12 abaixo e corpo em 90%

    assert pose["perna_e"]["sy"] > 1.0               # a perna compensa o corpo baixo
    _, y = tornozelo(pose)
    assert abs(y - movimentos.PERNA) < 2.0


def test_no_pulo_o_pe_sai_do_chao():
    assert movimentos.MOVIMENTOS["pular"]["passo"] is True

    _, y = tornozelo(movimentos.pose("pular", 0.45))
    assert y < movimentos.PERNA - 40                 # pés no ar, sem IK segurando


def test_movimento_que_nao_anda_nao_ganha_osso_de_perna():
    # parado não tem trilha de raiz: nada para compensar, a pose fica como está
    assert "perna_e" not in movimentos.pose("parado", 1.0)


def test_sombra_cheia_com_o_pe_no_chao():
    sombra = movimentos.sombra(movimentos.pose("parado", 0.0), CHAO)

    assert sombra["rx"] == pytest.approx(CHAO["raio"], rel=1e-3)
    assert sombra["ry"] < sombra["rx"]                # achatada no chão
    assert sombra["cy"] < CHAO["y"]                   # encostada na linha do chão
    assert sombra["opacidade"] == pytest.approx(movimentos.SOMBRA_OPACIDADE, rel=1e-3)


def test_sombra_encolhe_e_clareia_quando_o_corpo_sobe():
    baixo = movimentos.sombra(movimentos.pose("parado", 0.0), CHAO)
    alto = movimentos.sombra(movimentos.pose("levitar", 0.52), CHAO)

    assert alto["rx"] < baixo["rx"] * 0.85
    assert alto["opacidade"] < baixo["opacidade"]


def test_sombra_acompanha_o_quadril():
    for t in (0.1, 0.4, 0.9):
        pose = movimentos.pose("dancar", t)
        sombra = movimentos.sombra(pose, CHAO)
        assert sombra["cx"] == pytest.approx(CHAO["x"] + pose["raiz"]["x"], abs=0.02)
        assert sombra["cy"] < CHAO["y"]


def test_catalogo_ensina_perna_e_sombra_ao_painel():
    anim = movimentos.catalogo()["animacao"]

    assert anim["perna"] == movimentos.PERNA
    assert anim["sombra"] == {"altura": movimentos.SOMBRA_ALTURA,
                              "opacidade": movimentos.SOMBRA_OPACIDADE}


def _rx(texto: str) -> float:
    return float(re.search(r'<ellipse[^>]*rx="([\d.]+)"', texto).group(1))


def test_svg_do_video_tem_sombra_e_ela_encolhe_no_pulo():
    from app.servicos.vetor import render

    parado = render.svg("Léo", "parado", 0.0)
    assert '<ellipse cx=' in parado and 'opacity="0.3' in parado
    assert parado.index("<ellipse") < parado.index("<g")     # sombra atrás do boneco
    pulo = render.svg("Léo", "pular", 0.45)
    assert _rx(pulo) < _rx(parado) * 0.8
