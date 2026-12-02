"""Novelinha: até cinco episódios que se puxam, e a trava do vídeo completo."""
from __future__ import annotations

import asyncio
import json

import pytest

from app import banco
from app.servicos import episodios, metricas, produtor, roteirista, serie


def _plano(quantos: int = 3) -> dict:
    return {"serie": "A escola travou", "premissa": "A escola vira um jogo e ninguém sai",
            "episodios": [{"numero": i + 1, "premissa": f"dia {i + 1}",
                           "gancho": f"Próximo: e se o dia {i + 2} chegasse?"}
                          for i in range(quantos)]}


@pytest.fixture
def plano_limpo() -> dict:
    return serie.limpar_plano(_plano(3))


# ------------------------------------------------------------------ o plano
def test_plano_de_seis_episodios_e_recusado():
    with pytest.raises(serie.ErroSerie):
        serie.limpar_plano(_plano(6))


def test_pedir_um_episodio_avisa_a_faixa_de_verdade():
    # "use de 2 a 1" não é resposta para ninguém
    with pytest.raises(serie.ErroSerie, match="use de 2 a 2"):
        serie.limpar_plano(_plano(3), episodios=1)


def test_plano_sem_gancho_no_meio_e_recusado():
    p = _plano(3)
    p["episodios"][0]["gancho"] = ""
    with pytest.raises(serie.ErroSerie):
        serie.limpar_plano(p)


def test_ultimo_episodio_fecha_sem_gancho():
    p = _plano(2)
    p["episodios"][-1]["gancho"] = "Próximo: e se nada?"
    limpo = serie.limpar_plano(p)
    assert limpo["episodios"][-1]["gancho"] == ""
    assert limpo["episodios"][0]["gancho"].startswith("Próximo:")


def test_episodio_fora_de_ordem_e_recusado():
    p = _plano(3)
    p["episodios"][1]["numero"] = 7
    with pytest.raises(serie.ErroSerie):
        serie.limpar_plano(p)


# ----------------------------------------------------------------- o prompt
def test_prompt_paga_o_gancho_anterior_e_pede_o_do_proximo(plano_limpo):
    prompt = roteirista.montar_prompt(
        "tema", [{"nome": "Léo", "papel": "menino"}],
        novelinha={"plano": plano_limpo, "numero": 2})
    assert "NOVELINHA" in prompt and "episódio 2 de 3" in prompt
    assert plano_limpo["episodios"][0]["gancho"] in prompt      # o que ficou prometido
    assert plano_limpo["episodios"][2]["premissa"] in prompt    # o que o gancho promete
    assert "PRIMEIRA cena" in prompt and "última fala" in prompt


def test_episodio_fora_do_plano_e_erro_claro(plano_limpo):
    # a bíblia fica no disco do episódio e pode ser editada à mão
    with pytest.raises(serie.ErroSerie, match="episódio 9 não existe"):
        roteirista.montar_prompt("tema", [{"nome": "Léo"}],
                                 novelinha={"plano": plano_limpo, "numero": 9})


def test_ultimo_episodio_nao_pede_gancho(plano_limpo):
    prompt = roteirista.montar_prompt("tema", [{"nome": "Léo"}],
                                      novelinha={"plano": plano_limpo, "numero": 3})
    assert "episódio FINAL" in prompt
    # nada de pedir gancho nem de anunciar um episódio que não existe
    assert "O episódio 4 será" not in prompt
    assert 'em pergunta: o campo "gancho"' not in prompt


# ------------------------------------------------------------- o fim falado
def test_novelinha_termina_na_pergunta_do_proximo():
    roteiro = {"formato": "novelinha", "gancho": "Próximo: e se a prova falasse?",
               "comentario": "Comenta PROVA"}
    assert produtor._texto_do_cta(roteiro) == "Próximo: e se a prova falasse?"


def test_sketch_termina_no_pedido_de_comentario():
    roteiro = {"gancho": "Próximo: e se a prova falasse?", "comentario": "Comenta PROVA"}
    assert produtor._texto_do_cta(roteiro) == "Comenta PROVA"


def test_novelinha_sem_gancho_cai_no_comentario():
    assert produtor._texto_do_cta({"formato": "novelinha",
                                   "comentario": "Comenta X"}) == "Comenta X"


