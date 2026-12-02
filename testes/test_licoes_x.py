"""Lições do X: pedido para a xAI, leitura da resposta, estados e entrada no prompt do roteirista."""
from __future__ import annotations

import asyncio
import json
from datetime import date

import pytest

from app import config
from app.servicos import licoes_x, roteirista


def _resposta(licoes):
    return {"model": "grok-4.3",
            "output": [{"type": "custom_tool_call", "name": "x_keyword_search"},
                       {"type": "message", "content": [{"type": "output_text", "text": json.dumps({"licoes": licoes})}]}],
            "usage": {"input_tokens": 1000, "output_tokens": 500,
                      "server_side_tool_usage_details": {"x_posts_fetched": 40}}}


def test_pedido_usa_x_search_com_perfis_e_datas():
    p = licoes_x.montar_pedido(["CelticMatheus"], 14, hoje=date(2026, 12, 2))
    tool = p["tools"][0]
    assert tool["type"] == "x_search" and tool["allowed_x_handles"] == ["CelticMatheus"]
    assert tool["from_date"] == "2026-11-18" and tool["to_date"] == "2026-12-03"


def test_perfil_aceita_link_e_arroba():
    assert licoes_x.limpar_perfil("https://x.com/CelticMatheus") == "CelticMatheus"
    assert licoes_x.limpar_perfil("@CelticMatheus") == "CelticMatheus"
    assert licoes_x.limpar_perfil("isso não é perfil!") == ""


def test_custo_e_interpretacao():
    d = _resposta([{"tecnica": "Gancho com pergunta", "como_no_nosso_estilo": "personagem pergunta no 1º segundo"}, {"x": 1}])
    assert abs(licoes_x._custo(d) - (40 * 0.005 + 1000 * 1.25e-6 + 500 * 2.5e-6)) < 1e-9
    assert [x["tecnica"] for x in licoes_x.interpretar(d)] == ["Gancho com pergunta"]


def test_coletar_grava_sem_repetir_e_anota_gasto(monkeypatch):
    monkeypatch.setattr(config, "segredo", lambda n: "k" if n == "xai" else None)
    gastos = []
    from app.servicos import gastos as g
    monkeypatch.setattr(g, "registrar_gasto", lambda *a, **k: gastos.append(a))

    class R:
        status_code = 200
        text = ""

        def json(self):
            return _resposta([{"tecnica": "Loop no final"}, {"tecnica": "Gancho"}])

    class Cliente:
        def __init__(self, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, json, headers):
            assert headers["Authorization"] == "Bearer k" and json["tools"][0]["type"] == "x_search"
            return R()

    import httpx
    monkeypatch.setattr(httpx, "AsyncClient", Cliente)
    r1 = asyncio.run(licoes_x.coletar(modo="ampla"))
    r2 = asyncio.run(licoes_x.coletar(modo="ampla"))
    assert r1["novas"] == 2 and r2["novas"] == 0 and len(gastos) == 2 and gastos[0][0] == "xai"


def test_estados_limite_e_prompt():
    licoes = [{"id": str(i), "tecnica": f"T{i}", "como_no_nosso_estilo": "x", "estado": "nova"} for i in range(5)]
    licoes_x._gravar(licoes)
    for i in range(3):
        licoes_x.mudar_estado(str(i), "testando")
    with pytest.raises(licoes_x.ErroX):
        licoes_x.mudar_estado("3", "testando")
    assert licoes_x.ids_em_teste() == ["0", "1", "2"]
    prompt = roteirista.montar_prompt("um tema", [{"nome": "Léo", "papel": "menino"}])
    assert "TÉCNICAS DE ENGAJAMENTO" in prompt and "T0" in prompt and "T4" not in prompt


def test_pesquisa_ampla_nao_filtra_perfil_e_usa_termos():
    p = licoes_x.montar_pedido([], 7, hoje=date(2026, 12, 2), lista_termos=["retenção em Shorts"])
    tool = p["tools"][0]
    assert "allowed_x_handles" not in tool and tool["type"] == "x_search"
    assert "retenção em Shorts" in p["input"][0]["content"] and "X inteiro" in p["input"][0]["content"]


def test_termos_salvos_e_modo_invalido(monkeypatch):
    assert licoes_x.salvar_termos(["  a ", "a", "b"]) == ["a", "b"] and licoes_x.termos() == ["a", "b"]
    monkeypatch.setattr(config, "segredo", lambda n: "k")
    with pytest.raises(licoes_x.ErroX, match="Modo"):
        asyncio.run(licoes_x.coletar(modo="tudo"))
