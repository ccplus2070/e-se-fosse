"""PR 3: fila persistente, trabalhos (cancelar/repetir), resumo e diagnóstico em cache."""
from __future__ import annotations

import asyncio
import json
import time

import pytest
from fastapi.testclient import TestClient

from app import banco
from app.servicos import fila as fila_mod, gastos


@pytest.fixture
def produzir_falso(monkeypatch):
    """Produção falsa: não desenha, não fala, não gasta. Demora um pouco."""
    async def falso(t, eid, rascunho=True, longo=False, estilo="2d"):
        fila_mod.fila.comecar(t, "tema", "falso")
        await asyncio.sleep(0.4)
        fila_mod.fila.terminar(t, "tema")
        return {"pasta": f"ep{eid:03d}-falso"}
    from app.servicos import producao, trabalhos

    async def licencas_ok(eid):                  # a conferência de licença não é o que se testa aqui
        return None
    monkeypatch.setattr(producao, "produzir_episodio", falso)
    monkeypatch.setattr(trabalhos, "conferir_licencas", licencas_ok)


@pytest.fixture
def cliente():
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        yield c


def _episodio(cliente, tema="E se o teste rodasse?") -> int:
    return cliente.post("/api/episodios", json={"tema": tema}).json()["id"]


# --------------------------------------------------------------- persistência
def test_trabalho_fica_gravado_no_banco(cliente, produzir_falso):
    eid = _episodio(cliente)
    t = cliente.post(f"/api/episodios/{eid}/produzir", json={"rascunho": True}).json()
    with banco.conectar() as con:
        linha = dict(con.execute("SELECT * FROM trabalho WHERE id = ?", (t["id"],)).fetchone())
    assert linha["tipo"] == "producao"
    assert json.loads(linha["parametros_json"]) == {"episodio_id": eid, "rascunho": False, "longo": False, "estilo": "2d"}


def test_reiniciar_vira_interrompido_com_evento(cliente):
    banco.iniciar()
    with banco.conectar() as con:
        cur = con.execute(
            "INSERT INTO trabalho (episodio_id, tipo, estado, criado_em, alterado_em, titulo, "
            "parametros_json) VALUES (1, 'producao', 'rodando', 'x', 'x', 'Preso', ?)",
            (json.dumps({"episodio_id": 1, "rascunho": True, "longo": False}),))
        tid = cur.lastrowid
    # a trava que o processo anterior deixou (no Docker: pid 1 dos dois lados)
    from app import config
    from app.servicos import trava
    alvo = config.DADOS / ".trabalho-pesado.lock"
    alvo.write_text(json.dumps({"pid": trava._meu_pid(), "descricao": "Preso",
                                "desde": "2026-12-01 02:28:59", "boot_id": "bootvelho"}), "utf-8")
    nova = fila_mod.Fila()            # como se o servidor tivesse acabado de ligar
    assert tid in nova.recuperar()
    with banco.conectar() as con:
        assert con.execute("SELECT estado FROM trabalho WHERE id=?", (tid,)).fetchone()[0] == "interrompido"
    ev = cliente.get("/api/agente/eventos?tipos=trabalho.interrompido").json()["eventos"]
    assert any(e["trabalho_id"] == tid for e in ev)
    assert not alvo.exists()          # a trava não sobrevive ao recuperar
    ev = cliente.get("/api/agente/eventos?tipos=trava.liberada").json()["eventos"]
    assert ev and ev[-1]["dados"]["boot_id_antigo"] == "bootvelho"