# ---------------------------------------------------------------- o compilado
def _ep(formato: str = "sketch", serie_nome: str = "", numero: int = 0) -> dict:
    return {"formato": formato, "serie": serie_nome, "serie_numero": numero}


def test_novelinha_nao_entra_no_meio_de_sketch():
    ok, motivo = serie.pode_juntar([_ep(), _ep("novelinha", "A", 1)])
    assert not ok and "novelinha" in motivo


def test_novelinha_de_outra_serie_nao_se_junta():
    ok, motivo = serie.pode_juntar([_ep("novelinha", "A", 1), _ep("novelinha", "B", 2)])
    assert not ok and "séries" in motivo


def test_novelinha_fora_de_ordem_nao_se_junta():
    ok, motivo = serie.pode_juntar([_ep("novelinha", "A", 2), _ep("novelinha", "A", 1)])
    assert not ok and "ordem" in motivo


def test_novelinha_inteira_na_ordem_pode_ser_juntada():
    ok, motivo = serie.pode_juntar([_ep("novelinha", "A", 1), _ep("novelinha", "A", 2),
                                    _ep("novelinha", "A", 3)])
    assert ok and motivo == ""


def test_sketches_se_juntam():
    assert serie.pode_juntar([_ep(), _ep()])[0]
    assert not serie.pode_juntar([_ep()])[0]


# ------------------------------------------------------------ a conferência
def _roteiro_novelinha(**extra) -> dict:
    r = {"titulo": "E se a escola travasse?", "titulo_feed": "A escola travou",
         "formato": "novelinha", "serie": "A escola travou", "serie_numero": 1,
         "serie_total": 3, "pergunta": "Você fugiria?", "comentario": "Comenta FUGA",
         "gancho": "Próximo: e se o dia 2 chegasse?",
         "cenas": [{"id": 1, "cenario": "sala-de-aula",
                    "personagens": [{"nome": "Léo", "emocao": "feliz"}],
                    "falas": [{"personagem": "Léo", "texto": "Oi"}]}]}
    r.update(extra)
    return r


def test_novelinha_sem_gancho_reprova():
    rel = roteirista.conferir(_roteiro_novelinha(gancho=""), {"Léo"})
    assert not rel["ok"] and any("gancho" in e for e in rel["erros"]), rel


def test_ultimo_episodio_da_novelinha_pode_nao_ter_gancho():
    rel = roteirista.conferir(_roteiro_novelinha(gancho="", serie_numero=3), {"Léo"})
    assert not any("gancho do" in e for e in rel["erros"]), rel


# --------------------------------------------------------------- o formato
def test_metricas_separam_sketch_de_novelinha():
    banco.iniciar()
    sk, _ = episodios.criar("E se o lanche fosse o chefe?", "Escola")
    sn, _ = episodios.criar("Dia 1", "Escola", formato="novelinha",
                            serie_nome="A escola travou", serie_numero=1)
    with banco.conectar() as con:
        con.execute("UPDATE episodio SET youtube_id = 'sk' WHERE id = ?", (sk["id"],))
        con.execute("UPDATE episodio SET youtube_id = 'sn' WHERE id = ?", (sn["id"],))
    metricas.registrar([
        {"video_id": "sk", "data": "2026-11-29", "views": 100, "retencao_media": 0.5},
        {"video_id": "sn", "data": "2026-11-29", "views": 300, "retencao_media": 0.8}])
    por = {f["formato"]: f for f in metricas.consultar()["por_formato"]}
    assert por["sketch"]["views"] == 100 and por["novelinha"]["views"] == 300
    assert por["novelinha"]["retencao_media"] == 0.8


