import asyncio
import wave

import numpy as np
import pytest

from app.servicos import montagem, sons_voz, voz


def _bloco(inicio, reacoes, objetos=None, fim=None):
    return {"tipo": "cena", "inicio": inicio, "fim": fim or inicio + 6, "reacoes": reacoes,
            "cena": {"id": 1, "objetos_cena": objetos or []}, "falas": []}


def _reacao(nome, emocao, ini, dur=0.6):
    return {"personagem": nome, "emocao": emocao, "inicio": ini, "fim": ini + dur}


def test_emocao_vira_som_na_voz_da_personagem():
    linha = [_bloco(1, [_reacao("Léo", "bravo", 1.0), _reacao("Mel", "feliz", 6.0),
                        _reacao("Léo", "panico", 11.0), _reacao("Mel", "surpresa", 16.0),
                        _reacao("Léo", "triste", 21.0)])]
    evs = sons_voz.eventos(linha)
    assert [(e["personagem"], e["texto"]) for e in evs] == [
        ("Léo", "Argh!"), ("Mel", "Ha ha ha!"), ("Léo", "Ai!"), ("Mel", "Uau!")]


def test_nunca_dois_em_menos_de_4_segundos():
    reacoes = [_reacao("Léo", "bravo", t) for t in (1.0, 2.0, 4.9, 5.0, 9.5)]
    ts = [e["t"] for e in sons_voz.eventos([_bloco(0, reacoes)])]
    assert ts == [1.0, 5.0, 9.5]
    assert all(b - a >= sons_voz.INTERVALO_S for a, b in zip(ts, ts[1:]))


def test_som_cabe_antes_da_fala_da_propria_personagem():
    ev = sons_voz.eventos([_bloco(0, [_reacao("Léo", "bravo", 2.0, 0.6)])])[0]
    assert (ev["t"], ev["fim"]) == (2.0, 2.6)       # a reação acaba quando a fala dela começa


def test_recortar_respeita_a_janela_e_termina_em_silencio():
    onda = np.ones(montagem.TAXA)                    # 1 s
    cortada = sons_voz.recortar(onda, 0.6)
    assert len(cortada) == int(montagem.TAXA * 0.6)
    assert abs(cortada[-1]) < 0.05


def test_batidas_dos_objetos_que_caem_ou_pulam(monkeypatch):
    from app.servicos.vetor import objetos
    monkeypatch.setattr(objetos, "carregar", lambda id_: {"w": 1})
    obj = {"objeto": "bola", "inicio": 0.0, "fim": 0.5, "acao": "cai"}
    linha = [_bloco(10, [], [obj, {**obj, "acao": "surge"}, {**obj, "acao": "pulo"}], fim=20)]
    bs = sons_voz.batidas(linha)
    assert ("tombo", pytest.approx(10 + 0.35 * 10)) in [(n, t) for t, n in bs] or \
        any(n == "tombo" and t == pytest.approx(13.5) for t, n in bs)
    assert sum(1 for _, n in bs if n == "boing") == 2           # o pulo quica duas vezes
    assert all(n in ("tombo", "boing") for _, n in bs)


def _wav(caminho, segundos=0.4):
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(montagem.TAXA)
        w.writeframes((np.sin(np.arange(int(montagem.TAXA * segundos)) / 9) * 9000).astype(np.int16).tobytes())


def test_preparar_gera_com_cache_e_pula_quem_falha(tmp_path, monkeypatch):
    chamadas = []

    async def falar(texto, perfil, destino, **kw):
        chamadas.append(texto)
        if texto == "Ai!":
            raise voz.ErroVoz("caiu")
        destino.write_bytes(b"mp3")
        return {"provedor": "edge"}

    monkeypatch.setattr(voz, "falar", falar)
    monkeypatch.setattr(montagem, "mp3_para_wav", lambda origem, destino: _wav(destino) or destino)

    linha = [_bloco(0, [_reacao("Léo", "bravo", 1.0), _reacao("Mel", "panico", 6.0)])]
    elenco = {"Léo": {"nome": "Léo"}, "Mel": {"nome": "Mel"}}
    sons = asyncio.run(sons_voz.preparar(linha, elenco, tmp_path))
    assert [(s["t"], s["fim"]) for s in sons] == [(1.0, 1.6)]
    assert sons[0]["arquivo"].exists()
    asyncio.run(sons_voz.preparar(linha, elenco, tmp_path))
    assert chamadas.count("Argh!") == 1                         # a segunda vez veio do cache


