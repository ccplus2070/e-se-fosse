"""Motor pena: corpo, roupa, objeto preso na mão e personagem inteira."""
from __future__ import annotations

import re

import pytest

from app.servicos.pena import cabeca, corpo, esqueleto, objetos, personagem, traco
from testes.test_pena_cabeca import COZINHEIRO, RAINHA


def test_proporcao_por_tipo_de_corpo():
    p = {c: corpo.proporcao(cabeca.validar_ficha({"id": "x", "corpo": c})) for c in cabeca.CORPOS}
    assert set(p["medio"]) >= {"tronco", "braco", "antebraco", "mao", "perna", "canela", "ombro", "quadril"}
    assert p["baixo"]["perna"] == pytest.approx(p["medio"]["perna"] * 0.7, rel=0.02)
    assert p["magro"]["braco"] > p["medio"]["braco"]
    assert p["grande"]["largura"] > p["medio"]["largura"]


def test_objeto_preso_na_mao_em_toda_pose():
    f = cabeca.validar_ficha(RAINHA)
    prop = corpo.proporcao(f)
    for nome_pose in ("parado", "segura", "ergue", "comemora"):
        pose = esqueleto.POSES[nome_pose]
        mx, my, ang = esqueleto.mao(pose, prop, "d")
        for obj in ("galinha", "vassoura"):
            g = objetos.na_mao(obj, (mx, my, ang))
            px, py = objetos._ponto_de_pega_transformado(g, obj)
            assert (px, py) == pytest.approx((mx, my), abs=0.5)


def test_catalogo_de_objetos_rasteriza():
    for nome in ("galinha", "ovo", "coroa", "saco", "carta", "xicara", "vassoura", "livro", "peca_engrenagem",
                 "asa", "pena", "lupa", "concha", "panela"):
        assert nome in objetos.PEGA
        doc = traco.svg(objetos.CATALOGO[nome](), 300, 300, (-150, -150, 300, 300))
        assert traco.raster(doc, 100).getbbox(), nome


def test_objeto_desconhecido_erro():
    with pytest.raises(ValueError, match="objeto"):
        objetos.na_mao("dragao", (0, 0, 0))


def test_vestido_cobre_ate_o_joelho():
    f = cabeca.validar_ficha({**RAINHA, "roupa": {"cor": "#7a3b6e", "comprimento": "vestido", "padrao": "flores"}})
    s = personagem.svg(f, esqueleto.POSES["parado"], "neutro", None, False, "dir")
    assert 'data-parte="vestido"' in s
    assert 'data-parte="vestido"' not in personagem.svg(cabeca.validar_ficha(COZINHEIRO), esqueleto.POSES["parado"],
                                                        "neutro", None, False, "dir")


def test_virado_espelha():
    f = cabeca.validar_ficha(COZINHEIRO)
    assert "scale(-1" in personagem.svg(f, esqueleto.POSES["parado"], "neutro", None, False, "esq")
    assert "scale(-1" not in personagem.svg(f, esqueleto.POSES["parado"], "neutro", None, False, "dir")


def test_pes_no_chao():
    f = cabeca.validar_ficha(COZINHEIRO)
    doc = traco.svg(personagem.svg(f, esqueleto.POSES["parado"], "neutro", None, False, "dir"), 400, 600,
                    (-200, -560, 400, 600))
    img = traco.raster(doc, 400)
    _, _, _, fundo = img.getbbox()
    assert abs(fundo - 560) <= 6                            # a sola encosta em y = 0


def test_caixa_do_rosto_acima_do_tronco():
    f = cabeca.validar_ficha(COZINHEIRO)
    x, y, w, h = personagem.caixa_rosto(f, esqueleto.POSES["parado"], "dir")
    prop = corpo.proporcao(f)
    assert y + h < -(prop["perna"] + prop["canela"] + prop["tronco"] * 0.8)
    xe, *_ = personagem.caixa_rosto(f, esqueleto.POSES["parado"], "esq")
    assert xe == pytest.approx(-(x + w))


def test_personagem_segurando_objeto():
    f = cabeca.validar_ficha(RAINHA)
    s = personagem.svg(f, esqueleto.POSES["segura"], "alegria", None, False, "dir", objeto="galinha")
    assert 'data-objeto="galinha"' in s
