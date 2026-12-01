"""Atuação facial na arte vetorizada: olhos achados na cabeça e pupila desenhada por cima.

A cabeça da arte é um desenho só (olhos assados no traço). O que dá para animar
sem recortar a arte é a pupila: ela é encontrada por cor e o render cobre a
antiga com a cor do branco do olho e põe a nova no lugar do olhar.
"""
from __future__ import annotations

import json
import re

import pytest

from app import config
from app.servicos.vetor import boneco_arte, movimentos, olhos, render

CABECA = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">
<circle cx="60" cy="58" r="55" fill="#ecc9a0"/>
<path d="M30 32 L52 32" stroke="#1d1b18" stroke-width="5" fill="none"/>
<path d="M68 32 L90 32" stroke="#1d1b18" stroke-width="5" fill="none"/>
<circle cx="42" cy="50" r="7" fill="#ffffff"/>
<circle cx="78" cy="50" r="7" fill="#ffffff"/>
<circle cx="42" cy="50" r="3" fill="#1d1b18"/>
<circle cx="78" cy="50" r="3" fill="#1d1b18"/>
<path d="M48 88 q12 10 24 0" stroke="#1d1b18" stroke-width="4" fill="none"/>
</svg>"""


def _boneco_falso(tmp_path, slug: str) -> dict:
    pasta = tmp_path / "vetores" / "arte" / slug
    (pasta / "cabecas").mkdir(parents=True)
    (pasta / "bracos").mkdir()
    (pasta / "cabecas" / "neutro-1.svg").write_text(CABECA, "utf-8")
    (pasta / "cabecas.json").write_text(json.dumps({
        "personagem": slug, "expressoes": {"neutro": "neutro-1"}, "pescoco": [60, 120],
        "itens": {"neutro-1": {"x": 0, "y": 0, "w": 120, "h": 120, "dy": 0}}}), "utf-8")
    (pasta / "bracos" / "braco_e.svg").write_text('<rect width="10" height="80" fill="#ffd84a"/>', "utf-8")
    (pasta / "bracos" / "braco_d.svg").write_text('<rect width="10" height="80" fill="#ffd84a"/>', "utf-8")
    (pasta / "bracos.json").write_text(json.dumps({"lados": {
        "e": {"x": 40, "y": 110, "w": 10, "h": 80, "junta": [45, 116]},
        "d": {"x": 70, "y": 110, "w": 10, "h": 80, "junta": [75, 116]}}}), "utf-8")
    (pasta / "roupa.svg").write_text('<rect width="120" height="160" rx="20" fill="#ffd84a"/>', "utf-8")
    (pasta / "roupa.json").write_text(json.dumps({
        "x": 0, "y": 100, "w": 120, "h": 160, "pescoco": [60, 100], "pele": [236, 201, 160]}), "utf-8")
    return boneco_arte.carregar(slug)


# --------------------------------------------------------------------------- #
# Achar os olhos
# --------------------------------------------------------------------------- #

def test_acha_o_par_de_olhos_e_a_pupila():
    achados = olhos.achar(CABECA, 120.0, 120.0)

    assert achados is not None and len(achados) == 2
    esquerdo, direito = achados
    assert esquerdo["x"] == pytest.approx(42, abs=1.5)
    assert direito["x"] == pytest.approx(78, abs=1.5)
    assert esquerdo["r"] == pytest.approx(7, abs=1.5)
    assert esquerdo["pr"] < esquerdo["r"]              # a pupila cabe no branco
    assert esquerdo["branco"].lower() == "#ffffff"
    assert esquerdo["pupila"] not in ("#ffffff", "#ecc9a0")


def test_cabeca_sem_olhos_nao_inventa_olho():
    sem_olhos = CABECA.replace('fill="#ffffff"', 'fill="#ecc9a0"')

    assert olhos.achar(sem_olhos, 120.0, 120.0) is None


def test_olhos_grandes_com_armacao_preservam_o_contorno():
    arte = CABECA.replace('r="7" fill="#ffffff"', 'r="15" fill="#ffffff" stroke="black" stroke-width="2"')
    achados = olhos.achar(arte, 120.0, 120.0)
    assert achados and len(achados) == 2
    assert all(o["palpebra"] and o["r"] > 11 for o in achados)


def test_so_um_olho_tambem_nao_serve():
    um_olho = CABECA.replace('<circle cx="78" cy="50" r="7" fill="#ffffff"/>', "")

    assert olhos.achar(um_olho, 120.0, 120.0) is None


# --------------------------------------------------------------------------- #
# A pupila na cabeça da arte
# --------------------------------------------------------------------------- #

def test_pupila_anda_com_o_olhar(tmp_path):
    cabeca = {"olhos": olhos.achar(CABECA, 120.0, 120.0), "svg": ""}

    assert boneco_arte.olhar_na_cabeca(cabeca, (0.0, 0.0)) == ""      # parado: não toca na arte
    texto = boneco_arte.olhar_na_cabeca(cabeca, (6.0, 0.0))
    assert texto.count("<circle") == 4                               # 2 tampas + 2 pupilas
    assert 'fill="#ffffff"' in texto


def test_pupila_grudada_no_contorno_cai_para_a_pupila_central():
    """Pupila encostada na pálpebra: pupila escura + traço do contorno viram um pedaço
    escuro só, que é o olho inteiro e não a pupila. Ele é recusado pela guarda de
    tamanho e o olho fica com a pupila central (45% do raio), em vez de uma pupila
    gigante pintada por cima da arte."""
    grudada = CABECA.replace(
        '<circle cx="42" cy="50" r="3" fill="#1d1b18"/>',
        '<circle cx="42" cy="50" r="7" fill="none" stroke="#1d1b18" stroke-width="1.2"/>'
        '<circle cx="45.8" cy="50" r="2.8" fill="#1d1b18"/>').replace(
        '<circle cx="78" cy="50" r="3" fill="#1d1b18"/>',
        '<circle cx="78" cy="50" r="7" fill="none" stroke="#1d1b18" stroke-width="1.2"/>'
        '<circle cx="81.8" cy="50" r="2.8" fill="#1d1b18"/>')
    achados = olhos.achar(grudada, 120.0, 120.0)

    assert achados is not None and len(achados) == 2
    for olho in achados:
        assert olho["pr"] < 0.75 * olho["r"]                      # não é o olho todo
        assert olho["pr"] == pytest.approx(0.45 * olho["r"], abs=0.05)
        assert olho["px"] == pytest.approx(olho["x"], abs=0.01)    # pupila central
        assert olho["py"] == pytest.approx(olho["y"], abs=0.01)


def test_tampa_para_no_contorno_do_olho():
    """Pupila encostada na pálpebra: a tampa não pode passar por cima do traço do olho."""
    apertado = CABECA.replace(
        '<circle cx="42" cy="50" r="3" fill="#1d1b18"/>',
        '<circle cx="45.5" cy="50" r="3" fill="#1d1b18"/>').replace(
        '<circle cx="42" cy="50" r="7" fill="#ffffff"/>',
        '<circle cx="42" cy="50" r="7" fill="#ffffff"/>'
        '<circle cx="42" cy="50" r="7.6" fill="none" stroke="#1d1b18" stroke-width="2"/>')
    achados = olhos.achar(apertado, 120.0, 120.0)

    assert achados is not None
    olho = achados[0]
    assert olho["tampa"] <= 1.05 * olho["pr"] + 0.01          # só a área da pupila
    assert olho["tampa"] < olho["r"]                          # nada até o contorno


def test_pupila_nova_cabe_no_branco_com_qualquer_olhar():
    cabeca = {"olhos": olhos.achar(CABECA, 120.0, 120.0), "svg": ""}

    for olhar in ((6.0, 0.0), (-6.0, 0.0), (0.0, -5.0), (-6.0, 5.0)):
        texto = boneco_arte.olhar_na_cabeca(cabeca, olhar)
        pupilas = re.findall(r'<circle cx="([-\d.]+)" cy="([-\d.]+)" r="([\d.]+)" fill="#1d1b18"', texto)
        assert len(pupilas) == 2
        for (cx, _cy, rr), o in zip(pupilas, cabeca["olhos"]):
            assert abs(float(cx) - o["x"]) + float(rr) <= o["r"] + 0.05


def test_svg_desenha_a_tampa_medida_e_nao_um_circulo_cheio():
    cabeca = {"olhos": olhos.achar(CABECA, 120.0, 120.0), "svg": ""}

    texto = boneco_arte.olhar_na_cabeca(cabeca, (6.0, 0.0))
    raios = [float(x) for x in re.findall(r'r="([\d.]+)"', texto)]

    for o, raio in zip(cabeca["olhos"], raios[0::2]):
        assert raio == pytest.approx(o["tampa"], abs=0.1)
        assert raio <= 1.05 * o["pr"] + 0.05


def test_boneco_da_arte_ganha_olhos_e_o_svg_desenha_a_pupila(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DADOS", tmp_path)
    boneco = _boneco_falso(tmp_path, "teste-olhos")

    assert boneco is not None
    achados = boneco["cabecas"]["neutro-1"]["olhos"]
    assert achados and len(achados) == 2

    parado = boneco_arte.svg(boneco, movimentos.pose("parado", 0.0))
    apontando = boneco_arte.svg(boneco, movimentos.pose("apontar", 0.56))

    assert parado.count("<circle") == 5                     # só os círculos do próprio traço
    assert apontando.count("<circle") == 5 + 4              # + tampas e pupilas deslocadas


def test_painel_recebe_os_olhos_da_arte(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DADOS", tmp_path)
    boneco = _boneco_falso(tmp_path, "teste-painel")

    info = boneco_arte.info(boneco)

    assert len(info["olhos"]["neutro-1"]) == 2
    assert "data-olhos-arte" in info["cabecas"]["neutro-1"]


def test_producao_usa_a_arte_quando_existe(tmp_path, monkeypatch):
    """O caminho da produção é o da arte: boneco_da_arte decide pelo disco."""
    from app.servicos import produtor

    monkeypatch.setattr(config, "DADOS", tmp_path)
    slug = produtor.apelido("Léo")
    assert render.boneco_da_arte("Léo") is None                       # ainda sem arte

    _boneco_falso(tmp_path, slug)
    boneco_arte._cache.pop(slug, None)

    assert render.boneco_da_arte("Léo") is not None
    assert render.svg("Léo", "apontar", 0.56).count("<circle") == 5 + 4


# --------------------------------------------------------------------------- #
# Piscar na cabeça da arte
# --------------------------------------------------------------------------- #

def test_piscar_cobre_o_branco_com_a_pele_e_desenha_a_palpebra():
    """Olho fechado na arte: pinta o branco com a pele (até o contorno) e a pálpebra
    vira um arco escuro. A pupila antiga some junto, sem recortar a arte."""
    cabeca = {"olhos": olhos.achar(CABECA, 120.0, 120.0), "svg": ""}

    texto = boneco_arte.piscar_na_cabeca(cabeca, "rgb(236, 201, 160)")

    assert texto.count("<polygon") == 2 and texto.count("<path") == 2
    assert 'fill="#ecc9a0"' in texto
    for o in cabeca["olhos"]:
        assert o["palpebra"] in texto


def test_arte_sem_olhos_nao_pisca():
    assert boneco_arte.piscar_na_cabeca({}, "rgb(1, 2, 3)") == ""
    assert boneco_arte.piscar_na_cabeca({"olhos": None}, "rgb(1, 2, 3)") == ""


def test_svg_da_arte_piscando_troca_a_pupila_pela_palpebra(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DADOS", tmp_path)
    boneco = _boneco_falso(tmp_path, "teste-pisca")
    pose = movimentos.pose("apontar", 0.56)

    aberto = boneco_arte.svg(boneco, pose, boca="A")
    fechado = boneco_arte.svg(boneco, pose, boca="A", piscando=True)

    assert fechado.count("<circle") == aberto.count("<circle") - 4       # sem pupilas móveis
    assert fechado.count("<path") == aberto.count("<path") + 2           # 2 pálpebras
    boca = re.search(r'<g data-boca-falada=.*?</g></g>', aberto)
    assert boca and boca.group() in fechado


def test_painel_recebe_o_olho_fechado(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DADOS", tmp_path)
    boneco = _boneco_falso(tmp_path, "teste-pisca-painel")

    info = boneco_arte.info(boneco)

    assert "<path" in info["piscar"]["neutro-1"]
    assert "data-piscar" in info["cabecas"]["neutro-1"]


def test_render_do_video_leva_o_piscar_para_a_arte(tmp_path, monkeypatch):
    from app.servicos import produtor

    monkeypatch.setattr(config, "DADOS", tmp_path)
    slug = produtor.apelido("Léo")
    _boneco_falso(tmp_path, slug)
    boneco_arte._cache.pop(slug, None)

    aberto = render.svg("Léo", "apontar", 0.56)
    fechado = render.svg("Léo", "apontar", 0.56, piscando=True)

    assert fechado.count("<path") == aberto.count("<path") + 2


def test_arte_sem_olhos_achados_nao_quebra():
    assert boneco_arte.olhar_na_cabeca({"olhos": None}, (6.0, 5.0)) == ""
    assert boneco_arte.olhar_na_cabeca({}, (6.0, 5.0)) == ""
