"""PR 4: conformidade regra por regra, criar episódio pelo agente, escrever e enviar roteiro."""
from __future__ import annotations

import copy
import glob
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.servicos import checkpoints, conformidade, direcao

RAIZ = Path(__file__).resolve().parent.parent
ELENCO = {"Léo", "Bolinha", "Dona Sônia", "Tucano", "Mel", "Seu Jorge", "Narrador"}


def roteiro_bom() -> dict:
    return {
        "titulo": "E se a escola fosse um teste?", "mascote": "Bolinha",
        "pergunta": "Você aguentaria? Sim ou não?", "gancho": "Próximo: e se a prova falasse?",
        "quadro0": {"texto": "TESTE", "personagem": "Léo", "emocao": "panico", "duracao": 0.9},
        "cenas": [
            {"id": 1, "cenario": "sala-de-aula", "descricao_visual": "Léo percebe a regra nova.",
             "personagens": [{"nome": "Léo"}, {"nome": "Bolinha"}],
             "falas": [{"personagem": "Léo", "texto": "Gente, isso não é normal.", "acao_visual": "shaking with fear"},
                       {"personagem": "Bolinha", "texto": "Au au!", "acao_visual": "jumping up"}]},
            {"id": 2, "cenario": "recreio", "descricao_visual": "Mel tenta ajudar.",
             "personagens": [{"nome": "Mel"}],
             "falas": [{"personagem": "Mel", "texto": "Eu sei, eu sei!", "acao_visual": "running fast"},
                       {"personagem": "Narrador", "texto": "Não deu certo."}]},
        ],
    }


def _status(parecer: dict, regra) -> str:
    return next(r["status"] for r in parecer["regras"] if r["regra"] == regra)


# --------------------------------------------------------------- uma reprovação por regra
def test_roteiro_bom_passa():
    p = conformidade.conferir_roteiro(roteiro_bom(), ELENCO)
    assert p["ok"], p["reprovadas"]


@pytest.mark.parametrize("roteiro_dos_arquivos", sorted(glob.glob(str(RAIZ / "roteiros" / "antigos" / "*.json"))))
def test_os_roteiros_de_roteiros_passam(roteiro_dos_arquivos):
    r = json.loads(Path(roteiro_dos_arquivos).read_text("utf-8"))
    assert conformidade.conferir_roteiro(r, ELENCO)["ok"]


def _com(mudar) -> dict:
    r = copy.deepcopy(roteiro_bom())
    mudar(r)
    return conformidade.conferir_roteiro(r, ELENCO)


def test_regra_2_marca():
    p = _com(lambda r: r["cenas"][0]["falas"][0].update(texto="Vamos jogar Minecraft agora."))
    assert _status(p, 2) == "erro" and 2 in p["reprovadas"]


def test_regra_3_dinheiro():
    p = _com(lambda r: r["cenas"][0]["falas"][0].update(texto="Me dá dinheiro pra comprar."))
    assert _status(p, 3) == "erro"


def test_regra_4_narrador_demais():
    def narrar(r):
        for c in r["cenas"]:
            for f in c["falas"]:
                f["personagem"] = "Narrador"
        r["cenas"][0]["personagens"].append({"nome": "Bolinha"})
    p = _com(narrar)
    regra = next(x for x in p["regras"] if x["regra"] == 4)
    assert regra["status"] == "erro" and "Troque" in regra["correcao"]


def test_regra_6_inscreva_se_no_meio():
    p = _com(lambda r: r["cenas"][0]["falas"][0].update(texto="Se inscreve no canal!"))
    assert _status(p, 6) == "erro"


def test_regra_6_no_fim_e_so_aviso():
    p = _com(lambda r: r["cenas"][-1]["falas"][0].update(texto="Se inscreve aí."))
    assert _status(p, 6) == "aviso"


def test_regra_7_sem_gancho_e_aviso():
    p = _com(lambda r: r.pop("gancho"))
    assert _status(p, 7) == "aviso" and p["ok"]


