"""Motor pena: marca dos canais (banner, avatar, capas) desenhada pelo motor."""
from __future__ import annotations

import pytest
from PIL import Image

from app.servicos.pena import marca


def test_letreiro_deterministico_e_torto():
    a = marca.letreiro("CAUSOS", 120, "#d9a43a", "#7a2e3a", "x")
    b = marca.letreiro("CAUSOS", 120, "#d9a43a", "#7a2e3a", "x")
    assert a.tobytes() == b.tobytes() and a.height > 120


def test_titulo_cabe_na_caixa():
    t = marca.titulo(("O QUE VAI", "VIRAR?"), 600, 200, "#f3ead2", "#e2733a", "y")
    assert t.width <= 600 and t.height <= 200


def test_avatar_e_banner_nos_tamanhos_do_youtube():
    assert marca.avatar("criando").size == (marca.AVATAR, marca.AVATAR)
    assert marca.banner("nanquim").size == marca.BANNER
    x, y, w, h = marca.SEGURA
    assert (x * 2 + w, y * 2 + h) == (2560, 1439)        # área segura centrada


def test_capa_vertical_e_layout_invalido():
    q = Image.new("RGB", (540, 960), "#806040")
    assert marca.capa("nanquim", "objeto", q, ("CADÊ", "A COROA?"), alvo=(500, 1100)).size == marca.CAPA
    with pytest.raises(ValueError, match="layout"):
        marca.capa("nanquim", "cartaz", q, ("X",))
    with pytest.raises(ValueError, match="canal"):
        marca.gerar("outro")
