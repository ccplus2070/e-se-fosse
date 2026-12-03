import asyncio
import json

from app.servicos import debate_roteiro as dr
from app.servicos import roteirista as rt

ROTEIRO = {"titulo": "NPC", "cenas": [
    {"id": 1, "cenario": "sala", "camera": "medio", "descricao_visual": "aula",
     "arte": [{"personagem": "Léo", "desenho": "boy"}],
     "falas": [{"personagem": "Léo", "texto": "Oi!", "emocao": "neutro", "acao_visual": "waving"}]}]}


def _cfg(monkeypatch, provedor="api", direcao=True):
    c = {"roteiro": {"revisor": "auto", "provedor": provedor, "mesa_direcao": direcao}}
    monkeypatch.setattr(rt.config, "carregar", lambda: c)
    monkeypatch.setattr(dr.config, "carregar", lambda: c)
    monkeypatch.setattr(dr.config, "segredo", lambda k: "x")
    monkeypatch.setattr(rt, "conferir", lambda r, n, *a, **k: {"ok": True, "erros": [], "avisos": []})


def _parecer(n):
    return {"notas": dict.fromkeys(dr.CRITERIOS, float(n)), "nota": float(n), "comentario": "ok", "dicas": []}


def test_tres_na_mesa_e_um_cai(monkeypatch):
    _cfg(monkeypatch)
    conversas = []

    async def revisar(roteiro, tema, pilar, pers, rev, autor, conversa=""):
        conversas.append((rev, conversa))
        if rev == "grok":
            raise rt.ErroRoteiro("503 muita demanda")
        return _parecer(8)

    async def pedir(prompt, prov=None, modelo=None):
        if "COORDENA" in prompt:
            return {"aceitos": [0, 1], "comentario": "Fechado."}
        return {"comentario": "Close na piada.", "ajustes": [
            {"cena": 1, "campo": "camera", "valor": "close", "porque": "piada"},
            {"cena": 1, "fala": 0, "campo": "texto", "valor": "hack"},          # campo proibido: some
            {"cena": 1, "fala": 0, "campo": "emocao", "valor": "empolgado", "porque": "energia"}],
            "sugestoes_texto": [{"cena": 1, "fala": 0, "texto": "Oi, NPC!", "porque": "mais claro"}]}

    monkeypatch.setattr(rt, "_revisar", revisar)
    monkeypatch.setattr(rt, "_pedir", pedir)
    r = asyncio.run(rt._debater(json.loads(json.dumps(ROTEIRO)), "P", "tema", "Escola", [], {"Léo"}, None))
    d = r["_debate"]
    # a mesa: o autor + Grok, DeepSeek e Gemini; o Grok cai e os outros dois seguem
    assert d["participantes"] == ["Claude", "Grok", "DeepSeek", "Gemini"]
    assert d["fora_da_mesa"] == ["Grok"] and d["revisor"] == "DeepSeek + Gemini"
    assert any(m["papel"] == "saiu" for m in d["mensagens"])
    assert r["cenas"][0]["camera"] == "close"
    assert r["cenas"][0]["falas"][0]["emocao"] == "empolgado"
    assert r["cenas"][0]["falas"][0]["texto"] == "Oi!"               # texto aprovado não muda
    assert d["sugestoes_texto"][0]["texto"] == "Oi, NPC!"
    assert d["ao_vivo"] is False and {m.get("fase") for m in d["mensagens"]} >= {"roteiro", "direcao"}


def test_segundo_revisor_le_o_primeiro(monkeypatch):
    _cfg(monkeypatch, direcao=False)
    vistos = {}

    async def revisar(roteiro, tema, pilar, pers, rev, autor, conversa=""):
        vistos[rev] = conversa
        return _parecer(9)

    monkeypatch.setattr(rt, "_revisar", revisar)
    asyncio.run(rt._debater(json.loads(json.dumps(ROTEIRO)), "P", "tema", "Escola", [], set(), None))
    assert vistos["grok"] == "" and "Grok" in vistos["deepseek"] and "DeepSeek" in vistos["gemini"]


def test_autor_cai_e_outro_escreve(monkeypatch):
    _cfg(monkeypatch, provedor="gemini")
    chamados = []

    async def pedir(prompt, prov=None, modelo=None):
        chamados.append(prov)
        if prov in (None, "gemini"):
            raise rt.ErroRoteiro("402")
        return {"titulo": "x"}

    monkeypatch.setattr(rt, "_pedir", pedir)
    roteiro, autor = asyncio.run(rt._pedir_autor("P"))
    # sem o autor escolhido, o próximo da ordem (o Grok) escreve
    assert autor == "grok" and chamados == [None, "grok"]


def test_conversa_gravada_ao_vivo(monkeypatch, tmp_path):
    monkeypatch.setattr(dr.config, "EPISODIOS", tmp_path)
    tok = dr.EPISODIO.set(7)
    try:
        d = dr.novo("api", "gemini")
        dr.falar(d, "Claude", "roteirista", "Escrevi.")
        assert dr.ler(7)["mensagens"][0]["texto"] == "Escrevi." and dr.ler(7)["ao_vivo"] is True
        dr.fechar(d)
        assert dr.ler(7)["ao_vivo"] is False
    finally:
        dr.EPISODIO.reset(tok)


def test_direcao_nunca_muda_texto():
    novo, aplicados = dr.aplicar_direcao(ROTEIRO, [
        {"cena": 1, "fala": 0, "campo": "acao_visual", "valor": "jumping", "personagem": "", "de": "X", "porque": ""},
        {"cena": 1, "fala": None, "campo": "camera", "valor": "drone", "personagem": "", "de": "X", "porque": ""},
        {"cena": 9, "fala": None, "campo": "camera", "valor": "close", "personagem": "", "de": "X", "porque": ""}],
        rt.EMOCOES, [])
    assert len(aplicados) == 1 and novo["cenas"][0]["falas"][0]["acao_visual"] == "jumping"
    assert ROTEIRO["cenas"][0]["falas"][0]["acao_visual"] == "waving"   # original intacto
