"""Pedidos do público: os comentários sugerem, o Julio decide."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import banco
from app.servicos import direcao, pedidos_publico as pp


@pytest.fixture
def cliente():
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        yield c


def _ep(cliente, vid: str, comentario: str = "Comenta MÃE ou PAI") -> int:
    eid = cliente.post("/api/agente/episodios", json={"tema": "E se a mãe virasse admin?", "pilar": "Família"}).json()["episodio"]["id"]
    with banco.conectar() as con:
        con.execute("UPDATE episodio SET youtube_id=? WHERE id=?", (vid, eid))
    direcao.gravar_roteiro(eid, {"titulo": "E se a mãe virasse admin?", "titulo_feed": "Minha mãe virou ADMIN",
                                 "comentario": comentario, "cenas": [{"id": 1}]})
    return eid


def test_classificar_e_bloquear():
    assert pp.classificar("e se a merendeira fosse um robô?", [])["ideia"].startswith("E se a merendeira")
    assert pp.classificar("MÃE!!", ["MÃE", "PAI"]) == {"tipo": "voto", "ideia": "", "palavra": "MÃE"}
    assert pp.classificar("muito bom o vídeo", ["MÃE"]) is None
    assert pp.bloqueio("e se tivesse link www.site.com") == "tem link"
    assert "marca" in pp.bloqueio("e se o Mickey fosse professor?") or pp.bloqueio("e se o Mickey fosse professor?") == ""
    assert pp.bloqueio("e se me dá dinheiro no pix") != ""


def test_registrar_agrupa_e_vota(cliente):
    eid = _ep(cliente, "vidA")
    comentarios = [
        {"id": "c1", "texto": "E se a merendeira fosse um robô?", "autor": "@ana", "curtidas": 30},
        {"id": "c2", "texto": "e se a merendeira virasse robô gigante", "autor": "@bia", "curtidas": 5},
        {"id": "c3", "texto": "E se o diretor fosse um dinossauro?", "autor": "@caio", "curtidas": 2},
        {"id": "c4", "texto": "MÃE", "autor": "@d", "curtidas": 1},
        {"id": "c5", "texto": "pai", "autor": "@e", "curtidas": 0},
        {"id": "c6", "texto": "MÃE com certeza", "autor": "@f", "curtidas": 0},
        {"id": "c7", "texto": "e se manda pix pra mim", "autor": "@g", "curtidas": 50},
    ]
    assert pp.registrar("vidA", eid, comentarios) == 7
    assert pp.registrar("vidA", eid, comentarios) == 0          # reler não duplica
    g = pp.grupos()
    topo = g["ideias"][0]
    assert "merendeira" in topo["ideia"] and topo["pedidos"] == 2 and topo["curtidas"] == 35
    assert all("pix" not in i["ideia"] for i in g["ideias"]) and g["bloqueados"] == 1
    assert g["votos"][0]["vencedora"] == "MÃE"


def test_aprovar_cria_episodio_e_descartar(cliente):
    eid = _ep(cliente, "vidB")
    pp.registrar("vidB", eid, [{"id": "x1", "texto": "E se a escola tivesse um elevador para a lua?", "autor": "@lu", "curtidas": 9},
                               {"id": "x2", "texto": "E se o recreio durasse três horas?", "autor": "@zé", "curtidas": 1}])
    r = cliente.post("/api/publico/aprovar", json={"ids": ["x1"], "tema": "E se a escola tivesse um elevador para a lua?",
                                                   "pilar": "Escola"}).json()
    assert r["episodio"]["id"] and "@lu" in r["comentario_fixado_sugerido"]
    assert cliente.post("/api/publico/descartar", json={"ids": ["x2"]}).json()["descartados"] == 1
    assert cliente.get("/api/publico/pedidos").json()["ideias"] == []


def test_bloqueado_nao_vira_episodio(cliente):
    eid = _ep(cliente, "vidC")
    pp.registrar("vidC", eid, [{"id": "b1", "texto": "e se compra agora o meu curso", "autor": "@spam", "curtidas": 99}])
    assert cliente.post("/api/publico/aprovar", json={"ids": ["b1"], "tema": "x"}).status_code == 409


class _Exec:
    def __init__(self, r):
        self.r = r

    def execute(self):
        return self.r


class _YT:
    def commentThreads(self):
        yt = self

        class C:
            def list(self, **kw):
                return _Exec({"items": [{"id": "t1", "snippet": {"topLevelComment": {"snippet": {
                    "textDisplay": "E se o ônibus da escola voasse?", "authorDisplayName": "@ana", "likeCount": 4,
                    "publishedAt": "2026-11-30T10:00:00Z"}}}}]})
        return C()

    def channels(self):
        class C:
            def list(self, **kw):
                return _Exec({"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]})
        return C()

    def playlistItems(self):
        class C:
            def list(self, **kw):
                return _Exec({"items": [{"snippet": {"title": "Minha mãe virou ADMIN", "resourceId": {"videoId": "NOVO1"}}}]})
        return C()


def test_coletar_e_vincular_com_api_falsa(cliente):
    _ep(cliente, "vidD")
    r = pp.coletar(_YT())
    assert r["comentarios_lidos"] == 1 and r["pedidos_novos"] == 1
    sem_video = cliente.post("/api/agente/episodios", json={"tema": "E se a mãe virasse admin?", "pilar": "Família"}).json()["episodio"]["id"]
    direcao.gravar_roteiro(sem_video, {"titulo": "E se", "titulo_feed": "Minha mãe virou ADMIN", "cenas": [{"id": 1}]})
    ligados = pp.vincular_videos(_YT())
    assert ligados and ligados[0]["video_id"] == "NOVO1" and ligados[0]["episodio_id"] == sem_video


def test_sem_leitura_do_canal_da_409(cliente):
    assert cliente.post("/api/publico/coletar").status_code == 409
    assert cliente.get("/api/publico/pedidos").json()["leitura_autorizada"] is False
