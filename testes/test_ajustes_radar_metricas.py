"""PR 7: gastos na API, ajustes com lista branca, radar e métricas."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import banco, config
from app.servicos import gastos


@pytest.fixture
def cliente():
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        yield c


# --------------------------------------------------------------- gastos
def test_gastos_por_dia_e_bloqueio(cliente, ajustes):
    ajustes(imagem={"teto_usd_dia": 0.2, "limite_diario_gemini": 40})
    gastos.registrar_gasto("gemini-imagem", "gemini-3-pro-image", 0.134)
    r = cliente.get("/api/agente/gastos?dias=3").json()
    assert len(r["por_dia"]) == 3 and r["por_dia"][-1]["imagens"] == 1
    assert r["bloqueado_hoje"] is False
    gastos.registrar_gasto("gemini-imagem", "gemini-3-pro-image", 0.134)
    assert cliente.get("/api/agente/gastos").json()["bloqueado_hoje"] is True


def test_limite_de_imagens_tambem_bloqueia(cliente, ajustes):
    ajustes(imagem={"teto_usd_dia": 100, "limite_diario_gemini": 1})
    gastos.registrar_gasto("gemini-imagem", "gemini-3.1-flash-image", 0.039)
    assert cliente.get("/api/agente/gastos").json()["bloqueado_hoje"] is True


# --------------------------------------------------------------- ajustes
def test_ajuste_permitido_grava_e_gera_evento(cliente):
    r = cliente.patch("/api/agente/ajustes", json={"canal.horario_short": "09:30", "desenhista.tentativas": 4})
    assert r.status_code == 200 and r.json()["antes"]["canal.horario_short"] == "08:00"
    cfg = config.carregar()
    assert cfg["canal"]["horario_short"] == "09:30" and cfg["desenhista"]["tentativas"] == 4
    ev = cliente.get("/api/agente/eventos?tipos=ajustes.alterado").json()["eventos"]
    assert ev and ev[-1]["dados"]["por"] == "grokbot"


@pytest.mark.parametrize("chave,valor", [
    ("canal.feito_para_criancas", True), ("roteiro.permitir_marcas", True),
    ("imagem.teto_usd_dia", 999), ("voz.provedor", "voicestudio"), ("youtube.auditoria_aprovada", True),
    ("aprovacoes.publicacao", "julio_ou_agente"), ("chave.que.nao.existe", 1),
])
def test_ajuste_proibido_da_403(cliente, chave, valor):
    r = cliente.patch("/api/agente/ajustes", json={chave: valor})
    assert r.status_code == 403 and r.json()["erro"]["codigo"] == "AJUSTE_SO_JULIO"


@pytest.mark.parametrize("chave,valor", [
    ("canal.horario_short", "25:00"), ("desenhista.tentativas", 9), ("canal.dias_longo", ["domingo"]),
    ("imagem.estilo", "x" * 700), ("radar.canais", [{"channel_id": "nao-e-canal"}]),
])
def test_ajuste_fora_da_faixa_da_400(cliente, chave, valor):
    r = cliente.patch("/api/agente/ajustes", json={chave: valor})
    assert r.status_code == 400 and r.json()["erro"]["codigo"] == "AJUSTE_INVALIDO"


def test_radar_canais_pela_lista_branca(cliente):
    r = cliente.patch("/api/agente/ajustes", json={"radar.canais": [{"channel_id": "UCabcdefghijkl", "nome": "X"}]})
    assert r.status_code == 200
    from app.servicos import radar
    assert radar.canais()[0]["channel_id"] == "UCabcdefghijkl"


def test_ajustes_mostram_segredo_so_como_booleano(cliente):
    config.SEGREDOS.parent.mkdir(parents=True, exist_ok=True)
    config.guardar_segredo("gemini", "chave-secreta-de-teste")
    r = cliente.get("/api/agente/ajustes")
    assert r.json()["ajustes"]["_segredos"]["gemini"] is True
    assert "chave-secreta-de-teste" not in r.text


# --------------------------------------------------------------- radar
def test_temas_sem_ranking_da_400(cliente):
    r = cliente.post("/api/agente/radar/temas", json={"quantos": 3})
    assert r.status_code == 400 and r.json()["erro"]["codigo"] == "SEM_RANKING"


def test_temas_filtra_marca_e_compra(cliente, monkeypatch):
    from app.servicos import radar
    monkeypatch.setattr(radar, "ultimo_ranking", lambda: [{"titulo": "Vídeo A", "video_id": "a", "canal": "C",
                                                           "outlier": 4.2}])

    async def temas(_elenco, _quantos):
        return [{"tema": "E se a escola fosse um jogo?", "formato": "x", "origem": "Vídeo A"},
                {"tema": "E se o recreio virasse Minecraft?", "formato": "y", "origem": "Vídeo A"},
                {"tema": "E se você comprasse agora?", "formato": "compre agora", "origem": "Vídeo A"}]
    monkeypatch.setattr(radar, "temas_do_radar", temas)
    r = cliente.post("/api/agente/radar/temas", json={"quantos": 3}).json()
    assert [t["tema"] for t in r["temas"]] == ["E se a escola fosse um jogo?"]
    assert r["temas"][0]["pontuacao"] == 4.2 and len(r["descartados"]) == 2


# --------------------------------------------------------------- métricas
def test_metricas_upsert_e_agregados_por_pilar(cliente):
    ep = cliente.post("/api/agente/episodios", json={"tema": "E se?", "pilar": "Jogo"}).json()["episodio"]["id"]
    with banco.conectar() as con:
        con.execute("UPDATE episodio SET youtube_id = 'vid1' WHERE id = ?", (ep,))
    itens = [{"video_id": "vid1", "data": "2026-11-29", "views": 100, "retencao_media": 0.7, "ctr": 0.05}]
    assert cliente.post("/api/agente/metricas", json={"itens": itens}).json()["gravados"] == 1
    itens[0]["views"] = 250                                 # mesmo vídeo e dia: atualiza
    cliente.post("/api/agente/metricas", json={"itens": itens})
    cliente.post("/api/agente/metricas", json={"itens": [{"video_id": "vid1", "data": "2026-11-30", "views": 50,
                                                          "retencao_media": 0.5}]})
    r = cliente.get("/api/agente/metricas").json()
    assert len(r["serie"]) == 2
    jogo = next(p for p in r["por_pilar"] if p["pilar"] == "Jogo")
    assert jogo["views"] == 300 and jogo["retencao_media"] == 0.6
    assert r["top5"][0]["episodio_id"] == ep


def test_metrica_em_porcentagem_da_400(cliente):
    r = cliente.post("/api/agente/metricas", json={"itens": [{"video_id": "v", "data": "2026-11-29", "ctr": 6.4}]})
    assert r.status_code == 400
