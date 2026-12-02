"""Grok como roteirista/revisor: Responses API da xAI, JSON tirado do texto e gasto anotado."""
from __future__ import annotations

import asyncio
import json

from app import config
from app.servicos import debate_roteiro as dr, roteirista


def test_grok_escreve_pela_responses_api(monkeypatch):
    monkeypatch.setattr(config, "segredo", lambda n: "k" if n == "xai" else None)
    gastos = []
    from app.servicos import gastos as g
    monkeypatch.setattr(g, "registrar_gasto", lambda *a, **k: gastos.append(a))

    class R:
        status_code = 200
        text = ""

        def json(self):
            return {"output": [{"type": "message", "content": [
                {"type": "output_text", "text": "```json\n" + json.dumps({"titulo": "E se?", "cenas": []}) + "\n```"}]}],
                "usage": {"cost_in_nano_usd": 2_500_000}}

    class C:
        def __init__(self, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, headers, json):
            assert url.endswith("/v1/responses") and json["model"].startswith("grok")
            return R()

    import httpx
    monkeypatch.setattr(httpx, "AsyncClient", C)
    r = asyncio.run(roteirista._pedir("P", "grok", "qualquer"))
    assert r["titulo"] == "E se?" and abs(gastos[0][2] - 0.0025) < 1e-9


def test_grok_entra_na_mesa_com_a_chave_da_xai(monkeypatch):
    monkeypatch.setattr(config, "carregar", lambda: {"roteiro": {"revisor": "auto"}})
    monkeypatch.setattr(config, "segredo", lambda n: "k" if n == "xai" else None)
    assert dr.revisores_para("deepseek") == ["grok"] and dr.NOME["grok"] == "Grok"
