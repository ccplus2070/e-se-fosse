"""PR 5: checkpoints humanos, Desenhista pela API, conformidade do pacote, laudo e galeria."""
from __future__ import annotations

import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from app.servicos import conformidade, galeria, trabalhos

from test_conformidade_e_roteiro import roteiro_bom

AGENTE, HUMANO = "tok-agente", "tok-humano"


@pytest.fixture
def cliente():
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        yield c


def _episodio_com_roteiro(cliente) -> tuple[int, object]:
    eid = cliente.post("/api/agente/episodios", json={"tema": "E se o teste?"}).json()["episodio"]["id"]
    assert cliente.put(f"/api/agente/episodios/{eid}/roteiro", json={"roteiro": roteiro_bom()}).status_code == 200
    _, pasta = trabalhos.roteiro_e_pasta(eid)
    return eid, pasta


def _laudo(pasta, reprovadas=False):
    d = pasta / "desenhos"
    d.mkdir(parents=True, exist_ok=True)
    item = {"destino": str(d / "cena-01-leo.png"), "aprovada": not reprovadas,
            "contexto": {"cena": 1, "personagem": "Léo"},
            "problemas": [{"chave": "pes", "texto": "flutuando"}] if reprovadas else [],
            "origem": {"provedor": "comfyui", "modelo": "flux-2-klein-4b-fp8.safetensors"}}
    (d / "cena-01-leo.png").write_bytes(b"\x89PNG")
    laudo = {"total": 1, "aprovadas": 0 if reprovadas else 1,
             "reprovadas": [item["destino"]] if reprovadas else [], "gasto_gemini_usd": 0.0, "itens": [item]}
    (d / "laudo-desenhista.json").write_text(json.dumps(laudo), "utf-8")


def _video(pasta, segundos=None, monkeypatch=None):
    s = pasta / "saida"
    s.mkdir(parents=True, exist_ok=True)
    (s / "short.mp4").write_bytes(b"video-falso")
    (s / "publicacao.json").write_text(json.dumps(
        {"titulo": "Seu professor repete tudo?", "descricao": "Animação original.", "hashtags": ["#humor"]}), "utf-8")
    if monkeypatch is not None:
        monkeypatch.setattr(galeria, "_duracao", lambda arq: segundos)


# --------------------------------------------------------------- checkpoints
def test_agente_aprova_roteiro_conforme(cliente):
    eid, _ = _episodio_com_roteiro(cliente)
    r = cliente.post(f"/api/agente/episodios/{eid}/checkpoints/roteiro/aprovar", json={"nota": "ok"})
    assert r.status_code == 200 and r.json()["por"] == "grokbot"
    cps = {c["etapa"]: c for c in cliente.get(f"/api/agente/episodios/{eid}/checkpoints").json()["checkpoints"]}
    assert cps["roteiro"]["estado"] == "aprovado"


def test_arte_precisa_de_laudo_sem_reprovacao(cliente):
    eid, pasta = _episodio_com_roteiro(cliente)
    r = cliente.post(f"/api/agente/episodios/{eid}/checkpoints/arte/aprovar", json={})
    assert r.status_code == 409 and r.json()["erro"]["codigo"] == "CHECKPOINT_BLOQUEADO"
    _laudo(pasta, reprovadas=True)
    assert cliente.post(f"/api/agente/episodios/{eid}/checkpoints/arte/aprovar", json={}).status_code == 409
    _laudo(pasta)
    assert cliente.post(f"/api/agente/episodios/{eid}/checkpoints/arte/aprovar", json={}).status_code == 200


def test_agente_nao_aprova_previa_nem_publicacao(cliente):
    eid, _ = _episodio_com_roteiro(cliente)
    for etapa in ("previa", "publicacao"):
        r = cliente.post(f"/api/agente/episodios/{eid}/checkpoints/{etapa}/aprovar", json={})
        assert r.status_code == 403 and r.json()["erro"]["codigo"] == "APROVACAO_HUMANA"


