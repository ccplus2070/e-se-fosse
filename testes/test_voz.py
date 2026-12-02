import asyncio
import json

import pytest

from app.servicos import produtor, voz


def test_lista_de_ajustes_tambem_bloqueia(ajustes):
    ajustes(voz={"modelos_nao_comerciais": ["motor-x"]})
    assert voz.nao_comercial("Motor-X-v2")
    with pytest.raises(voz.ErroVoz):
        voz.conferir_licenca("motor-x")


def test_chatterbox_e_o_padrao_com_edge_de_reserva():
    from app import config
    cfg = config.carregar()["voz"]
    assert cfg["provedor"] == "chatterbox" and cfg["cair_para_edge"] is True


def _motor(monkeypatch, ativo=None, erro=False):
    from app import config
    config.salvar({"voz": {"provedor": "voicestudio"}})
    async def falso(_base, _chave):
        if erro:
            raise voz.ErroVoz("fora do ar")
        return {"ativo": ativo, "modelo": "", "comercial": not voz.nao_comercial(ativo),
                "opcoes_comerciais": ["chatterbox"]}
    monkeypatch.setattr(voz, "motor_ativo", falso)


def test_render_final_recusa_motor_nao_comercial(monkeypatch):
    _motor(monkeypatch, ativo="omnivoice")
    with pytest.raises(voz.ErroVoz, match="NÃO COMERCIAL"):
        asyncio.run(voz.provedor_do_episodio(rascunho=False))


def test_rascunho_aceita_mas_avisa(monkeypatch):
    _motor(monkeypatch, ativo="omnivoice")
    r = asyncio.run(voz.provedor_do_episodio(rascunho=True))
    assert r["provedor"] == "voicestudio" and not r["comercial"] and r["aviso"]


def test_voicestudio_fora_vira_edge_no_episodio_todo(monkeypatch):
    _motor(monkeypatch, erro=True)
    r = asyncio.run(voz.provedor_do_episodio(rascunho=False))
    assert r["provedor"] == "edge"


def test_voicestudio_fora_sem_reserva_explica(monkeypatch, ajustes):
    ajustes(voz={"cair_para_edge": False})
    _motor(monkeypatch, erro=True)
    with pytest.raises(voz.ErroVoz, match="cair_para_edge"):
        asyncio.run(voz.provedor_do_episodio(rascunho=False))


def test_final_nao_reaproveita_audio_de_rascunho(tmp_path):
    wav = tmp_path / "00-leo.wav"
    wav.write_bytes(b"x")
    escolha = {"provedor": "voicestudio", "comercial": True}
    assert produtor._pode_reaproveitar(wav, escolha, rascunho=True)
    assert not produtor._pode_reaproveitar(wav, escolha, rascunho=False)   # sem origem
    wav.with_suffix(".origem.json").write_text(json.dumps(
        {"provedor": "voicestudio", "comercial": False}), "utf-8")
    assert not produtor._pode_reaproveitar(wav, escolha, rascunho=False)
    wav.with_suffix(".origem.json").write_text(json.dumps(
        {"provedor": "voicestudio", "comercial": True}), "utf-8")
    assert produtor._pode_reaproveitar(wav, escolha, rascunho=False)


def test_queda_no_meio_refaz_tudo_no_edge(monkeypatch, tmp_path):
    """Nenhum personagem pode trocar de voz no meio do episódio."""
    from app.servicos import montagem

    async def escolha(_r):
        return {"provedor": "voicestudio", "comercial": True, "motor": "chatterbox", "aviso": ""}
    chamadas = []

    async def falar(texto, perfil, destino, voice_id="", provedor=None, cair_para_edge=None, **kw):
        chamadas.append(provedor)
        if provedor == "voicestudio" and len(chamadas) == 2:
            raise voz.ErroVoz("VoiceStudio reiniciou")
        destino.write_bytes(b"mp3")
        return {"provedor": provedor}
    monkeypatch.setattr(voz, "provedor_do_episodio", escolha)
    monkeypatch.setattr(voz, "falar", falar)
    def converter(_mp3, destino):
        import wave
        with wave.open(str(destino), "wb") as wav:
            wav.setparams((1, 2, montagem.TAXA, 0, "NONE", "not compressed"))
            wav.writeframes(bytes([0, 32, 0, 224]) * 1200)

    monkeypatch.setattr(montagem, "mp3_para_wav", converter)
    roteiro = {"cenas": [{"id": 1, "falas": [{"personagem": "Léo", "texto": "Oi"},
                                              {"personagem": "Mel", "texto": "Olá"},
                                              {"personagem": "Léo", "texto": "Tchau"}]}]}
    falas = asyncio.run(produtor.gerar_vozes(roteiro, {}, tmp_path, rascunho=False))
    assert len(falas) == 3
    assert chamadas == ["voicestudio", "voicestudio", "edge", "edge", "edge"]
    origens = {json.loads(p.read_text())["provedor"] for p in tmp_path.glob("*.origem.json")}
    assert origens == {"edge"}


def test_tom_do_roteiro_muda_so_a_fala_marcada(monkeypatch, tmp_path):
    import wave
    import numpy as np
    from app.servicos import montagem

    taxa = montagem.TAXA
    sinal = (9000 * np.sin(2 * np.pi * 220 * np.arange(taxa) / taxa)).astype("<i2")
    chamadas = []

    async def falar(texto, perfil, destino, **kwargs):
        chamadas.append(texto)
        return {"provedor": "edge"}

    def converter(_origem, destino):
        with wave.open(str(destino), "wb") as arq:
            arq.setparams((1, 2, taxa, 0, "NONE", "not compressed"))
            arq.writeframes(sinal.tobytes())

    def frequencia(caminho):
        with wave.open(str(caminho), "rb") as arq:
            assert arq.getnframes() == taxa
            amostras = np.frombuffer(arq.readframes(taxa), dtype="<i2")
        return np.argmax(abs(np.fft.rfft(amostras)))

    monkeypatch.setattr(voz, "falar", falar)
    monkeypatch.setattr(montagem, "mp3_para_wav", converter)
    falas = [{"personagem": "Léo", "texto": "Oi", "tom_voz": tom}
             for tom in ("fina", "grossa", "normal")]
    roteiro = {"cenas": [{"id": 1, "falas": falas}]}
    escolha = {"provedor": "edge", "comercial": True, "motor": "edge-tts"}

    def produzir():
        return asyncio.run(produtor._gerar_vozes_com(roteiro, {}, tmp_path, escolha, True))

    geradas = produzir()
    assert [item["tom_voz"] for item in geradas] == ["aguda", "grave", "normal"]
    aguda, grave, normal = [frequencia(item["arquivo"]) for item in geradas]
    assert aguda > 270 and grave < 180 and normal == 220
    produzir()
    assert len(chamadas) == 3
    falas[0]["tom_voz"] = "normal"
    assert frequencia(produzir()[0]["arquivo"]) == normal
    assert len(chamadas) == 4
