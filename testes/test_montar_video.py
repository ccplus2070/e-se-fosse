"""Montar o vídeo não pode travar a fila nem deixar um mp4 pela metade.

A montagem manda os quadros por um cano para o ffmpeg. Se ele para de ler ou
demora demais, o write trava e a produção fica pendurada para sempre — por isso
o prazo com vigia. E o que sobra no disco é um arquivo truncado, que a galeria
publicaria como se estivesse pronto.
"""
from __future__ import annotations

import time
from pathlib import Path

import pytest
from PIL import Image

from app.servicos import montagem


class _Cano:
    def __init__(self, quebra: bool) -> None:
        self.quebra = quebra
        self.escrito = 0

    def write(self, dados: bytes) -> int:
        if self.quebra:
            raise BrokenPipeError("o ffmpeg fechou o cano")
        self.escrito += len(dados)
        return len(dados)

    def close(self) -> None:
        pass


class _FfmpegFalso:
    """No lugar do ffmpeg: cano, código de saída e a marca de quem foi morto."""

    def __init__(self, quebra: bool = False, codigo: int = 0, demora: float = 0.0) -> None:
        self.stdin = _Cano(quebra)
        self.returncode = codigo
        self.demora = demora
        self.morto = False

    def wait(self, timeout=None) -> int:
        if self.demora:
            time.sleep(self.demora)
        return self.returncode

    def kill(self) -> None:
        self.morto = True
        self.returncode = -9


def _quadros(n: int = 2):
    for _ in range(n):
        yield Image.new("RGB", (8, 8), (10, 20, 30))


def _rodar(tmp_path, monkeypatch, proc: _FfmpegFalso, **kwargs) -> None:
    def falso(cmd, **_: object) -> _FfmpegFalso:
        Path(cmd[-1]).write_bytes(b"mp4 novo")
        return proc

    monkeypatch.setattr(montagem.subprocess, "Popen", falso)
    monkeypatch.setattr(montagem, "ffmpeg", lambda: "ffmpeg-de-teste")
    return montagem.montar_video(_quadros(), tmp_path / "audio.wav", tmp_path / "short.mp4", **kwargs)


def test_monta_o_video_e_devolve_o_caminho(tmp_path, monkeypatch):
    proc = _FfmpegFalso()

    destino = _rodar(tmp_path, monkeypatch, proc)

    assert destino == tmp_path / "short.mp4"
    assert destino.read_bytes() == b"mp4 novo"
    assert proc.stdin.escrito == 2 * 8 * 8 * 3            # dois quadros rgb24
    assert not proc.morto


def test_ffmpeg_que_para_de_ler_vira_erro_legivel_e_sem_arquivo(tmp_path, monkeypatch):
    proc = _FfmpegFalso(quebra=True)

    with pytest.raises(RuntimeError) as erro:
        _rodar(tmp_path, monkeypatch, proc)

    assert "ffmpeg" in str(erro.value)
    assert "short.mp4" in str(erro.value)
    assert proc.morto
    assert not (tmp_path / "short.mp4").exists()          # nada truncado na pasta de saída


def test_codigo_de_saida_diferente_de_zero_preserva_o_video_anterior(tmp_path, monkeypatch):
    destino = tmp_path / "short.mp4"
    destino.write_bytes(b"mp4 anterior")

    with pytest.raises(RuntimeError) as erro:
        _rodar(tmp_path, monkeypatch, _FfmpegFalso(codigo=1))

    assert "falhou ao montar" in str(erro.value)
    assert destino.read_bytes() == b"mp4 anterior"
    assert not list(tmp_path.glob(".render-*"))


def test_ffmpeg_pendurado_e_morto_pelo_prazo(tmp_path, monkeypatch):
    proc = _FfmpegFalso(demora=0.3)

    with pytest.raises(RuntimeError) as erro:
        _rodar(tmp_path, monkeypatch, proc, tempo=0.05)

    assert "0.05s" in str(erro.value)
    assert "interrompido" in str(erro.value)
    assert proc.morto


def test_erro_do_gerador_de_quadros_nao_deixa_o_ffmpeg_vivo(tmp_path, monkeypatch):
    proc = _FfmpegFalso()

    def quebra():
        yield Image.new("RGB", (8, 8), (0, 0, 0))
        raise ValueError("o desenho falhou")

    monkeypatch.setattr(montagem.subprocess, "Popen", lambda cmd, **_: proc)
    monkeypatch.setattr(montagem, "ffmpeg", lambda: "ffmpeg-de-teste")

    with pytest.raises(ValueError):
        montagem.montar_video(quebra(), tmp_path / "audio.wav", tmp_path / "short.mp4")

    assert proc.morto
    assert not (tmp_path / "short.mp4").exists()


def test_video_longo_que_avanca_nao_e_morto(tmp_path, monkeypatch):
    """03/12/2026: o ep. 15 levou mais de 900 s desenhando quadros e o vigia matou um ffmpeg saudável.
    O prazo conta tempo SEM AVANÇO, não a montagem inteira."""
    proc = _FfmpegFalso()

    def lentos():
        for _ in range(8):
            time.sleep(0.04)                       # cada quadro demora, mas chega
            yield Image.new("RGB", (8, 8), (1, 2, 3))

    monkeypatch.setattr(montagem.subprocess, "Popen", lambda cmd, **_: (Path(cmd[-1]).write_bytes(b"ok"), proc)[1])
    monkeypatch.setattr(montagem, "ffmpeg", lambda: "ffmpeg-de-teste")
    montagem.montar_video(lentos(), tmp_path / "audio.wav", tmp_path / "short.mp4", tempo=0.15)

    assert not proc.morto
    assert (tmp_path / "short.mp4").read_bytes() == b"ok"


def test_tem_teto_total_mesmo_avancando(tmp_path, monkeypatch):
    proc = _FfmpegFalso()
    monkeypatch.setattr(montagem, "TEMPO_TOTAL_VIDEO", 0.1)

    def lentos():
        for _ in range(20):
            time.sleep(0.03)
            yield Image.new("RGB", (8, 8), (1, 2, 3))

    monkeypatch.setattr(montagem.subprocess, "Popen", lambda cmd, **_: proc)
    monkeypatch.setattr(montagem, "ffmpeg", lambda: "ffmpeg-de-teste")
    with pytest.raises(RuntimeError):
        montagem.montar_video(lentos(), tmp_path / "audio.wav", tmp_path / "short.mp4", tempo=5)
    assert proc.morto
