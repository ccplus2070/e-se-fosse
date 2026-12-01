"""Portal de análises: diagnóstico de 48 h, normal do canal, prisão, degrau, experimento e coleta."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import banco, config
from app.servicos import analises, metricas_youtube, roteirista


@pytest.fixture
def cliente():
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        yield c


def _episodio(cliente, vid: str, dias_atras: int, pilar: str = "Família") -> int:
    eid = cliente.post("/api/agente/episodios", json={"tema": f"E se {vid}?", "pilar": pilar}).json()["episodio"]["id"]
    quando = (datetime.now() - timedelta(days=dias_atras)).isoformat(timespec="minutes")
    with banco.conectar() as con:
        con.execute("UPDATE episodio SET youtube_id=?, publicar_em=? WHERE id=?", (vid, quando, eid))
    return eid


def test_diagnostico_48h():
    assert analises.diagnostico({"idade_h": 10})["tipo"] == "aguardar"
    assert analises.diagnostico({"idade_h": 60, "continuaram_pct": 0.62})["tipo"] == "comeco"
    meio = analises.diagnostico({"idade_h": 60, "continuaram_pct": 0.79, "duracao_media_pct": 0.55,
                                 "degrau": {"segundo": 21.0, "na_tela": "Léo: se inscreve!"}})
    assert meio["tipo"] == "meio" and "21.0 s" in meio["texto"]
    assert analises.diagnostico({"idade_h": 60, "continuaram_pct": 0.81, "duracao_media_pct": 0.95,
                                 "comentarios_por_mil": 0.2})["tipo"] == "acao"
    assert analises.diagnostico({"idade_h": 60, "continuaram_pct": 0.82, "duracao_media_pct": 0.95,
                                 "comentarios_por_mil": 9})["tipo"] == "bom"


def test_degrau_acha_a_queda_do_segundo_21():
    # vídeo de 49 s: retenção estável em 72% e cai para 30% em ~2 s no segundo 21
    pontos = [[i / 100, 0.95 - i * 0.002] for i in range(0, 40)]
    pontos += [[0.43, 0.72], [0.44, 0.55], [0.46, 0.30]]
    pontos += [[i / 100, 0.29] for i in range(47, 101)]
    d = analises.degrau(pontos, 49.0)
    assert d and 20 <= d["segundo"] <= 22 and d["queda"] > 0.3


def test_portal_normal_outlier_prisao_e_experimento(cliente):
    eids = [_episodio(cliente, f"v{i}", 10 - i) for i in range(5)]
    hoje = date.today().isoformat()
    views = [900, 950, 980, 870, 30000]
    for i, eid in enumerate(eids[:4]):
        cliente.post("/api/analises/metricas", json={"episodio_id": eid, "data": hoje, "views": views[i],
                                                     "comentarios": 1, "continuaram_pct": 64})
    r = cliente.get("/api/analises").json()
    assert any("Prisão" in a["titulo"] for a in r["alertas"])
    cliente.post("/api/analises/metricas", json={"episodio_id": eids[4], "data": hoje, "views": views[4],
                                                 "comentarios": 300, "continuaram_pct": 0.82})
    r = cliente.get("/api/analises").json()
    topo = next(v for v in r["videos"] if v["episodio_id"] == eids[4])
    assert topo["multiplicador"] >= 3 and topo["continuaram_pct"] == pytest.approx(0.82)
    assert topo["diagnostico"]["tipo"] == "bom"
    assert any("Outlier" in a["titulo"] for a in r["alertas"])
    # ficha do experimento: uma variável só, da lista
    ruim = cliente.post(f"/api/analises/experimento/{eids[4]}", json={"variavel": "tudo", "hipotese": "x"})
    assert ruim.status_code == 400
    ok = cliente.post(f"/api/analises/experimento/{eids[4]}",
                      json={"variavel": "tema", "hipotese": "família sobe o continuaram"}).json()
    assert ok["experimento"]["variavel"] == "tema"
    cliente.post(f"/api/analises/experimento/{eids[4]}", json={"resultado_d2": "82%"})
    assert analises.experimento(eids[4])["hipotese"] == "família sobe o continuaram"


def test_portal_compara_formato_e_serie(cliente):
    sk = _episodio(cliente, "vsk", 10)
    # o episódio 2 publicado antes do 1: a lista da série tem de sair na ordem do gancho
    e2 = _episodio(cliente, "vn2", 8, "Escola")
    e1 = _episodio(cliente, "vn1", 9, "Escola")
    with banco.conectar() as con:
        con.execute("UPDATE episodio SET formato='novelinha', serie='A escola travou', "
                    "serie_numero=1 WHERE id=?", (e1,))
        con.execute("UPDATE episodio SET formato='novelinha', serie='A escola travou', "
                    "serie_numero=2 WHERE id=?", (e2,))
    hoje = date.today().isoformat()
    for eid, views, cont in ((sk, 1000, 0.60), (e1, 500, 0.85), (e2, 900, 0.88)):
        cliente.post("/api/analises/metricas", json={"episodio_id": eid, "data": hoje,
                                                     "views": views, "continuaram_pct": cont})
    r = cliente.get("/api/analises").json()
    # o sketch é a régua: a novelinha só se paga se passar dele
    formatos = {f["formato"]: f for f in r["formatos"]}
    assert [f["formato"] for f in r["formatos"]][0] == "sketch"
    assert formatos["sketch"]["episodios"] == 1 and formatos["novelinha"]["episodios"] == 2
    assert formatos["novelinha"]["mediana_continuaram"] == pytest.approx(0.865)
    # e a série vem episódio por episódio, na ordem do gancho
    [serie] = r["series"]
    assert serie["serie"] == "A escola travou" and serie["episodios"] == 2
    assert [e["numero"] for e in serie["por_episodio"]] == [1, 2]
    assert serie["por_episodio"][1]["continuaram_pct"] == pytest.approx(0.88)


def test_curva_cruza_com_a_fala_na_tela(cliente):
    eid = _episodio(cliente, "vcurva", 5)
    pasta = config.EPISODIOS / f"ep{eid:03d}-teste" / "saida"
    pasta.mkdir(parents=True)
    linha = [{"tipo": "quadro0", "inicio": 0, "fim": 0.9},
             {"tipo": "cena", "cena": 1, "inicio": 0.9, "fim": 49.0, "descricao": "",
              "falas": [{"personagem": "Léo", "texto": "Se inscreve no canal!", "inicio": 20.5, "fim": 23.0}]}]
    (pasta / "linha.json").write_text(json.dumps(linha), "utf-8")
    pontos = [[i / 100, 0.9] for i in range(0, 42)] + [[0.43, 0.72], [0.45, 0.3]] + \
             [[i / 100, 0.29] for i in range(46, 101)]
    assert cliente.post("/api/analises/curva", json={"episodio_id": eid, "pontos": pontos}).json()["ok"]
    v = next(v for v in cliente.get("/api/analises").json()["videos"] if v["episodio_id"] == eid)
    assert v["degrau"] and "Se inscreve" in v["degrau"]["na_tela"]


class _Consulta:
    def __init__(self, resp):
        self.resp = resp

    def execute(self):
        return self.resp


class _Relatorios:
    def query(self, **kw):
        dim = kw.get("dimensions")
        if dim == "day":
            cols = ["day"] + kw["metrics"].split(",")
            linha = ["2026-11-28", 1000, 600, 48, 97, 50, 10, 4, 7] + ([800] if "engagedViews" in kw["metrics"] else [])
            return _Consulta({"columnHeaders": [{"name": c} for c in cols], "rows": [linha]})
        if dim == "elapsedVideoTimeRatio":
            return _Consulta({"columnHeaders": [{"name": "elapsedVideoTimeRatio"}, {"name": "audienceWatchRatio"}],
                              "rows": [[i / 10, 1.0 - i * 0.05] for i in range(1, 11)]})
        return _Consulta({"columnHeaders": [{"name": "insightTrafficSourceType"}, {"name": "views"}],
                          "rows": [["SHORTS", 900], ["YT_SEARCH", 100]]})


class _YT:
    def reports(self):
        return _Relatorios()


def test_sincronizar_com_api_falsa(cliente):
    eid = _episodio(cliente, "vapi", 4)
    r = metricas_youtube.sincronizar(28, yt=_YT())
    assert r["dias"] == 1 and r["curvas"] == 1
    v = next(v for v in analises.painel()["videos"] if v["episodio_id"] == eid)
    assert v["views"] == 1000 and v["compartilhamentos"] == 4 and v["views_engajadas"] == 800
    assert v["trafego_feed_pct"] == pytest.approx(0.9)
    assert v["duracao_media_pct"] == pytest.approx(0.97)


def test_sem_autorizacao_da_409(cliente):
    assert cliente.post("/api/analises/sincronizar").status_code == 409


def test_boas_praticas_do_roteiro():
    r = {"titulo": "E se a sua mãe virasse admin?", "titulo_feed": "Sua mãe virou ADMIN da casa #humor",
         "comentario": "Comenta admin",
         "cenas": [{"falas": [{"texto": "Hoje a escola acordou estranha."}]}]}
    avisos = roteirista.conferir_boas_praticas(r)
    assert "#" not in r["titulo_feed"]
    assert r["comentario"] == "Comenta ADMIN"
    assert any("1ª fala" in a for a in avisos)
    assert r["titulos_teste"][0] == r["titulo_feed"] and len(r["titulos_teste"]) == 2
