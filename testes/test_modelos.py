"""Modelos de vídeo: registro, episódio com modelo e filtro da lista."""
from __future__ import annotations

import pytest

from app import banco
from app.erros import ErroEstudio
from app.servicos import episodios, modelos


def _cliente():
    from fastapi.testclient import TestClient

    from app.main import app
    return TestClient(app, base_url="http://127.0.0.1:8810")


def test_episodio_antigo_e_do_e_se_fosse():
    banco.iniciar()
    with banco.conectar() as con:
        con.execute("INSERT INTO episodio (titulo, tema, criado_em, alterado_em) VALUES ('a','a','x','x')")
        linha = con.execute("SELECT modelo FROM episodio").fetchone()
    assert linha["modelo"] == "e-se-fosse"


def test_criar_com_modelo():
    banco.iniciar()
    ep, _ = episodios.criar("E se a galinha comesse ouro?", modelo="nanquim")
    assert ep["modelo"] == "nanquim"
    ep2, _ = episodios.criar("E se chovesse pipoca?")
    assert ep2["modelo"] == "e-se-fosse"


def test_criar_com_modelo_desconhecido_recusa():
    banco.iniciar()
    with pytest.raises(ErroEstudio) as e:
        episodios.criar("tema", modelo="nada")
    assert e.value.status == 400


def test_lista_filtra_por_modelo():
    banco.iniciar()
    episodios.criar("E se chovesse pipoca?")
    episodios.criar("A galinha do prefeito", modelo="nanquim")
    c = _cliente()
    todos = c.get("/api/episodios").json()
    so = c.get("/api/episodios?modelo=nanquim").json()
    assert {e["modelo"] for e in todos} == {"e-se-fosse", "nanquim"}
    assert [e["modelo"] for e in so] == ["nanquim"]


def test_modelo_desconhecido_400():
    banco.iniciar()
    r = _cliente().get("/api/episodios?modelo=xyz")
    assert r.status_code == 400


def test_criar_pela_rota_com_modelo():
    banco.iniciar()
    r = _cliente().post("/api/episodios", json={"tema": "O que estamos criando hoje?", "modelo": "criando"})
    assert r.status_code == 200 and r.json()["modelo"] == "criando"


def test_api_modelos():
    banco.iniciar()
    lista = _cliente().get("/api/modelos").json()
    por_id = {m["id"]: m for m in lista}
    assert list(por_id) == ["e-se-fosse", "nanquim", "criando"]
    assert por_id["e-se-fosse"]["estado"] == "pronto"
    assert por_id["nanquim"]["estado"] == "em construção" and por_id["nanquim"]["chega_na_parte"] == 3
    assert por_id["criando"]["chega_na_parte"] == 4
    assert all("na_fila" in m and m["menu_estudio"] for m in lista)


def test_validar():
    assert modelos.validar(None) == "e-se-fosse"
    assert modelos.validar("") == "e-se-fosse"
    assert modelos.validar("nanquim") == "nanquim"
    with pytest.raises(ValueError):
        modelos.validar("xyz")


def test_gancho_em_construcao_409():
    with pytest.raises(ErroEstudio) as e:
        modelos.gancho("nanquim", "produzir")()
    assert e.value.status == 409 and e.value.codigo == "MODELO_EM_CONSTRUCAO"


def test_gancho_e_se_fosse_aponta_para_o_atual():
    from app.servicos import producao
    assert modelos.gancho("e-se-fosse", "produzir") is producao.produzir_episodio
    assert modelos.gancho("e-se-fosse", "escrever_roteiro") is episodios.escrever_roteiro


def test_produzir_episodio_de_modelo_em_construcao_409():
    banco.iniciar()
    ep, _ = episodios.criar("A galinha do prefeito", modelo="nanquim")
    r = _cliente().post(f"/api/episodios/{ep['id']}/produzir", json={"rascunho": False})
    assert r.status_code == 409 and r.json()["erro"]["codigo"] == "MODELO_EM_CONSTRUCAO"
