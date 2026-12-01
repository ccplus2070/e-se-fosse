"""Sexo e idade da voz saem de palavras inteiras da ficha, não de pedaços nem dos bordões."""
from app.servicos import elenco_audio as e


def test_bordao_nao_decide_idade_e_pedaco_nao_decide_sexo():
    tiao = {"nome": "Seu Tião", "papel": "Zelador mago trapalhão",
            "descricao": "Um senhor velhinho e simpático que tenta usar magia.",
            "bordoes": "Epa, crianças! · Isso sai com vinagre!"}
    p = e.escolher_perfil(tiao)
    assert (p.sexo, p.idade) == ("masculino", "idoso")


def test_garoto_e_crianca():
    p = e.escolher_perfil({"nome": "Léo", "papel": "Protagonista (garoto)", "descricao": "Ansioso."})
    assert (p.sexo, p.idade) == ("masculino", "crianca")


def test_plural_e_palavra_inteira():
    assert e._achou_palavra("duas meninas", ["menina"])
    assert not e._achou_palavra("muita simpatia", ["tia"])
