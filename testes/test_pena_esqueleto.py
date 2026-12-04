"""Motor pena: esqueleto, poses com mola, respiração e andar."""
from __future__ import annotations

import pytest

from app.servicos.pena import esqueleto

PROP = {"tronco": 100, "braco": 60, "antebraco": 55, "mao": 15, "perna": 80, "canela": 75,
        "ombro": 30, "quadril": 20}


def test_catalogo_de_poses_completo():
    for nome in ("parado", "fala", "aponta", "segura", "ergue", "bracos_cruzados", "maos_na_cintura", "bate_pe",
                 "conta_dedos", "comemora", "susto", "encolhe", "ri", "bravo", "anda_1", "anda_2"):
        p = esqueleto.POSES[nome]
        assert set(esqueleto.OSSOS) <= set(p) and "quadril_y" in p


def test_mola_passa_do_alvo_e_volta():
    atos = [{"t": 0, "pose": "parado"}, {"t": 1.0, "pose": "ergue"}]
    alvo = esqueleto.POSES["ergue"]["braco_d"]
    ini = esqueleto.POSES["parado"]["braco_d"]
    meio = [esqueleto.pose_no_tempo(atos, 1.0 + k * 0.01)["braco_d"] for k in range(29)]
    sinal = 1 if alvo > ini else -1
    assert max(sinal * (v - alvo) for v in meio) > 0
    assert esqueleto.pose_no_tempo(atos, 1.0 + esqueleto.MOLA_S)["braco_d"] == pytest.approx(alvo)


def test_antes_do_primeiro_ato_vale_o_primeiro():
    atos = [{"t": 0.5, "pose": "aponta"}]
    assert esqueleto.pose_no_tempo(atos, 0.0) == esqueleto.POSES["aponta"]


def test_ato_sem_pose_nao_mexe_no_corpo():
    atos = [{"t": 0, "pose": "aponta"}, {"t": 0.5, "expressao": "raiva"}]
    assert esqueleto.pose_no_tempo(atos, 1.0) == esqueleto.POSES["aponta"]


def test_plano_curto_chega_ao_alvo():
    atos = [{"t": 0, "pose": "parado"}, {"t": 0.3, "pose": "aponta"}]
    assert esqueleto.pose_no_tempo(atos, 0.6)["braco_d"] == pytest.approx(esqueleto.POSES["aponta"]["braco_d"])


def test_atos_colados_partem_de_onde_o_corpo_esta():
    atos = [{"t": 0, "pose": "parado"}, {"t": 1.0, "pose": "ergue"}, {"t": 1.05, "pose": "aponta"}]
    antes = esqueleto.pose_no_tempo(atos, 1.05 - 1e-6)["braco_d"]
    depois = esqueleto.pose_no_tempo(atos, 1.05)["braco_d"]
    assert depois == pytest.approx(antes, abs=0.5)        # sem pulo


def test_respira_pequeno_e_deterministico():
    p = esqueleto.POSES["parado"]
    a, b = esqueleto.respirar(p, 1.3, 5), esqueleto.respirar(p, 1.3, 5)
    assert a == b and abs(a["tronco"] - p["tronco"]) <= 1.2
    assert esqueleto.respirar(p, 1.3, 5) != esqueleto.respirar(p, 2.1, 5)


def test_andar_alterna_pernas_e_desce_no_contato():
    p0, p1 = esqueleto.andar(0.0), esqueleto.andar(0.5)
    assert p0["canela_d"] < p0["canela_e"] and p1["canela_e"] < p1["canela_d"]
    assert esqueleto.andar(0.0)["quadril_y"] > esqueleto.andar(0.25)["quadril_y"]


def test_lados_espelhados_de_frente():
    j = esqueleto.juntas(esqueleto.POSES["comemora"], PROP)
    assert j["mao_d"][0] > 0 > j["mao_e"][0]              # os dois braços abrem para fora
    j = esqueleto.juntas(esqueleto.POSES["bracos_cruzados"], PROP)
    assert j["pulso_d"][0] < j["cotovelo_d"][0] and j["pulso_e"][0] > j["cotovelo_e"][0]


def test_mao_segue_o_braco():
    m1 = esqueleto.mao(esqueleto.POSES["parado"], PROP, "d")
    m2 = esqueleto.mao(esqueleto.POSES["ergue"], PROP, "d")
    assert m2[1] < m1[1] - 50


def test_juntas_comprimentos():
    j = esqueleto.juntas(esqueleto.POSES["parado"], PROP)
    for nome in ("pescoco", "ombro_d", "cotovelo_d", "pulso_d", "mao_d", "joelho_e", "tornozelo_e"):
        assert nome in j
    ox, oy, _ = j["ombro_d"]
    cx, cy, _ = j["cotovelo_d"]
    assert ((cx - ox) ** 2 + (cy - oy) ** 2) ** 0.5 == pytest.approx(PROP["braco"])
