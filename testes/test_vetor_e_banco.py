"""Desenho vetorial (esqueleto + quadros-chave) e o banco de imagens."""
from __future__ import annotations

import math
import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient

from app import banco
from app.servicos import banco_imagens, desenhista
from app.servicos.vetor import escolha, movimentos, personagens, render


@pytest.fixture
def cliente():
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        yield c


def _pid(nome: str) -> int:
    with banco.conectar() as con:
        return con.execute("SELECT id FROM personagem WHERE nome = ?", (nome,)).fetchone()["id"]


# --------------------------------------------------------------- movimentos
@pytest.mark.parametrize("ease", ["linear", "in", "out", "inOut", "back", "elastic"])
def test_curvas_comecam_em_0_e_terminam_em_1(ease):
    assert movimentos.suavizar(ease, 0) == pytest.approx(0, abs=1e-9)
    assert movimentos.suavizar(ease, 1) == pytest.approx(1, abs=1e-9)


@pytest.mark.parametrize("nome", sorted(movimentos.MOVIMENTOS))
def test_todo_movimento_da_pose_valida(nome):
    for i in range(25):
        p = movimentos.pose(nome, i * 0.13)
        for osso, v in p.items():
            assert osso in movimentos.catalogo()["ossos"]
            assert all(math.isfinite(x) for x in v.values())


def test_loop_volta_ao_comeco_e_movimento_unico_para_no_fim():
    assert movimentos.pose("correr", 0) == movimentos.pose("correr", movimentos.MOVIMENTOS["correr"]["duracao"])
    fim = movimentos.pose("apontar", 99)
    assert fim == movimentos.pose("apontar", movimentos.MOVIMENTOS["apontar"]["duracao"])


def test_apelidos_do_diretor():
    assert movimentos.nome_do_movimento("mastigar") == "comer"
    assert movimentos.nome_do_movimento("coisa-que-nao-existe") == "fala"


# --------------------------------------------------------------- render
@pytest.mark.parametrize("nome", sorted(personagens.ELENCO))
def test_cada_personagem_vira_svg_valido_e_imagem_de_tamanho_fixo(nome):
    tamanhos = set()
    for mov in ("parado", "pular", "cair", "fala"):
        texto = render.svg(nome, mov, 0.4, "feliz")
        ET.fromstring(texto)                                  # XML válido
        assert "{ROSTO" not in texto
        img = render.imagem(nome, mov, 0.4, "feliz", altura=300)
        assert img.getbbox() is not None
        tamanhos.add(img.size)
    assert len(tamanhos) == 1          # mesmo tamanho em toda pose: não "pula" na montagem


def test_boca_mexe_quando_fala_e_olho_pisca():
    bocas = {render.boca_falando(t / 30) for t in range(30)}
    assert len(bocas) >= 3
    assert any(render.piscando("Léo", t / 30) for t in range(120))
    assert not all(render.piscando("Léo", t / 30) for t in range(120))


def test_personagem_sem_vetor_da_keyerror():
    with pytest.raises(KeyError):
        render.svg("Ninguém")


def test_info_para_a_previa_tem_tudo():
    info = render.info("Mel")
    assert set(info["pivos"]) >= {"raiz", "tronco", "cabeca", "braco_d_inf"}
    assert "{ROSTO}" in info["partes"]["cabeca"]
    assert "feliz|A|0" in info["rostos"]


# --------------------------------------------------------------- escolha vetor × imagem
def test_padrao_e_imagem_e_vetor_so_com_versao_vetorial(cliente):
    assert escolha.tipos()["Léo"] == "imagem"
    r = cliente.patch(f"/api/personagens/{_pid('Léo')}", json={"arte_tipo": "vetor"})
    assert r.status_code == 200
    assert escolha.tipos()["Léo"] == "vetor"
    r = cliente.patch(f"/api/personagens/{_pid('Narrador')}", json={"arte_tipo": "vetor"})
    assert r.status_code == 409 and r.json()["erro"]["codigo"] == "SEM_VETOR"
    r = cliente.patch(f"/api/personagens/{_pid('Léo')}", json={"arte_tipo": "aquarela"})
    assert r.status_code == 400