def test_render_audio_poe_os_sons_6db_abaixo_da_fala_e_as_batidas(tmp_path, monkeypatch):
    from app.servicos import produtor
    postos = []

    class Mixer:
        def __init__(self, duracao):
            pass

        def por(self, onda, segundo, volume=1.0):
            postos.append((round(segundo, 3), round(volume, 3), len(onda)))

        def em_loop(self, *a, **k):
            pass

        def salvar(self, caminho):
            return caminho

    monkeypatch.setattr(montagem, "Mixer", Mixer)
    monkeypatch.setattr(montagem, "normalizar_audio", lambda *a: (_ for _ in ()).throw(RuntimeError("x")))
    som = tmp_path / "argh.wav"
    _wav(som, 1.0)
    linha = [{"tipo": "quadro0", "inicio": 0, "fim": 0.5}]
    produtor.render_audio({"cenas": []}, linha, {}, tmp_path / "mix.wav",
                          sons_voz=[{"t": 2.0, "fim": 2.6, "arquivo": som}], batidas=[(3.0, "tombo")])
    assert (2.0, round(1.15 * sons_voz.GANHO, 3), int(montagem.TAXA * 0.6)) in postos
    from app import config
    assert any(t == 3.0 for t, _, _ in postos) or not (config.TRILHAS / "efeitos" / "tombo.wav").exists()


def test_recortar_tira_o_silencio_do_comeco():
    onda = np.concatenate([np.zeros(int(montagem.TAXA * 0.15)), np.ones(montagem.TAXA)])
    assert sons_voz.recortar(onda, 0.5)[0] == 1.0


def test_preparar_usa_a_voz_das_falas_e_nao_troca_de_voz_quando_falha(tmp_path, monkeypatch):
    usados = []

    async def falar(texto, perfil, destino, **kw):
        usados.append((kw.get("provedor"), kw.get("cair_para_edge"), perfil.voz_edge))
        destino.write_bytes(b"mp3")
        return {}

    async def nao_chame(rascunho):
        raise AssertionError("o provedor vem das falas")

    monkeypatch.setattr(voz, "falar", falar)
    monkeypatch.setattr(voz, "provedor_do_episodio", nao_chame)
    monkeypatch.setattr(montagem, "mp3_para_wav", lambda origem, destino: _wav(destino) or destino)
    elenco = {"Zeca": {"nome": "Zeca"}, "Léo": {"nome": "Léo"}}
    linha = [_bloco(0, [_reacao("Zeca", "bravo", 1.0)])]
    asyncio.run(sons_voz.preparar(linha, elenco, tmp_path, provedor="edge", narrador=True))
    com_narrador = voz.vozes_do_elenco({**elenco, "Narrador": {"nome": "Narrador", "papel": "narrador"}})
    assert usados == [("edge", False, com_narrador["Zeca"])]


def test_batidas_ignoram_objeto_sem_desenho_e_fora_do_intervalo(monkeypatch):
    from app.servicos.vetor import objetos
    monkeypatch.setattr(objetos, "carregar", lambda id_: None if id_ == "fantasma" else {"w": 1})
    obj = {"objeto": "bola", "inicio": 0.0, "fim": 0.5, "acao": "cai"}
    linha = [_bloco(10, [], [obj, {**obj, "objeto": "fantasma"}], fim=20)]
    assert sons_voz.batidas(linha) == [(13.5, "tombo")]
