"""Motor pena: Laboratório no servidor (exemplos, pedido na fila e rotas)."""
from __future__ import annotations

import json

import pytest

from app.erros import ErroEstudio
from app.servicos import fila as fila_mod
from app.servicos.fila import fila
from app.servicos.pena import cena, conferir, laboratorio, sonoplastia


def _cliente():
    from fastapi.testclient import TestClient

    from app.main import app
    return TestClient(app, base_url="http://127.0.0.1:8810")


@pytest.fixture(autouse=True)
def sem_rodar(monkeypatch):
    """A fila guarda o pedido mas não roda o render (sem voz, sem ffmpeg)."""
    guardados = []
    monkeypatch.setattr(fila, "enfileirar", lambda t, tarefa: guardados.append((t, tarefa)))
    return guardados


def _resolvida(c):
    durs = [max(1.0, len(p["fala"]["texto"].split()) / 3.0) for p in c["planos"]]
    return cena.resolver(c, [None] * len(durs), durs)


def test_exemplos_validos():
    ex = laboratorio.exemplos()
    assert {e["id"] for e in ex} == {"comedia_coroa", "criando_aguia"}
    for e in ex:
        cena.validar(laboratorio.ler_exemplo(e["id"]))
        assert e["planos"] > 3 and 15 <= e["segundos_estimados"] <= 35


def test_exemplos_sem_avisos():
    for e in laboratorio.exemplos():
        assert conferir.avisos(_resolvida(laboratorio.ler_exemplo(e["id"]))) == []


def test_comedia_tem_risada_e_resmungo():
    sons = {e["som"] for e in sonoplastia.eventos(_resolvida(laboratorio.ler_exemplo("comedia_coroa")))}
    assert {"risada", "resmungo"} <= sons


def test_pedir_valida_antes_da_fila(sem_rodar):
    with pytest.raises(ErroEstudio) as e:
        laboratorio.pedir({"paleta": ["#zz"], "planos": []}, None, "ficha")
    assert e.value.status == 400 and e.value.detalhes["erros"]
    assert sem_rodar == [] and not fila._trabalhos


def test_mesmo_pedido_nao_duplica(sem_rodar):
    a = laboratorio.pedir(None, "criando_aguia", "folha")
    b = laboratorio.pedir(None, "criando_aguia", "folha")
    c = laboratorio.pedir(None, "criando_aguia", "teste")
    assert a.id == b.id != c.id and len(sem_rodar) == 2
    assert a.tipo == "laboratorio" and "laboratorio" in fila_mod.TIPOS_PESADOS


def test_cena_e_exemplo_juntos_400():
    c = laboratorio.ler_exemplo("criando_aguia")
    for cena_, ex in ((c, "criando_aguia"), (None, None)):
        with pytest.raises(ErroEstudio) as e:
            laboratorio.pedir(cena_, ex, "ficha")
        assert e.value.status == 400


def test_resultado_inexistente_404():
    with pytest.raises(ErroEstudio) as e:
        laboratorio.resultado("abc123abc123")
    assert e.value.status == 404


def test_rotas(sem_rodar):
    cli = _cliente()
    r = cli.get("/api/laboratorio/exemplos")
    assert r.status_code == 200 and len(r.json()["exemplos"]) == 2
    r = cli.post("/api/laboratorio/render", json={"exemplo": "comedia_coroa", "etapa": "ficha"})
    assert r.status_code == 200
    lid = r.json()["lid"]
    assert r.json()["trabalho"]["tipo"] == "laboratorio"
    assert cli.post("/api/laboratorio/render", json={"exemplo": "comedia_coroa", "etapa": "final"}).status_code == 400
    assert cli.get(f"/api/laboratorio/{lid}").status_code == 200
    pasta = laboratorio.pasta(lid)
    (pasta / "ficha.png").write_bytes(b"\x89PNG")
    (pasta / "segredo.txt").write_text("x")
    assert cli.get(f"/api/laboratorio/{lid}/arquivo/ficha.png").status_code == 200
    assert cli.get(f"/api/laboratorio/{lid}/arquivo/segredo.txt").status_code == 404
    assert cli.get("/api/laboratorio/..%2F..%2Fconfig/arquivo/ficha.png").status_code in (400, 404)


def test_tarefa_grava_resultado(sem_rodar, monkeypatch):
    import asyncio

    async def rodar(c, pasta, etapa, progresso=None, processos=None):
        (pasta / "folha.png").write_bytes(b"x")
        return {"arquivos": {"folha": str(pasta / "folha.png")}, "avisos": [{"codigo": "X", "plano": 1, "texto": "t"}]}

    monkeypatch.setattr(laboratorio.render, "rodar", rodar)
    t = laboratorio.pedir(None, "criando_aguia", "folha")
    asyncio.run(sem_rodar[0][1](t))
    res = laboratorio.resultado(t.parametros["lid"])
    assert res["arquivos"] == {"folha": "folha.png"} and res["avisos"][0]["codigo"] == "X"


def test_rota_render_poe_na_fila_de_verdade(monkeypatch):
    """Sem trocar a fila: a rota precisa rodar no loop do servidor, senão a fila não consegue começar o trabalho."""
    from app.servicos.fila import Fila

    monkeypatch.setattr(fila, "enfileirar", Fila.enfileirar.__get__(fila))     # a de verdade, não a do fixture

    async def rodar(c, pasta, etapa, progresso=None, processos=None):
        return {"arquivos": {}, "avisos": []}

    monkeypatch.setattr(laboratorio.render, "rodar", rodar)
    with _cliente() as cli:
        r = cli.post("/api/laboratorio/render", json={"exemplo": "criando_aguia", "etapa": "ficha"})
    assert r.status_code == 200, r.text
