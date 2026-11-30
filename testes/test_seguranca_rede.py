"""PR 1: rede, tokens, o que o agente não pode e o que /api/arquivo não entrega."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app import config, seguranca

AGENTE = "token-do-agente-teste"
HUMANO = "token-humano-teste"


@pytest.fixture
def cliente():
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        yield c


@pytest.fixture
def com_tokens(monkeypatch):
    monkeypatch.setenv("ESTUDIO_TOKEN", AGENTE)
    monkeypatch.setenv("ESTUDIO_TOKEN_HUMANO", HUMANO)


def test_host_estranho_e_recusado(cliente):
    r = cliente.get("/api/estado", headers={"host": "site-malicioso.com"})
    assert r.status_code == 403 and r.json()["erro"]["codigo"] == "HOST_RECUSADO"


def test_localhost_e_ipv6_passam(cliente):
    for host in ("localhost:8810", "127.0.0.1:8810", "[::1]:8810"):
        assert cliente.get("/api/estado", headers={"host": host}).status_code == 200


def test_lan_sem_token_nao_sobe(monkeypatch):
    monkeypatch.setenv("ESTUDIO_LAN", "1")
    with pytest.raises(seguranca.ConfiguracaoInsegura):
        seguranca.conferir_inicio()


def test_tokens_iguais_nao_sobem(monkeypatch):
    monkeypatch.setenv("ESTUDIO_TOKEN", "x")
    monkeypatch.setenv("ESTUDIO_TOKEN_HUMANO", "x")
    with pytest.raises(seguranca.ConfiguracaoInsegura):
        seguranca.conferir_inicio()


def test_lan_com_token_aceita_host_da_lista_e_exige_token_ate_no_get(cliente, monkeypatch):
    monkeypatch.setenv("ESTUDIO_LAN", "1")
    monkeypatch.setenv("ESTUDIO_TOKEN", AGENTE)
    monkeypatch.setenv("ESTUDIO_HOSTS", "notebook.lan")
    sem = cliente.get("/api/estado", headers={"host": "notebook.lan:8810"})
    assert sem.status_code == 401 and sem.json()["erro"]["codigo"] == "TOKEN_AUSENTE"
    com = cliente.get("/api/estado", headers={"host": "notebook.lan:8810", "X-Estudio-Token": AGENTE})
    assert com.status_code == 200
    assert cliente.get("/api/estado", headers={"host": "outro.lan"}).status_code == 403


def test_com_token_escrita_exige_token_e_leitura_local_nao(cliente, com_tokens):
    assert cliente.get("/api/estado").status_code == 200
    r = cliente.post("/api/episodios", json={"tema": "E se teste?"})
    assert r.status_code == 401
    errado = cliente.post("/api/episodios", json={"tema": "E se teste?"},
                          headers={"X-Estudio-Token": "errado"})
    assert errado.status_code == 401
    ok = cliente.post("/api/episodios", json={"tema": "E se teste?"},
                      headers={"X-Estudio-Token": AGENTE})
    assert ok.status_code == 200


def test_agente_nao_apaga(cliente, com_tokens):
    r = cliente.delete("/api/galeria/qualquer?confirmar=sim", headers={"X-Estudio-Token": AGENTE})
    assert r.status_code == 403 and r.json()["erro"]["codigo"] == "APAGAR_SO_JULIO"
    # cancelar trabalho é a exceção
    assert cliente.delete("/api/trabalhos/999", headers={"X-Estudio-Token": AGENTE}).status_code == 200


def test_humano_pode_apagar(cliente, com_tokens):
    r = cliente.delete("/api/galeria/nao-existe?confirmar=sim",
                       headers={"X-Estudio-Token": AGENTE, "X-Estudio-Aprovacao": HUMANO})
    assert r.status_code == 404          # passou da segurança; a pasta é que não existe


def test_agente_nao_grava_segredo_nem_ajustes(cliente, com_tokens):
    h = {"X-Estudio-Token": AGENTE}
    r = cliente.put("/api/ajustes/segredo", json={"nome": "gemini", "valor": "x"}, headers=h)
    assert r.status_code == 403 and r.json()["erro"]["codigo"] == "SEGREDO_SO_JULIO"
    r = cliente.put("/api/ajustes", json={"dados": {"canal": {"feito_para_criancas": True}}}, headers=h)
    assert r.status_code == 403 and r.json()["erro"]["codigo"] == "AJUSTE_SO_JULIO"
    assert config.carregar()["canal"]["feito_para_criancas"] is False


def test_rota_do_agente_sem_token_configurado_ainda_e_agente(cliente):
    # mesmo sem token no servidor, /api/agente/* nunca apaga
    r = cliente.delete("/api/agente/qualquer")
    assert r.status_code == 403


@pytest.mark.parametrize("caminho", [
    "youtube-token.json", "youtube-client.json", "estudio.db", "estudio-v1.db",
    "config.json", "config-v1.json", "config.json.bak-20261130", "gastos.jsonl",
    ".trabalho-pesado.lock", "gasto_imagens.json", "../segredos/chaves.json",
    "episodios/../youtube-token.json",
])
def test_arquivo_nao_entrega_o_que_nao_e_midia(cliente, dados_temporarios, caminho):
    for nome in ("youtube-token.json", "youtube-client.json", "estudio-v1.db", "config-v1.json",
                 "config.json.bak-20261130", "gastos.jsonl", ".trabalho-pesado.lock",
                 "gasto_imagens.json"):
        (dados_temporarios / nome).write_text("{}", "utf-8")
    config.SEGREDOS.parent.mkdir(parents=True, exist_ok=True)
    config.SEGREDOS.write_text(json.dumps({"gemini": "segredo"}), "utf-8")
    r = cliente.get(f"/api/arquivo/{caminho}")
    assert r.status_code == 404
    assert "segredo" not in r.text


def test_arquivo_entrega_midia_e_laudo(cliente, dados_temporarios):
    pasta = dados_temporarios / "episodios" / "ep001-teste" / "saida"
    pasta.mkdir(parents=True)
    (pasta / "capa_a.png").write_bytes(b"\x89PNG\r\n")
    (pasta.parent / "laudo-desenhista.json").write_text("{}", "utf-8")
    assert cliente.get("/api/arquivo/episodios/ep001-teste/saida/capa_a.png").status_code == 200
    assert cliente.get("/api/arquivo/episodios/ep001-teste/laudo-desenhista.json").status_code == 200


def test_token_nunca_aparece_em_resposta(cliente, com_tokens):
    respostas = [
        cliente.post("/api/episodios", json={"tema": "x"}, headers={"X-Estudio-Token": "errado"}),
        cliente.delete("/api/galeria/x", headers={"X-Estudio-Token": AGENTE}),
        cliente.get("/api/ajustes"),
    ]
    for r in respostas:
        assert AGENTE not in r.text and HUMANO not in r.text
