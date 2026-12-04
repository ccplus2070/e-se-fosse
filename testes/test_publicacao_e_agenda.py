"""PR 6: pedido → aprovação do Julio → envio, publishAt, e a agenda de 7 dias.
O upload é falso: nada vai ao YouTube."""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.servicos import agenda, galeria, trabalhos

from test_conformidade_e_roteiro import roteiro_bom


@pytest.fixture
def cliente():
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        yield c


@pytest.fixture
def produzido(cliente, monkeypatch):
    """Episódio com roteiro e vídeo prontos (conteúdo falso)."""
    monkeypatch.setattr(galeria, "_duracao", lambda arq: 50)
    eid = cliente.post("/api/agente/episodios", json={"tema": "E se o teste?"}).json()["episodio"]["id"]
    cliente.put(f"/api/agente/episodios/{eid}/roteiro", json={"roteiro": roteiro_bom()})
    _, pasta = trabalhos.roteiro_e_pasta(eid)
    saida = pasta / "saida"
    saida.mkdir(parents=True)
    (saida / "short.mp4").write_bytes(b"video-v1")
    (saida / "publicacao.json").write_text(json.dumps(
        {"titulo": "Seu professor repete tudo?", "descricao": "Animação original.", "hashtags": ["#humor"]}), "utf-8")
    _conferir_antes_de_publicar(eid)
    return eid, pasta


def _conferir_antes_de_publicar(eid):
    """O Julio marca o que confere à mão na lista "Antes de publicar" (a trava continua valendo)."""
    from app.servicos import antes_de_publicar
    for item in antes_de_publicar.conferir(eid)["itens"]:
        if item["estado"] == "mao":
            antes_de_publicar.marcar(eid, item["id"], True)


class YouTubeFalso:
    def __init__(self):
        self.enviados = []

    def videos(self):
        falso = self

        class V:
            def insert(self, part, body, media_body):
                falso.enviados.append(body)

                class P:
                    def next_chunk(self):
                        return None, {"id": "VIDEO123"}
                return P()
        return V()


@pytest.fixture
def youtube(monkeypatch):
    import publicar
    yt = YouTubeFalso()
    monkeypatch.setattr(publicar, "_servico", lambda: yt)
    return yt


def _pedir(cliente, eid, **corpo):
    return cliente.post(f"/api/agente/episodios/{eid}/publicacao/pedidos", json={"formato": "short", **corpo})


# --------------------------------------------------------------- pedido
def test_pedido_grava_o_hash(cliente, produzido):
    eid, _ = produzido
    r = _pedir(cliente, eid)
    assert r.status_code == 201
    p = r.json()["pedido"]
    assert p["estado"] == "aguardando_aprovacao"
    assert p["video_sha256"] == hashlib.sha256(b"video-v1").hexdigest()
    ev = cliente.get("/api/agente/eventos?tipos=publicacao.*").json()["eventos"]
    assert ev[-1]["tipo"] == "publicacao.pedida"


def test_pedido_do_completo_recusa_youtube(cliente, produzido):
    eid, pasta = produzido
    saida = pasta / "saida"
    (saida / "completo.mp4").write_bytes(b"completo-v1")
    (saida / "publicacao-completo.json").write_text(json.dumps({
        "titulo": "A escola travou — a novelinha completa (3 episódios)",
        "descricao": "A série inteira.", "hashtags": ["#novelinha"]}), "utf-8")

    r = cliente.post(f"/api/agente/episodios/{eid}/publicacao/pedidos",
                     json={"formato": "completo"})
    assert r.status_code == 422
    assert r.json()["erro"]["codigo"] == "DESTINO_BLOQUEADO"


def test_publico_sem_auditoria_da_422(cliente, produzido):
    eid, _ = produzido
    r = _pedir(cliente, eid, privacidade="public")
    assert r.status_code == 422 and "auditoria" in r.json()["erro"]["mensagem"]
    r = _pedir(cliente, eid, privacidade="private", publicar_em="2030-01-01T08:00-03:00")
    assert r.status_code == 422           # agendamento também conta como ir ao ar


def test_publico_com_auditoria_pode_pedir(cliente, produzido, ajustes):
    ajustes(youtube={"auditoria_aprovada": True})
    eid, _ = produzido
    assert _pedir(cliente, eid, privacidade="public").status_code == 201


# --------------------------------------------------------------- aprovação
def test_agente_nao_aprova(cliente, produzido):
    eid, _ = produzido
    p = _pedir(cliente, eid).json()["pedido"]
    r = cliente.post(f"/api/agente/episodios/{eid}/publicacao/pedidos/{p['id']}/aprovar",
                     json={"video_sha256": p["video_sha256"]})
    assert r.status_code == 403 and r.json()["erro"]["codigo"] == "APROVACAO_HUMANA"


