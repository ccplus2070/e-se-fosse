"""Hold + snap: nos gestos de impacto a pose fica parada e a virada resolve num quadro.

É o que separa animação desenhada de interpolação contínua: em vez de todo osso
deslizar a 15 desenhos por segundo, a pose segura dois desenhos e muda de uma vez.
Os movimentos contínuos (respirar, andar, correr, dançar) e os de loop ficam de
fora: neles a suavidade é a graça, e o loop não pode dar solavanco na emenda.
"""
from __future__ import annotations

import pytest

from app.servicos.vetor import movimentos

HOLD = 2 / movimentos.DESENHOS_POR_SEGUNDO        # 0,133 s: dois desenhos parados


def test_gesto_de_impacto_segura_a_pose_e_vira_de_uma_vez():
    dentro = (0.147, 0.147 + HOLD * 0.7)

    assert movimentos.pose("apontar", dentro[0]) == movimentos.pose("apontar", dentro[1])

    antes = movimentos.pose("apontar", 0.10)                # hold anterior
    depois = movimentos.pose("apontar", 0.10 + HOLD)        # hold seguinte
    assert antes != depois                                   # a virada aconteceu


def test_o_hold_nao_suja_a_ultima_pose_do_gesto():
    """Sem loop, o fim do movimento é a pose final inteira, não o começo de um hold."""
    fim = movimentos.MOVIMENTOS["apontar"]["duracao"]

    assert movimentos.pose("apontar", fim) == movimentos.pose("apontar", fim + 2.0)


def test_movimento_continuo_continua_em_quinze_por_segundo():
    for nome in ("parado", "andar", "correr", "dancar", "fala"):
        assert "segura" not in movimentos.MOVIMENTOS[nome], nome


def test_quem_segura_esta_no_catalogo_do_painel():
    """O app.js lê `segura` do catálogo: se o vídeo segurar e o painel não, a prévia mente."""
    catalogo = movimentos.catalogo()["movimentos"]

    for nome in movimentos.SEGURADOS:
        assert catalogo[nome]["segura"] == 2, nome
    assert "segurados" in movimentos.catalogo()["animacao"]


def test_smear_nao_aparece_em_pose_parada():
    assert movimentos.smear("parado", 0.5) == pytest.approx(0.0)


def test_gesto_rapido_ganha_arrasto_e_fica_dentro_do_limite():
    valores = [movimentos.smear("pular", i / 30) for i in range(1, 30)]

    assert max(valores) > 0
    assert max(valores) <= movimentos.SMEAR_MAXIMO + 1e-9


def test_quadro_rapido_do_video_leva_o_arrasto_do_anterior(tmp_path, monkeypatch):
    """O arrasto é o desenho anterior atrás, transparente — só nos quadros rápidos."""
    from app import config
    from app.servicos import produtor
    from testes.test_olhos_arte import _boneco_falso

    monkeypatch.setattr(config, "DADOS", tmp_path)
    slug = produtor.apelido("Léo")
    _boneco_falso(tmp_path, slug)
    from app.servicos.vetor import boneco_arte, render
    boneco_arte._cache.pop(slug, None)

    rapido = next(i / 30 for i in range(1, 40) if movimentos.smear("pular", i / 30) > 0)

    limpo = render.imagem(slug, "pular", rapido, altura=200, _sem_smear=True)
    com = render.imagem(slug, "pular", rapido, altura=200)

    assert com.size == limpo.size
    assert com.tobytes() != limpo.tobytes()
