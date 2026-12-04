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


def test_agenda_traz_o_modelo(cliente):
    from app import banco
    with banco.conectar() as con:
        con.execute("INSERT INTO episodio (titulo, tema, status, publicar_em, modelo, criado_em, alterado_em) "
                    "VALUES ('t','t','pronto','2030-01-08T08:00','nanquim','x','x')")
    a = cliente.get("/api/agenda").json()
    assert a["agendados"][0]["modelo"] == "nanquim"


def test_revisao_mostra_so_instrucoes_do_modelo_do_episodio(cliente):
    from app.servicos import revisoes
    ep = cliente.post("/api/episodios", json={"tema": "A galinha do prefeito", "modelo": "nanquim"}).json()
    revisoes._gravar([{"id": "a", "regra": "A", "estado": "ativa", "para": ["roteirista"]},
                      {"id": "b", "regra": "B", "estado": "ativa", "para": ["roteirista"], "modelo": "nanquim"}])
    rv = cliente.get(f"/api/episodios/{ep['id']}/revisao").json()
    assert [r["id"] for r in rv["instrucoes"]] == ["b"]


def test_painel_tem_seletor_de_modelo_e_antes_de_publicar():
    from pathlib import Path
    js = (Path(__file__).resolve().parent.parent / "app" / "estatico" / "app.js").read_text("utf-8")
    assert "seletor-modelo" in js and "api('/modelos')" in js
    assert "antes-de-publicar" in js and "adp-marcar" in js
    assert "`/episodios?modelo=${MODELO}`" in js and "`/melhorias?modelo=${MODELO}`" in js


def test_painel_tem_laboratorio_no_sistema(cliente):
    import re
    from pathlib import Path
    js = (Path(__file__).resolve().parent.parent / "app" / "estatico" / "app.js").read_text("utf-8")
    sistema = re.search(r"const MENU_V2 = \[.*?\['Sistema', \[(.*?)\]\]", js, re.S).group(1)
    assert "['laboratorio', 'Laboratório', 'varinha']" in sistema
    assert "async function telaLaboratorio" in js and "laboratorio: telaLaboratorio" in js
    assert "ACOES['lab-render']" in js and "ACOES['lab-colar']" in js
    assert "'/laboratorio/render'" in js and "<video controls" in js
    assert cliente.get("/").status_code == 200