def test_aprovar_com_hash_errado_da_409(cliente, produzido):
    eid, _ = produzido
    p = _pedir(cliente, eid).json()["pedido"]
    r = cliente.post(f"/api/episodios/{eid}/publicacao/pedidos/{p['id']}/aprovar", json={"video_sha256": "0" * 64})
    assert r.status_code == 409 and r.json()["erro"]["codigo"] == "HASH_DIFERENTE"


def test_julio_aprova_e_grava_o_arquivo_de_aprovacao(cliente, produzido):
    eid, pasta = produzido
    p = _pedir(cliente, eid).json()["pedido"]
    r = cliente.post(f"/api/episodios/{eid}/publicacao/pedidos/{p['id']}/aprovar",
                     json={"video_sha256": p["video_sha256"]})
    assert r.status_code == 200 and r.json()["estado"] == "aprovado"
    aprov = json.loads((pasta / "saida" / "aprovacao-short.json").read_text("utf-8"))
    assert aprov["video_sha256"] == p["video_sha256"] and aprov["pedido"] == p["id"]


def test_video_renderizado_de_novo_invalida(cliente, produzido):
    eid, pasta = produzido
    p = _pedir(cliente, eid).json()["pedido"]
    (pasta / "saida" / "short.mp4").write_bytes(b"video-v2")
    r = cliente.post(f"/api/episodios/{eid}/publicacao/pedidos/{p['id']}/aprovar",
                     json={"video_sha256": p["video_sha256"]})
    assert r.status_code == 409 and r.json()["erro"]["codigo"] == "VIDEO_MUDOU"
    pedidos = cliente.get(f"/api/agente/episodios/{eid}/publicacao").json()["pedidos"]
    assert pedidos[0]["estado"] == "invalidado"


# --------------------------------------------------------------- envio
def test_enviar_sem_aprovacao_da_403(cliente, produzido):
    eid, _ = produzido
    p = _pedir(cliente, eid).json()["pedido"]
    r = cliente.post(f"/api/agente/episodios/{eid}/publicacao/pedidos/{p['id']}/enviar")
    assert r.status_code == 403 and r.json()["erro"]["codigo"] == "PEDIDO_NAO_APROVADO"


def test_envio_aprovado_sobe_privado_e_nunca_para_criancas(cliente, produzido, youtube):
    eid, _ = produzido
    p = _pedir(cliente, eid).json()["pedido"]
    cliente.post(f"/api/episodios/{eid}/publicacao/pedidos/{p['id']}/aprovar",
                 json={"video_sha256": p["video_sha256"]})
    r = cliente.post(f"/api/agente/episodios/{eid}/publicacao/pedidos/{p['id']}/enviar")
    assert r.status_code == 202
    for _ in range(50):
        estado = cliente.get(f"/api/agente/episodios/{eid}/publicacao").json()["pedidos"][0]["estado"]
        if estado in ("enviado", "falhou"):
            break
        time.sleep(0.1)
    assert estado == "enviado"
    assert youtube.enviados[0]["status"] == {"privacyStatus": "private", "selfDeclaredMadeForKids": False,
                                             "containsSyntheticMedia": False}
    assert cliente.get(f"/api/agente/episodios/{eid}").json()["episodio"]["youtube_id"] == "VIDEO123"


def test_publish_at_vai_privado_com_data(produzido):
    import publicar
    corpo = publicar.corpo_do_upload({"titulo": "t", "descricao": "d"}, "public", "2030-01-02T08:00-03:00")
    assert corpo["status"]["privacyStatus"] == "private"
    assert corpo["status"]["publishAt"] == "2030-01-02T08:00:00-03:00"
    for priv in ("private", "unlisted", "public"):
        assert publicar.corpo_do_upload({"titulo": "t", "descricao": "d"}, priv)["status"][
            "selfDeclaredMadeForKids"] is False


def test_rota_antiga_nao_deixa_o_agente_publicar(cliente, produzido, monkeypatch):
    monkeypatch.setenv("ESTUDIO_TOKEN", "a")
    eid, _ = produzido
    r = cliente.post(f"/api/episodios/{eid}/publicar", json={"formato": "short", "privacidade": "private"},
                     headers={"X-Estudio-Token": "a"})
    assert r.status_code == 403 and r.json()["erro"]["codigo"] == "PUBLICAR_POR_PEDIDO"


