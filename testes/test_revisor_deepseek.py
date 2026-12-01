import asyncio

from app.servicos import debate_roteiro as dr
from app.servicos import roteirista as rt


def _chaves(monkeypatch, tem):
    monkeypatch.setattr(dr.config, "carregar", lambda: {"roteiro": {"revisor": "auto", "provedor": "api", "mesa_direcao": False}})
    monkeypatch.setattr(dr.config, "segredo", lambda k: "x" if k in tem else None)


def test_ordem_dos_revisores(monkeypatch):
    _chaves(monkeypatch, {"gemini_gratis", "deepseek", "anthropic"})
    assert dr.revisores_para("api") == ["gemini", "deepseek"]
    assert dr.revisores_para("cli") == ["gemini", "deepseek"]
    assert dr.revisores_para("gemini") == ["deepseek", "api"]
    assert dr.revisores_para("deepseek") == ["gemini", "api"]
    _chaves(monkeypatch, {"anthropic"})
    assert dr.revisores_para("api") == []


def test_gemini_falha_e_deepseek_revisa(monkeypatch):
    _chaves(monkeypatch, {"gemini", "deepseek"})
    monkeypatch.setattr(rt.config, "carregar", lambda: {"roteiro": {"revisor": "auto", "provedor": "api", "mesa_direcao": False}})
    chamados = []

    async def revisar(roteiro, tema, pilar, pers, revisor, autor):
        chamados.append(revisor)
        if revisor == "gemini":
            raise rt.ErroRoteiro("O Gemini chegou ao limite de uso (429).")
        return {"nota": 9, "notas": {"gancho": 9}, "dicas": [], "comentario": "bom"}

    monkeypatch.setattr(rt, "_revisar", revisar)
    r = asyncio.run(rt._debater({"titulo": "t", "cenas": []}, "p", "tema", "Escola", [], set(), None))
    assert chamados == ["gemini", "deepseek"]
    assert r["_debate"]["revisor"] == "DeepSeek"
    assert r["_debate"]["fora_da_mesa"] == ["Gemini"]


def test_todos_falham_nao_trava(monkeypatch):
    _chaves(monkeypatch, {"gemini", "deepseek"})
    monkeypatch.setattr(rt.config, "carregar", lambda: {"roteiro": {"revisor": "auto", "provedor": "api", "mesa_direcao": False}})

    async def revisar(*a, **k):
        raise rt.ErroRoteiro("fora")

    monkeypatch.setattr(rt, "_revisar", revisar)
    r = asyncio.run(rt._debater({"titulo": "t", "cenas": []}, "p", "tema", "Escola", [], set(), None))
    assert r["_debate"]["decisao"] == "sem revisão"


def test_gemini_tenta_chave_gratis_e_depois_a_paga(monkeypatch):
    monkeypatch.setattr(rt.config, "segredo", lambda k: {"gemini_gratis": "G", "gemini": "P"}.get(k))
    usadas = []

    async def com(chave, prompt, modelo):
        usadas.append(chave)
        if chave == "G":
            raise rt.ErroRoteiro("429")
        return {"ok": 1}

    monkeypatch.setattr(rt, "_gemini_com", com)
    assert asyncio.run(rt._pelo_gemini("p", "gemini-3.8-flash")) == {"ok": 1}
    assert usadas == ["G", "P"]
