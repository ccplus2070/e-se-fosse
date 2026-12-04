"""Motor pena: cabeça de caricatura por faixas, expressões e bocas."""
from __future__ import annotations

import pytest

from app.servicos.pena import cabeca, traco

COZINHEIRO = {"id": "cozinheiro", "sexo": "m", "pele": "#d9a074",
              "cabeca": {"largura": 1.2, "altura": 1.0, "cranio": 0.8, "bochecha": 1.2, "mandibula": 1.1, "queixo": 0.7},
              "idade": 2, "nariz": "batata", "cabelo": {"tipo": "careca", "cor": "#3b2a1e"},
              "bigode": "farto", "chapeu": "touca_chef"}
RAINHA = {"id": "rainha", "sexo": "f", "pele": "#f0c7a0",
          "cabeca": {"largura": 0.95, "altura": 1.05, "cranio": 1.0, "bochecha": 0.9, "mandibula": 0.75, "queixo": 0.5},
          "nariz": "ponta", "cabelo": {"tipo": "coque", "cor": "#8a4b2a"}, "chapeu": "coroa",
          "cilios": True, "batom": "#b8324a"}


def _raster(f, e, boca=None, piscando=False):
    doc = traco.svg(cabeca.svg(f, e, boca, piscando), 300, 300, (-150, -250, 300, 300))
    return traco.raster(doc, 150)


def test_ficha_completa_com_padroes():
    f = cabeca.validar_ficha({"id": "x"})
    assert f["nome"] == "x" and f["cabeca"]["bochecha"] == 1.0 and f["cilios"] is False


def test_ficha_invalida_diz_o_campo():
    with pytest.raises(ValueError, match="bochecha"):
        cabeca.validar_ficha({**RAINHA, "cabeca": {**RAINHA["cabeca"], "bochecha": 2.0}})
    with pytest.raises(ValueError, match="nariz"):
        cabeca.validar_ficha({**RAINHA, "nariz": "tromba"})
    with pytest.raises(ValueError, match="pele"):
        cabeca.validar_ficha({**RAINHA, "pele": "rosa"})
    with pytest.raises(ValueError, match="id"):
        cabeca.validar_ficha({"nome": "sem id"})


def test_todas_expressoes_rasterizam():
    for ficha in (RAINHA, COZINHEIRO):
        f = cabeca.validar_ficha(ficha)
        for e in cabeca.EXPRESSOES:
            assert _raster(f, e).getbbox()
        for b in cabeca.BOCAS:
            assert _raster(f, "fala", b).getbbox()
        assert _raster(f, "neutro", None, True).getbbox()


def test_expressao_desconhecida_erro():
    with pytest.raises(ValueError, match="expressão"):
        cabeca.svg(cabeca.validar_ficha(RAINHA), "tedio", None, False)


def test_cilios_e_batom_aparecem():
    s = cabeca.svg(cabeca.validar_ficha(RAINHA), "neutro", None, False)
    assert 'data-parte="cilios"' in s and "#b8324a" in s
    assert 'data-parte="cilios"' not in cabeca.svg(cabeca.validar_ficha(COZINHEIRO), "neutro", None, False)


def test_sobrancelha_feminina_mais_fina_por_padrao():
    assert cabeca.validar_ficha(RAINHA)["sobrancelha"]["grossura"] == pytest.approx(0.6)
    assert cabeca.validar_ficha(COZINHEIRO)["sobrancelha"]["grossura"] == pytest.approx(1.0)
    assert cabeca.validar_ficha({**RAINHA, "sobrancelha": {"grossura": 1.2}})["sobrancelha"]["grossura"] == 1.2


def test_expressoes_diferentes_desenhos_diferentes():
    f = cabeca.validar_ficha(COZINHEIRO)
    assert len({cabeca.svg(f, e, None, False) for e in cabeca.EXPRESSOES}) == len(cabeca.EXPRESSOES)


def test_mesma_ficha_mesmo_svg():
    f = cabeca.validar_ficha(COZINHEIRO)
    assert cabeca.svg(f, "raiva", "a", False) == cabeca.svg(f, "raiva", "a", False)


def test_todo_visema_tem_boca():
    for v in ("A", "E", "O", "M", "X"):
        assert cabeca.boca_do_visema(v) in cabeca.BOCAS
    assert cabeca.boca_do_visema("?") == "fechada"


def test_caixa_do_rosto_cobre_a_cabeca():
    f = cabeca.validar_ficha(RAINHA)
    x, y, w, h = cabeca.caixa_rosto(f)
    assert y < -100 and y + h > -10 and w > 80
