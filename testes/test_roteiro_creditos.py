"""Créditos do Gemini acabados viram uma mensagem clara, não "resposta inutilizável"."""
import asyncio
import sys
import types

import pytest

from app.servicos import roteirista


def test_402_vira_aviso_de_credito(monkeypatch):
    class Modelos:
        def generate_content(self, **k):
            raise RuntimeError("402 RESOURCE_EXHAUSTED. Your prepayment credits are depleted.")

    class Cliente:
        def __init__(self, **k):
            self.models = Modelos()

    genai = types.SimpleNamespace(Client=Cliente)
    tipos = types.SimpleNamespace(GenerateContentConfig=lambda **k: None, HttpOptions=lambda **k: None)
    monkeypatch.setitem(sys.modules, "google.genai", types.SimpleNamespace(**genai.__dict__, types=tipos))
    monkeypatch.setitem(sys.modules, "google.genai.types", tipos)
    monkeypatch.setattr(roteirista.config, "segredo", lambda k: "x")
    with pytest.raises(roteirista.ErroRoteiro, match="créditos do Gemini acabaram"):
        asyncio.run(roteirista._pelo_gemini("p", "gemini-x"))
