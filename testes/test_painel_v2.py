"""Painel v2: /v2 entrega a mesma interface e a lista de episódios traz a decisão da mesa."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def cliente():
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        yield c


def test_v2_entrega_o_painel(cliente):
    r = cliente.get("/v2")
    assert r.status_code == 200 and '/app.js?v=' in r.text


def test_episodios_trazem_decisao_da_mesa(cliente):
    r = cliente.post("/api/episodios", json={"tema": "E se a escola fosse na lua?", "pilar": "Escola"})
    assert r.status_code == 200, r.text
    eps = cliente.get("/api/episodios").json()
    assert eps and "decisao_ia" in eps[0] and eps[0]["mesa_ao_vivo"] is False
