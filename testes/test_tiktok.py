"""TikTok: login (OAuth v2), renovação do token e envio do rascunho, com o TikTok simulado."""
from __future__ import annotations

import json
import time
import urllib.parse

import httpx
import pytest

from app import config
from app.erros import ErroEstudio
from app.servicos import tiktok


@pytest.fixture
def chaves():
    config.guardar_segredo("tiktok_client_key", "CK")
    config.guardar_segredo("tiktok_client_secret", "CS")


def _cliente(registro):
    def responder(req: httpx.Request) -> httpx.Response:
        registro.append(req)
        if req.url.path.endswith("/oauth/token/"):
            corpo = urllib.parse.parse_qs(req.content.decode())
            assert corpo["client_key"] == ["CK"] and corpo["client_secret"] == ["CS"]
            return httpx.Response(200, json={"access_token": "AT", "refresh_token": "RT", "expires_in": 86400,
                                             "open_id": "o1", "scope": "user.info.basic,video.upload"})
        if req.url.path.endswith("/user/info/"):
            return httpx.Response(200, json={"data": {"user": {"display_name": "Tá, E Se Fosse!"}}})
        if req.url.path.endswith("/inbox/video/init/"):
            assert req.headers["Authorization"] == "Bearer AT"
            return httpx.Response(200, json={"data": {"publish_id": "p123", "upload_url": "https://upload.test/x"},
                                             "error": {"code": "ok"}})
        if req.url.host == "upload.test":
            assert req.headers["Content-Range"].startswith("bytes 0-")
            return httpx.Response(201)
        return httpx.Response(404)
    return httpx.Client(transport=httpx.MockTransport(responder))


def test_sem_chaves_da_erro_claro():
    with pytest.raises(ErroEstudio) as e:
        tiktok.link_de_login()
    assert e.value.codigo == "TIKTOK_SEM_CHAVES"


def test_login_completo(chaves):
    url = tiktok.link_de_login()
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert q["redirect_uri"] == [tiktok.RETORNO] and "video.upload" in q["scope"][0]
    reg = []
    e = tiktok.receber_codigo("CODE", q["state"][0], _cliente(reg))
    assert e["conectado"] and e["conta"] == "Tá, E Se Fosse!"
    # o mesmo state não vale duas vezes (CSRF)
    with pytest.raises(ErroEstudio):
        tiktok.receber_codigo("CODE", q["state"][0], _cliente([]))


def test_envio_de_rascunho(chaves, monkeypatch, tmp_path):
    from app.servicos import publicacao
    video = tmp_path / "short.mp4"
    video.write_bytes(b"\x00" * 2048)
    (tmp_path / "saida").mkdir()
    (tmp_path / "saida" / "publicacao.json").write_text(json.dumps(
        {"titulo": "Minha mãe virou ADMIN", "comentario_fixado": "Comenta MÃE ou PAI", "hashtags": ["#humor"]}), "utf-8")
    monkeypatch.setattr(publicacao, "_video", lambda eid, f, rede: video)
    monkeypatch.setattr(publicacao, "_pasta", lambda eid: tmp_path)
    config.guardar_segredo("tiktok_token", json.dumps({"access_token": "AT", "refresh_token": "RT",
                                                        "expires_in": 86400, "obtido_em": int(time.time())}))
    reg = []
    r = tiktok.enviar_rascunho(1, _cliente(reg))
    assert r["publish_id"] == "p123" and "Minha mãe virou ADMIN" in r["legenda"] and "#humor" in r["legenda"]
    assert any(req.url.host == "upload.test" for req in reg)


def test_token_vencido_renova(chaves):
    config.guardar_segredo("tiktok_token", json.dumps({"access_token": "VELHO", "refresh_token": "RT",
                                                        "expires_in": 10, "obtido_em": 0}))
    reg = []
    assert tiktok._acesso(_cliente(reg)) == "AT"
    assert urllib.parse.parse_qs(reg[0].content.decode())["grant_type"] == ["refresh_token"]


def test_retorno_sem_estado_mostra_pagina(chaves):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        r = c.get("/api/tiktok/retorno?code=x&state=nao-existe")
    assert r.status_code == 200 and "não conectado" in r.text


def _cliente_numeros():
    def responder(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/user/info/"):
            return httpx.Response(200, json={"data": {"user": {"display_name": "Tá", "follower_count": 120,
                                                               "likes_count": 900, "video_count": 3}}})
        if req.url.path.endswith("/video/list/"):
            return httpx.Response(200, json={"data": {"has_more": False, "videos": [
                {"id": "1", "title": "A", "view_count": 1000, "like_count": 80, "comment_count": 10, "share_count": 10},
                {"id": "2", "title": "B", "view_count": 9000, "like_count": 900, "comment_count": 50, "share_count": 50},
                {"id": "3", "title": "C", "view_count": 2000, "like_count": 100, "comment_count": 0, "share_count": 0}]}})
        return httpx.Response(404)
    return httpx.Client(transport=httpx.MockTransport(responder))


def test_estatisticas(chaves):
    config.guardar_segredo("tiktok_token", json.dumps({"access_token": "AT", "refresh_token": "RT", "expires_in": 86400,
                                                        "obtido_em": int(time.time()),
                                                        "scope": "user.info.basic,video.upload,user.info.stats,video.list"}))
    d = tiktok.estatisticas(_cliente_numeros())
    assert d["perfil"]["follower_count"] == 120 and d["normal_views"] == 2000
    b = next(v for v in d["videos"] if v["id"] == "2")
    assert b["multiplicador"] == 4.5 and b["engajamento_pct"] == 11.1


def test_estatisticas_sem_escopo_pede_reconectar(chaves):
    config.guardar_segredo("tiktok_token", json.dumps({"access_token": "AT", "refresh_token": "RT", "expires_in": 86400,
                                                        "obtido_em": int(time.time()), "scope": "user.info.basic,video.upload"}))
    with pytest.raises(ErroEstudio) as e:
        tiktok.estatisticas(_cliente_numeros())
    assert e.value.codigo == "TIKTOK_SEM_ESCOPO"
