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

def test_mexer_objeto_move_braco_sem_deslocar_os_pes():
    from app.servicos import diretor

    fala = {"texto": "Calma!", "acao_visual": "stirring with a broom"}
    assert diretor.dirigir_fala(fala, {})["movimento"] == "mexer"
    duracao = movimentos.MOVIMENTOS["mexer"]["duracao"]
    repouso = movimentos.pose("mexer", 0)
    ativa = movimentos.pose("mexer", duracao * 0.43)
    assert ativa["braco_d_sup"]["r"] != repouso["braco_d_sup"]["r"]
    assert not {"raiz", "perna_e", "perna_d"}.intersection(ativa)
    assert movimentos.pose("mexer", duracao) == repouso


def test_catalogo_persistido_em_sqlite(cliente):
    banco.iniciar()
    dados = banco.listar_movimentos()
    assert dados == movimentos.MOVIMENTOS
    assert dados["mexer"]["ajustar_a_fala"] is True
    assert cliente.get("/api/vetor/movimentos").json()["movimentos"] == dados

def test_boca_vetorial_responde_ao_wav_e_fecha_na_pausa(tmp_path, monkeypatch):
    import wave

    from app.servicos import montagem, produtor

    arquivo = tmp_path / "fala.wav"
    amostras = montagem.TAXA // 50
    with wave.open(str(arquivo), "wb") as wav:
        wav.setparams((1, 2, montagem.TAXA, 0, "NONE", "not compressed"))
        wav.writeframes(b"\x00\x00" * amostras + b"\x00\x40" * amostras * 3)
    fala = {"arquivo": arquivo, "inicio": 2.0}
    cache = {}
    formas = []
    monkeypatch.setattr(render, "imagem", lambda *args, **kwargs: formas.append(args[4]))
    for t in (2.005, 2.045, 2.105):
        nivel = produtor._nivel_da_fala(fala, t, cache)
        render.quadro_do_ator("Leo", "fala", 0.0, t, "neutro", True, nivel_boca=nivel)
    assert formas == ["X", "A", "X"]
    assert len(cache) == 1

def test_ouvir_voz_selecionada_antes_de_salvar(cliente, monkeypatch):
    from app.servicos import voz

    personagem = next(p for p in cliente.get("/api/personagens").json() if p["nome"] == "L\u00e9o")
    pid = personagem["id"]
    assert personagem["tem_voz"] and not personagem["tem_referencia_voz"]
    assert personagem["voz_disponivel"]
    opcao = "pt-BR-FranciscaNeural"

    async def falar(texto, perfil, destino, **kw):
        assert kw["provedor"] == "edge"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(b"ID3amostra")
        return {"provedor": "edge", "voz": voz.voz_edge_do_perfil(perfil)}

    monkeypatch.setattr(voz, "falar", falar)
    r = cliente.post(f"/api/personagens/{pid}/ouvir", json={"texto": "Oi!", "voz_edge": opcao})
    assert r.status_code == 200
    assert r.json()["voz"] == opcao
    assert cliente.get(r.json()["url"]).content == b"ID3amostra"
    assert next(p for p in cliente.get("/api/personagens").json() if p["id"] == pid)["voz_edge"] == ""
    assert cliente.patch(f"/api/personagens/{pid}", json={"voz_edge": opcao}).json()["voz_edge"] == opcao


def test_sequencia_e_catalogada_em_ordem_numerica(cliente):
    from app import config

    pasta = config.PERSONAGENS / "leo"
    pasta.mkdir(parents=True, exist_ok=True)
    for n in (10, 2, 1):
        (pasta / f"seq-erguer-braco-{n}.png").write_bytes(b"")
    lista = cliente.get("/api/agente/biblioteca").json()["sequencias_imagem"]["L\u00e9o"]
    assert [q.rsplit("-", 1)[-1] for q in lista[0]["quadros"]] == ["1.png", "2.png", "10.png"]
