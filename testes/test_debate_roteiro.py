"""Gemini x Claude: uma IA escreve, a outra revisa; nota baixa vira uma reescrita."""
import asyncio

from app.servicos import debate_roteiro as dr, roteirista


def test_parecer_limpo_e_satira_ofensiva_derruba_nota():
    p = dr._limpar_parecer({"notas": {"gancho": 9, "satira": 2, "ritmo": 9, "final": 9, "personagens": 9},
                            "comentario": "x", "dicas": ["a", "b", "c", "d"]})
    assert p["nota"] == 2 and len(p["dicas"]) == 3


def test_revisor_e_a_outra_ia(monkeypatch):
    monkeypatch.setattr(dr.config, "carregar", lambda: {"roteiro": {"revisor": "auto"}})
    monkeypatch.setattr(dr.config, "segredo", lambda k: "x")
    assert dr.revisor_para("gemini") == "grok" and dr.revisor_para("api") == "grok"
    assert dr.revisor_para("grok") == "deepseek"
    monkeypatch.setattr(dr.config, "carregar", lambda: {"roteiro": {"revisor": "nao"}})
    assert dr.revisor_para("gemini") is None


def test_debate_reescreve_quando_nota_baixa(monkeypatch):
    monkeypatch.setattr(roteirista.config, "carregar", lambda: {"roteiro": {"provedor": "gemini", "revisor": "auto", "mesa_direcao": False}})
    monkeypatch.setattr(dr, "revisores_para", lambda prov: ["api"])
    notas = iter([4, 8])

    async def revisar(*a, **k):
        n = next(notas)
        return {"notas": dict.fromkeys(dr.CRITERIOS, float(n)), "nota": float(n), "comentario": "ok", "dicas": ["mude a fala 1"]}

    async def pedir(prompt, *a, **k):
        assert "mude a fala 1" in prompt
        return {"titulo": "v2", "cenas": []}

    monkeypatch.setattr(roteirista, "_revisar", revisar)
    monkeypatch.setattr(roteirista, "_pedir", pedir)
    monkeypatch.setattr(roteirista, "conferir", lambda r, n, *a, **k: {"ok": True, "erros": [], "avisos": []})
    r = asyncio.run(roteirista._debater({"titulo": "v1", "cenas": []}, "P", "tema", "Escola", [], set(), None))
    assert r["titulo"] == "v2"
    d = r["_debate"]
    assert d["autor"] == "Gemini" and d["revisor"] == "Claude" and d["nota_final"] == 8
    assert [m["quem"] for m in d["mensagens"]] == ["Gemini", "Claude", "Gemini", "Claude", "Estúdio", "Estúdio"]


def test_revisor_fora_do_ar_nao_trava(monkeypatch):
    monkeypatch.setattr(roteirista.config, "carregar", lambda: {"roteiro": {"provedor": "gemini"}})
    monkeypatch.setattr(dr, "revisores_para", lambda prov: ["api"])

    async def falha(*a, **k):
        raise RuntimeError("sem rede")

    monkeypatch.setattr(roteirista, "_revisar", falha)
    r = asyncio.run(roteirista._debater({"titulo": "v1", "cenas": []}, "P", "t", "Escola", [], set(), None))
    assert r["titulo"] == "v1" and r["_debate"]["decisao"] == "sem revisão"
