"""Humor de 5ª série: roteiro certinho mas sem graça não passa na mesa."""
from app.servicos import debate_roteiro as dr
from app.servicos import roteirista, sala_roteiristas

BOAS = {"gancho": 9, "satira": 9, "ritmo": 9, "final": 9, "personagens": 9, "dialogo": 9, "originalidade": 9}


def test_sem_graca_derruba_a_nota_geral():
    p = dr._limpar_parecer({"notas": {**BOAS, "graca": 5}})
    assert p["notas"]["graca"] == 5
    assert p["nota"] == 5                       # o resto 9 não salva roteiro que não faz rir


def test_com_graca_entra_na_media():
    p = dr._limpar_parecer({"notas": {**BOAS, "graca": 9}})
    assert p["nota"] == 9


def test_revisor_e_roteirista_pedem_humor_de_5a_serie():
    prompt = dr.montar_prompt({"cenas": []}, "tema", "Escola", [], roteirista.REGRAS, "Claude")
    assert '"graca"' in prompt and "5ª série" in prompt
    assert "5ª SÉRIE" in roteirista.REGRAS
    assert "5ª série" in sala_roteiristas.HUMOR
