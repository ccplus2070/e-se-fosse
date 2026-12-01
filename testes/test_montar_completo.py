"""O completo da novelinha: concatenar os Shorts sem perder nem enganar.

A junção é ffmpeg puro: copia os streams quando os episódios têm o mesmo
tamanho/fps (o caso normal) e re-encoda quando alguém foi renderizado em
resolução de rascunho. Falha nunca pode deixar um mp4 pela metade na pasta.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from app.servicos import montagem


class _Resultado:
    def __init__(self, stderr: str = "", codigo: int = 0) -> None:
        self.stderr = stderr
        self.stdout = ""
        self.returncode = codigo


def _cabecalho(largura: int = 1080, altura: int = 1920, fps: float = 30,
               segundos: float = 50.0, codec: str = "h264 ", perfil: str = "High",
               pixel: str = "yuv420p", audio: str = "aac, 44100 Hz, stereo, fltp") -> str:
    return (f"  Duration: 00:00:{segundos:05.2f}, start: 0.000000, bitrate: 1 kb/s\n"
            f"  Stream #0:0: Video: {codec}({perfil}), {pixel}, {largura}x{altura}, {fps} fps\n"
            f"  Stream #0:1: Audio: {audio}\n")


class _Ffmpeg:
    """No lugar do ffmpeg: responde o cabeçalho de cada arquivo e grava o destino."""

    def __init__(self, cabecalhos: dict[str, str] | None = None, falhar: bool = False) -> None:
        self.cabecalhos = cabecalhos or {}
        self.falhar = falhar
        self.chamadas: list[list[str]] = []
        self.lista = ""
        self.conteudo = b"completo"

    def __call__(self, cmd, **_ignorado):
        self.chamadas.append(list(cmd))
        if "-f" in cmd and "concat" in cmd:
            self.lista = Path(cmd[cmd.index("-i") + 1]).read_text("utf-8")
            if self.falhar:
                Path(cmd[-1]).write_bytes(b"parcial")
                return _Resultado("Invalid data found when processing input\n", 1)
            destino = Path(cmd[-1])
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(self.conteudo)
            return _Resultado()
        return _Resultado(self.cabecalhos.get(str(cmd[-1]), _cabecalho()))


def _shorts(tmp_path: Path, quantos: int = 2) -> list[Path]:
    videos = []
    for i in range(quantos):
        caminho = tmp_path / f"ep{i + 1:03d}" / "saida" / "short.mp4"
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_bytes(b"x")
        videos.append(caminho)
    return videos


def _montador(tmp_path: Path, monkeypatch, falso: _Ffmpeg) -> None:
    monkeypatch.setattr(montagem.subprocess, "run", falso)
    monkeypatch.setattr(montagem, "ffmpeg", lambda: "ffmpeg-de-teste")


def test_junta_na_ordem_copiando_os_streams(tmp_path, monkeypatch):
    videos = _shorts(tmp_path)
    falso = _Ffmpeg()
    _montador(tmp_path, monkeypatch, falso)

    destino = montagem.montar_completo(videos, tmp_path / "ultimo" / "saida" / "completo.mp4")

    assert destino.exists() and destino.read_bytes() == b"completo"
    concat = next(c for c in falso.chamadas if "concat" in c)
    assert concat[concat.index("-c"):][:2] == ["-c", "copy"]
    assert falso.lista.strip().splitlines() == [
        f"file '{v.resolve().as_posix()}'" for v in videos]


def test_duracoes_diferentes_ainda_copiam_os_streams(tmp_path, monkeypatch):
    """Episódio não tem todos a mesma duração: isso não impede a cópia."""
    videos = _shorts(tmp_path, 3)
    falso = _Ffmpeg({str(videos[0]): _cabecalho(segundos=48.5),
                     str(videos[1]): _cabecalho(segundos=61.0),
                     str(videos[2]): _cabecalho(segundos=73.25)})
    _montador(tmp_path, monkeypatch, falso)

    montagem.montar_completo(videos, tmp_path / "completo.mp4")

    concat = next(c for c in falso.chamadas if "concat" in c)
    assert concat[concat.index("-c"):][:2] == ["-c", "copy"]
    assert "libx264" not in concat


def test_resolucao_diferente_reencoda_com_escala(tmp_path, monkeypatch):
    videos = _shorts(tmp_path)
    falso = _Ffmpeg({str(videos[0]): _cabecalho(1080, 1920),
                     str(videos[1]): _cabecalho(720, 1280)})
    _montador(tmp_path, monkeypatch, falso)

    montagem.montar_completo(videos, tmp_path / "completo.mp4")

    concat = next(c for c in falso.chamadas if "concat" in c)
    assert "libx264" in concat and "copy" not in concat
    assert any(str(c).startswith("scale=1080:1920") for c in concat)


def test_ffmpeg_que_falha_nao_deixa_completo_pela_metade(tmp_path, monkeypatch):
    videos = _shorts(tmp_path)
    destino = tmp_path / "completo.mp4"
    destino.write_bytes(b"completo anterior")
    _montador(tmp_path, monkeypatch, _Ffmpeg(falhar=True))

    with pytest.raises(RuntimeError, match="completo.mp4"):
        montagem.montar_completo(videos, destino)

    assert destino.read_bytes() == b"completo anterior"
    assert not list(tmp_path.glob(".render-*"))


def test_video_faltando_e_erro_antes_de_chamar_o_ffmpeg(tmp_path, monkeypatch):
    videos = _shorts(tmp_path)
    videos[1].unlink()
    falso = _Ffmpeg()
    _montador(tmp_path, monkeypatch, falso)

    with pytest.raises(RuntimeError, match="short.mp4"):
        montagem.montar_completo(videos, tmp_path / "completo.mp4")

    assert falso.chamadas == []


def test_um_episodio_so_nao_e_completo(tmp_path):
    with pytest.raises(ValueError):
        montagem.montar_completo(_shorts(tmp_path, 1), tmp_path / "completo.mp4")


def test_fps_diferente_reencoda(tmp_path, monkeypatch):
    videos = _shorts(tmp_path)
    falso = _Ffmpeg({str(videos[0]): _cabecalho(fps=30),
                     str(videos[1]): _cabecalho(fps=24)})
    _montador(tmp_path, monkeypatch, falso)

    montagem.montar_completo(videos, tmp_path / "completo.mp4")

    concat = next(c for c in falso.chamadas if "concat" in c)
    assert "libx264" in concat and "copy" not in concat


def test_fps_quase_igual_29_97_nao_e_30(tmp_path, monkeypatch):
    """O fps não é arredondado: 29,97 e 30 são formatos diferentes no concat."""
    videos = _shorts(tmp_path)
    falso = _Ffmpeg({str(videos[0]): _cabecalho(fps=30),
                     str(videos[1]): _cabecalho(fps=29.97)})
    _montador(tmp_path, monkeypatch, falso)

    montagem.montar_completo(videos, tmp_path / "completo.mp4")

    assert montagem.descricao_video(videos[1])["fps"] == 29.97
    concat = next(c for c in falso.chamadas if "concat" in c)
    assert "copy" not in concat


def test_perfil_ou_audio_diferente_reencoda(tmp_path, monkeypatch):
    """Mesma resolução e fps, mas outra receita de encode: também re-encoda."""
    videos = _shorts(tmp_path)
    falso = _Ffmpeg({str(videos[0]): _cabecalho(),
                     str(videos[1]): _cabecalho(perfil="Main", pixel="yuv422p")})
    _montador(tmp_path, monkeypatch, falso)
    montagem.montar_completo(videos, tmp_path / "completo.mp4")
    assert "copy" not in next(c for c in falso.chamadas if "concat" in c)

    falso2 = _Ffmpeg({str(videos[0]): _cabecalho(),
                      str(videos[1]): _cabecalho(audio="aac, 48000 Hz, stereo, fltp")})
    _montador(tmp_path, monkeypatch, falso2)
    montagem.montar_completo(videos, tmp_path / "completo.mp4")
    assert "copy" not in next(c for c in falso2.chamadas if "concat" in c)


def test_apostrofo_no_caminho_entra_escapado_na_lista(tmp_path, monkeypatch):
    videos = _shorts(tmp_path)
    pasta = tmp_path / "d'água" / "saida"
    pasta.mkdir(parents=True)
    video = pasta / "short.mp4"
    video.write_bytes(b"x")
    videos.append(video)
    falso = _Ffmpeg()
    _montador(tmp_path, monkeypatch, falso)

    montagem.montar_completo(videos, tmp_path / "completo.mp4")

    assert "d'\\''água" in falso.lista


def test_descricao_do_video_le_tamanho_fps_e_duracao(tmp_path, monkeypatch):
    _montador(tmp_path, monkeypatch, _Ffmpeg())

    assert montagem.descricao_video(tmp_path / "qualquer.mp4") == {
        "largura": 1080, "altura": 1920, "fps": 30.0, "duracao": 50.0,
        "codec": "h264", "perfil": "High", "pix_fmt": "yuv420p",
        "audio_codec": "aac", "taxa_audio": 44100, "canais": "stereo"}


def test_assinatura_do_formato_ignora_duracao(tmp_path, monkeypatch):
    _montador(tmp_path, monkeypatch, _Ffmpeg())

    curto = montagem.descricao_video(tmp_path / "a.mp4")
    longo = montagem.descricao_video(tmp_path / "b.mp4")
    assert montagem.formato_do_video(curto) == montagem.formato_do_video(longo)
    assert montagem.formato_do_video(None) is None
