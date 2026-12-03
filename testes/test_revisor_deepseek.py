import asyncio

from app.servicos import debate_roteiro as dr
from app.servicos import roteirista as rt


def _chaves(monkeypatch, tem):
    monkeypatch.setattr(dr.config, "carregar", lambda: {"roteiro": {"revisor": "auto", "provedor": "api", "mesa_direcao": False}})
    monkeypatch.setattr(dr.config, "segredo", lambda k: "x" if k in tem else None)


def test_ordem_dos_revisores(monkeypatch):
    _chaves(monkeypatch, {"gemini_gratis", "deepseek", "anthropic"})
    assert dr.revisores_para("api") == ["deepseek", "gemini"]
    assert dr.revisores_para("cli") == ["deepseek", "gemini"]
    assert dr.revisores_para("gemini") == ["deepseek", "api"]
    assert dr.revisores_para("deepseek") == ["gemini", "api"]
    # com a xAI, o Grok entra primeiro e a mesa chega a 3 revisores (todos com chave, sem o autor)
    _chaves(monkeypatch, {"gemini_gratis", "deepseek", "anthropic", "xai"})
    assert dr.revisores_para("api") == ["grok", "deepseek", "gemini"]
    assert dr.revisores_para("grok") == ["deepseek", "gemini", "api"]
    assert dr.MAX_REVISORES == 3
    _chaves(monkeypatch, {"anthropic"})
    assert dr.revisores_para("api") == []


def test_gemini_falha_e_deepseek_revisa(monkeypatch):
    _chaves(monkeypatch, {"gemini", "deepseek"})
    monkeypatch.setattr(rt.config, "carregar", lambda: {"roteiro": {"revisor": "auto", "provedor": "api", "mesa_direcao": False}})
    chamados = []

    async def revisar(roteiro, tema, pilar, pers, revisor, autor, conversa=""):
        chamados.append(revisor)
        if revisor == "gemini":
            raise rt.ErroRoteiro("O Gemini chegou ao limite de uso (429).")
        return {"nota": 9, "notas": {"gancho": 9}, "dicas": [], "comentario": "bom"}

    monkeypatch.setattr(rt, "_revisar", revisar)
    r = asyncio.run(rt._debater({"titulo": "t", "cenas": []}, "p", "tema", "Escola", [], set(), None))
    assert chamados == ["deepseek", "gemini"]       # o Gemini cai depois de o DeepSeek revisar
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


def test_rodada_substitui_quem_cai(monkeypatch):
    """Quem cai (sem crédito, erro) sai e o próximo da lista entra: a mesa fica com até 3."""
    chamados = []

    async def revisar(roteiro, tema, pilar, pers, revisor, autor, **k):
        chamados.append(revisor)
        if revisor == "grok":
            raise rt.ErroRoteiro("Os créditos acabaram (402).")
        return {"notas": dict.fromkeys(dr.CRITERIOS, 9), "nota": 9.0, "comentario": "ok", "dicas": []}

    monkeypatch.setattr(rt, "_revisar", revisar)
    debate = dr.novo("Claude", "Grok")
    presentes, pareceres = asyncio.run(rt._rodada(debate, {"titulo": "x", "cenas": []}, "t", "Escola", [],
                                                  ["grok", "deepseek", "gemini", "api"], "api"))
    assert presentes == ["deepseek", "gemini", "api"] and len(pareceres) == 3
    assert chamados == ["grok", "deepseek", "gemini", "api"]
    # ninguém cai: param os 3 primeiros (o 4º nem é chamado)
    chamados.clear()
    monkeypatch.setattr(rt, "_revisar", lambda *a, **k: revisar(*a[:4], "deepseek", *a[5:], **k))
    presentes, _ = asyncio.run(rt._rodada(dr.novo("Claude", "DeepSeek"), {"titulo": "x", "cenas": []}, "t",
                                          "Escola", [], ["deepseek", "gemini", "api", "grok"], "api"))
    assert presentes == ["deepseek", "gemini", "api"] and len(chamados) == 3
