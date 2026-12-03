"""Rotas da aba Revisão, da página Melhorias e do botão Refazer com as melhorias."""
from __future__ import annotations

import time

from app import banco, config
from app.servicos import direcao, episodios, revisoes, roteirista


def _ep(com_video: bool = True) -> int:
    banco.iniciar()
    ep, _ = episodios.criar("E se o recreio durasse o dia todo?")
    eid = ep["id"]
    direcao.gravar_roteiro(eid, {"titulo": "E se o recreio durasse o dia todo?", "molde": {"estrutura": "mentira"},
                                 "cenas": [{"id": 1, "falas": [{"personagem": "Léo", "texto": "Oi"}]}]})
    if com_video:
        pasta = config.EPISODIOS / f"ep{eid:03d}-recreio"
        (pasta / "saida").mkdir(parents=True)
        (pasta / "saida" / "short.mp4").write_bytes(b"velho")
        (pasta / "desenhos").mkdir()
        (pasta / "desenhos" / "cena-01-fundo.png").write_bytes(b"png")
    return eid


def _cliente():
    from fastapi.testclient import TestClient

    from app.main import app
    return TestClient(app, base_url="http://127.0.0.1:8810")


def test_fluxo_completo(monkeypatch):
    eid = _ep()

    async def ia(prompt):
        return {"melhorias": [{"area": "cenario", "regra": "Fundo nunca branco.", "para": ["desenhista"]}]}, "grok"
    monkeypatch.setattr(roteirista, "_pedir_autor", ia)
    chamado = {}

    async def escrever(eid, pedido="", base=None):
        chamado.update(eid=eid, pedido=pedido, base=base)
        return {"ok": True}
    monkeypatch.setattr(episodios, "escrever_roteiro", escrever)

    with _cliente() as c:
        assert c.get(f"/api/episodios/{eid}/revisao").json()["pode_refazer"] is False
        assert c.post(f"/api/episodios/{eid}/refazer-com-melhorias").status_code == 400   # sem transformar
        c.put(f"/api/episodios/{eid}/consideracoes", json={"texto": "O fundo ficou branco."})
        r = c.post(f"/api/episodios/{eid}/consideracoes/transformar").json()
        assert r["pode_refazer"] and r["novas_deste"] == 1
        rid = r["novas"][0]["id"]

        # editar o texto depois de transformar apaga o Refazer de novo
        assert c.put(f"/api/episodios/{eid}/consideracoes", json={"texto": "mudei"}).json()["pode_refazer"] is False
        c.put(f"/api/episodios/{eid}/consideracoes", json={"texto": "O fundo ficou branco."})
        assert c.get(f"/api/episodios/{eid}/revisao").json()["pode_refazer"] is True

        assert c.post(f"/api/episodios/{eid}/refazer-com-melhorias").status_code == 202
        for _ in range(50):
            if chamado:
                break
            time.sleep(0.05)
        assert chamado["base"]["molde"] == {"estrutura": "mentira"} and "branco" in chamado["pedido"]
        pasta = episodios.pasta_do_episodio(eid)
        assert not (pasta / "saida" / "short.mp4").exists() and not (pasta / "desenhos").exists()
        guardado = next((pasta / "versao-anterior").iterdir())
        assert (guardado / "short.mp4").read_bytes() == b"velho" and (guardado / "desenhos").is_dir()

        m = c.get("/api/melhorias").json()
        assert m["contagem"]["ativa"] == 1 and m["no_prompt"]["desenhista"] == [rid]
        assert c.patch(f"/api/melhorias/{rid}", json={"texto": "Fundo sempre cheio."}).json()["editada_a_mao"]
        assert c.patch(f"/api/melhorias/{rid}", json={"estado": "excluida"}).json()["estado"] == "excluida"
        h = c.get("/api/melhorias/historico").json()
        assert [x["tipo"] for x in h["historico"][:3]] == ["excluida", "editada", "criada"]
        assert h["excluidas"][0]["id"] == rid
        assert c.patch(f"/api/melhorias/{rid}", json={"estado": "zzz"}).status_code == 400
        assert c.patch("/api/melhorias/nao-existe", json={"estado": "ativa"}).status_code == 400


def test_transformar_sem_texto_da_400():
    eid = _ep(com_video=False)
    with _cliente() as c:
        r = c.post(f"/api/episodios/{eid}/consideracoes/transformar")
        assert r.status_code == 400


def test_refazer_mantem_a_historia_no_prompt(monkeypatch):
    vistos = []

    async def falso(prompt):
        vistos.append(prompt)
        raise roteirista.ErroRoteiro("parou aqui")
    monkeypatch.setattr(roteirista, "_pedir_autor", falso)
    base = {"titulo": "E se o recreio durasse?", "molde": {"estrutura": "mentira", "abertura": "camera"},
            "cenas": [{"id": 1}]}
    import asyncio

    import pytest
    with pytest.raises(roteirista.ErroRoteiro):
        asyncio.run(roteirista.escrever("tema", [], tentativas=1, correcao="fundo branco", base=base))
    assert "MESMA HISTÓRIA" in vistos[0] and "E se o recreio durasse?" in vistos[0] and "fundo branco" in vistos[0]
    assert "FOI REPROVADO" not in vistos[0]
    assert "MENTIRA QUE CRESCE" in vistos[0]                 # o molde da versão anterior ficou
