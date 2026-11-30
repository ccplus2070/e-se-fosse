"""Prazo nas chamadas do ffmpeg: um processo pendurado não pode travar a fila.

A fila roda um trabalho por vez; antes, um ffmpeg que não terminava deixava a
produção inteira esperando para sempre.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from app.servicos import galeria, montagem


def _ffmpeg_falso(monkeypatch, resultado=None, erro=None) -> list[tuple[list[str], dict]]:
    """Troca o subprocess.run por um que só anota como foi chamado."""
    chamadas: list[tuple[list[str], dict]] = []

    def falso(cmd, **kwargs):
        chamadas.append((list(cmd), kwargs))
        if erro is not None:
            raise erro
        return resultado if resultado is not None else subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(subprocess, "run", falso)
    monkeypatch.setattr(montagem, "ffmpeg", lambda: "ffmpeg-de-teste")
    return chamadas


def test_mp3_para_wav_limita_o_tempo_do_ffmpeg(tmp_path, monkeypatch):
    chamadas = _ffmpeg_falso(monkeypatch)

    montagem.mp3_para_wav(tmp_path / "fala.mp3", tmp_path / "fala.wav")

    (cmd, kwargs), = chamadas
    assert kwargs["timeout"] == montagem.TEMPO_FFMPEG
    assert kwargs["check"] is True
    assert cmd[-1].endswith("fala.wav")


def test_medicao_de_loudness_usa_prazo_curto(tmp_path, monkeypatch):
    medicao = subprocess.CompletedProcess([], 0, "", 'lixo antes {"input_i": "-20.5"} depois')
    chamadas = _ffmpeg_falso(monkeypatch, resultado=medicao)

    assert montagem._loudness(tmp_path / "mix.wav") == -20.5

    (_, kwargs), = chamadas
    assert kwargs["timeout"] == montagem.TEMPO_MEDICAO


def test_ffmpeg_que_estoura_o_prazo_falha_com_mensagem_clara(tmp_path, monkeypatch):
    _ffmpeg_falso(monkeypatch, erro=subprocess.TimeoutExpired(["ffmpeg"], montagem.TEMPO_FFMPEG))

    with pytest.raises(RuntimeError) as erro:
        montagem.mp3_para_wav(tmp_path / "fala.mp3", tmp_path / "fala.wav")

    assert str(montagem.TEMPO_FFMPEG) in str(erro.value)
    assert "interrompido" in str(erro.value)


def test_toda_chamada_do_ffmpeg_em_montagem_passa_pelo_prazo():
    """Quem chamar subprocess.run direto fura o prazo; o helper é a única porta."""
    fonte = Path(montagem.__file__).read_text("utf-8")

    assert fonte.count("subprocess.run(") == 1      # só dentro de _rodar_ffmpeg


def test_duracao_da_galeria_tem_prazo_e_nao_quebra(tmp_path, monkeypatch):
    _ffmpeg_falso(monkeypatch, erro=subprocess.TimeoutExpired(["ffmpeg"], galeria.TEMPO_FFMPEG))

    assert galeria._medir_duracao(tmp_path / "short.mp4") is None


def test_duracao_da_galeria_passa_o_prazo(tmp_path, monkeypatch):
    chamadas = _ffmpeg_falso(monkeypatch)

    assert galeria._medir_duracao(tmp_path / "short.mp4") is None

    (_, kwargs), = chamadas
    assert kwargs["timeout"] == galeria.TEMPO_FFMPEG
