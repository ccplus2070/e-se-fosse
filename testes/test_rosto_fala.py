"""Atuação facial: boca pelos fonemas da fala e olhar/sobrancelha pelo gesto.

A boca segue o texto da fala (visemas derivados do roteiro) em vez de abrir e
fechar numa senoide; o olhar vai para o braço levantado e a sobrancelha
acompanha o esforço do gesto.
"""
from __future__ import annotations

import re

import pytest

from app.servicos.vetor import fala, movimentos, personagens, render


def _translado(texto: str, camada: str) -> tuple[float, float]:
    achado = re.search(rf'<g data-{camada}="" transform="translate\(([-\d.]+),([-\d.]+)\)"', texto)
    assert achado, f"camada {camada} não está no SVG"
    return float(achado.group(1)), float(achado.group(2))


# --------------------------------------------------------------------------- #
# Boca pelos fonemas
# --------------------------------------------------------------------------- #

def test_visemas_cobrem_a_fala_inteira_em_ordem():
    passos = fala.visemas("Oi, tudo bem com você?", 2.4)

    assert passos[0][0] == 0
    assert passos[-1][1] == pytest.approx(2.4, abs=0.002)
    for antes, depois in zip(passos, passos[1:]):
        assert antes[1] <= depois[0] + 1e-6


def test_vogal_aberta_abre_a_boca_e_vogal_redonda_arredonda():
    assert fala.boca("pá", 1.0, 0.6) == "A"
    assert fala.boca("pô", 1.0, 0.6) == "O"


def test_oclusiva_fecha_a_boca_o_tempo_todo():
    assert {fala.boca("mmm", 0.9, t) for t in (0.1, 0.45, 0.8)} == {"M"}


def test_frase_de_verdade_usa_varias_formas_de_boca():
    formas = {fala.boca("Mamãe pediu pão com café", 2.2, i / 40) for i in range(80)}

    assert {"M", "A", "O"} <= formas
    assert len(formas) >= 4


def test_silencio_no_audio_fecha_a_boca():
    assert render.boca_falando(0.6, 0.0, "olá, tudo bem", 1.0) == "X"


def test_fala_com_texto_vence_a_sequencia_antiga():
    # sem texto a boca é uma sequência fixa; com o texto, ela fecha na oclusiva
    assert render.boca_falando(0.4, None) != "M"
    assert render.boca_falando(0.4, None, "mmm", 1.0) == "M"


def test_quadro_do_ator_usa_os_fonemas_da_fala(monkeypatch):
    bocas = []
    monkeypatch.setattr(render, "imagem", lambda *a, **k: bocas.append(a[4]))
    linha = {"inicio": 2.0, "fim": 3.0, "texto": "mmm"}

    render.quadro_do_ator("Léo", "fala", 0.4, 2.4, "neutro", True, fala=linha)

    assert bocas == ["M"]


# --------------------------------------------------------------------------- #
# Boca pelo áudio (Rhubarb), quando existe
# --------------------------------------------------------------------------- #

def test_alinhamento_do_rhubarb_vira_as_formas_do_desenho(tmp_path):
    arquivo = tmp_path / "fala.json"
    arquivo.write_text('{"mouthCues": [{"start": 0.0, "end": 0.2, "value": "A"},'
                       ' {"start": 0.2, "end": 0.5, "value": "D"},'
                       ' {"start": 0.5, "end": 0.8, "value": "H"}]}', "utf-8")

    cues = fala.alinhamento(arquivo)

    assert cues == ((0.0, 0.2, "X"), (0.2, 0.5, "A"), (0.5, 0.8, "O"))
    assert fala.boca_do_alinhamento(cues, 0.3) == "A"
    assert fala.boca_do_alinhamento(cues, 0.9) == "X"          # fora da fala: fechada


def test_alinhamento_ausente_ou_estragado_nao_e_erro(tmp_path):
    estragado = tmp_path / "ruim.json"
    estragado.write_text("nada a ver", "utf-8")

    assert fala.alinhamento(tmp_path / "nao-existe.json") is None
    assert fala.alinhamento(estragado) is None


def test_sem_rhubarb_a_boca_segue_o_texto(tmp_path, monkeypatch):
    monkeypatch.setattr(fala.shutil, "which", lambda _: None)

    assert fala.gerar(tmp_path / "fala.wav") is None


