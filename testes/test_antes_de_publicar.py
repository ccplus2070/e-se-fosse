"""Antes de publicar: lista anti-desmonetização que trava a aprovação."""
from __future__ import annotations

import json

import pytest

from app import banco, config
from app.servicos import antes_de_publicar as adp
from app.servicos import episodios


@pytest.fixture(autouse=True)
def _sem_pacote(monkeypatch):
    monkeypatch.setattr(adp, "_regras_pacote", lambda eid: {})
    from app.servicos import biblioteca_som
    monkeypatch.setattr(biblioteca_som, "situacao", lambda: {"bloqueados": []})


def _ep(titulo="E se o recreio durasse o dia todo?", molde=None, cenarios=("patio",), elenco=("Léo",),
        modelo="e-se-fosse", publicar_em=None, video=b"v1") -> int:
    banco.iniciar()
    ep, _ = episodios.criar(titulo, modelo=modelo, elenco=list(elenco))
    eid = ep["id"]
    roteiro = {"titulo": titulo, "molde": molde or {"estrutura": f"e{eid}", "abertura": "a", "final": "f"},
               "cenas": [{"id": i + 1, "cenario": c, "falas": []} for i, c in enumerate(cenarios)]}
    with banco.conectar() as con:
        con.execute("UPDATE episodio SET roteiro = ?, publicar_em = ? WHERE id = ?",
                    (json.dumps(roteiro, ensure_ascii=False), publicar_em, eid))
    if video is not None:
        pasta = config.EPISODIOS / f"ep{eid:03d}-teste"
        (pasta / "saida").mkdir(parents=True, exist_ok=True)
        (pasta / "saida" / "short.mp4").write_bytes(video)
    return eid


def _estado(eid, item):
    return next(i for i in adp.conferir(eid)["itens"] if i["id"] == item)


def _aprovar_roteiro(eid):
    from app.servicos import checkpoints
    checkpoints._gravar(eid, "roteiro", "aprovado", "julio")


def test_itens_a_mao_seguram_aprovacao():
    eid = _ep()
    _aprovar_roteiro(eid)
    assert adp.conferir(eid)["pode_aprovar"] is False
    adp.marcar(eid, "tres_videos", True)
    assert adp.conferir(eid)["pode_aprovar"] is False
    r = adp.marcar(eid, "titulo_capa", True)
    assert r["pode_aprovar"] is True


def test_revisado_com_checkpoint_ok_sem_ele_vira_mao():
    eid = _ep()
    assert _estado(eid, "revisado")["estado"] == "mao"
    adp.marcar(eid, "revisado", True)
    assert _estado(eid, "revisado")["marcado"] is True
    _aprovar_roteiro(eid)
    assert _estado(eid, "revisado")["estado"] == "ok"


def test_mesmo_molde_que_episodio_anterior_e_problema():
    _ep("E se chovesse pipoca?", molde={"estrutura": "x", "abertura": "y", "final": "z"})
    eid = _ep("E se a escola flutuasse?", molde={"estrutura": "x", "abertura": "y", "final": "z"})
    it = _estado(eid, "nao_repetido")
    assert it["estado"] == "mao" and it["marcado"] is False and "estrutura" in it["motivo"]
    adp.marcar(eid, "nao_repetido", True)            # o Julio olhou e decidiu que está diferente
    assert _estado(eid, "nao_repetido")["marcado"] is True


def test_titulo_que_comeca_igual_pede_olhar():
    _ep("E se chovesse pipoca na escola?")
    eid = _ep("E se chovesse pipoca na escola inteira?")
    assert _estado(eid, "nao_repetido")["estado"] == "mao"


def test_titulos_com_e_se_o_nao_sao_repetidos():
    _ep("E se o recreio durasse o dia todo?")
    eid = _ep("E se o professor virasse criança?")
    assert _estado(eid, "nao_repetido")["estado"] == "ok"


def test_outro_modelo_nao_conta_na_repeticao():
    _ep("E se chovesse pipoca?", molde={"estrutura": "x", "abertura": "y", "final": "z"}, modelo="nanquim")
    eid = _ep("E se a escola flutuasse?", molde={"estrutura": "x", "abertura": "y", "final": "z"})
    assert _estado(eid, "nao_repetido")["estado"] == "ok"


def test_mesmos_cenarios_e_elenco_do_anterior_e_problema():
    _ep("E se chovesse pipoca?", cenarios=("patio", "sala"), elenco=("Léo", "Bia"))
    eid = _ep("Um dia sem professor", cenarios=("sala", "patio"), elenco=("Bia", "Léo"))
    assert _estado(eid, "cenas_mudam")["estado"] == "mao"
    eid2 = _ep("A cantina mágica", cenarios=("cantina",), elenco=("Bia", "Léo"))
    assert _estado(eid2, "cenas_mudam")["estado"] == "ok"


