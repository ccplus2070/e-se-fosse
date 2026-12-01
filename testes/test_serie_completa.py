"""O completo da série: quando nasce, onde fica e o que acontece se falhar."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

from app import banco, config
from app.servicos import episodios, eventos, montagem, producao, serie


def _plano(quantos: int = 3, nome: str = "A escola travou") -> dict:
    return serie.limpar_plano({
        "serie": nome, "premissa": "A escola vira um jogo e ninguém sai",
        "episodios": [{"numero": i + 1, "premissa": f"dia {i + 1}",
                       "gancho": f"Próximo: e se o dia {i + 2} chegasse?"}
                      for i in range(quantos)]})


def _pasta(eid: int) -> Path:
    return config.EPISODIOS / f"ep{eid:03d}-teste"


def _serie(quantos: int = 3, prontos: int | None = None, shorts: bool = True,
           numeros: list[int] | None = None) -> list[dict]:
    """Cria a novelinha e as pastas de produção, como se os episódios tivessem rodado."""
    banco.iniciar()
    plano = _plano(quantos)
    numeros = numeros or [item["numero"] for item in plano["episodios"]]
    criados = []
    for numero in numeros:
        ep, _ = episodios.criar(plano["episodios"][numero - 1]["premissa"], "Escola",
                                formato="novelinha", serie_nome=plano["serie"],
                                serie_numero=numero)
        criados.append(ep)
    for ep in criados:
        pasta = _pasta(ep["id"])
        (pasta / "saida").mkdir(parents=True, exist_ok=True)
        if shorts:
            (pasta / "saida" / "short.mp4").write_bytes(b"x")
        episodios._arquivo_do_plano(ep["id"]).write_text(
            json.dumps(plano, ensure_ascii=False), "utf-8")
    prontos = len(criados) if prontos is None else prontos
    with banco.conectar() as con:
        for ep in criados[:prontos]:
            con.execute("UPDATE episodio SET status = 'pronto' WHERE id = ?", (ep["id"],))
    return criados


def _montador(monkeypatch) -> list[list[Path]]:
    """No lugar da concatenação: guarda a ordem e escreve o destino."""
    chamadas: list[list[Path]] = []

    def falso(videos, destino):
        chamadas.append(list(videos))
        Path(destino).parent.mkdir(parents=True, exist_ok=True)
        Path(destino).write_bytes(f"completo-{len(chamadas)}".encode())
        return Path(destino)

    monkeypatch.setattr(montagem, "montar_completo", falso)
    monkeypatch.setattr(montagem, "descricao_video", lambda _v: {"duracao": 50.0})
    return chamadas


def test_ultimo_episodio_pronto_gera_o_completo(monkeypatch):
    criados = _serie(3)
    chamadas = _montador(monkeypatch)

    asyncio.run(producao._completar_serie(criados[2]["id"]))

    destino = _pasta(criados[2]["id"]) / "saida" / "completo.mp4"
    assert destino.read_bytes() == b"completo-1"
    assert chamadas == [[_pasta(e["id"]) / "saida" / "short.mp4" for e in criados]]
    resumo = json.loads((destino.parent / "completo.json").read_text("utf-8"))
    assert resumo["serie"] == "A escola travou"
    assert [e["numero"] for e in resumo["episodios"]] == [1, 2, 3]
    assert resumo["duracao_s"] == 150.0 and len(resumo["videos"]) == 3
    # o texto do YouTube do completo fica pronto junto, sem herdar o do Short
    texto = json.loads((destino.parent / "publicacao-completo.json").read_text("utf-8"))
    assert texto["titulo"].startswith("A escola travou")
    assert "3 episódios" in texto["titulo"]
    assert "dia 1" in texto["descricao"] and "dia 3" in texto["descricao"]


def test_episodio_do_meio_reprocessado_refaz_o_completo_no_ultimo(monkeypatch):
    criados = _serie(3)
    chamadas = _montador(monkeypatch)

    asyncio.run(producao._completar_serie(criados[1]["id"]))
    asyncio.run(producao._completar_serie(criados[1]["id"]))

    destino = _pasta(criados[2]["id"]) / "saida" / "completo.mp4"
    assert destino.read_bytes() == b"completo-2"        # refeito, não acumulou
    assert len(chamadas) == 2
    assert not (_pasta(criados[1]["id"]) / "saida" / "completo.mp4").exists()


def test_serie_incompleta_nao_gera(monkeypatch):
    criados = _serie(3, prontos=2)
    chamadas = _montador(monkeypatch)

    asyncio.run(producao._completar_serie(criados[0]["id"]))

    assert chamadas == []
    assert not (_pasta(criados[2]["id"]) / "saida" / "completo.mp4").exists()


def test_falta_short_nao_gera_e_avisa():
    criados = _serie(3, shorts=False)

    asyncio.run(producao._completar_serie(criados[2]["id"]))

    assert not (_pasta(criados[2]["id"]) / "saida" / "completo.mp4").exists()


def test_fora_de_ordem_nao_gera(monkeypatch):
    criados = _serie(3, numeros=[1, 3])                 # buraco no 2
    chamadas = _montador(monkeypatch)

    asyncio.run(producao._completar_serie(criados[-1]["id"]))

    assert chamadas == []


def test_falha_do_ffmpeg_nao_derruba_a_producao(monkeypatch):
    criados = _serie(3)
    avisos = []

    def explode(_videos, _destino):
        raise RuntimeError("ffmpeg falhou ao juntar a novelinha (completo.mp4)")

    monkeypatch.setattr(montagem, "montar_completo", explode)
    monkeypatch.setattr(eventos, "publicar",
                        lambda tipo, texto, nivel="info", **k: avisos.append(tipo))

    asyncio.run(producao._completar_serie(criados[2]["id"]))   # não levanta

    assert "serie.completa_falhou" in avisos
    assert not (_pasta(criados[2]["id"]) / "saida" / "completo.mp4").exists()


def test_completo_velho_e_refeito_pela_varredura(monkeypatch):
    import os

    criados = _serie(3)
    chamadas = _montador(monkeypatch)
    asyncio.run(producao._completar_serie(criados[2]["id"]))
    assert len(chamadas) == 1

    # recente: a varredura não mexe
    assert asyncio.run(producao.atualizar_completos()) == []
    assert len(chamadas) == 1

    # o completo ficou para trás (um Short foi refeito): a varredura refaz, uma vez
    completo = _pasta(criados[2]["id"]) / "saida" / "completo.mp4"
    os.utime(completo, (completo.stat().st_atime, completo.stat().st_mtime - 60))
    assert asyncio.run(producao.atualizar_completos()) == ["A escola travou"]
    assert len(chamadas) == 2
    assert asyncio.run(producao.atualizar_completos()) == []


def test_varredura_nao_junta_serie_incompleta(monkeypatch):
    _serie(3, prontos=2)
    chamadas = _montador(monkeypatch)

    assert asyncio.run(producao.atualizar_completos()) == []
    assert chamadas == []


def test_sketch_nao_tem_completo(monkeypatch):
    banco.iniciar()
    ep, _ = episodios.criar("E se a prova falasse?", "Escola")
    chamadas = _montador(monkeypatch)

    asyncio.run(producao._completar_serie(ep["id"]))

    assert chamadas == []