def test_repetir_usa_os_mesmos_parametros(cliente, produzir_falso):
    eid = _episodio(cliente)
    t = fila_mod.fila.novo("Velho", episodio_id=eid, tipo="producao",
                           parametros={"episodio_id": eid, "rascunho": False, "longo": True})
    t.estado = "falhou"
    r = cliente.post(f"/api/agente/trabalhos/{t.id}/repetir", headers={"Idempotency-Key": "rep-1"})
    assert r.status_code == 202
    novo = r.json()["trabalho"]
    assert novo["parametros"] == {"episodio_id": eid, "rascunho": False, "longo": True, "estilo": "2d"}
    # mesma chave: não cria outro
    r2 = cliente.post(f"/api/agente/trabalhos/{t.id}/repetir", headers={"Idempotency-Key": "rep-1"})
    assert r2.json()["trabalho"]["id"] == novo["id"]


def test_repetir_trabalho_pronto_da_409(cliente):
    t = fila_mod.fila.novo("Pronto", tipo="producao", parametros={"episodio_id": 1})
    t.estado = "pronto"
    r = cliente.post(f"/api/agente/trabalhos/{t.id}/repetir")
    assert r.status_code == 409 and r.json()["erro"]["codigo"] == "NAO_DA_PARA_REPETIR"


def test_dois_pesados_um_roda_e_outro_espera(cliente, produzir_falso):
    a, b = _episodio(cliente, "E se A?"), _episodio(cliente, "E se B?")
    cliente.post(f"/api/episodios/{a}/produzir", json={})
    cliente.post(f"/api/episodios/{b}/produzir", json={})
    estados = {t["episodio_id"]: t for t in cliente.get("/api/agente/trabalhos?tipo=producao").json()["trabalhos"]}
    assert estados[a]["estado"] in ("rodando", "pronto")
    assert estados[b]["estado"] == "na_fila" and estados[b]["posicao"] == 1


def test_trava_com_outro_processo_da_423(cliente, dados_temporarios):
    import os
    from app.servicos import trava
    eid = _episodio(cliente)
    # outro processo VIVO (o pai do pytest) na mesma máquina, de outro boot
    (dados_temporarios / ".trabalho-pesado.lock").write_text(
        json.dumps({"pid": os.getppid(), "descricao": "produzir.py no terminal", "desde": "agora",
                    "boot_id": "outro", "maquina": trava._maquina()}), "utf-8")
    r = cliente.post(f"/api/episodios/{eid}/produzir", json={})
    assert r.status_code == 423 and r.json()["erro"]["codigo"] == "OCUPADO"


def test_trava_de_processo_morto_nao_da_423(cliente, dados_temporarios, produzir_falso):
    eid = _episodio(cliente)
    alvo = dados_temporarios / ".trabalho-pesado.lock"
    alvo.write_text(json.dumps({"pid": 999999, "descricao": "produzir.py no terminal",
                                "desde": "agora"}), "utf-8")
    r = cliente.post(f"/api/episodios/{eid}/produzir", json={})
    assert r.status_code in (200, 202), r.text
    assert not alvo.exists()


def test_cancelar_o_que_roda_puxa_o_proximo_da_fila():
    """Depois de cancelar o trabalho que roda, o que esperava começa sozinho
    (antes ficava parado até alguém pedir outra coisa)."""
    async def cenario():
        f = fila_mod.Fila()

        async def demorado(t):
            f.comecar(t, "tema", "demorando")
            await asyncio.sleep(30)

        async def rapido(t):
            return {"ok": True}


        t1 = f.novo("primeiro", etapas=[("tema", "Tema")])
        t2 = f.novo("segundo", etapas=[("tema", "Tema")])
        f.enfileirar(t1, demorado)
        f.enfileirar(t2, rapido)
        await asyncio.sleep(0.05)
        assert t1.estado == "rodando" and t2.estado == "na_fila"
        assert f.cancelar(t1.id)
        for _ in range(100):
            if t2.estado == "pronto":
                break
            await asyncio.sleep(0.02)
        assert t1.estado == "cancelado"
        assert t2.estado == "pronto"

    asyncio.run(cenario())


