import numpy as np
import pytest
from PIL import Image

from app.servicos import ceu, montagem, produtor, vida
from testes.test_regra18_montagem import PEQUENO, _linha, _preparar_desenhos, _roteiro


def test_tom_frio_de_manha_neutro_ao_meio_dia_dourado_a_tarde():
    r, g, b, f = ceu.tom(9 * 60, "dia")
    assert f > 0 and b > r
    assert ceu.tom(12 * 60, "dia")[3] == 0
    r, g, b, f = ceu.tom(16 * 60, "dia")
    assert f > 0 and r > b


def test_tom_nunca_passa_de_18_por_cento_e_noite_nao_tem_tom():
    assert max(ceu.tom(m, "dia")[3] for m in range(0, 24 * 60, 5)) <= ceu.FORCA_MAX == 0.18
    assert ceu.tom(16 * 60, "noite")[3] == 0
    assert ceu.tom(16 * 60, None)[3] > 0


def test_aplicar_sem_forca_nao_muda_e_com_forca_muda():
    img = Image.new("RGB", (40, 30), (120, 160, 200))
    assert np.array_equal(np.asarray(ceu.aplicar(img, (255, 200, 120, 0.0))), np.asarray(img))
    mudou = np.asarray(ceu.aplicar(img, ceu.tom(17 * 60, "dia"))).astype(int)
    assert (np.abs(mudou - np.asarray(img).astype(int)).sum()) > 0


def _base():
    return Image.new("RGB", (360, 640), (90, 140, 200))


@pytest.mark.parametrize("cena", [{"cenario": "rua", "hora": "dia"}, {"cenario": "sala-de-aula"},
                                  {"cenario": "praca", "hora": "noite"}, {"cenario": "cozinha"}, {}])
def test_vida_mexe_no_fundo_e_e_deterministica(cena):
    a = np.asarray(vida.desenhar(_base(), cena, 3.0))
    assert not np.array_equal(a, np.asarray(_base()))
    assert np.array_equal(a, np.asarray(vida.desenhar(_base(), cena, 3.0)))
    assert not np.array_equal(a, np.asarray(vida.desenhar(_base(), cena, 4.0)))


def test_externo_reconhece_lugar_aberto():
    assert vida.externo({"cenario": "praca-central"})
    assert vida.externo({"cenario": "x", "ambiente_sonoro": "recreio"})
    assert not vida.externo({"cenario": "sala-de-aula"})
    assert not vida.externo({})


def _fundos(monkeypatch, ligada, pasta):
    from app.servicos.vetor import escolha
    roteiro = _roteiro()
    roteiro["melhorias_motor"] = ligada
    monkeypatch.setattr(escolha, "tipos", lambda: {})
    fundos = []

    def compor(f, fundo, atores, **kw):
        fundos.append(np.asarray(fundo).copy())
        return Image.new("RGB", (f.largura, f.altura))

    monkeypatch.setattr(montagem, "compor_quadro", compor)
    list(produtor.render_formato(roteiro, _linha(roteiro), {}, PEQUENO, fps=10, pasta=pasta))
    return fundos


def test_chave_desligada_nem_chama_ceu_nem_vida(monkeypatch):
    def explode(*a, **k):
        raise AssertionError("não devia ser chamado")
    pasta = _preparar_desenhos()
    desligada = _fundos(monkeypatch, False, pasta)
    monkeypatch.setattr(ceu, "aplicar", explode)
    monkeypatch.setattr(vida, "desenhar", explode)
    assert all(np.array_equal(x, y) for x, y in zip(desligada, _fundos(monkeypatch, False, pasta)))


def test_chave_ligada_muda_o_fundo_da_cena(monkeypatch):
    pasta = _preparar_desenhos()
    desligada = _fundos(monkeypatch, False, pasta)
    ligada = _fundos(monkeypatch, True, pasta)
    assert len(desligada) == len(ligada)
    assert any(not np.array_equal(x, y) for x, y in zip(desligada, ligada))


def test_ceu_segue_o_relogio_da_tela_que_anda_por_cena():
    linha = [{"tipo": "quadro0"}, {"tipo": "cena"}, {"tipo": "cena"}, {"tipo": "final"}]
    assert ceu.minutos_do_bloco(linha, linha[1]) == ceu.RELOGIO_INI + (ceu.RELOGIO_FIM - ceu.RELOGIO_INI) / 3
    assert ceu.minutos_do_bloco(linha, linha[3]) == ceu.RELOGIO_FIM


def test_ceu_do_2d_usa_o_mesmo_horario_do_hud(monkeypatch):
    from app.servicos.vetor import escolha
    roteiro = _roteiro()
    roteiro["melhorias_motor"] = True
    monkeypatch.setattr(escolha, "tipos", lambda: {})
    vistos = []
    original = ceu.tom
    monkeypatch.setattr(ceu, "tom", lambda m, h: vistos.append(m) or original(m, h))
    huds = []

    def compor(f, fundo, atores, **kw):
        if kw.get("hud"):
            huds.append(kw["hud"]["relogio"])
        return Image.new("RGB", (f.largura, f.altura))

    monkeypatch.setattr(montagem, "compor_quadro", compor)
    list(produtor.render_formato(roteiro, _linha(roteiro), {}, PEQUENO, fps=10, pasta=_preparar_desenhos()))
    assert vistos and {f"{int(m // 60):02d}:{int(m % 60):02d}" for m in vistos} == set(huds)
