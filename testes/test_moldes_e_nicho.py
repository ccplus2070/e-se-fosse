"""Moldes dos virais (estrutura do roteiro) e validação de pilar novo no YouTube."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app import config
from app.servicos import consultoria, moldes, nicho, radar


@pytest.fixture
def cliente():
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        yield c


VTT = """WEBVTT
Kind: captions
Language: pt

00:00:00.000 --> 00:00:01.500
e se a escola<00:00:00.800><c> virasse jogo</c>

00:00:01.500 --> 00:00:03.000
e se a escola virasse jogo

00:00:03.000 --> 00:00:05.200
o professor <c>vira o chefão</c>
"""


def test_ler_vtt_tira_tags_e_repeticao():
    frases = moldes.ler_vtt(VTT)
    assert frases == [(0.0, "e se a escola virasse jogo"), (3.0, "o professor vira o chefão")]


def _ranking(tmp_vids):
    pasta = config.RADAR / "ranking"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "2099-01-01.json").write_text(json.dumps(tmp_vids), "utf-8")


def test_candidatos_so_outlier_curto_e_novo():
    vids = [
        {"video_id": "curtoforte", "titulo": "A", "outlier": 8, "views": 900000, "duracao": 45},
        {"video_id": "longo", "titulo": "B", "outlier": 12, "views": 2000000, "duracao": 900},
        {"video_id": "fraco", "titulo": "C", "outlier": 1.2, "views": 5000, "duracao": 40},
        {"video_id": "semdur", "titulo": "D", "outlier": 4, "views": 80000},
    ]
    c = [v["video_id"] for v in moldes.candidatos(vids)]
    assert c == ["curtoforte", "semdur"]


def test_quebrar_grava_molde_sem_transcricao(monkeypatch):
    monkeypatch.setattr(moldes, "legenda", lambda vid: moldes.ler_vtt(VTT) + [(9.0, "e você, o que faria?")])

    async def falso(prompt, busca_web, imagens=None):
        assert "MOLDE" in prompt and "[3s] o professor vira o chefão" in prompt and not busca_web
        return {"resumo": "escola vira jogo", "gancho": {"segundo": 0, "como": "pergunta na tela"},
                "degraus": [{"segundo": 3, "o_que_acontece": "professor vira chefão"}],
                "molde": "rotina comum vira regra de jogo", "como_usar": "Bia e Davi",
                "exemplo_tema": "E se a cantina tivesse fase bônus?", "pilar": "Escola",
                "nao_copiar": "o bordão do autor", "serve_para_short": True}, []
    monkeypatch.setattr(consultoria, "_gemini", falso)
    import asyncio
    m = asyncio.run(moldes.quebrar({"video_id": "abc123", "titulo": "Escola game", "outlier": 7, "views": 500000}))
    assert m["molde"] and m["falas"] == 3
    salvo = json.loads((config.RADAR / "moldes" / "abc123.json").read_text("utf-8"))
    assert "o professor vira o chefão" not in json.dumps(salvo, ensure_ascii=False)   # transcrição não é guardada
    assert moldes.para_o_contexto()[0]["molde"] == "rotina comum vira regra de jogo"
    # já quebrado não volta como candidato
    assert not moldes.candidatos([{"video_id": "abc123", "outlier": 9, "duracao": 40}])


def test_sem_legenda_marca_e_nao_chama_gemini(monkeypatch):
    monkeypatch.setattr(moldes, "legenda", lambda vid: [])

    async def proibido(*a, **k):
        raise AssertionError("não devia chamar o Gemini")
    monkeypatch.setattr(consultoria, "_gemini", proibido)
    import asyncio
    m = asyncio.run(moldes.quebrar({"video_id": "mudo1", "titulo": "X", "outlier": 5}))
    assert m["sem_legenda"] and not any(x["video_id"] == "mudo1" for x in moldes.listar())


def test_notas_do_nicho():
    aberto = [{"video_id": str(i), "canal_id": f"c{i}", "views": 400_000, "duracao": 40} for i in range(12)]
    n = nicho.notas(aberto)
    assert n["demanda"] > 8 and n["abertura"] > 8 and n["curto"] == 10 and n["veredito"] == "vale testar"
    fechado = [{"video_id": str(i), "canal_id": "um", "views": 2_000, "duracao": 600} for i in range(12)]
    f = nicho.notas(fechado)
    assert f["nota"] < 4.5 and f["veredito"].startswith("fraco")
    assert nicho.notas([])["veredito"] == "sem dados"


def test_termos_do_pilar():
    assert nicho.termos_do_pilar("Sátira > Novelas") == ["Novelas", "Novelas animação", "e se Novelas"]
    assert nicho.termos_do_pilar("X", termos=["novela exagerada", " "]) == ["novela exagerada"]


def test_validar_proposta_de_pilar_grava_a_nota(cliente, monkeypatch):
    buscas = []

    def falsa_busca(termo, quantos=12):
        buscas.append(termo)
        return [{"video_id": f"{termo}-{i}", "canal_id": f"c{i}", "canal": f"Canal {i}", "titulo": f"{termo} {i}",
                 "views": 250_000, "duracao": 50} for i in range(5)]
    monkeypatch.setattr(radar, "buscar_por_termo", falsa_busca)
    prop = consultoria.criar_proposta("estudio", "gemini", {
        "tipo": "novo_pilar", "titulo": "Pilar de novela",
        "pilar": {"nome": "Sátira > Novelas", "descricao": "clichês", "termos": ["novela exagerada", "parodia novela"]}})
    r = cliente.post(f"/api/consultoria/validar/{prop['id']}").json()
    assert buscas == ["novela exagerada", "parodia novela"]
    assert r["validacao"]["nota"] > 6 and len(r["validacao"]["exemplos"]) == 5
    p = next(x for x in cliente.get("/api/consultoria").json()["pendentes"] if x["id"] == prop["id"])
    assert p["dados"]["validacao"]["veredito"] and p["status"] == "pendente"   # validar não aprova
    # o agente também valida, mas não aprova
    assert cliente.post(f"/api/agente/consultoria/validar/{prop['id']}").json()["ok"]
    acao = consultoria.criar_proposta("estudio", "gemini", {"tipo": "acao", "titulo": "outra coisa"})
    assert cliente.post(f"/api/consultoria/validar/{acao['id']}").status_code == 400


def test_rotas_de_moldes(cliente):
    r = cliente.get("/api/radar").json()
    assert "moldes" in r and "quebra" in r
    a = cliente.get("/api/agente/radar/moldes").json()
    assert a["ok"] and "faltam_quebrar" in a
