"""Molde em rodízio: o canal não pode parecer fábrica (conteúdo repetitivo no YouTube)."""
import random

from app.servicos import produtor, roteirista, variacao


def test_nunca_repete_parte_do_episodio_anterior():
    for semente in range(300):
        sorte = random.Random(semente)
        anterior = variacao.sortear([], sorte)
        novo = variacao.sortear([{"molde": anterior}], sorte)
        for parte in variacao.PARTES:
            assert novo[parte] != anterior[parte], (semente, parte)


def test_prefere_o_menos_usado():
    recentes = [{"molde": {"estrutura": "escada"}}, {"molde": {"estrutura": "plano_burro"}},
                {"molde": {"estrutura": "escada"}}, {"molde": {"estrutura": "mentira"}}]
    for semente in range(50):
        assert variacao.sortear(recentes, random.Random(semente))["estrutura"] == "contagem"


def test_episodio_antigo_sem_molde_nao_atrapalha():
    m = variacao.sortear([{"titulo": "velho"}, {"molde": None}])
    assert set(m) == set(variacao.PARTES)


def test_prompt_traz_o_molde_e_nao_fixa_escada_por_dias():
    molde = {"estrutura": "mentira", "abertura": "no_meio", "final": "corte_seco",
             "titulo": "numero", "capa": "dupla"}
    p = roteirista.montar_prompt("E se o pum falasse?", [], molde=molde)
    assert "MOLDE DESTE EPISÓDIO" in p and "MENTIRA QUE CRESCE" in p and "CORTE SECO" in p
    assert "A escalada é por dias" not in p
    assert "A PRIMEIRA fala lê a pergunta do título" not in roteirista.REGRAS


def test_final_do_molde_decide_o_fecho_do_video():
    base = {"comentario": "Comenta PUM", "pergunta": "Você contaria? Sim ou não?"}
    assert produtor._texto_do_cta({**base, "molde": {"final": "corte_seco"}}) == ""
    assert produtor._texto_do_cta({**base, "molde": {"final": "pergunta"}}) == "Você contaria? Sim ou não?"
    assert produtor._texto_do_cta({**base, "molde": {"final": "comenta"}}) == "Comenta PUM"
    assert produtor._texto_do_cta(base) == "Comenta PUM"        # roteiro antigo, sem molde


def test_aviso_da_primeira_fala_so_na_abertura_que_le_o_titulo():
    rot = {"titulo": "E se a professora virasse NPC?",
           "cenas": [{"falas": [{"personagem": "Léo", "texto": "Socorro, ela travou!"}]}]}
    aviso = "a 1ª fala não lê a pergunta do título"
    assert any(aviso in a for a in roteirista.conferir_boas_praticas(dict(rot)))
    com = roteirista.conferir_boas_praticas({**rot, "molde": {"abertura": "no_meio"}})
    assert not any(aviso in a for a in com)


def test_reescrita_mantem_o_molde(monkeypatch):
    monkeypatch.setattr(roteirista, "conferir", lambda *a, **k: {"ok": True, "erros": [], "avisos": []})
    molde = {"estrutura": "mentira", "abertura": "camera", "final": "corte_seco", "titulo": "fala", "capa": "dupla"}
    outro, _ = roteirista._preparar_reescrita({"titulo": "v2", "cenas": []}, {"titulo": "v1", "molde": molde},
                                              set(), [], None)
    assert outro["molde"] == molde
