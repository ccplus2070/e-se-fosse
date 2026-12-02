"""Uma voz por personagem: o elenco não compartilha as três vozes pt-BR do Edge."""
import pytest

from app.servicos import voz

ELENCO = {
    "Mãe": {"nome": "Mãe", "papel": "mãe do protagonista"},
    "Léo": {"nome": "Léo", "papel": "menino de 11 anos"},
    "Vovó": {"nome": "Vovó", "papel": "avó"},
    "Tico": {"nome": "Tico", "papel": "vizinho"},
}


def test_automatico_so_usa_voz_brasileira_e_diferencia_pelo_tom():
    mapa = voz.vozes_do_elenco(ELENCO)
    assert set(mapa) == set(ELENCO)
    assert all(v in ("pt-BR-AntonioNeural", "pt-BR-FranciscaNeural") for v in mapa.values()), mapa
    tons = voz.tons_do_elenco(mapa)
    pares = {(mapa[n], tons[n]) for n in mapa}
    assert len(pares) == len(ELENCO)              # ninguém com a mesma voz E o mesmo tom


def test_voz_escolhida_no_painel_vence():
    elenco = {**ELENCO, "Mãe": {**ELENCO["Mãe"], "voz_edge": "en-US-EmmaMultilingualNeural"}}
    mapa = voz.vozes_do_elenco(elenco)
    assert mapa["Mãe"] == "en-US-EmmaMultilingualNeural"
    # e ninguém mais fica com a voz que ela reservou
    assert list(mapa.values()).count("en-US-EmmaMultilingualNeural") == 1


def test_menina_usa_voz_brasileira_nunca_multilingue():
    # a Thalita (multilíngue) escorregava para o espanhol: o agudo de criança vem do tom do perfil
    mapa = voz.vozes_do_elenco({"Mel": {"nome": "Mel", "papel": "menina de 9 anos"}})
    assert mapa["Mel"] == "pt-BR-FranciscaNeural"


def test_narrador_tambem_recebe_voz_fixa():
    mapa = voz.vozes_do_elenco({**ELENCO, "Narrador": {"nome": "Narrador", "papel": "narrador"}})
    assert mapa["Narrador"] in voz.VOZES_EDGE and "Multilingual" not in mapa["Narrador"]


def test_elenco_maior_que_a_paleta_nao_fica_sem_voz():
    grande = {f"Pessoa {i}": {"nome": f"Pessoa {i}", "papel": "aluno"} for i in range(12)}
    mapa = voz.vozes_do_elenco(grande)
    assert len(mapa) == 12
    assert all(v in voz.VOZES_EDGE for v in mapa.values())


def test_mesmo_elenco_da_sempre_o_mesmo_mapa():
    """A voz não pode mudar de um episódio para o outro."""
    assert voz.vozes_do_elenco(ELENCO) == voz.vozes_do_elenco(dict(reversed(list(ELENCO.items()))))


def test_perfil_usa_a_voz_fixa_do_elenco():
    from app.servicos import elenco_audio

    perfil = elenco_audio.escolher_perfil(ELENCO["Mãe"])
    perfil.voz_edge = voz.vozes_do_elenco(ELENCO)["Mãe"]
    assert voz.voz_edge_do_perfil(perfil) == perfil.voz_edge
