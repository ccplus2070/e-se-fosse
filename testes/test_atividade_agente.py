"""Atividade do agente: o que o Grok faz na API fica registrado e aparece em Integração."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.servicos import atividade_agente, integracao


@pytest.fixture
def cliente():
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        yield c


def test_chamadas_do_agente_ficam_registradas(cliente):
    antes = atividade_agente.resumo(1)["total"]
    cab = {"X-Estudio-Agente": "grok", "X-Estudio-Tarefa": "relat%C3%B3rio%20do%20gerente"}
    assert cliente.get("/api/agente/pilares", headers=cab).status_code == 200
    cliente.get("/api/agente/episodios/999", headers=cab)               # 404, conta como erro
    cliente.delete("/api/agente/episodios/1", headers=cab)              # a segurança nega: conta como negada
    cliente.get("/api/pilares")                                          # o painel não entra no registro
    r = atividade_agente.resumo(1)
    assert r["total"] - antes == 3 and r["negadas"] >= 1 and r["erros"] >= 1
    assert "grok" in r["agentes"]
    ult = r["ultimas"][0]
    assert ult["metodo"] == "DELETE" and ult["status"] == 403 and ult["tarefa"] == "relatório do gerente"
    rotas = {x["rota"] for x in r["rotas"]}
    assert "/api/agente/episodios/{id}" in rotas and not any("{eid}" in x for x in rotas)
    assert any(t["tarefa"] == "relatório do gerente" and t["chamadas"] >= 3 for t in r["tarefas"])
    assert cliente.get("/api/integracao/atividade?horas=24").json()["total"] >= 3


def test_rota_generica_e_origem():
    assert atividade_agente.rota_generica("/api/agente/episodios/12/laudo") == "/api/agente/episodios/{id}/laudo"
    assert atividade_agente.origem_do("estudio.ps1") == "estudio.ps1"
    assert atividade_agente.origem_do("python-requests/2.31") == "python"
    assert atividade_agente.origem_do("") == "desconhecida"


def test_prompt_e_novidades_no_painel(cliente):
    d = cliente.get("/api/integracao").json()
    assert "X-Estudio-Tarefa" in d["prompt"] and "NUNCA" in d["prompt"]
    assert d["novidades"] and d["novidades"][0]["data"] and d["novidades"][0]["itens"]
    assert {"prompt", "novidades"} <= {doc["nome"] for doc in d["documentos"]}
    pagina = cliente.get("/grok/doc/prompt").text
    assert "<pre><code>" in pagina and "ESTUDIO_TAREFA" in pagina
    assert "/grok/doc/novidades" in cliente.get("/grok").text
    assert integracao.novidades(1)[0]["titulo"]


def test_console_ao_vivo_e_historico(cliente):
    cab = {"X-Estudio-Agente": "grok", "X-Estudio-Tarefa": "console"}
    base = cliente.get("/api/integracao/console?limite=1").json()["ultimo_id"]
    for _ in range(5):
        cliente.get("/api/agente/pilares", headers=cab)
    cliente.delete("/api/agente/episodios/3", headers=cab)
    novas = cliente.get(f"/api/integracao/console?desde={base}").json()
    ids = [l["id"] for l in novas["linhas"]]
    assert len(ids) == 6 and ids == sorted(ids) and novas["ultimo_id"] == ids[-1]
    assert cliente.get(f"/api/integracao/console?desde={ids[-1]}").json()["linhas"] == []      # nada novo
    antigas = cliente.get(f"/api/integracao/console?antes={ids[-1]}&limite=3").json()
    assert [l["id"] for l in antigas["linhas"]] == ids[-4:-1] and antigas["tem_mais_antigas"]
    so = cliente.get(f"/api/integracao/console?desde={base}&so_problemas=true").json()["linhas"]
    assert [l["status"] for l in so] == [403]
    busca = cliente.get(f"/api/integracao/console?desde={base}&busca=episodios").json()["linhas"]
    assert len(busca) == 1


def test_tela_do_julio_no_navegador_nao_entra_no_console(cliente):
    antes = atividade_agente.resumo(1)["total"]
    nav = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0) Edge"}
    cliente.get("/api/pilares", headers={**nav, "X-Estudio-Token": "qualquer"})
    assert atividade_agente.resumo(1)["total"] == antes
    cliente.get("/api/agente/pilares", headers=nav)                     # /api/agente sempre conta
    assert atividade_agente.resumo(1)["total"] == antes + 1
