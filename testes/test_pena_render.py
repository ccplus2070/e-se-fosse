"""Motor pena: render de ficha, folha e vídeo (voz trocada por uma falsa, sem internet)."""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

from app.servicos import conferencia_fala, montagem
from app.servicos.pena import quadro, render, tempos

FF = ("C:/Users/JullioPC/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/"
      "ffmpeg-9.1-full_build/bin")
if Path(FF).exists() and FF not in os.environ.get("PATH", ""):
    os.environ["PATH"] += os.pathsep + FF

PAL = ["#5b4b8a", "#e0b23a", "#3a7a6a", "#d9c9a3", "#f2e6cc"]


def _cena(n_planos: int = 2) -> dict:
    enq = ["aberto", "medio"]
    return {"titulo": "T", "semente": 4, "paleta": PAL, "elenco": [{"id": "rainha", "sexo": "f"}],
            "planos": [{"fala": {"quem": "rainha" if i % 2 else "narrador", "texto": "A rainha olhou o ovo"},
                        "cenario": "cozinha", "enquadramento": enq[i % 2],
                        "atores": [{"id": "rainha", "x": 0.5, "atos": [{"quando": 0.4, "pose": "aponta",
                                                                       "expressao": "alegria"}]}]}
                       for i in range(n_planos)]}


@pytest.fixture(autouse=True)
def voz_falsa(monkeypatch):
    chamadas = []

    async def falar(texto, perfil, destino):
        chamadas.append(texto)
        destino.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([montagem.ffmpeg(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        "sine=frequency=330:duration=0.6", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                        "-filter_complex", "[0][1]concat=n=2:v=0:a=1,atrim=0:1", str(destino)], check=True)
        marcas = tempos.estimar(texto, 1.0)
        destino.with_suffix(".tempos.json").write_text(json.dumps(marcas), encoding="utf-8")
        return marcas

    monkeypatch.setattr(tempos, "falar_com_tempos", falar)
    monkeypatch.setattr(conferencia_fala, "disponivel", lambda: False)
    return chamadas


REAL = quadro.quadro


@pytest.fixture
def quadro_barato(monkeypatch):
    """Para testar duração e formato do mp4 sem desenhar (o desenho é conferido em _sha_quadros)."""
    from PIL import Image
    monkeypatch.setattr(quadro, "quadro", lambda r, t, larg, **k: Image.new("RGB", (larg, round(larg * 16 / 9)),
                                                                            (int(t * 90) % 255, 80, 60)))


def _rodar(cena, pasta, etapa, **kw):
    return asyncio.run(render.rodar(cena, pasta, etapa, **kw))


def _sha_quadros(pasta: Path) -> list[str]:
    r = json.loads((pasta / "cena_resolvida.json").read_text(encoding="utf-8"))
    return [hashlib.sha256(REAL(r, i / 30, 270).tobytes()).hexdigest() for i in (0, 15, 30)]


def test_mesma_cena_mesmo_video(tmp_path, quadro_barato):
    _rodar(_cena(), tmp_path / "a", "teste", processos=1)
    _rodar(_cena(), tmp_path / "b", "teste", processos=1)
    assert _sha_quadros(tmp_path / "a") == _sha_quadros(tmp_path / "b")


def test_teste_tem_10s_ou_a_cena(tmp_path, quadro_barato):
    res = _rodar(_cena(), tmp_path, "teste", processos=1)
    total = json.loads((tmp_path / "cena_resolvida.json").read_text(encoding="utf-8"))["planos"][-1]["fim"]
    d = montagem.descricao_video(Path(res["arquivos"]["teste"]))
    assert d["duracao"] == pytest.approx(min(10.0, total), abs=0.1)
    assert (d["largura"], d["altura"]) == (720, 1280)


def test_cache_nao_refaz_fala(tmp_path, voz_falsa):
    _rodar(_cena(), tmp_path, "ficha")
    n = len(voz_falsa)
    _rodar(_cena(), tmp_path, "ficha")
    assert len(voz_falsa) == n


def test_ficha_e_folha_existem(tmp_path):
    a = _rodar(_cena(), tmp_path, "ficha")["arquivos"]["ficha"]
    b = _rodar(_cena(), tmp_path, "folha")["arquivos"]["folha"]
    assert Path(a).stat().st_size > 10_000 and Path(b).stat().st_size > 10_000


def test_final_1080x1920_30fps(tmp_path, quadro_barato):
    res = _rodar(_cena(1), tmp_path, "final", processos=1)
    d = montagem.descricao_video(Path(res["arquivos"]["final"]))
    assert (d["largura"], d["altura"], d["fps"]) == (1080, 1920, 30)


def test_etapa_invalida(tmp_path):
    with pytest.raises(ValueError, match="etapa"):
        _rodar(_cena(), tmp_path, "cinema")


def test_fala_que_comeu_palavra_vira_aviso(tmp_path, monkeypatch):
    monkeypatch.setattr(conferencia_fala, "disponivel", lambda: True)
    monkeypatch.setattr(conferencia_fala, "conferir", lambda wav, texto, **k: {"faltou": ["ovo"], "ok": False})
    av = _rodar(_cena(1), tmp_path, "ficha")["avisos"]
    assert {"codigo": "FALA_COMEU_PALAVRA", "plano": 1} in [{k: a[k] for k in ("codigo", "plano")} for a in av]
    assert any("ovo" in a["texto"] for a in av)


def test_paralelo_limita_processos(monkeypatch, tmp_path):
    visto = {}

    class Falso:
        def __init__(self, max_workers=None, initializer=None, initargs=(), mp_context=None):
            visto["n"] = max_workers
            visto["ctx"] = mp_context.get_start_method() if mp_context else None
            if initializer:
                initializer(*initargs)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def map(self, fn, itens):
            return map(fn, itens)

    monkeypatch.setattr(render, "ProcessPoolExecutor", Falso)
    monkeypatch.setattr(render.os, "cpu_count", lambda: 32)
    asyncio.run(render.preparar(_cena(1), tmp_path))
    r = json.loads((tmp_path / "cena_resolvida.json").read_text(encoding="utf-8"))
    render.video(r, tmp_path / "audio.wav", tmp_path / "v.mp4", 270, ate_s=0.5)
    assert 1 <= visto["n"] <= 4
    assert visto["ctx"] == "spawn"            # nunca fork de dentro do servidor (threads + fork travam)


def test_silencio_do_fim_da_fala_nao_alonga_o_plano(tmp_path, monkeypatch):
    async def falar(texto, perfil, destino):
        destino.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([montagem.ffmpeg(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                        "sine=frequency=330:duration=1.5", str(destino)], check=True)
        return [(0.05, 0.3, "A"), (0.32, 0.6, "rainha")]          # a voz acaba em 0,6 s; o resto é rabo

    monkeypatch.setattr(tempos, "falar_com_tempos", falar)
    c = _cena(1)
    c["planos"][0]["fala"]["texto"] = "A rainha"
    r = asyncio.run(render.preparar(c, tmp_path))["cena_r"]
    assert r["planos"][0]["fala_dur"] == pytest.approx(0.6 + render.RABO_S, abs=0.01)
