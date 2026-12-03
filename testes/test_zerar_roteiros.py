"""Zerar e refazer os roteiros dos episódios não publicados (com backup)."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime

from app import banco, config
from app.servicos import direcao, episodios, zerar_roteiros

AGORA = datetime(2026, 12, 3, 10, 0, 0)


def _ep(tema: str, com_pasta: bool = True) -> int:
    banco.iniciar()
    ep, _ = episodios.criar(tema)
    eid = ep["id"]
    direcao.gravar_roteiro(eid, {"titulo": tema, "cenas": [{"id": 1, "falas": []}]})
    with banco.conectar() as con:
        con.execute("INSERT INTO checkpoint (episodio_id, etapa, estado, por, nota, video_sha256, em) "
                    "VALUES (?, 'roteiro', 'pendente', '', '', '', '2026-12-03')", (eid,))
        con.execute("UPDATE episodio SET roteiro = '{\"cenas\": [1]}', passo = 5 WHERE id = ?", (eid,))
    if com_pasta:
        (config.EPISODIOS / f"ep{eid:03d}-x" / "saida").mkdir(parents=True)
        (config.EPISODIOS / str(eid)).mkdir(parents=True, exist_ok=True)
        (config.EPISODIOS / str(eid) / "debate-roteiro.json").write_text("{}", "utf-8")
    return eid


def _linhas(tabela: str, eid: int) -> int:
    with banco.conectar() as con:
        return con.execute(f"SELECT COUNT(*) FROM {tabela} WHERE episodio_id = ?", (eid,)).fetchone()[0]


def test_publicado_fica_intacto():
    no_youtube = _ep("E se a prova fosse surpresa?")
    com_arquivo = _ep("E se o sinal tocasse ao contrário?")
    livre = _ep("E se o recreio durasse o dia todo?")
    with banco.conectar() as con:
        con.execute("UPDATE episodio SET youtube_id = 'abc' WHERE id = ?", (no_youtube,))
    (config.EPISODIOS / f"ep{com_arquivo:03d}-x" / "saida" / "publicado-short.json").write_text("{}", "utf-8")
    meus = {no_youtube, com_arquivo, livre}          # o banco novo já traz um episódio de exemplo
    assert [e["id"] for e in zerar_roteiros.candidatos() if e["id"] in meus] == [livre]
    r = zerar_roteiros.zerar(AGORA)
    assert [e for e in r["episodios"] if e in meus] == [livre]
    for eid in (no_youtube, com_arquivo):
        assert _linhas("episodio_roteiro", eid) == 1 and (config.EPISODIOS / f"ep{eid:03d}-x").exists()


def test_backup_e_limpeza():
    eid = _ep("E se o recreio durasse o dia todo?")
    r = zerar_roteiros.zerar(AGORA)
    backup = config.DADOS / ".lixeira-zerar-20261203-100000"
    assert r["backup"] == str(backup)
    for tabela in ("episodio_roteiro", "direcao_fala", "checkpoint"):
        assert _linhas(tabela, eid) == 0
    salvo = json.loads((backup / "banco.json").read_text("utf-8"))
    assert salvo[str(eid)]["episodio_roteiro"] and salvo[str(eid)]["checkpoint"]
    assert (backup / "episodios" / f"ep{eid:03d}-x").is_dir() and (backup / "episodios" / str(eid)).is_dir()
    assert not (config.EPISODIOS / f"ep{eid:03d}-x").exists() and not (config.EPISODIOS / str(eid)).exists()
    ep = episodios.ler(eid)
    assert (ep["roteiro"], ep["passo"], ep["status"]) == ("", 2, "rascunho")
    assert direcao.ler_roteiro(eid) is None


def test_repetidos_viram_um():
    a = _ep("E se a fila da cantina nunca andasse?")
    b = _ep("e se a FILA da cantina nunca andasse", com_pasta=False)
    c = _ep("E se eu acordasse com 3 olhos?", com_pasta=False)
    r = zerar_roteiros.zerar(AGORA)
    assert [e for e in r["episodios"] if e in (a, b, c)] == [a, c] and r["removidos"] == [b]
    with banco.conectar() as con:
        assert con.execute("SELECT COUNT(*) FROM episodio WHERE id = ?", (b,)).fetchone()[0] == 0


def test_lote_segue_depois_de_falha(monkeypatch):
    chamados = []

    async def escrever(eid, pedido="", produzir_sozinho=True):
        chamados.append((eid, produzir_sozinho))
        if eid == 1:
            raise RuntimeError("Os créditos do Gemini acabaram (402).")
        return {"ok": True}

    monkeypatch.setattr(episodios, "escrever_roteiro", escrever)
    r = asyncio.run(zerar_roteiros.refazer([1, 2]))
    assert chamados == [(1, False), (2, False)]
    assert (r["total"], r["feitos"], r["ok"]) == (2, 2, 1)
    assert r["falhas"][0]["id"] == 1 and "402" in r["falhas"][0]["erro"] and r["atual"] is None


def test_rotas_pedem_confirmacao_e_mostram_andamento(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    eid = _ep("E se o recreio durasse o dia todo?")
    feitos = []

    async def escrever(eid, pedido="", produzir_sozinho=True):
        feitos.append(eid)
        return {"ok": True}

    monkeypatch.setattr(episodios, "escrever_roteiro", escrever)
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        assert c.post("/api/zerar-roteiros").status_code == 400
        antes = c.get("/api/zerar-roteiros").json()
        assert antes["estado"] == "parado" and antes["candidatos"] >= 1
        r = c.post("/api/zerar-roteiros?confirmar=sim").json()
        assert r["lote"]["backup"] and r["estado"] in ("rodando", "pronto")
        import time
        for _ in range(50):
            if c.get("/api/zerar-roteiros").json()["estado"] != "rodando":
                break
            time.sleep(0.05)
        depois = c.get("/api/zerar-roteiros").json()
    assert depois["estado"] == "pronto" and eid in feitos and depois["lote"]["ok"] == depois["lote"]["total"]
    assert episodios.ler(eid)["passo"] == 2


def test_nao_zera_com_producao_na_fila():
    """Produção ou desenho na fila: zerar moveria a pasta no meio do render. Recusa e não mexe em nada."""
    import pytest

    from app.servicos.fila import fila
    eid = _ep("E se o recreio durasse o dia todo?")
    fila.novo("Produção", episodio_id=eid)
    with pytest.raises(zerar_roteiros.TrabalhoAtivo) as erro:
        zerar_roteiros.comecar()
    assert str(eid) in str(erro.value)
    assert _linhas("episodio_roteiro", eid) == 1 and (config.EPISODIOS / f"ep{eid:03d}-x").exists()