def test_trabalho_leve_nao_espera_a_sobra(monkeypatch):
    """Só produção/desenhista esperam a thread de um cancelado soltar a trava."""
    from app.servicos import trava
    monkeypatch.setattr(trava, "sobra_neste_processo", lambda: True)

    async def leve(t):
        return {"ok": True}

    async def cenario():
        f = fila_mod.Fila()
        t = f.novo("leve", tipo="consulta", etapas=[("tema", "Tema")])
        await asyncio.wait_for(f.rodar(t, leve), 2)
        assert t.estado == "pronto"

    asyncio.run(cenario())


def test_cancelar_trabalho_terminado_da_409(cliente):
    t = fila_mod.fila.novo("Feito", tipo="producao", parametros={})
    t.estado = "pronto"
    r = cliente.post(f"/api/agente/trabalhos/{t.id}/cancelar")
    assert r.status_code == 409 and r.json()["erro"]["codigo"] == "JA_TERMINOU"


def test_detalhe_do_trabalho_traz_o_registro(cliente, produzir_falso):
    eid = _episodio(cliente)
    t = cliente.post(f"/api/episodios/{eid}/produzir", json={}).json()
    time.sleep(0.6)
    d = cliente.get(f"/api/agente/trabalhos/{t['id']}").json()
    assert d["trabalho"]["id"] == t["id"]
    assert any("entrou na fila" in l["texto"] for l in d["registro"])


# --------------------------------------------------------------- resumo
@pytest.fixture
def diagnostico_lento(monkeypatch):
    async def lento():
        await asyncio.sleep(3)
        return {"grupos": {}, "problemas": 0}
    from app.servicos import diagnostico
    monkeypatch.setattr(diagnostico, "tudo", lento)


def test_resumo_tem_os_campos_e_responde_rapido(cliente, diagnostico_lento):
    inicio = time.time()
    r = cliente.get("/api/agente/resumo").json()
    assert time.time() - inicio < 1.0
    for campo in ("agora", "servidor", "saude", "fila", "agenda_7_dias", "pipeline",
                  "gasto_hoje", "disco", "alertas", "ultimo_evento"):
        assert campo in r
    assert r["agora"][-6] in "+-"          # hora com fuso


def test_resumo_fila_curta(cliente, diagnostico_lento):
    codigos = [a["codigo"] for a in cliente.get("/api/agente/resumo").json()["alertas"]]
    assert "FILA_CURTA" in codigos


def test_resumo_teto_80(cliente, diagnostico_lento, ajustes):
    ajustes(imagem={"teto_usd_dia": 1.0})
    gastos.registrar_gasto("gemini-imagem", "gemini-3-pro-image", 0.85)
    r = cliente.get("/api/agente/resumo").json()
    assert "TETO_80" in [a["codigo"] for a in r["alertas"]]
    assert r["gasto_hoje"]["usd"] == pytest.approx(0.85)
    ev = cliente.get("/api/agente/eventos?tipos=gasto.*").json()["eventos"]
    assert len([e for e in ev if e["tipo"] == "gasto.teto_80"]) == 1
    cliente.get("/api/agente/resumo")      # de novo: o evento não repete no mesmo dia
    ev = cliente.get("/api/agente/eventos?tipos=gasto.*").json()["eventos"]
    assert len([e for e in ev if e["tipo"] == "gasto.teto_80"]) == 1


def test_diagnostico_em_cache(cliente, monkeypatch):
    chamadas = []

    async def rapido():
        chamadas.append(1)
        return {"grupos": {"voz": {"titulo": "Voz", "escolhido": "edge",
                                   "itens": [{"id": "edge", "nome": "Edge", "estado": "ok", "detalhe": ""}]}}}
    from app.servicos import diagnostico
    monkeypatch.setattr(diagnostico, "tudo", rapido)
    d1 = cliente.get("/api/agente/diagnostico?fresco=true").json()
    d2 = cliente.get("/api/agente/diagnostico").json()
    assert d1["geral"] == "ok" and d2["geral"] == "ok"
    assert len(chamadas) == 1
    assert d1["grupos"]["voz"]["itens"][0]["como_resolver"]