def test_julio_com_token_humano_aprova_previa(cliente, monkeypatch):
    monkeypatch.setenv("ESTUDIO_TOKEN", AGENTE)
    monkeypatch.setenv("ESTUDIO_TOKEN_HUMANO", HUMANO)
    h = {"X-Estudio-Token": AGENTE}
    eid = cliente.post("/api/agente/episodios", json={"tema": "E se?"}, headers=h).json()["episodio"]["id"]
    cliente.put(f"/api/agente/episodios/{eid}/roteiro", json={"roteiro": roteiro_bom()}, headers=h)
    _, pasta = trabalhos.roteiro_e_pasta(eid)
    _video(pasta)
    assert cliente.post(f"/api/agente/episodios/{eid}/checkpoints/previa/aprovar", json={},
                        headers=h).status_code == 403
    r = cliente.post(f"/api/agente/episodios/{eid}/checkpoints/previa/aprovar", json={},
                     headers={**h, "X-Estudio-Aprovacao": HUMANO})
    assert r.status_code == 200 and r.json()["por"] == "julio"


def test_painel_sem_tokens_e_o_julio(cliente):
    eid, pasta = _episodio_com_roteiro(cliente)
    _video(pasta)
    r = cliente.post(f"/api/episodios/{eid}/checkpoints/previa/aprovar", json={})
    assert r.status_code == 200 and r.json()["por"] == "julio"


def test_reprovar_exige_nota_e_gera_evento(cliente):
    eid, _ = _episodio_com_roteiro(cliente)
    assert cliente.post(f"/api/agente/episodios/{eid}/checkpoints/roteiro/reprovar", json={}).status_code == 400
    r = cliente.post(f"/api/agente/episodios/{eid}/checkpoints/roteiro/reprovar",
                     json={"nota": "a piada não fecha"})
    assert r.status_code == 200
    ev = cliente.get("/api/agente/eventos?tipos=checkpoint.reprovado").json()["eventos"]
    assert ev and ev[-1]["dados"]["nota"] == "a piada não fecha"


def test_produzir_nao_espera_aprovacao_de_roteiro_e_arte(cliente, monkeypatch):
    """Sem rascunho (decisão do Julio): toda produção é a final, e roteiro/arte viraram opcionais.
    A trava que fica é a da publicação (prévia e publicação só do Julio)."""
    from app.servicos import trabalhos as t
    pedidos = []
    monkeypatch.setattr(t, "pedir_producao", lambda *a, **k: (pedidos.append(a) or type("T", (), {"como_dict": lambda s: {"id": 1}})(), False))
    eid, _ = _episodio_com_roteiro(cliente)
    r = cliente.post(f"/api/agente/episodios/{eid}/produzir", json={"rascunho": True})
    assert r.status_code == 202 and pedidos and pedidos[0][1] is False      # pedido de rascunho vira final


def test_final_desligavel_so_por_ajuste(cliente, ajustes, monkeypatch):
    ajustes(aprovacoes={"exigir_antes_do_final": False})
    from app.servicos import trabalhos as t

    async def ok(eid):
        return None
    eid, _ = _episodio_com_roteiro(cliente)
    monkeypatch.setattr(t, "pedir_producao", lambda *a, **k: (type("T", (), {"como_dict": lambda s: {"id": 1}})(), False))
    from app.servicos import voz

    async def provedor(rascunho):
        return {"provedor": "edge", "comercial": True}
    monkeypatch.setattr(voz, "provedor_do_episodio", provedor)
    from app.servicos import comfyui
    monkeypatch.setattr(comfyui, "caminho_disponivel", lambda *a, **k: {"ok": False, "detalhe": "fora"})
    r = cliente.post(f"/api/agente/episodios/{eid}/produzir", json={"rascunho": False})
    assert r.status_code == 202


def test_final_com_modelo_nao_comercial_da_422(cliente, ajustes, monkeypatch):
    ajustes(aprovacoes={"exigir_antes_do_final": False})
    from app.servicos import comfyui, voz

    async def provedor(rascunho):
        return {"provedor": "edge", "comercial": True}
    monkeypatch.setattr(voz, "provedor_do_episodio", provedor)
    monkeypatch.setattr(comfyui, "caminho_disponivel", lambda *a, **k: {
        "ok": False, "licenca": False, "detalhe": "O modelo flux-2-klein-9b tem licença FLUX Non-Commercial"})
    eid, _ = _episodio_com_roteiro(cliente)
    r = cliente.post(f"/api/agente/episodios/{eid}/produzir", json={"rascunho": False})
    assert r.status_code == 422 and r.json()["erro"]["regra"] == 19


