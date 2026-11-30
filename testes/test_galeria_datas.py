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


def test_galeria_do_agente_tem_data_e_ordena_como_o_painel(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    for nome, titulo, quando, dur in (("ep01-a", "Banana", 1_900_000_000, 30.0),
                                      ("ep02-b", "Abacaxi", 2_000_000_000, 50.0)):
        saida = config.EPISODIOS / nome / "saida"
        saida.mkdir(parents=True)
        (config.EPISODIOS / nome / "roteiro.json").write_text(f'{{"titulo": "{titulo}"}}', "utf-8")
        (saida / "short.mp4").write_bytes(nome.encode())
        os.utime(saida / "short.mp4", (quando, quando))
    durs = {"ep01-a": 30.0, "ep02-b": 50.0}
    monkeypatch.setattr(galeria, "_duracao", lambda arq: durs[arq.parent.parent.name])
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        def pastas(ordem):
            r = c.get(f"/api/agente/galeria?ordem={ordem}")
            assert r.status_code == 200
            return [e["pasta"] for e in r.json()["episodios"]]
        assert pastas("recentes") == ["ep02-b", "ep01-a"]
        assert pastas("antigos") == ["ep01-a", "ep02-b"]
        assert pastas("titulo") == ["ep02-b", "ep01-a"]                      # Abacaxi, Banana
        assert pastas("duracao") == ["ep02-b", "ep01-a"]
        ep = c.get("/api/agente/galeria").json()["episodios"][0]
        assert ep["produzido_em"] == galeria._iso(2_000_000_000) and ep["arquivos"][0]["alterado_em"]
        r = c.get("/api/agente/galeria?ordem=aleatoria")
        assert r.status_code == 422 and r.json()["erro"]["codigo"] == "ORDEM_INVALIDA"


def test_pasta_sem_arquivo_fica_sem_data(tmp_path, monkeypatch):
    (config.EPISODIOS / "ep02-vazio").mkdir(parents=True)
    [ep] = galeria.listar()
    assert ep["produzido_em"] is None