def test_alinhamento_do_audio_vence_o_texto():
    cues = ((0.0, 0.3, "O"),)

    assert render.boca_falando(0.1, None, "mmm", 1.0, cues) == "O"
    assert render.boca_falando(0.1, 0.0, "mmm", 1.0, cues) == "X"     # silêncio ainda cala


def test_quadro_do_ator_usa_o_alinhamento_do_audio(monkeypatch):
    bocas = []
    monkeypatch.setattr(render, "imagem", lambda *a, **k: bocas.append(a[4]))

    render.quadro_do_ator("Léo", "fala", 0.4, 2.1, "neutro", True,
                          fala={"inicio": 2.0, "fim": 3.0, "texto": "mmm"},
                          cues=((0.0, 1.0, "O"),))

    assert bocas == ["O"]


def test_produtor_le_o_alinhamento_ao_lado_do_audio(tmp_path, monkeypatch):
    from app.servicos import produtor

    produtor._cache_alinhamento.clear()
    wav = tmp_path / "fala.wav"
    wav.write_bytes(b"")
    (tmp_path / "fala.json").write_text(
        '{"mouthCues": [{"start": 0.0, "end": 0.4, "value": "B"}]}', "utf-8")

    assert produtor._cues_da_fala({"arquivo": str(wav)}) == ((0.0, 0.4, "X"),)
    assert produtor._cues_da_fala({"arquivo": str(tmp_path / "outro.wav")}) is None
    produtor._cache_alinhamento.clear()


# --------------------------------------------------------------------------- #
# Olhar e sobrancelha
# --------------------------------------------------------------------------- #

def test_olhar_vai_para_o_braco_que_aponta():
    atuacao = movimentos.rosto(movimentos.pose("apontar", 0.56))

    assert atuacao["olhar"][0] > 4          # olha para o lado do braço
    assert atuacao["olhar"][1] < 0          # e um pouco para cima
    assert atuacao["sobrancelha"] > 1


def test_dois_bracos_no_ar_olham_para_cima():
    atuacao = movimentos.rosto(movimentos.pose("gritar", 0.4))

    assert abs(atuacao["olhar"][0]) < 0.5   # os lados se anulam
    assert atuacao["olhar"][1] < -2         # sobe o olhar


def test_personagem_parado_olha_para_a_frente():
    atuacao = movimentos.rosto(movimentos.pose("parado", 1.2))

    assert atuacao == {"olhar": [0.0, 0.0], "sobrancelha": 0.0}


def test_empurrar_baixa_a_sobrancelha():
    assert movimentos.rosto(movimentos.pose("empurrar", 0.5))["sobrancelha"] < -1


def test_svg_do_video_move_pupila_e_sobrancelha():
    parado = render.svg("Léo", "parado", 0.0)
    apontando = render.svg("Léo", "apontar", 0.56)

    assert _translado(parado, "pupila") == (0.0, 0.0)
    dx, dy = _translado(apontando, "pupila")
    assert dx > 0 and dy < 0
    assert _translado(apontando, "sobrancelha")[1] < -1     # translate para cima


def test_pupila_e_sobrancelha_nunca_saem_do_lugar():
    limite = 0.42 * 14                                    # raio do olho - raio da pupila
    for nome, mov in movimentos.MOVIMENTOS.items():
        for t in (0.0, mov["duracao"] * 0.33, mov["duracao"] * 0.66):
            atuacao = movimentos.rosto(movimentos.pose(nome, t))
            assert abs(atuacao["olhar"][0]) <= movimentos.OLHAR_X, nome
            assert abs(atuacao["olhar"][1]) <= movimentos.OLHAR_Y, nome
            assert abs(atuacao["sobrancelha"]) <= movimentos.SOBRANCELHA, nome
    # no desenho, a pupila é limitada ao branco do olho
    dx, dy = _translado(render.svg("Léo", "apontar", 0.56), "pupila")
    assert abs(dx) <= limite and abs(dy) <= limite


def test_painel_recebe_as_camadas_do_rosto_marcadas():
    info = render.info("Mel")
    rosto = info["rostos"]["neutro|X|0"]

    assert "data-pupila" in rosto and "data-sobrancelha" in rosto
    assert "data-pupila" in personagens.rosto(personagens.ELENCO["Mel"], "feliz", False, "A")


def test_catalogo_ensina_o_rosto_ao_painel():
    regras = movimentos.catalogo()["animacao"]["rosto"]

    assert regras["olhar_x"] == movimentos.OLHAR_X
    assert regras["sobrancelha"] == movimentos.SOBRANCELHA
