import pytest
from PIL import Image

from app.servicos import montagem, produtor
from testes.test_regra18_montagem import PEQUENO, _linha, _preparar_desenhos, _roteiro


def _quadros_com_objeto(monkeypatch, ligada: bool, acao: str = "cai"):
    from app.servicos.vetor import escolha, objetos

    roteiro = _roteiro()
    roteiro["melhorias_motor"] = ligada
    roteiro["cenas"][0]["objetos_cena"] = [{"objeto": "bola", "inicio": 0.1, "fim": 0.6, "x": 0.2,
                                            "x_final": 0.8, "acao": acao}]
    monkeypatch.setattr(escolha, "tipos", lambda: {})
    monkeypatch.setattr(objetos, "carregar", lambda id_: {
        "w": 10, "h": 10, "svg": '<circle cx="5" cy="5" r="5" fill="red"/>'})
    quadros = []

    def compor(f, fundo, atores, **kw):
        quadros.append([a for a in atores if not a.get("etiqueta")])
        return Image.new("RGB", (f.largura, f.altura))

    monkeypatch.setattr(montagem, "compor_quadro", compor)
    list(produtor.render_formato(roteiro, _linha(roteiro), {}, PEQUENO, fps=30, pasta=_preparar_desenhos()))
    return [q[0] for q in quadros if q]


def test_chave_desligada_objeto_desliza_como_antes(monkeypatch):
    objs = _quadros_com_objeto(monkeypatch, False)
    assert all("escala_y" not in o for o in objs)
    assert objs[-1]["x_rel"] == pytest.approx(0.8)


def test_chave_ligada_objeto_cai_e_para_no_lugar(monkeypatch):
    objs = _quadros_com_objeto(monkeypatch, True, "cai")
    assert min(o["y_rel"] for o in objs) < objs[-1]["y_rel"] - 0.2      # veio do alto
    assert any(o["escala_y"] < 0.95 for o in objs)                      # boing
    assert objs[-1]["x_rel"] == pytest.approx(0.8)
    assert (objs[-1]["escala_x"], objs[-1]["escala_y"]) == (1.0, 1.0)