def test_regra_8_sem_bolinha():
    def tirar(r):
        r["cenas"][0]["personagens"] = [{"nome": "Léo"}]
        r["cenas"][0]["falas"] = [r["cenas"][0]["falas"][0]]
    assert _status(_com(tirar), 8) == "erro"


def test_regra_12_nome_no_prompt():
    p = _com(lambda r: r["cenas"][0]["falas"][0].update(acao_visual="hugging Tucano"))
    assert _status(p, 12) == "erro"


def test_regra_14_palavras():
    longa = "uma fala comprida demais que passa de catorze palavras e vira legenda impossível de ler"
    p = _com(lambda r: r["cenas"][0]["falas"][0].update(texto=longa))
    assert _status(p, "14p") == "erro"


def test_regra_11_transformacao_sem_arte_e_manual_e_nao_reprova():
    p = _com(lambda r: r["cenas"][0].update(descricao_visual="Léo acorda com três braços."))
    assert _status(p, 11) == "manual" and p["ok"]
    p2 = _com(lambda r: r["cenas"][0].update(descricao_visual="Léo acorda com três braços.",
                                             arte=[{"personagem": "Léo", "desenho": "with three arms"}]))
    assert _status(p2, 11) == "ok"


# --------------------------------------------------------------- API
@pytest.fixture
def cliente():
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        yield c


def test_criar_episodio_pelo_agente(cliente):
    r = cliente.post("/api/agente/episodios", json={"tema": "E se a prova fosse surpresa?",
                                                    "elenco": ["Léo", "Mel"]})
    assert r.status_code == 201 and r.json()["episodio"]["status"] == "rascunho"


def test_criar_com_marca_troca_pelo_cliche_e_avisa(cliente):
    r = cliente.post("/api/agente/episodios", json={"tema": "E se a escola fosse Hogwarts?"})
    assert r.status_code == 201
    assert "hogwarts" not in r.json()["episodio"]["tema"].lower()
    assert r.json()["avisos"]


def test_criar_que_pede_dinheiro_da_422(cliente):
    r = cliente.post("/api/agente/episodios", json={"tema": "E se você me dá dinheiro?"})
    assert r.status_code == 422 and r.json()["erro"]["regra"] == 3


def test_criar_com_elenco_ou_pilar_errado_da_400(cliente):
    r = cliente.post("/api/agente/episodios", json={"tema": "E se?", "elenco": ["Goku"]})
    assert r.status_code == 400 and "validos" in r.json()["erro"]["detalhes"]
    r = cliente.post("/api/agente/episodios", json={"tema": "E se?", "pilar": "Terror"})
    assert r.status_code == 400 and r.json()["erro"]["codigo"] == "PILAR_INVALIDO"


def test_tipos_de_satira_sao_salvos_e_guiam_o_roteirista(cliente):
    from app.servicos import pilares, roteirista

    for pilar, orientacao in pilares.SATIRAS.items():
        r = cliente.post("/api/agente/episodios", json={"tema": "E se a escola fosse Hogwarts?", "pilar": pilar})
        assert r.status_code == 201
        episodio = r.json()["episodio"]
        assert episodio["pilar"] == pilar
        assert "hogwarts" not in episodio["tema"].lower()
        prompt = roteirista.montar_prompt(episodio["tema"], [], pilar=pilar)
        assert orientacao in prompt and "REGRAS DA SÁTIRA" in prompt


def test_criar_com_mesma_chave_nao_duplica(cliente):
    corpo = {"tema": "E se o recreio durasse para sempre?"}
    a = cliente.post("/api/agente/episodios", json=corpo, headers={"Idempotency-Key": "ep-1"}).json()
    b = cliente.post("/api/agente/episodios", json=corpo, headers={"Idempotency-Key": "ep-1"}).json()
    assert a["episodio"]["id"] == b["episodio"]["id"]


def _novo(cliente) -> int:
    return cliente.post("/api/agente/episodios", json={"tema": "E se o teste?"}).json()["episodio"]["id"]


