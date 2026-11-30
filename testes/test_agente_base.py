"""PR 2: base da API do agente — envelope, versão, eventos, idempotência."""
from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

from app import banco
from app.agente_api import idempotente
from app.erros import ErroEstudio
from app.servicos import eventos


@pytest.fixture
def cliente():
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        yield c


def _envelope_ok(dados: dict) -> None:
    assert dados["ok"] is False
    for campo in ("codigo", "mensagem", "como_resolver"):
        assert campo in dados["erro"]
    assert dados["detail"] == dados["erro"]["mensagem"]


# --------------------------------------------------------------- envelope
def test_rota_inexistente_do_agente_vem_no_envelope(cliente):
    r = cliente.get("/api/agente/nao-existe")
    assert r.status_code == 404
    _envelope_ok(r.json())


def test_entrada_invalida_vira_400_no_envelope(cliente):
    r = cliente.get("/api/agente/eventos?desde=-5")
    assert r.status_code == 400
    _envelope_ok(r.json())
    assert r.json()["erro"]["codigo"] == "ENTRADA_INVALIDA"


def test_tela_antiga_continua_com_detail(cliente):
    r = cliente.get("/api/episodios/99999/direcao")
    assert r.status_code == 404 and "detail" in r.json()


# --------------------------------------------------------------- versão
def test_versao(cliente):
    v = cliente.get("/api/agente/versao").json()
    assert v["ok"] and v["api_agente"] == "1" and v["esquema_banco"] == banco.ESQUEMA_VERSAO
    assert len(v["openapi_sha256"]) == 64


# --------------------------------------------------------------- eventos
def test_eventos_ids_crescentes_e_filtro(cliente):
    a = eventos.publicar("trabalho.na_fila", "um")
    b = eventos.publicar("publicacao.pedida", "dois")
    c = eventos.publicar("trabalho.pronto", "três")
    assert a < b < c
    tudo = cliente.get(f"/api/agente/eventos?desde={a - 1}").json()
    assert [e["id"] for e in tudo["eventos"]][-3:] == [a, b, c]
    so = cliente.get(f"/api/agente/eventos?desde={a - 1}&tipos=trabalho.*").json()
    assert {e["tipo"] for e in so["eventos"]} == {"trabalho.na_fila", "trabalho.pronto"}
    depois = cliente.get(f"/api/agente/eventos?desde={b}").json()
    assert [e["id"] for e in depois["eventos"]] == [c]


def test_eventos_reiniciado_quando_desde_passa_do_ultimo(cliente):
    eventos.publicar("x.y", "a")
    r = cliente.get("/api/agente/eventos?desde=999999").json()
    assert r["reiniciado"] is True and r["eventos"]


def test_servidor_ligou_vira_evento(cliente):
    tipos = [e["tipo"] for e in cliente.get("/api/agente/eventos").json()["eventos"]]
    assert "servidor.ligou" in tipos


def test_limpeza_de_30_dias():
    banco.iniciar()
    with banco.conectar() as con:
        con.execute("INSERT INTO evento (em, tipo) VALUES ('2020-01-01T00:00:00-03:00', 'velho')")
    eventos.publicar("novo", "x")
    assert eventos.limpar() >= 1
    with banco.conectar() as con:
        assert not con.execute("SELECT 1 FROM evento WHERE tipo='velho'").fetchall()


def test_criar_episodio_gera_evento(cliente):
    ep = cliente.post("/api/episodios", json={"tema": "E se o teste passasse?"}).json()
    ev = cliente.get("/api/agente/eventos?tipos=episodio.*").json()["eventos"]
    assert any(e["episodio_id"] == ep["id"] for e in ev)


# --------------------------------------------------------------- idempotência
def test_idempotencia_mesma_chave_roda_uma_vez():
    banco.iniciar()
    chamadas = []

    async def fazer():
        chamadas.append(1)
        return 202, {"ok": True, "n": len(chamadas)}

    r1 = asyncio.run(idempotente("chave-1", "rota-x", {"a": 1}, fazer))
    r2 = asyncio.run(idempotente("chave-1", "rota-x", {"a": 1}, fazer))
    assert len(chamadas) == 1
    assert r1.body == r2.body and r2.status_code == 202
    assert r2.headers.get("Idempotent-Replay") == "true"


def test_idempotencia_corpo_diferente_da_409():
    banco.iniciar()

    async def fazer():
        return 200, {"ok": True}

    asyncio.run(idempotente("chave-2", "rota-x", {"a": 1}, fazer))
    with pytest.raises(ErroEstudio) as erro:
        asyncio.run(idempotente("chave-2", "rota-x", {"a": 2}, fazer))
    assert erro.value.status == 409 and erro.value.codigo == "IDEMPOTENCIA_CONFLITO"


def test_idempotencia_sem_chave_sempre_roda():
    banco.iniciar()
    chamadas = []

    async def fazer():
        chamadas.append(1)
        return 200, {"ok": True}

    asyncio.run(idempotente(None, "rota-x", {}, fazer))
    asyncio.run(idempotente(None, "rota-x", {}, fazer))
    assert len(chamadas) == 2
