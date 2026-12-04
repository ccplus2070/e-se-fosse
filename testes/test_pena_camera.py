"""Motor pena: câmera por plano."""
from __future__ import annotations

import pytest

from app.servicos.pena import camera

PLANO = {"inicio": 2.0, "fim": 5.0, "enquadramento": "medio", "camera": {"soco_t": 3.0}}


def test_camera_nunca_para():
    for t in (2.1, 2.6, 3.6, 4.4):
        assert camera.estado(PLANO, t, (540, 900))["zoom"] < camera.estado(PLANO, t + 0.5, (540, 900))["zoom"] or t + 0.5 > 5


def test_enquadramentos_tem_zoom_e_desfoque():
    for nome, cfg in camera.ENQUADRAMENTOS.items():
        e = camera.estado({**PLANO, "enquadramento": nome, "camera": {}}, 2.0, (540, 900))
        assert e["zoom"] == pytest.approx(cfg["zoom"]) and e["desfoque_fundo"] == cfg["desfoque"]


def test_soco_aumenta_e_volta():
    sem = {**PLANO, "camera": {}}
    antes = camera.estado(PLANO, 2.95, (540, 900))["zoom"]
    durante = camera.estado(PLANO, 3.1, (540, 900))["zoom"]
    assert durante > antes + 0.05
    assert camera.estado(PLANO, 3.4, (540, 900))["zoom"] == pytest.approx(camera.estado(sem, 3.4, (540, 900))["zoom"])


def test_borrao_so_nas_bordas_do_plano():
    assert camera.estado(PLANO, 3.5, (540, 900))["borrao"] == 0
    assert camera.estado(PLANO, 4.98, (540, 900))["borrao"] > 0.5
    assert camera.estado(PLANO, 2.01, (540, 900))["borrao"] > 0.5


def test_viewbox_nunca_sai_da_cena():
    e = camera.estado({**PLANO, "enquadramento": "close"}, 2.5, (10, 1900))
    vx, vy, vw, vh = camera.enquadrar(e)
    assert vx >= 0 and vy >= 0 and vx + vw <= 1080 + 1e-6 and vy + vh <= 1920 + 1e-6
    assert vw / vh == pytest.approx(1080 / 1920)


def test_aberto_mostra_a_cena_toda():
    e = camera.estado({**PLANO, "enquadramento": "aberto", "camera": {}}, 2.0, (100, 300))
    assert camera.enquadrar(e) == pytest.approx((0, 0, 1080, 1920), abs=1)


def test_close_centra_no_foco():
    e = camera.estado({**PLANO, "enquadramento": "close", "camera": {}}, 2.0, (540, 800))
    vx, vy, vw, vh = camera.enquadrar(e)
    assert vx + vw / 2 == pytest.approx(540, abs=15) and vy + vh / 2 == pytest.approx(800, abs=15)
