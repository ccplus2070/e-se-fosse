"""Motor pena: paleta e traço de pena."""
from __future__ import annotations

import pytest

from app.servicos.pena import paleta, traco


def _lum(cor: str) -> float:
    r, g, b = (int(cor[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def test_paleta_4_a_5():
    assert paleta.validar(["#aa3322", "#ddcc88", "#335577", "#88aa55"])
    assert paleta.validar(["#aa3322", "#ddcc88", "#335577", "#88aa55", "#ffffff"])
    for ruim in (["#aa3322"] * 3, ["#aa3322"] * 6, ["#zz0000"] * 4, ["aa3322"] * 4):
        with pytest.raises(ValueError):
            paleta.validar(ruim)


def test_tons_derivados():
    t = paleta.tons("#cc6644")
    assert _lum(t["sombra"]) < _lum(t["base"]) < _lum(t["luz"])
    assert t["base"] == "#cc6644"


def test_pena_afina_nas_pontas():
    larg = traco._larguras(20, 10.0)
    assert larg[0] < 2.0 and larg[-1] < 2.0
    assert max(larg) == pytest.approx(10.0, rel=0.05)


def test_pena_e_um_path_preenchido():
    s = traco.pena([(0, 0), (50, 20), (100, 0)], 8.0)
    assert s.startswith("<path") and paleta.TINTA in s


def test_nunca_preto_puro():
    s = traco.forma([(0, 0), (10, 0), (10, 10)], "#ffffff") + traco.luz_diagonal([(0, 0), (10, 0), (10, 10)], "#ffffff")
    assert "#000000" not in s.lower() and "black" not in s.lower()


def test_luz_diagonal_tem_dois_tons():
    s = traco.luz_diagonal([(0, 0), (100, 0), (100, 100), (0, 100)], "#cc6644")
    t = paleta.tons("#cc6644")
    assert t["sombra"] in s and t["base"] in s and "clipPath" in s


def test_textura_marcas_curtas_e_deterministica():
    a = traco.textura((0, 0, 200, 200), "risquinhos", "#333333", semente=7)
    assert a == traco.textura((0, 0, 200, 200), "risquinhos", "#333333", semente=7)
    assert a != traco.textura((0, 0, 200, 200), "risquinhos", "#333333", semente=8)
    for tipo in ("risquinhos", "pontos", "fileiras"):
        marcas = traco._comprimentos(traco.textura((0, 0, 200, 200), tipo, "#333333", semente=1))
        assert marcas and all(c <= 12.0 for c in marcas)


def test_padroes():
    for tipo in ("listras", "bolinhas", "xadrez", "flores"):
        pid, defs = traco.padrao(tipo, "#aa3322", "#ddcc88", 1.0)
        assert f'id="{pid}"' in defs and "<pattern" in defs
    with pytest.raises(ValueError):
        traco.padrao("oncinha", "#aa3322", "#ddcc88", 1.0)


def test_raster_tamanho():
    img = traco.raster(traco.svg(traco.forma([(0, 0), (50, 0), (50, 50)], "#cc6644"), 100, 100), 200)
    assert img.size == (200, 200) and img.getbbox()