def test_cancelar_pedido(cliente, produzido):
    eid, _ = produzido
    p = _pedir(cliente, eid).json()["pedido"]
    r = cliente.post(f"/api/agente/episodios/{eid}/publicacao/pedidos/{p['id']}/cancelar")
    assert r.status_code == 200 and r.json()["pedido"]["estado"] == "cancelado"


# --------------------------------------------------------------- agenda
def test_agenda_vazia_tem_7_buracos(cliente):
    r = cliente.get("/api/agente/agenda?dias=7").json()
    assert r["regra10"]["status"] == "violada" and len(r["buracos"]) == 7


def test_agendar_passado_e_vaga_ocupada(cliente):
    a = cliente.post("/api/agente/episodios", json={"tema": "E se A?"}).json()["episodio"]["id"]
    b = cliente.post("/api/agente/episodios", json={"tema": "E se B?"}).json()["episodio"]["id"]
    passado = (datetime.now() - timedelta(days=1)).isoformat(timespec="minutes")
    assert cliente.put(f"/api/agente/episodios/{a}/agenda", json={"publicar_em": passado}).status_code == 400
    futuro = (datetime.now() + timedelta(days=2)).replace(hour=8, minute=0).isoformat(timespec="minutes")
    r = cliente.put(f"/api/agente/episodios/{a}/agenda", json={"publicar_em": futuro})
    assert r.status_code == 200 and r.json()["publicar_em"][-6] in "+-"
    r = cliente.put(f"/api/agente/episodios/{b}/agenda", json={"publicar_em": futuro})
    assert r.status_code == 409 and r.json()["erro"]["codigo"] == "VAGA_OCUPADA"
    assert cliente.put(f"/api/agente/episodios/{a}/agenda", json={"limpar": True}).json()["publicar_em"] is None


def test_sugestao_igual_a_do_piloto(cliente):
    import piloto
    from app import banco
    eid = cliente.post("/api/agente/episodios", json={"tema": "E se pronto?"}).json()["episodio"]["id"]
    with banco.conectar() as con:
        con.execute("UPDATE episodio SET status = 'pronto' WHERE id = ?", (eid,))
    sug = cliente.get("/api/agente/agenda").json()["sugestao"][0]
    esperado = agenda.com_fuso(piloto.proximo_horario(False).isoformat(timespec="minutes"))
    assert sug["publicar_em"] == esperado

def test_destinos_do_episodio_respeitam_serie_e_configuracao(tmp_path):
    from app import config
    from app.erros import ErroEstudio
    from app.servicos import destinos

    ep = {"formato": "novelinha"}
    destinos.conferir("tiktok", "short", tmp_path, ep)
    config.salvar({"canal": {"destinos": {"serie": {"tiktok": False, "youtube": True}}}})
    for rede in ("youtube", "tiktok"):
        with pytest.raises(ErroEstudio, match="Destino bloqueado"):
            destinos.conferir(rede, "short", tmp_path, ep)
    destinos.conferir("youtube", "short", tmp_path, {"formato": "sketch"})


def test_rascunho_720p_nao_vai_para_o_youtube(cliente, produzido, monkeypatch):
    """O rascunho (720x1280) fica no mesmo short.mp4: abaixo de 1080p o pedido é recusado."""
    from app.servicos import publicacao
    eid, _ = produzido
    monkeypatch.setattr(publicacao, "resolucao", lambda video: (720, 1280))
    r = cliente.post(f"/api/agente/episodios/{eid}/publicacao/pedidos", json={"formato": "short"})
    assert r.status_code == 422 and r.json()["erro"]["codigo"] == "VIDEO_ABAIXO_1080P"
    laudo = cliente.get(f"/api/agente/episodios/{eid}/laudo").json()
    assert not laudo["pronto_para_pedir_publicacao"] and any("1080p" in m for m in laudo["motivos"])
    monkeypatch.setattr(publicacao, "resolucao", lambda video: (1080, 1920))
    assert cliente.post(f"/api/agente/episodios/{eid}/publicacao/pedidos", json={"formato": "short"}).status_code == 201


def test_resolucao_lida_do_video_de_verdade(tmp_path):
    import subprocess
    from app.servicos import montagem, publicacao
    mp4 = tmp_path / "short.mp4"
    subprocess.run([montagem.ffmpeg(), "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=720x1280:rate=10",
                    "-t", "1", "-pix_fmt", "yuv420p", str(mp4)], check=True)
    assert publicacao.resolucao(mp4) == (720, 1280)
    import pytest as _pytest
    from app.erros import ErroEstudio
    with _pytest.raises(ErroEstudio):
        publicacao.conferir_resolucao(mp4)
