"""Refazer roteiro: o motivo da reprovação vai para a IA como correção."""
import asyncio

from app.servicos import episodios, roteirista


def test_correcao_entra_no_prompt(monkeypatch):
    visto = {}

    async def pedir(prompt, *a, **k):
        visto["p"] = prompt
        raise roteirista.ErroRoteiro("parar aqui")

    monkeypatch.setattr(roteirista, "_pedir", pedir)
    try:
        asyncio.run(roteirista.escrever("tema", [{"nome": "Léo"}], tentativas=1, correcao="conversa demais"))
    except roteirista.ErroRoteiro:
        pass
    assert "REPROVADO" in visto["p"] and "conversa demais" in visto["p"]


def test_pedido_vem_da_reprovacao(monkeypatch):
    monkeypatch.setattr(episodios.checkpoints, "ler", lambda eid: {"roteiro": {"estado": "reprovado", "nota": "mais ação"}})
    assert episodios.pedido_de_correcao(1) == "mais ação"
    monkeypatch.setattr(episodios.checkpoints, "ler", lambda eid: {"roteiro": {"estado": "aprovado", "nota": "x"}})
    assert episodios.pedido_de_correcao(1) == ""


def test_lista_traz_nota_das_ias(monkeypatch, tmp_path):
    from app.servicos import debate_roteiro
    monkeypatch.setattr(debate_roteiro.config, "EPISODIOS", tmp_path)
    debate_roteiro.salvar(5, {"autor": "Gemini", "revisor": "Claude", "nota_final": 8.2, "mensagens": [1]})
    assert debate_roteiro.ler(5)["nota_final"] == 8.2


def test_alteracao_pct():
    from app.servicos import debate_roteiro as dr
    a = {"cenas": [{"falas": [{"texto": "eu sei eu sei"}, {"texto": "calma Léo"}]}]}
    assert dr.alteracao_pct(a, a) == 0
    assert dr.alteracao_pct(a, {"cenas": [{"falas": [{"texto": "nada a ver aqui"}]}]}) == 100
    assert 0 < dr.alteracao_pct(a, {"cenas": [{"falas": [{"texto": "eu sei eu sei"}, {"texto": "calma Mel"}]}]}) < 50
