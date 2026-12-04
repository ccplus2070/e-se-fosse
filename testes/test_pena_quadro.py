"""Motor pena: legenda a 80% e o quadro final."""
from __future__ import annotations

import copy

import pytest

from app.servicos.pena import cena, legenda, quadro
from testes.test_pena_cena import CENA, MARCAS


def _cena_r():
    c = copy.deepcopy(CENA)
    c["planos"][0]["camera"] = {"soco": "@ouro"}
    return cena.resolver(c, MARCAS, [2.2])


def test_legenda_a_80_sem_rosto():
    y = legenda.posicao(1920, 100, [])
    assert y + 50 == pytest.approx(0.80 * 1920, abs=2)


def test_legenda_sobe_quando_rosto_no_caminho():
    y = legenda.posicao(1920, 100, [(400, 1480, 300, 200)])
    assert y + 100 <= 1480


def test_legenda_nunca_acima_de_55():
    y = legenda.posicao(1920, 100, [(0, 700, 1080, 1200)])
    assert y >= 0.55 * 1920 - 1


def test_legenda_nunca_desce_de_80():
    y = legenda.posicao(1920, 100, [(0, 0, 1080, 300)])
    assert y + 50 <= 0.80 * 1920 + 1


def test_grupos_de_ate_3_palavras():
    pal = [(0.0, 0.2, "Que"), (0.25, 0.5, "ovo"), (0.5, 0.6, "é"), (0.6, 0.9, "esse?"), (1.0, 1.2, "Um"),
           (1.25, 1.5, "ovo"), (1.55, 1.7, "de"), (1.75, 2.1, "ouro!")]
    g = legenda.grupos(pal)
    assert all(1 <= len(txt.split()) <= 3 for *_, txt in g)
    assert g[0][2] == "Que ovo é" and g[1][2] == "esse?"           # a pontuação fecha o grupo
    assert " ".join(txt for *_, txt in g) == "Que ovo é esse? Um ovo de ouro!"
    assert all(a[1] <= b[0] + 1e-9 for a, b in zip(g, g[1:]))


def test_legenda_no_tempo():
    r = _cena_r()
    p = r["planos"][0]
    assert quadro.legenda_no_tempo(r, p["fala_inicio"] + 0.3) == "Que ovo é"
    assert quadro.legenda_no_tempo(r, 0.0) is None


def test_quadro_deterministico_e_tamanho():
    r = _cena_r()
    a = quadro.quadro(r, 1.23, 360)
    b = quadro.quadro(r, 1.23, 360)
    assert a.size == (360, 640) and a.tobytes() == b.tobytes()


def test_boca_mexe_so_de_quem_fala():
    r = _cena_r()
    p = r["planos"][0]
    t = p["fala_inicio"] + 0.3                                         # dentro de "ovo"
    rainha = quadro.ator_no_tempo(r, p, p["atores"][0], t)
    cozinheiro = quadro.ator_no_tempo(r, p, p["atores"][1], t)
    assert rainha["boca"] is not None and cozinheiro["boca"] is None
    assert cozinheiro["olhar"][0] < 0                                  # olha para quem fala (à esquerda)


def test_objeto_entra_na_mao_na_palavra():
    r = _cena_r()
    p = r["planos"][0]
    coz = p["atores"][1]
    assert quadro.ator_no_tempo(r, p, coz, p["fala_inicio"] + 0.1)["objeto"] is None
    assert quadro.ator_no_tempo(r, p, coz, p["fala_inicio"] + 0.4)["objeto"] == "ovo"


def test_info_traz_rostos_em_pixels():
    r = _cena_r()
    *_, info = quadro.svg_do_quadro(r, 1.0, 1080)
    assert len(info["rostos"]) == 2
    for x, y, w, h in info["rostos"]:
        assert 0 < w < 1080 and 0 < h < 1920