def test_som_bloqueado_ou_regra19_e_problema(monkeypatch):
    eid = _ep()
    assert _estado(eid, "som_licenca")["estado"] == "ok"
    monkeypatch.setattr(adp, "_regras_pacote", lambda e: {19: "erro"})
    assert _estado(eid, "som_licenca")["estado"] == "problema"
    from app.servicos import biblioteca_som
    monkeypatch.setattr(adp, "_regras_pacote", lambda e: {})
    monkeypatch.setattr(biblioteca_som, "situacao", lambda: {"bloqueados": [{"nome": "trilha-x"}]})
    assert "trilha-x" in _estado(eid, "som_licenca")["motivo"]


def test_marca_registrada_e_problema(monkeypatch):
    eid = _ep()
    monkeypatch.setattr(adp, "_regras_pacote", lambda e: {2: "erro"})
    assert _estado(eid, "sem_marca")["estado"] == "problema"


def test_feito_para_criancas_marcado_e_problema():
    eid = _ep()
    assert _estado(eid, "feito_criancas")["estado"] == "ok"
    cfg = config.carregar()
    cfg["canal"]["feito_para_criancas"] = True
    config.salvar(cfg)
    assert _estado(eid, "feito_criancas")["estado"] == "problema"


def test_sintetico_e_trecho_alheio_ok():
    eid = _ep()
    assert _estado(eid, "sintetico")["estado"] == "ok"
    assert _estado(eid, "sem_trecho_alheio")["estado"] == "ok"


def test_dois_shorts_no_mesmo_dia_e_problema():
    _ep("Primeiro", publicar_em="2030-01-08T08:00")      # 08/01/2030 é terça (não é dia de longo)
    eid = _ep("Segundo", publicar_em="2030-01-08T12:00")
    assert _estado(eid, "ritmo")["estado"] == "problema"
    eid3 = _ep("Terceiro", publicar_em="2030-01-09T08:00")
    assert _estado(eid3, "ritmo")["estado"] == "ok"


def test_marca_apagada_quando_video_muda():
    eid = _ep()
    adp.marcar(eid, "tres_videos", True)
    assert _estado(eid, "tres_videos")["marcado"] is True
    (config.EPISODIOS / f"ep{eid:03d}-teste" / "saida" / "short.mp4").write_bytes(b"v2")
    assert _estado(eid, "tres_videos")["marcado"] is False


def test_marcar_item_automatico_recusa():
    eid = _ep()
    with pytest.raises(ValueError):
        adp.marcar(eid, "sem_marca", True)


def _cliente():
    from fastapi.testclient import TestClient

    from app.main import app
    return TestClient(app, base_url="http://127.0.0.1:8810")


def test_rotas():
    eid = _ep()
    c = _cliente()
    r = c.get(f"/api/episodios/{eid}/antes-de-publicar")
    assert r.status_code == 200 and len(r.json()["itens"]) == len(adp.ITENS)
    r = c.put(f"/api/episodios/{eid}/antes-de-publicar/tres_videos", json={"marcado": True})
    assert r.status_code == 200
    assert next(i for i in r.json()["itens"] if i["id"] == "tres_videos")["marcado"] is True
    assert c.put(f"/api/episodios/{eid}/antes-de-publicar/sem_marca", json={"marcado": True}).status_code == 400


def test_aprovar_publicacao_travado_409(monkeypatch):
    from app.erros import ErroEstudio
    from app.servicos import galeria, publicacao
    eid = _ep()
    monkeypatch.setattr(galeria, "_duracao", lambda arq: 50)
    monkeypatch.setattr(publicacao, "conferir_resolucao", lambda video: None)
    monkeypatch.setattr(publicacao, "_so_julio", lambda papel: None)
    sha = adp.sha_do_video(eid)
    monkeypatch.setattr(publicacao, "_ler", lambda pid, eid=None: {"estado": "aguardando_aprovacao",
                                                                 "formato": "short", "video_sha256": sha,
                                                                 "titulo": "t"})
    monkeypatch.setattr(publicacao, "_video", lambda e, f: config.EPISODIOS / f"ep{eid:03d}-teste" / "saida" / "short.mp4")
    with pytest.raises(ErroEstudio) as e:
        publicacao.aprovar(eid, 1, sha, "julio")
    assert e.value.status == 409 and e.value.codigo == "ANTES_DE_PUBLICAR"
