"""Integração: manual do Grok (/grok), documentos, OpenAPI do agente e estado das contas."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.servicos import integracao


@pytest.fixture
def cliente():
    from app.main import app
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        yield c


def test_manual_tem_instrucoes_e_biblioteca(cliente):
    r = cliente.get("/grok")
    assert r.status_code == 200 and "Biblioteca da API" in r.text
    assert "/api/agente/consultoria/relatorios" in r.text and "/grok/doc/grokbot" in r.text


def test_documentos_viram_html(cliente):
    r = cliente.get("/grok/doc/grokbot")
    assert r.status_code == 200 and "<h2" in r.text and "Gerentes do estúdio" in r.text
    assert cliente.get("/grok/doc/nao-existe").status_code == 404


def test_openapi_so_do_agente(cliente):
    d = cliente.get("/api/agente/openapi.json").json()
    assert d["paths"] and all(p.startswith("/api/agente") for p in d["paths"])


def test_estado_das_integracoes(cliente):
    d = cliente.get("/api/integracao").json()
    assert {"youtube", "tiktok", "instagram", "grok"} <= set(d["estado"])
    assert d["api"]["rotas"] > 40 and d["api"]["manual"] == "/grok"
    assert any(doc["nome"] == "regras" for doc in d["documentos"])


def test_markdown_basico():
    h = integracao.md_para_html("# Título\n\n- um **forte**\n- dois `código`\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n```\nx < y\n```")
    assert "<h1" in h and "<ul>" in h and "<b>forte</b>" in h and "<code>código</code>" in h
    assert "<table>" in h and "<td>2</td>" in h and "x &lt; y" in h