def test_put_so_conferir_nao_grava(cliente):
    eid = _novo(cliente)
    r = cliente.put(f"/api/agente/episodios/{eid}/roteiro", json={"roteiro": roteiro_bom(), "modo": "so_conferir"})
    assert r.status_code == 200 and r.json()["salvo"] is False
    assert direcao.ler_roteiro(eid) is None


def test_put_reprovado_nao_grava(cliente):
    eid = _novo(cliente)
    ruim = roteiro_bom()
    ruim["cenas"][0]["falas"][0]["texto"] = "Vamos jogar Minecraft agora."
    r = cliente.put(f"/api/agente/episodios/{eid}/roteiro", json={"roteiro": ruim})
    assert r.status_code == 422 and r.json()["erro"]["codigo"] == "CONFORMIDADE_REPROVADA"
    assert 2 in r.json()["erro"]["detalhes"]["conformidade"]["reprovadas"]
    assert direcao.ler_roteiro(eid) is None


def test_put_aprovado_grava_e_reabre_checkpoint(cliente):
    eid = _novo(cliente)
    r = cliente.put(f"/api/agente/episodios/{eid}/roteiro", json={"roteiro": roteiro_bom()})
    assert r.status_code == 200 and r.json()["salvo"] is True
    assert direcao.ler_roteiro(eid)["titulo"] == roteiro_bom()["titulo"]
    assert checkpoints.ler(eid)["roteiro"]["estado"] == "pendente"


def test_conformidade_do_salvo_grava_parecer(cliente, dados_temporarios):
    eid = _novo(cliente)
    cliente.put(f"/api/agente/episodios/{eid}/roteiro", json={"roteiro": roteiro_bom()})
    r = cliente.get(f"/api/agente/episodios/{eid}/conformidade").json()
    assert r["ok"]
    assert list(dados_temporarios.rglob("parecer-conformidade.json"))


def test_post_conformidade_nao_grava(cliente):
    r = cliente.post("/api/agente/conformidade", json={"roteiro": roteiro_bom()})
    assert r.status_code == 200 and r.json()["ok"] is True


def test_escrever_roteiro_vira_tarefa_e_evento(cliente, monkeypatch):
    from app.servicos import roteirista

    async def falso(*a, **k):
        return roteiro_bom()
    monkeypatch.setattr(roteirista, "escrever", falso)
    eid = _novo(cliente)
    r = cliente.post(f"/api/agente/episodios/{eid}/roteiro/escrever")
    assert r.status_code == 202 and r.json()["tarefa"]["chave"] == f"roteiro-{eid}"
    for _ in range(30):
        ev = cliente.get("/api/agente/eventos?tipos=episodio.roteiro_escrito").json()["eventos"]
        if ev:
            break
        time.sleep(0.1)
    assert ev and ev[-1]["episodio_id"] == eid and ev[-1]["dados"]["ok"] is True


def test_painel_mostra_erro_do_roteiro_e_registra_sem_detalhe_do_provedor(cliente, monkeypatch):
    from app.servicos import roteirista

    async def falhar(*args, **kwargs):
        raise roteirista.RoteiroReprovado("detalhe interno do provedor")

    monkeypatch.setattr(roteirista, "escrever", falhar)
    eid = _novo(cliente)
    resposta = cliente.post(f"/api/episodios/{eid}/roteiro")
    assert resposta.status_code == 202                       # roda em segundo plano
    for _ in range(50):
        t = cliente.get(f"/api/episodios/{eid}").json()["roteiro_tarefa"]
        if t["estado"] != "rodando":
            break
        time.sleep(0.1)
    assert t["estado"] == "falhou"
    assert "detalhe interno" not in str(t)
    eventos = cliente.get("/api/agente/eventos?tipos=episodio.roteiro_falhou").json()["eventos"]
    assert eventos[-1]["episodio_id"] == eid
    assert eventos[-1]["dados"]["codigo"] == "ROTEIRO_REPROVADO"
    registro = cliente.get("/api/registro").json()["linhas"]
    assert any(f"Episódio {eid} · As tentativas de roteiro" in linha["texto"] for linha in registro)
