"""Conferência de cada fala gerada: pega palavra cortada pelo TTS."""
import math
import struct
import wave
from pathlib import Path

import pytest

from app.servicos import conferencia_fala as cf


def _wav(caminho: Path, segundos: float) -> Path:
    n = int(44100 * segundos)
    with wave.open(str(caminho), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(b"".join(
            struct.pack("<h", int(10000 * math.sin(2 * math.pi * 220 * i / 44100)))
            for i in range(n)))
    return caminho


def test_palavras_tiram_acento_e_pontuacao():
    assert cf.palavras("Olá, MÃE! Tudo bem?") == ["ola", "mae", "tudo", "bem"]


def test_fala_curta_demais_e_apontada_como_cortada():
    laudo = cf.conferir_duracao("eu não acredito que você fez isso", 0.8)
    assert laudo["cortada"] is True
    assert laudo["duracao_s"] == 0.8
    assert laudo["esperado_s"] > 1.0


def test_fala_no_tempo_nao_e_acusada():
    laudo = cf.conferir_duracao("eu não acredito que você fez isso", 3.0)
    assert laudo["cortada"] is False


def test_duas_palavras_nao_sao_acusadas():
    """Frase curta é curta: acusar aqui encheria o laudo de falso positivo."""
    laudo = cf.conferir_duracao("Au au", 0.3)
    assert laudo["cortada"] is False


def test_voz_mais_rapida_espera_menos_tempo():
    lenta = cf.conferir_duracao("uma frase de sete palavras bem contadas", 1.6, velocidade=1.0)
    rapida = cf.conferir_duracao("uma frase de sete palavras bem contadas", 1.6, velocidade=1.4)
    assert rapida["esperado_s"] < lenta["esperado_s"]


def test_faltando_acha_o_fim_comido():
    esperado = cf.palavras("a prova é amanhã de manhã")
    dito = cf.palavras("a prova é amanhã")
    assert cf.faltando(esperado, dito) == ["de", "manha"]


def test_faltando_no_meio_para_onde_parou():
    esperado = cf.palavras("eu quero um pastel de queijo")
    dito = cf.palavras("eu quero um pastel")
    assert cf.faltando(esperado, dito) == ["de", "queijo"]


def test_palavra_pulada_no_meio_nao_condena_o_fim():
    """Transcrição que pula uma palavra do meio: só ela falta, o resto foi dito."""
    esperado = cf.palavras("eu quero um pastel de queijo")
    dito = cf.palavras("eu quero pastel de queijo")
    assert cf.faltando(esperado, dito) == ["um"]


def test_palavra_inventada_pela_transcricao_e_ignorada():
    esperado = cf.palavras("eu quero um pastel")
    dito = cf.palavras("eu quero um pastel né")
    assert cf.faltando(esperado, dito) == []


def test_sem_modelo_carregado_a_transcricao_devolve_none(monkeypatch):
    from pathlib import Path

    monkeypatch.setattr(cf, "_MODELO", False)
    assert cf.transcrever(Path("nao-existe.wav")) is None


def test_disponivel_diz_se_ha_reconhecedor_sem_carregar_o_modelo():
    assert isinstance(cf.disponivel(), bool)


def test_sem_reconhecedor_o_laudo_fica_so_na_duracao(tmp_path, monkeypatch):
    monkeypatch.setattr(cf, "transcrever", lambda _wav: None)
    wav = _wav(tmp_path / "fala.wav", 2.8)
    laudo = cf.conferir(wav, "eu não acredito que você fez isso")
    assert laudo["transcrita"] is False
    assert laudo["faltou"] == []
    assert laudo["ok"] is True


def test_com_transcricao_aponta_a_palavra_que_faltou(tmp_path, monkeypatch):
    monkeypatch.setattr(cf, "transcrever", lambda _wav: "eu nao acredito")
    wav = _wav(tmp_path / "fala.wav", 2.8)
    laudo = cf.conferir(wav, "eu não acredito que você fez isso")
    assert laudo["transcrita"] is True
    assert laudo["faltou"] == ["que", "voce", "fez", "isso"]
    assert laudo["ok"] is False


def test_modelo_com_falha_no_download_degrada_para_duracao(tmp_path, monkeypatch, caplog):
    def falhar():
        raise OSError("download indisponível")

    monkeypatch.setattr(cf, "_MODELO", None)
    monkeypatch.setattr(cf, "_modelo", falhar)
    wav = _wav(tmp_path / "fala.wav", 2.8)
    laudo = cf.conferir(wav, "eu vou conferir este roteiro")
    assert laudo["ok"] and not laudo["transcrita"]
    assert "Conferindo pela duração" in caplog.text