def test_agente_nao_troca_tipo_de_arte(cliente, monkeypatch):
    monkeypatch.setenv("ESTUDIO_TOKEN", "a")
    r = cliente.patch(f"/api/personagens/{_pid('Mel')}", json={"arte_tipo": "vetor"},
                      headers={"X-Estudio-Token": "a"})
    assert r.status_code == 403 and r.json()["erro"]["codigo"] == "AJUSTE_SO_JULIO"


def test_desenhista_pula_personagem_vetorial(cliente, tmp_path):
    cliente.patch(f"/api/personagens/{_pid('Léo')}", json={"arte_tipo": "vetor"})
    roteiro = {"cenas": [{"id": 1, "personagens": [{"nome": "Léo"}, {"nome": "Mel"}],
                          "falas": [{"personagem": "Léo", "acao_visual": "pointing"}]}]}
    pedidos = desenhista.planejar_episodio(roteiro, {"Léo": {"nome": "Léo"}, "Mel": {"nome": "Mel"}}, tmp_path)
    alvos = [p.contexto.get("personagem") for p in pedidos]
    assert "Léo" not in alvos and "Mel" in alvos


def test_montagem_usa_o_vetor(cliente):
    from app.servicos import montagem, produtor
    cliente.patch(f"/api/personagens/{_pid('Léo')}", json={"arte_tipo": "vetor"})
    pos = {"x_rel": 0.5, "y_rel": 0.98, "giro": 0, "escala": 1.0}
    fala = {"inicio": 0.0, "fim": 2.0, "movimento": "apontar", "personagem": "Léo"}
    a = produtor._ator_vetorial("Léo", 0, 0.5, {"inicio": 0}, {}, fala, "feliz", pos, 0.6,
                                montagem.SHORT, True)
    b = produtor._ator_vetorial("Léo", 0, 1.2, {"inicio": 0}, {}, fala, "feliz", pos, 0.6,
                                montagem.SHORT, True)
    assert a["vetor"] and a["imagem"].size == b["imagem"].size
    assert a["imagem"].tobytes() != b["imagem"].tobytes()        # o corpo mexeu


# --------------------------------------------------------------- banco de imagens
def test_banco_tem_vetor_e_imagem_com_tipo(cliente, dados_temporarios):
    pasta = dados_temporarios / "personagens" / "leo"
    pasta.mkdir(parents=True)
    (pasta / "referencia.png").write_bytes(b"\x89PNG")
    (dados_temporarios / "cenarios" / "rua-dia-h.png").write_bytes(b"\x89PNG")
    r = cliente.get("/api/banco-imagens").json()
    tipos = {(i["categoria"], i["tipo"]) for i in r["itens"]}
    assert ("folha do personagem", "imagem") in tipos and ("cenário", "imagem") in tipos
    assert ("personagem vetorial", "vetor") in tipos
    assert r["resumo"]["vetor"] >= len(personagens.ELENCO)
    so_vetor = cliente.get("/api/banco-imagens?tipo=vetor").json()["itens"]
    assert so_vetor and all(i["tipo"] == "vetor" for i in so_vetor)


def test_miniatura_e_dados_do_vetor_pela_api(cliente):
    r = cliente.get("/api/vetor/svg/Bolinha?movimento=pular&t=0.4")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert cliente.get("/api/vetor/personagens/Dona Sônia").json()["nome"] == "Dona Sônia"
    assert "pular" in cliente.get("/api/vetor/movimentos").json()["movimentos"]


def test_agente_consulta_banco_e_vetor(cliente):
    r = cliente.get("/api/agente/banco-imagens?tipo=vetor").json()
    assert r["ok"] and r["itens"]
    v = cliente.get("/api/agente/vetor").json()
    assert "Léo" in [p["nome"] for p in v["personagens"]] and "comer" in v["movimentos"]


def test_consultar_filtra_por_personagem():
    banco.iniciar()
    r = banco_imagens.consultar(personagem="Mel")
    assert r["itens"] and all(i["personagem"] == "Mel" for i in r["itens"])
