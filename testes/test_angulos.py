from PIL import Image, ImageDraw

from app.servicos import angulos, comfyui


def _boneco(cor=(250, 200, 60)):
    im = Image.new("RGB", (1024, 1024), "white")
    d = ImageDraw.Draw(im)
    d.ellipse((380, 120, 640, 380), fill=cor, outline="black", width=8)
    d.rectangle((430, 380, 590, 940), fill=cor, outline="black", width=8)
    return im


def test_gera_alinha_e_completa_o_kit(tmp_path, monkeypatch):
    monkeypatch.setattr(angulos.config, "PERSONAGENS", tmp_path)
    p = tmp_path / "leo"
    p.mkdir()
    frente = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    frente.paste((200, 100, 50, 255), (300, 80, 700, 978))
    frente.save(p / "neutro-A.png")
    pedidos = []

    def gerar(prompt, referencia=None, **k):
        pedidos.append(prompt)
        return _boneco()
    monkeypatch.setattr(comfyui, "gerar", gerar)
    r = angulos.gerar({"nome": "Léo", "prompt_arte": "boy with a blue cap"})
    assert r["completo"] and set(angulos.VISTAS) <= set(r["feitas"])
    assert {"perfil-C", "perfil-D", "tres-quartos-C", "tres-quartos-D"} <= set(r["feitas"])   # bocas de lado
    assert (p / "angulo-perfil-D.png").exists() and not (p / "angulo-costas-C.png").exists()
    assert all("blue cap" in x and "Léo" not in x for x in pedidos)          # sem nome no prompt
    vista = Image.open(p / "angulo-perfil.png")
    caixa = vista.getchannel("A").point(lambda v: 255 if v > 40 else 0).getbbox()
    assert caixa[3] == 978 and caixa[3] - caixa[1] == 898                     # mesmo pé e mesma altura da frente
    assert angulos.gerar({"nome": "Léo"})["feitas"] == []                    # não refaz o que existe


def test_comfyui_fora_nao_quebra(tmp_path, monkeypatch):
    monkeypatch.setattr(angulos.config, "PERSONAGENS", tmp_path)
    (tmp_path / "mel").mkdir()
    Image.new("RGBA", (1024, 1024), (9, 9, 9, 255)).save(tmp_path / "mel" / "neutro-A.png")

    def fora(*a, **k):
        raise RuntimeError("ComfyUI não respondeu")
    monkeypatch.setattr(comfyui, "gerar", fora)
    r = angulos.gerar({"nome": "Mel"})
    assert r["feitas"] == [] and len(r["falhas"]) == 4 and not r["completo"]
