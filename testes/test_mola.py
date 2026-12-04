import pytest

from app.servicos import encenacao, melhorias, mola


@pytest.mark.parametrize("acao", mola.ACOES)
def test_toda_acao_termina_no_lugar_e_no_tamanho(acao):
    for p in (1.0, 1.3):
        r = mola.objeto(acao, p)
        assert r == {"p": 1.0, "escala_x": 1.0, "escala_y": 1.0, "giro": 0.0, "dy": 0.0}


@pytest.mark.parametrize("acao", ["surge", "pulo", "gira", "cai"])
def test_toda_acao_comeca_diferente_do_fim(acao):
    r = mola.objeto(acao, 0.02)
    fim = mola.objeto(acao, 1.0)
    assert r != fim


def test_surge_passa_do_tamanho_e_volta():
    escalas = [mola.objeto("surge", i / 100)["escala_y"] for i in range(101)]
    assert escalas[0] < 0.2
    assert max(escalas) > 1.02
    assert escalas[-1] == 1.0


def test_cai_vem_do_alto_e_achata_ao_bater():
    assert mola.objeto("cai", 0.0)["dy"] < -0.3
    achatado = [mola.objeto("cai", i / 100) for i in range(70, 100)]
    assert min(r["escala_y"] for r in achatado) < 0.9
    assert max(r["escala_x"] for r in achatado) > 1.05


def test_pulo_quica_mais_de_uma_vez():
    alturas = [mola.objeto("pulo", i / 200)["dy"] for i in range(201)]
    pousos = sum(1 for a, b in zip(alturas, alturas[1:]) if a < -0.001 and b > -0.001)
    assert pousos >= 2


def test_gira_da_uma_volta():
    assert abs(mola.objeto("gira", 0.0)["giro"]) >= 300


def test_desliza_e_o_jeito_de_hoje():
    from app.servicos.vetor import movimentos
    for p in (0.1, 0.5, 0.9):
        r = mola.objeto("desliza", p)
        assert r["p"] == pytest.approx(movimentos.suavizar("inOut", p))
        assert (r["escala_x"], r["escala_y"], r["giro"], r["dy"]) == (1.0, 1.0, 0.0, 0.0)


def test_acao_desconhecida_vira_surge():
    assert mola.normalizar("voar") == "surge"
    assert mola.normalizar(None) == "surge"
    assert mola.normalizar("CAI") == "cai"


def test_encenacao_le_a_acao_do_objeto():
    cena = {"personagens": [], "objetos_cena": [{"objeto": "bola", "acao": "pulo"}, {"objeto": "bola"},
                                                {"objeto": "bola", "acao": "xyz"}]}
    _, objs = encenacao.preparar(cena)
    assert [o["acao"] for o in objs] == ["pulo", "surge", "surge"]


def test_chave_desligada_por_padrao_e_roteiro_manda(monkeypatch):
    from app import config
    monkeypatch.setattr(config, "carregar", lambda: {"video": {"melhorias_motor": False}})
    assert melhorias.ligadas({}) is False
    assert melhorias.ligadas({"melhorias_motor": True}) is True
    monkeypatch.setattr(config, "carregar", lambda: {"video": {"melhorias_motor": True}})
    assert melhorias.ligadas({}) is True
    assert melhorias.ligadas({"melhorias_motor": False}) is False
    monkeypatch.setattr(config, "carregar", lambda: {})
    assert melhorias.ligadas({}) is False
