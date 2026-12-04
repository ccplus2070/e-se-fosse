"""Motor pena: cena (JSON), validação, @palavra e linha do tempo."""
from __future__ import annotations

import copy

import pytest

from app.servicos.pena import cena

PAL = ["#5b4b8a", "#e0b23a", "#3a7a6a", "#d9c9a3", "#f2e6cc"]
CENA = {
    "titulo": "Teste", "semente": 3, "paleta": PAL,
    "elenco": [{"id": "rainha", "sexo": "f"}, {"id": "cozinheiro"}],
    "planos": [
        {"fala": {"quem": "rainha", "texto": "Que ovo é esse? Um ovo de ouro!"}, "cenario": "cozinha", "luz": "interior",
         "enquadramento": "medio", "foco": "rainha",
         "atores": [{"id": "rainha", "x": 0.35, "atos": [{"quando": 0, "pose": "parado", "expressao": "neutro"},
                                                        {"quando": "@ovo#2", "pose": "aponta", "expressao": "choque",
                                                         "som": "hmpf"},
                                                        {"quando": "@ouro+0.2", "expressao": "alegria"}]},
                    {"id": "cozinheiro", "x": 0.7, "virado": "esq",
                     "atos": [{"quando": 0.5, "pose": "encolhe", "expressao": "medo"}]}],
         "objetos": [{"tipo": "ovo", "na_mao": "cozinheiro", "entra": "@ovo"}],
         "camera": {"soco": "@Majestade"}},
    ],
}
MARCAS = [[(0.0, 0.2, "Que"), (0.25, 0.5, "ovo"), (0.5, 0.6, "é"), (0.6, 0.9, "esse"), (1.0, 1.2, "Um"),
           (1.25, 1.5, "ovo"), (1.55, 1.7, "de"), (1.75, 2.1, "ouro")]]


def _cena(**mudar):
    c = copy.deepcopy(CENA)
    c["planos"][0].update(mudar)
    return c


def _ok():
    c = _cena(camera={"soco": "@ouro"})
    return cena.resolver(c, MARCAS, [2.2])


def test_palavra_resolve_para_o_inicio_dela():
    r = _ok()
    p = r["planos"][0]
    assert p["objetos"][0]["entra_t"] == pytest.approx(p["fala_inicio"] + 0.25)
    assert p["camera"]["soco_t"] == pytest.approx(p["fala_inicio"] + 1.75)


def test_palavra_repetida_usa_ocorrencia():
    p = _ok()["planos"][0]
    assert p["atores"][0]["atos"][1]["t"] == pytest.approx(p["fala_inicio"] + 1.25)


def test_deslocamento():
    p = _ok()["planos"][0]
    assert p["atores"][0]["atos"][2]["t"] == pytest.approx(p["fala_inicio"] + 1.95)


def test_fracao_do_plano():
    p = _ok()["planos"][0]
    assert p["atores"][1]["atos"][0]["t"] == pytest.approx(p["inicio"] + 0.5 * (p["fim"] - p["inicio"]))


def test_palavra_inexistente_erro_claro():
    with pytest.raises(cena.ErroCena) as e:
        cena.resolver(_cena(camera={"soco": "@dragao"}), MARCAS, [2.2])
    assert "plano 1" in e.value.erros[0] and "@dragao" in e.value.erros[0]


def test_sem_marcas_usa_estimativa():
    r = cena.resolver(_cena(camera={"soco": "@ouro"}), [None], [2.0])
    p = r["planos"][0]
    assert [w for *_, w in p["palavras"]][-1] == "ouro"
    assert p["camera"]["soco_t"] > p["fala_inicio"]


def test_planos_em_sequencia_e_duracao_total():
    c = _cena(camera={})
    c["planos"].append(copy.deepcopy(c["planos"][0]))
    r = cena.resolver(c, [MARCAS[0], None], [2.2, 1.5])
    a, b = r["planos"]
    assert a["inicio"] == 0 and b["inicio"] == pytest.approx(a["fim"])
    assert cena.duracao_total(r) == pytest.approx(b["fim"])
    assert b["palavras"][0][0] >= b["fala_inicio"]


def test_validar_junta_todos_os_erros():
    c = _cena(cenario="lua", camera={})
    c["planos"][0]["atores"][0]["atos"][1]["pose"] = "voa"
    c["planos"][0]["atores"][0]["atos"][1]["expressao"] = "tedio"
    c["paleta"] = ["#zzzzzz"] * 4
    with pytest.raises(cena.ErroCena) as e:
        cena.validar(c)
    assert len(e.value.erros) == 4


def test_ator_sem_ficha_erro():
    c = _cena(camera={})
    c["planos"][0]["atores"][0]["id"] = "bobo"
    with pytest.raises(cena.ErroCena, match="bobo"):
        cena.validar(c)


def test_som_desconhecido_erro():
    c = _cena(camera={})
    c["planos"][0]["atores"][0]["atos"][1]["som"] = "trovao"
    with pytest.raises(cena.ErroCena, match="trovao"):
        cena.validar(c)


def test_acento_e_pontuacao_ignorados():
    c = _cena(camera={"soco": "@E"})
    r = cena.resolver(c, MARCAS, [2.2])
    assert r["planos"][0]["camera"]["soco_t"] == pytest.approx(r["planos"][0]["fala_inicio"] + 0.5)


def test_narrador_padrao():
    c = _cena(camera={}, objetos=[], atores=[], foco=None, fala={"quem": "narrador", "texto": "Era uma vez"})
    assert cena.validar(c)["narrador"]["voz"]["edge"]
