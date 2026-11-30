"""Galeria: data e hora de cada vídeo, para o painel ordenar."""
from __future__ import annotations

import os
import re

from app import config
from app.servicos import galeria


def test_produzido_em_vem_do_video_mais_novo(tmp_path, monkeypatch):
    saida = config.EPISODIOS / "ep01-teste" / "saida"
    saida.mkdir(parents=True)
    (saida / "capa_a.png").write_bytes(b"x")
    (saida / "short.mp4").write_bytes(b"x")
    os.utime(saida / "capa_a.png", (2_000_000_000, 2_000_000_000))   # capa mais nova que o vídeo
    os.utime(saida / "short.mp4", (1_900_000_000, 1_900_000_000))
    monkeypatch.setattr(galeria, "_duracao", lambda _arq: 12.0)

    [ep] = galeria.listar()
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", ep["produzido_em"])
    assert ep["produzido_em"] == galeria._iso(1_900_000_000)          # manda a data do vídeo, não a da capa
    assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", a["alterado_em"]) for a in ep["arquivos"])


def test_pasta_sem_arquivo_fica_sem_data(tmp_path, monkeypatch):
    (config.EPISODIOS / "ep02-vazio").mkdir(parents=True)
    [ep] = galeria.listar()
    assert ep["produzido_em"] is None
