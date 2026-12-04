"""Motor pena: cenários em camadas, luz e vida."""
from __future__ import annotations

import numpy as np
import pytest

from app.servicos.pena import cenario, traco

PAL = ["#5b4b8a", "#e0b23a", "#3a7a6a", "#d9c9a3", "#f2e6cc"]


def _img(nome, luz, camada=None):
    c = cenario.camadas(nome, luz, PAL, 1)
    conteudo = c[camada] if camada else "".join(c[k] for k in ("ceu", "fundo", "meio", "frente"))
    return traco.raster(traco.svg(conteudo, 1080, 1920), 270)


def test_toda_receita_tem_4_camadas_e_rasteriza():
    assert len(cenario.CENARIOS) >= 7
    for nome in cenario.CENARIOS:
        for luz in cenario.LUZES:
            c = cenario.camadas(nome, luz, PAL, 1)
            assert set(c) == {"ceu", "fundo", "meio", "frente"}
            assert _img(nome, luz, "ceu").getbbox(), (nome, luz)


def test_camadas_da_frente_sao_transparentes_fora_das_pecas():
    for nome in cenario.CENARIOS:
        a = np.asarray(_img(nome, "dia", "meio"))[..., 3]
        assert (a == 0).mean() > 0.3, nome           # o meio não cobre a tela toda


def test_vida_muda_com_t_e_e_deterministica():
    assert cenario.vida("campo_noite", "noite", 1.0, 3) == cenario.vida("campo_noite", "noite", 1.0, 3)
    assert cenario.vida("campo_noite", "noite", 1.0, 3) != cenario.vida("campo_noite", "noite", 1.4, 3)
    assert cenario.vida("sala_trono", "interior", 2.0, 3)          # poeira no facho


def test_cenario_desconhecido_erro():
    with pytest.raises(ValueError, match="cenário"):
        cenario.camadas("lua_de_marte", "dia", PAL, 1)
    with pytest.raises(ValueError, match="luz"):
        cenario.camadas("quintal", "crepusculo", PAL, 1)


def test_noite_mais_escura_que_dia():
    dia = np.asarray(_img("quintal", "dia").convert("L")).mean()
    noite = np.asarray(_img("quintal", "noite").convert("L")).mean()
    assert noite < dia - 20


def test_mesma_semente_mesmo_cenario():
    assert cenario.camadas("rua_vila", "dia", PAL, 4) == cenario.camadas("rua_vila", "dia", PAL, 4)
