"""Nota abaixo de 8: até duas reescritas; abaixo de 8 na última, a melhor versão fica salva
com o aviso de que a mesa achou fraco, e o Julio decide (03/12/2026)."""
import asyncio

import pytest

from app.servicos import debate_roteiro as dr, roteirista


def _mesa(monkeypatch, notas):
    monkeypatch.setattr(roteirista.config, "carregar",
                        lambda: {"roteiro": {"provedor": "gemini", "revisor": "auto", "mesa_direcao": False}})
    monkeypatch.setattr(dr, "revisores_para", lambda prov: ["api"])
    seq = iter(notas)
    pedidos = []

    async def revisar(*a, **k):
        n = float(next(seq))
        return {"notas": dict.fromkeys(dr.CRITERIOS, n), "nota": n, "comentario": "ok", "dicas": ["melhore o final"]}

    async def pedir(prompt, *a, **k):
        pedidos.append(prompt)
        return {"titulo": f"v{len(pedidos) + 1}", "cenas": []}

    monkeypatch.setattr(roteirista, "_revisar", revisar)
    monkeypatch.setattr(roteirista, "_pedir", pedir)
    monkeypatch.setattr(roteirista, "conferir", lambda r, n, *a, **k: {"ok": True, "erros": [], "avisos": []})
    return pedidos


def test_abaixo_de_8_fica_salvo_para_o_julio_decidir(monkeypatch):
    pedidos = _mesa(monkeypatch, [5, 6.5, 7.5])
    r = asyncio.run(roteirista._debater({"titulo": "v1", "cenas": []}, "P", "t", "Escola", [], set(), None))
    assert len(pedidos) == 2                        # duas reescritas, e para
    db = r["_debate"]
    assert r["titulo"] == "v3" and db["nota_final"] == 7.5        # a melhor versão
    assert db["decisao"] == dr.DECISAO_FRACA and db["abaixo_da_nota"] is True
    assert "2 reescrita" in db["mensagens"][-1]["texto"] or any(
        "2 reescrita" in m["texto"] for m in db["mensagens"])


def test_reescrita_pior_conta_como_tentativa(monkeypatch):
    _mesa(monkeypatch, [7, 6, 5])
    r = asyncio.run(roteirista._debater({"titulo": "v1", "cenas": []}, "P", "t", "Escola", [], set(), None))
    assert r["titulo"] == "v1" and r["_debate"]["nota_final"] == 7
    assert any("2 reescrita" in m["texto"] for m in r["_debate"]["mensagens"])


def test_segunda_reescrita_chega_a_8_e_aprova(monkeypatch):
    _mesa(monkeypatch, [5, 7, 8])
    r = asyncio.run(roteirista._debater({"titulo": "v1", "cenas": []}, "P", "t", "Escola", [], set(), None))
    assert r["titulo"] == "v3" and r["_debate"]["decisao"] == "aprovado"


def test_reescrita_chega_a_8_e_aprova(monkeypatch):
    _mesa(monkeypatch, [6, 8])
    r = asyncio.run(roteirista._debater({"titulo": "v1", "cenas": []}, "P", "t", "Escola", [], set(), None))
    assert r["titulo"] == "v2" and r["_debate"]["decisao"] == "aprovado" and r["_debate"]["nota_final"] == 8


def test_nota_8_de_primeira_nao_reescreve(monkeypatch):
    pedidos = _mesa(monkeypatch, [8.5])
    r = asyncio.run(roteirista._debater({"titulo": "v1", "cenas": []}, "P", "t", "Escola", [], set(), None))
    assert r["titulo"] == "v1" and not pedidos


def test_roteiro_nunca_produz_sozinho():
    """Decisão de 03/12/2026: nota boa não manda produzir; o Julio aprova e produz."""
    import inspect

    from app.servicos import episodios
    assert not hasattr(episodios, "_produzir_se_nota_boa")
    fonte = inspect.getsource(episodios.escrever_roteiro)
    assert "pedir_producao" not in fonte and "produzir_sozinho" not in fonte


def test_reescrita_com_erro_de_regra_corrige(monkeypatch):
    """A reescrita pôs gente demais falando: o autor recebe o erro e corrige uma vez."""
    pedidos = _mesa(monkeypatch, [6, 8])
    respostas = iter([{"titulo": "v2-errado", "cenas": []}, {"titulo": "v2-certo", "cenas": []}])

    async def pedir(prompt, *a, **k):
        pedidos.append(prompt)
        return next(respostas)

    def conferir(r, n, *a, **k):
        if r.get("titulo") == "v2-errado":
            return {"ok": False, "erros": ["6 personagens falando; no máximo 4 no short"], "avisos": []}
        return {"ok": True, "erros": [], "avisos": []}

    monkeypatch.setattr(roteirista, "_pedir", pedir)
    monkeypatch.setattr(roteirista, "conferir", conferir)
    r = asyncio.run(roteirista._debater({"titulo": "v1", "cenas": []}, "P", "t", "Escola", [], set(), None))
    assert r["titulo"] == "v2-certo" and r["_debate"]["decisao"] == "aprovado"
    assert len(pedidos) == 2 and "6 personagens falando" in pedidos[1]
