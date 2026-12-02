import asyncio

import httpx
import pytest

from app.servicos import voz
from app.servicos.elenco_audio import PerfilVoz


def test_entonacao_do_roteiro_e_da_emocao():
    assert voz.entonacao_da_fala({"intensidade": 5, "ritmo": "rapido", "enfase": "NPC"}) == {
        "intensidade": 5, "ritmo": "rapido", "enfase": "NPC"}
    assert voz.entonacao_da_fala({}, "panico")["intensidade"] == 5       # sem o roteiro dizer: a emoção
    assert voz.entonacao_da_fala({"intensidade": 9, "ritmo": "turbo"}, "neutro") == {
        "intensidade": 2, "ritmo": "normal", "enfase": ""}


def test_enfase_vira_maiuscula_uma_vez():
    assert voz.texto_com_enfase("ela virou uma npc, uma npc!", "npc") == "ela virou uma NPC, uma npc!"
    assert voz.texto_com_enfase("oi", "") == "oi"


def test_chatterbox_manda_exagero_e_referencia(tmp_path, monkeypatch):
    monkeypatch.setattr(voz.config, "VOZES", tmp_path)
    (tmp_path / f"{voz._apelido('léo')}.wav").write_bytes(b"RIFFref")
    pedidos = []

    def tratar(req):
        import json
        pedidos.append(json.loads(req.content))
        return httpx.Response(200, content=b"RIFFwav")
    real = httpx.AsyncClient
    monkeypatch.setattr(voz.httpx, "AsyncClient", lambda **k: real(transport=httpx.MockTransport(tratar), **k))
    feitos = []
    monkeypatch.setattr("subprocess.run", lambda args, **k: feitos.append(args))
    perfil = PerfilVoz(rotulo="léo", velocidade=1.2)
    asyncio.run(voz._falar_chatterbox("ela virou uma npc", perfil, tmp_path / "fala.mp3",
                                       {"intensidade": 5, "ritmo": "rapido", "enfase": "npc"}))
    p = pedidos[0]
    assert p["exagero"] == voz.EXAGERO_DA_INTENSIDADE[5] and p["cfg"] == voz.CFG_DO_RITMO["rapido"]
    assert "NPC" in p["texto"] and p["referencia"]                        # timbre do Elenco
    assert any("atempo=" in str(a) for a in feitos[0])


def test_sem_pc_o_episodio_inteiro_cai_para_o_edge(monkeypatch):
    monkeypatch.setattr(voz, "_cfg", lambda: {"provedor": "chatterbox", "cair_para_edge": True, "espera_pc_s": 0})

    async def fora(espera_s=0):
        return False
    monkeypatch.setattr(voz, "chatterbox_no_ar", fora)
    r = asyncio.run(voz.provedor_do_episodio(rascunho=False))
    assert r["provedor"] == "edge" and "Edge" in r["aviso"]


def test_com_pc_usa_chatterbox(monkeypatch):
    monkeypatch.setattr(voz, "_cfg", lambda: {"provedor": "chatterbox"})

    async def no_ar(espera_s=0):
        return True
    monkeypatch.setattr(voz, "chatterbox_no_ar", no_ar)
    assert asyncio.run(voz.provedor_do_episodio(rascunho=False))["provedor"] == "chatterbox"
