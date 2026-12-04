"""Motor pena: voz com o tempo de cada palavra."""
from __future__ import annotations

import asyncio
import json

import pytest

from app.servicos.pena import tempos

FICHA = {"id": "rainha", "nome": "Rainha", "sexo": "f", "idade": 2,
         "voz": {"edge": "pt-BR-FranciscaNeural", "altura": 1.0, "velocidade": 1.2}}


class _ComunicaFalso:
    def __init__(self, chunks):
        self.chunks = chunks

    async def stream(self):
        for c in self.chunks:
            yield c


def test_marcas_viram_segundos(monkeypatch, tmp_path):
    falso = _ComunicaFalso([{"type": "audio", "data": b"ID3"},
                            {"type": "WordBoundary", "offset": 5_000_000, "duration": 3_000_000, "text": "Majestade"},
                            {"type": "audio", "data": b"x"}])
    monkeypatch.setattr(tempos, "_comunicar", lambda *a, **k: falso)
    marcas = asyncio.run(tempos.falar_com_tempos("Majestade", tempos.perfil_da_ficha(FICHA), tmp_path / "f.mp3"))
    assert marcas == [(0.5, 0.8, "Majestade")]
    assert (tmp_path / "f.mp3").read_bytes() == b"ID3x"
    assert json.loads((tmp_path / "f.tempos.json").read_text()) == [[0.5, 0.8, "Majestade"]]


def test_sem_audio_e_erro(monkeypatch, tmp_path):
    monkeypatch.setattr(tempos, "_comunicar", lambda *a, **k: _ComunicaFalso([]))
    with pytest.raises(tempos.ErroVoz):
        asyncio.run(tempos.falar_com_tempos("Oi", tempos.perfil_da_ficha(FICHA), tmp_path / "f.mp3"))


def test_estimar_cobre_a_duracao_em_ordem():
    m = tempos.estimar("A galinha botou ouro!", 2.0)
    assert [p for *_, p in m] == ["A", "galinha", "botou", "ouro"]
    assert m[0][0] == 0 and m[-1][1] == pytest.approx(2.0)
    assert all(a[1] <= b[0] + 1e-9 for a, b in zip(m, m[1:]))
    assert (m[1][1] - m[1][0]) > (m[0][1] - m[0][0])       # palavra maior dura mais


def test_perfil_da_ficha():
    p = tempos.perfil_da_ficha(FICHA)
    assert p.voz_edge == "pt-BR-FranciscaNeural" and p.sexo == "feminino" and p.velocidade == 1.2 and p.altura == 1.0
