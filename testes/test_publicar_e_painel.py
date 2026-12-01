import json

import pytest
from fastapi.testclient import TestClient

import publicar
from app import config
from app.servicos import comfyui


def _episodio(meta=None):
    pasta = config.EPISODIOS / "ep001-teste"
    (pasta / "saida").mkdir(parents=True)
    video = pasta / "saida" / "short.mp4"
    video.write_bytes(b"video-1")
    meta = meta or {"titulo": "Seu professor repete a frase?", "descricao": "Corre?",
                    "hashtags": ["#escola"]}
    (pasta / "saida" / "publicacao.json").write_text(json.dumps(meta), "utf-8")
    return pasta, video, meta


def test_privado_passa_sem_aprovacao():
    pasta, video, meta = _episodio()
    publicar.conferir_antes_de_subir(pasta, "short", "private", meta, video)


def test_publico_recusado_sem_auditoria():
    pasta, video, meta = _episodio()
    with pytest.raises(SystemExit, match="auditoria"):
        publicar.conferir_antes_de_subir(pasta, "short", "public", meta, video)


def test_publico_exige_aprovacao_do_mesmo_video(ajustes):
    ajustes(youtube={"auditoria_aprovada": True})
    pasta, video, meta = _episodio()
    with pytest.raises(SystemExit, match="aprovar"):
        publicar.conferir_antes_de_subir(pasta, "short", "public", meta, video)
    publicar.aprovar(pasta, "short", responder=lambda _p: "sim")
    publicar.conferir_antes_de_subir(pasta, "short", "public", meta, video)
    video.write_bytes(b"video-2")                    # outro render
    with pytest.raises(SystemExit, match="mudou"):
        publicar.conferir_antes_de_subir(pasta, "short", "public", meta, video)


def test_marca_no_titulo_barra_upload():
    pasta, video, meta = _episodio({"titulo": "O Roblox da escola", "descricao": "",
                                    "hashtags": []})
    with pytest.raises(SystemExit, match="roblox"):
        publicar.conferir_antes_de_subir(pasta, "short", "private", meta, video)


def test_completo_tem_texto_proprio_do_video_da_serie():
    pasta, _video, _meta = _episodio()
    (pasta / "saida" / "completo.mp4").write_bytes(b"completo")
    (pasta / "saida" / "publicacao-completo.json").write_text(json.dumps({
        "titulo": "A escola travou — a novelinha completa (3 episódios)",
        "descricao": "A série inteira, na ordem.", "hashtags": ["#novelinha"]}), "utf-8")

    # o completo não pode herdar o título do Short do último episódio
    assert publicar._metadados(pasta, "completo")["titulo"].startswith("A escola travou")
    assert publicar._metadados(pasta, "short")["titulo"] == "Seu professor repete a frase?"


def test_completo_sem_o_texto_dele_nao_cai_no_do_short():
    pasta, _video, _meta = _episodio()
    with pytest.raises(SystemExit, match="publicacao-completo.json"):
        publicar._metadados(pasta, "completo")


def test_made_for_kids_fica_falso_no_codigo():
    fonte = (config.RAIZ / "publicar.py").read_text("utf-8")
    assert '"selfDeclaredMadeForKids": False' in fonte


def _cliente():
    from app.main import app
    return TestClient(app, base_url="http://127.0.0.1:8810")


def test_painel_nao_serve_token_do_youtube():
    (config.DADOS / "youtube-token.json").write_text("{}", "utf-8")
    (config.DADOS / "capa.png").write_bytes(b"png")
    c = _cliente()
    assert c.get("/api/arquivo/youtube-token.json").status_code == 404
    assert c.get("/api/arquivo/capa.png").status_code == 200


def test_painel_recusa_host_estranho():
    from app.main import app
    c = TestClient(app, base_url="http://site-malicioso.com")
    assert c.get("/api/gastos").status_code == 403
    assert _cliente().get("/api/gastos").status_code == 200


def test_sdxl_e_qwen_q3_fora_da_producao(monkeypatch):
    monkeypatch.setattr(comfyui, "no_ar", lambda: True)
    monkeypatch.setattr(comfyui, "_modelos_disponiveis", lambda: {
        "checkpoints": ["juggernautXL.safetensors"], "unet": [],
        "gguf": ["Qwen-Image-Edit-2509-Q3_K_M.gguf"], "clip": [], "vae": [],
        "nos": ["UnetLoaderGGUF"]})
    r = comfyui.caminho_disponivel()
    assert not r["ok"] and "pose" in r["detalhe"]
    assert comfyui.caminho_disponivel(permitir_sdxl=True)["modo"] == "sdxl"


def test_estudio_hosts_nao_abre_mais_o_painel(monkeypatch):
    from app.main import app
    monkeypatch.setenv("ESTUDIO_HOSTS", "site-malicioso.com")
    c = TestClient(app, base_url="http://site-malicioso.com")
    assert c.get("/api/gastos").status_code == 403


def test_desenhista_sem_roteiro_explica_o_que_fazer():
    from app import banco
    banco.iniciar()
    with banco.conectar() as con:
        eid = con.execute("INSERT INTO episodio (titulo, criado_em, alterado_em) "
                                 "VALUES ('teste', '2026-11-29', '2026-11-29')").lastrowid
    r = _cliente().post(f"/api/episodios/{eid}/desenhar", json={"rascunho": True})
    assert r.status_code == 400 and "roteiro" in r.json()["detail"]
    assert _cliente().post("/api/episodios/99999/desenhar", json={}).status_code == 404
