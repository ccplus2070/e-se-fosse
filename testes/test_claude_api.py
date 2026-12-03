"""Chamada ao Claude pela API: o Opus 5.5 sempre pensa, e o raciocínio conta no max_tokens.

Com 8000 o roteiro longo estourava o limite e voltava sem texto ("A resposta não trouxe JSON").
"""
import asyncio
import sys
import types

import pytest

from app.servicos import roteirista


class _Bloco:
    def __init__(self, tipo, texto=""):
        self.type = tipo
        if tipo == "text":
            self.text = texto
        else:
            self.thinking = ""


class _Final:
    def __init__(self, stop, blocos):
        self.stop_reason = stop
        self.content = blocos


def _instalar(monkeypatch, final, pedidos):
    class _Stream:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get_final_message(self):
            return final

    class _Mensagens:
        def stream(self, **kw):
            pedidos.append(kw)
            return _Stream()

    class _Cliente:
        def __init__(self, **kw):
            self.messages = _Mensagens()

    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(AsyncAnthropic=_Cliente))
    monkeypatch.setattr(roteirista.config, "segredo", lambda nome: "chave-teste")


def test_usa_stream_com_folga_para_o_raciocinio(monkeypatch):
    pedidos = []
    _instalar(monkeypatch, _Final("end_turn", [_Bloco("thinking"), _Bloco("text", '{"titulo": "ok"}')]), pedidos)
    r = asyncio.run(roteirista._pela_api("escreva", "claude-opus-5-5"))
    assert r == {"titulo": "ok"}
    assert pedidos[0]["max_tokens"] >= 32000


def test_limite_estourado_vira_erro_claro(monkeypatch):
    _instalar(monkeypatch, _Final("max_tokens", [_Bloco("thinking")]), [])
    with pytest.raises(roteirista.ErroRoteiro, match="limite"):
        asyncio.run(roteirista._pela_api("escreva", "claude-opus-5-5"))


def test_recusa_vira_erro_claro(monkeypatch):
    _instalar(monkeypatch, _Final("refusal", []), [])
    with pytest.raises(roteirista.ErroRoteiro, match="recusou"):
        asyncio.run(roteirista._pela_api("escreva", "claude-opus-5-5"))
