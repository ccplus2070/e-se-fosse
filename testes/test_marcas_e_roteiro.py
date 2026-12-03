import copy
import json

from app.servicos import marcas, roteirista
from app.servicos.imagem_ia import limpar_prompt_arte
from conftest import RAIZ


def test_acha_marca_com_e_sem_acento():
    assert marcas.achar("E se o Pokémon fosse professor?") == ["pokemon"]
    assert marcas.achar("pokemon e MINECRAFT") == ["minecraft", "pokemon"]


def test_nao_confunde_palavra_comum_nem_nome_proprio():
    assert marcas.achar("que maravilha, Mário!") == []
    assert marcas.achar("o sonicador") == []


def test_trocar_preserva_o_resto():
    assert marcas.trocar("E se o Pokémon virasse aluno?") == \
        "E se o um jogo de monstrinhos de bolso virasse aluno?"


def _roteiro(**extra):
    base = {
        "titulo": "E se a prova ganhasse vida?", "mascote": "Bolinha",
        "pergunta": "Corre?", "gancho": "Próximo...",
        "cenas": [{"id": 1, "cenario": "sala-de-aula", "personagens": [],
                   "falas": [{"personagem": "Léo", "texto": "Nossa!"},
                             {"personagem": "Mel", "texto": "Corre!"},
                             {"personagem": "Bolinha", "texto": "Au au!"}]}],
    }
    base.update(extra)
    return base


NOMES = {"Léo", "Mel", "Bolinha", "Narrador"}


def test_conferencia_barra_marca_que_antes_passava():
    r = _roteiro(titulo="E se o Pokémon fosse professor?")
    rel = roteirista.conferir(r, NOMES)
    assert not rel["ok"]
    assert any("pokemon" in e for e in rel["erros"])


def test_conferencia_respeita_permitir_marcas(ajustes):
    ajustes(roteiro={"permitir_marcas": True})
    rel = roteirista.conferir(_roteiro(titulo="E se o Pokémon fosse professor?"), NOMES)
    assert rel["ok"]


def test_narrador_demais_agora_e_erro():
    r = _roteiro()
    r["cenas"][0]["falas"] = [{"personagem": "Narrador", "texto": "Era uma vez"},
                              {"personagem": "Narrador", "texto": "E então"},
                              {"personagem": "Léo", "texto": "Oi"}]
    rel = roteirista.conferir(r, NOMES)
    assert not rel["ok"] and any("narrador" in e for e in rel["erros"])


def test_fala_cortada_em_14_palavras():
    r = _roteiro()
    r["cenas"][0]["falas"][0]["texto"] = " ".join(["palavra"] * 20)
    roteirista.conferir(r, NOMES)
    assert len(r["cenas"][0]["falas"][0]["texto"].split()) == 14


def test_roteiros_do_projeto_continuam_passando():
    """Os roteiros prontos em roteiros/ não podem quebrar com a conferência nova."""
    for arquivo in sorted((RAIZ / "roteiros" / "antigos").glob("*.json")):
        roteiro = json.loads(arquivo.read_text("utf-8"))
        nomes = {"Narrador"}
        for cena in roteiro.get("cenas", []):
            nomes |= {f.get("personagem", "") for f in cena.get("falas", [])}
        rel = roteirista.conferir(copy.deepcopy(roteiro), nomes)
        assert rel["ok"], f"{arquivo.name}: {rel['erros']}"


def test_prompt_de_arte_sem_nome_do_elenco_nem_marca():
    p = limpar_prompt_arte("Mel handing a Minecraft pickaxe to Léo",
                           nomes=["Mel", "Léo", "Dona Sônia"], proprio="Mel")
    assert "Mel" not in p and "Léo" not in p and "minecraft" not in p.lower()
    assert p.startswith("the character") and "another character" in p