# --------------------------------------------------------------- Desenhista
def test_desenhar_cena_inexistente_da_400(cliente):
    eid, _ = _episodio_com_roteiro(cliente)
    r = cliente.post(f"/api/agente/episodios/{eid}/desenhar", json={"cenas": [99]})
    assert r.status_code == 400 and r.json()["erro"]["codigo"] == "CENA_NAO_EXISTE"


def test_desenhar_vai_para_a_fila_e_desenhos_traz_links(cliente, monkeypatch):
    from app.servicos import desenhista

    def falso(roteiro, por_nome, pasta, eid, rascunho, andou, refazer):
        _laudo(pasta)
        return json.loads((pasta / "desenhos" / "laudo-desenhista.json").read_text("utf-8"))
    monkeypatch.setattr(desenhista, "desenhar_episodio", falso)
    eid, _ = _episodio_com_roteiro(cliente)
    r = cliente.post(f"/api/agente/episodios/{eid}/desenhar", json={"rascunho": True, "cenas": [1]})
    assert r.status_code == 202 and r.json()["trabalho"]["parametros"]["cenas"] == [1]
    import time
    for _ in range(30):
        d = cliente.get(f"/api/agente/episodios/{eid}/desenhos")
        if d.status_code == 200:
            break
        time.sleep(0.1)
    item = d.json()["itens"][0]
    assert item["url"].startswith("/api/arquivo/episodios/") and item["licenca"].startswith("Apache")
    assert cliente.get(item["url"]).status_code == 200


# --------------------------------------------------------------- pacote
def test_pacote_regra_1_e_2(cliente, ajustes, monkeypatch):
    eid, pasta = _episodio_com_roteiro(cliente)
    _video(pasta, 50, monkeypatch)
    ajustes(canal={"feito_para_criancas": True})
    (pasta / "saida" / "publicacao.json").write_text(json.dumps(
        {"titulo": "A escola virou Minecraft", "descricao": "", "hashtags": []}), "utf-8")
    p = conformidade.conferir_pacote(eid)
    assert 1 in p["reprovadas"] and 2 in p["reprovadas"]


def test_pacote_duracao_fora_da_faixa(cliente, monkeypatch):
    eid, pasta = _episodio_com_roteiro(cliente)
    _video(pasta, 75, monkeypatch)
    assert "duracao" in conformidade.conferir_pacote(eid)["reprovadas"]


def test_pacote_regra_18_modo_antigo_e_19_voz(cliente, ajustes, monkeypatch):
    eid, pasta = _episodio_com_roteiro(cliente)
    _video(pasta, 50, monkeypatch)
    ajustes(imagem={"voltar_desenho_por_fala": True})
    (pasta / "audio").mkdir(exist_ok=True)
    (pasta / "audio" / "00-leo.origem.json").write_text(
        json.dumps({"provedor": "voicestudio", "motor": "xtts", "comercial": False}), "utf-8")
    p = conformidade.conferir_pacote(eid)
    assert 18 in p["reprovadas"] and 19 in p["reprovadas"]


def test_pacote_regra_13_pelo_laudo(cliente, monkeypatch):
    eid, pasta = _episodio_com_roteiro(cliente)
    _video(pasta, 50, monkeypatch)
    _laudo(pasta, reprovadas=True)
    assert 13 in conformidade.conferir_pacote(eid)["reprovadas"]


def test_laudo_diz_por_que_nao_pode_pedir_publicacao(cliente, monkeypatch):
    eid, pasta = _episodio_com_roteiro(cliente)
    _video(pasta, 50, monkeypatch)
    r = cliente.get(f"/api/agente/episodios/{eid}/laudo").json()
    assert r["pronto_para_pedir_publicacao"] is False
    assert any("checkpoint roteiro" in m for m in r["motivos"])
    assert len(r["videos"]["short"]["sha256"]) == 64


def test_galeria_do_agente_tem_sha256(cliente, monkeypatch):
    eid, pasta = _episodio_com_roteiro(cliente)
    _video(pasta, 50, monkeypatch)
    g = cliente.get("/api/agente/galeria").json()
    arq = next(a for e in g["episodios"] for a in e["arquivos"] if a["nome"] == "short.mp4")
    assert arq["sha256"] == hashlib.sha256(b"video-falso").hexdigest()
