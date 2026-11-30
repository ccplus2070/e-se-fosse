"""Animação "em duas" e ação secundária em movimentos.pose.

O que dá o ar de desenho de TV: a pose fica segurada no desenho atual (15 por
segundo) e o antebraço/cabeça chegam depois do braço/tronco, em vez de tudo
parar no mesmo quadro.
"""
from __future__ import annotations

import pytest

from app.servicos.vetor import movimentos


def test_pose_segura_o_desenho_atual():
    # dois quadros do vídeo (1/30 s) mostram a MESMA pose
    assert movimentos.pose("pular", 0.0) == movimentos.pose("pular", 0.05)


def test_pose_troca_no_desenho_seguinte():
    assert movimentos.pose("pular", 0.07) != movimentos.pose("pular", 0.05)


def test_um_segundo_tem_quinze_desenhos():
    poses = {repr(movimentos.pose("pular", i / 60)) for i in range(60)}

    assert len(poses) == movimentos.DESENHOS_POR_SEGUNDO


def test_ultimo_desenho_do_gesto_e_a_pose_final():
    for nome, mov in movimentos.MOVIMENTOS.items():
        if mov.get("loop"):
            continue
        fim = movimentos.pose(nome, mov["duracao"])
        assert fim == movimentos.pose(nome, 1000), nome
        # ação secundária some no fim: o personagem não congela com o braço torto
        assert set(fim) == set(mov["trilhas"]), nome


def test_antebraco_atrasa_o_braco_no_pulo():
    pose = movimentos.pose("pular", 0.25)

    assert pose["braco_e_sup"]["r"] > 100          # o braço subiu
    assert pose["braco_e_inf"]["r"] < -10          # o antebraço ficou para trás
    assert pose["braco_d_inf"]["r"] > 10


def test_acao_secundaria_aparece_mesmo_sem_trilha():
    assert "braco_d_inf" not in movimentos.MOVIMENTOS["mexer"]["trilhas"]

    assert movimentos.pose("mexer", 0.602)["braco_d_inf"]["r"] != 0


def test_quem_esta_parado_nao_ganha_tremida():
    for t in (0.0, 0.8, 1.6, 2.4):
        pose = movimentos.pose("parado", t)
        assert pose["braco_e_inf"]["r"] == pytest.approx(-4, abs=0.5)
        assert pose["braco_d_inf"]["r"] == pytest.approx(4, abs=0.5)


def test_catalogo_diz_ao_painel_qual_e_o_ritmo():
    anim = movimentos.catalogo()["animacao"]

    assert anim["desenhos_por_segundo"] == movimentos.DESENHOS_POR_SEGUNDO
    assert anim["atraso_secundario"] == movimentos.ATRASO_SECUNDARIO
    assert "braco_e_inf" in anim["seguidores"]