def test_api_cria_a_novelinha_inteira(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    async def plano_falso(*_a, **_k):
        return serie.limpar_plano(_plano(3))

    monkeypatch.setattr(roteirista, "planejar_serie", plano_falso)
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        r = c.post("/api/novelinhas", json={"tema": "a escola travou", "episodios": 3})
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["plano"]["serie"] == "A escola travou"
    assert [e["serie_numero"] for e in corpo["episodios"]] == [1, 2, 3]


def test_formato_vem_do_roteiro_revisado_e_nao_do_banco():
    from app.servicos import producao

    # banco atrasado: episódio criado como sketch, roteiro revisado como novelinha
    assert producao.formato_efetivo({"formato": "sketch"},
                                    {"formato": "novelinha"}) == "novelinha"
    # roteiro antigo, sem formato: vale o banco
    assert producao.formato_efetivo({"formato": "novelinha"}, {"cenas": []}) == "novelinha"
    # "completo" é vídeo montado, nunca um roteiro
    assert producao.formato_efetivo({"formato": "sketch"}, {"formato": "completo"}) == "sketch"


def test_serie_nasce_com_id_e_o_roteiro_carrega_ela(monkeypatch):
    from app.servicos import roteirista

    async def plano_falso(*_a, **_k):
        return {"serie": "A escola travou", "premissa": "a escola trava",
                "episodios": [{"numero": 1, "premissa": "dia 1", "gancho": "e o dia 2?"},
                              {"numero": 2, "premissa": "dia 2", "gancho": ""}]}

    monkeypatch.setattr(roteirista, "planejar_serie", plano_falso)
    banco.iniciar()
    criados, plano = asyncio.run(episodios.criar_novelinha("a escola travou", episodios=2))

    assert plano["serie_id"]
    assert {e["serie_id"] for e in criados} == {plano["serie_id"]}


def test_api_diz_por_que_nao_planejou(monkeypatch):
    # sem provedor de roteiro o painel precisa da frase, não de "Internal Server Error"
    from fastapi.testclient import TestClient

    from app.main import app

    async def sem_provedor(*_a, **_k):
        raise roteirista.ErroRoteiro("O comando `claude` não está no PATH.")

    monkeypatch.setattr(roteirista, "planejar_serie", sem_provedor)
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        r = c.post("/api/novelinhas", json={"tema": "a escola travou", "episodios": 3})
    assert r.status_code == 502
    corpo = r.json()
    assert corpo["erro"]["codigo"] == "SERIE_NAO_PLANEJADA"
    assert "claude" in corpo["erro"]["mensagem"]


@pytest.mark.parametrize("quantos", [1, 6])
def test_api_recusa_quantidade_fora_da_faixa(quantos):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        r = c.post("/api/novelinhas", json={"tema": "a escola travou", "episodios": quantos})
    assert r.status_code == 422


# --------------------------------------- produzir um episódio sem roteiro prévio
def _json_da_ia(gancho: str) -> dict:
    return {"titulo": "E se a escola travasse?", "titulo_feed": "A escola travou",
            "pilar": "Escola", "mascote": "Bolinha",
            "quadro0": {"texto": "A ESCOLA TRAVOU", "personagem": "Léo",
                        "emocao": "panico", "duracao": 0.9},
            "cenas": [{"id": 1, "cenario": "sala-de-aula",
                       "personagens": [{"nome": "Léo", "emocao": "feliz"}],
                       "falas": [{"personagem": "Léo", "texto": "Travou!",
                                  "acao_visual": "pointing at the door"}]}],
            "pergunta": "Você fugiria?", "comentario": "Comenta FUGA",
            "gancho": gancho, "capas": [{"texto": "TRAVOU", "personagem": "Léo"}],
            "hashtags": ["#escola"]}


def _produzir_do_zero(monkeypatch, numero: int = 2) -> tuple[dict, dict]:
    """Produção pelo painel: episódio de novelinha sem roteiro revisado."""
    from app.servicos import (desenhista, direcao, elenco_dinamico, imagem_ia,
                              producao)
    from app.servicos.fila import fila
    from app.servicos.vetor import movimento_arte

    banco.iniciar()
    plano = serie.limpar_plano(_plano(3))
    ep, _ = episodios.criar(plano["episodios"][numero - 1]["premissa"], "Escola",
                            formato="novelinha", serie_nome=plano["serie"],
                            serie_numero=numero)
    episodios._arquivo_do_plano(ep["id"]).write_text(
        json.dumps(plano, ensure_ascii=False), "utf-8")

    visto = {"prompt": "", "roteiro": None}

    async def ia(prompt):
        visto["prompt"] = prompt
        return {**_json_da_ia(plano["episodios"][numero - 1]["gancho"]),
                "continuidade": {"sabem": {"Léo": "Viu a porta fechar."}, "pendencias": ["Abrir a porta"]}}

    async def produzir(rot, pasta, pers, **_k):
        visto["roteiro"] = rot
        return {"falas": 1, "duracao": 5.0, "capas": []}

    monkeypatch.setattr(roteirista, "_pedir", ia)
    monkeypatch.setattr(direcao, "ler_roteiro", lambda eid: None)
    monkeypatch.setattr(direcao, "ler_ajustes", lambda eid: {})
    monkeypatch.setattr(direcao, "esquecer_roteiro", lambda eid: None)
    monkeypatch.setattr(producao, "_elenco",
                        lambda: [{"nome": "Léo", "papel": "menino"}])
    monkeypatch.setattr(desenhista, "desenhar_episodio",
                        lambda *a, **k: {"aprovadas": 1, "total": 1, "reprovadas": [],
                                         "gasto_gemini_usd": 0.0})
    monkeypatch.setattr(imagem_ia, "kit_personagem", lambda *a, **k: {})
    monkeypatch.setattr(elenco_dinamico, "preparar_cenarios",
                        lambda *a, **k: {"novos": [], "desenhados": [], "erros": []})
    monkeypatch.setattr(elenco_dinamico, "preparar_objetos",
                        lambda *a, **k: {"desenhados": [], "erros": []})
    monkeypatch.setattr(elenco_dinamico, "expressoes_faltando", lambda *a, **k: {})
    monkeypatch.setattr(movimento_arte, "preparar",
                        lambda *a, **k: {"novos": [], "erros": []})
    monkeypatch.setattr(produtor, "produzir", produzir)
    t = fila.novo("teste", episodio_id=ep["id"])
    asyncio.run(producao.produzir_episodio(t, ep["id"], rascunho=True))
    return visto, plano


def test_novelinha_produzida_do_zero_recebe_o_plano(monkeypatch):
    visto, plano = _produzir_do_zero(monkeypatch)
    # o prompt é o de novelinha, não o de sketch: paga o gancho do anterior
    assert 'NOVELINHA "A escola travou" — episódio 2 de 3' in visto["prompt"]
    assert plano["episodios"][0]["gancho"] in visto["prompt"]
    assert visto["roteiro"]["serie"] == "A escola travou"
    assert visto["roteiro"]["serie_numero"] == 2


def test_novelinha_produzida_do_zero_termina_na_pergunta_do_proximo(monkeypatch):
    visto, plano = _produzir_do_zero(monkeypatch)
    roteiro = visto["roteiro"]
    assert roteiro["formato"] == "novelinha"
    # é esta função que escolhe a última fala e o bloco final do vídeo
    fim = produtor._texto_do_cta(roteiro)
    assert fim == plano["episodios"][1]["gancho"]
    assert fim != roteiro["comentario"]


def test_criar_novelinha_grava_a_serie_nos_episodios(monkeypatch):
    banco.iniciar()

    async def plano_falso(*_a, **_k):
        return serie.limpar_plano(_plano(3))

    monkeypatch.setattr(roteirista, "planejar_serie", plano_falso)
    criados, plano = asyncio.run(episodios.criar_novelinha("a escola travou", episodios=3))
    assert plano["serie"] == "A escola travou"
    assert [e["serie_numero"] for e in criados] == [1, 2, 3]
    assert all(e["formato"] == "novelinha" and e["serie"] == "A escola travou" for e in criados)
    # cada episódio carrega a bíblia: é de lá que o roteiro tira o gancho de antes
    assert episodios.plano_da_serie(criados[1]["id"])["serie"] == "A escola travou"

def test_memoria_usa_revisao_e_isola_series_homonimas():
    from app.servicos import direcao
    banco.iniciar()
    def criar(numero, sid):
        return episodios.criar("A porta", formato="novelinha", serie_nome="O jogo",
                               serie_numero=numero, serie_id=sid)[0]
    primeiro, outro, segundo = criar(1, "a"), criar(1, "b"), criar(2, "a")
    for ep in (primeiro, outro):
        direcao.gravar_roteiro(ep["id"], {"cenas": [{}], "gancho": str(ep["id"]),
                              "continuidade": {"sabem": {"Mel": "Viu a chave"}, "pendencias": ["Abrir"]}})
    memoria = episodios.memoria_anterior(segundo)
    assert len(memoria) == 1 and memoria[0]["gancho"] == str(primeiro["id"])
    assert memoria[0]["continuidade"]["pendencias"] == ["Abrir"]
    assert episodios.memoria_anterior(primeiro) == []
