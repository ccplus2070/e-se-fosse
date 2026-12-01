"""Campo por formato: o Short fecha mais e foge dos botões; o longo abre mais."""
from app.servicos import camera


def _falas():
    return [{"personagem": "Léo", "inicio": 0.0, "fim": 3.0}]


def test_short_tem_mais_close_que_o_longo():
    cena = {"personagens": ["Léo", "Mel"], "camera": "medio"}
    v = camera.tomadas_da_cena(cena, 0, 3, _falas(), False, 2, vertical=True)
    h = camera.tomadas_da_cena(cena, 0, 3, _falas(), False, 2, vertical=False)
    closes = lambda ts: sum(t.tipo == "fala" for t in ts) / len(ts)
    assert closes(v) > closes(h)
    assert all(t.tipo != "aberto" for t in v)


def test_short_ninguem_embaixo_dos_botoes():
    for total in (1, 2, 3, 4):
        for i in range(min(total, 3)):
            assert camera.posicao_ator(i, min(total, 3), "parado", 0.5, vertical=True)["x_rel"] < 0.78


def test_short_fecha_e_longo_abre():
    for tipo in ("fala", "medio", "aberto"):
        assert camera._variante(tipo, 0, True).enquadramento > camera._variante(tipo, 0, False).enquadramento


def test_sem_formato_mantem_o_antigo():
    assert camera._variante("medio", 0).enquadramento == 0.63
    assert camera.posicao_ator(1, 2, "parado", 0.5)["x_rel"] == 0.68
