"""Figurantes: grupo gerado por código, criado pela história e multidão."""
from __future__ import annotations

from app.servicos import produtor
from app.servicos.vetor import figurantes, personagens


def test_ficha_deterministica_e_humana():
    a = figurantes.ficha(figurantes.nome(801, 0))
    assert a == figurantes.ficha(figurantes.nome(801, 0))
    assert a["esqueleto"] == "humano" and a["porte"] in figurantes.PORTES
    roupas = {figurantes.ficha(figurantes.nome(s, 0))["roupa"] for s in (801, 802, 803, 804)}
    assert len(roupas) > 1
    assert personagens.spec(figurantes.nome(801, 0))["roupa"] == a["roupa"]
    assert figurantes.ficha("Léo") is None


def test_posicoes_desviam_do_elenco():
    pos = figurantes.posicoes("fila", 4, [0.5], 0.0)
    assert 1 <= len(pos) <= 4
    assert all(not (0.38 < p["x_rel"] < 0.62) for p in pos)
    assert figurantes.posicoes("plateia", 3, [], 0.0) and len(figurantes.posicoes("plateia", 3, [], 0.0)) == 3


def test_render_da_cena_com_grupo():
    cena = {"id": 2, "figurantes": [{"modo": "grupo", "quantidade": 3, "acao": "fila"}]}
    atores = produtor.atores_figurantes(cena, t=1.0, dentro=0.3, enquadramento=0.5,
                                        ocupados_x=[0.5], episodio_id=8)
    assert len(atores) == 3
    for a in atores:
        assert a["imagem"].mode == "RGBA"
        assert not a.get("etiqueta") and not a.get("contorno")
        assert a["altura_rel"] < 0.5


def test_close_sem_figurantes():
    cena = {"id": 1, "figurantes": [{"modo": "grupo", "quantidade": 2, "acao": "fila"},
                                    {"modo": "multidao", "densidade": "cheia", "acao": "parados"}]}
    assert produtor.figurantes_da_cena(cena, close=True) == []
    assert [i["modo"] for i in produtor.figurantes_da_cena(cena, close=False)] == ["grupo"]


def test_figurante_se_mexe():
    movs = {figurantes.movimento_em(1, t / 10, "fila")[0] for t in range(0, 120)}
    assert "parado" in movs and len(movs) > 1
    assert figurantes.movimento_em(0, 0.5, "passando")[0] == "andar"


def test_render_poe_figurantes_atras_do_elenco(monkeypatch):
    from PIL import Image

    from app.servicos import montagem
    roteiro = {"titulo": "Teste", "cenas": [{
        "id": 1, "cenario": "sala-de-aula", "hora": "dia", "camera": "aberto",
        "personagens": [{"nome": "Léo", "emocao": "neutro"}],
        "figurantes": [{"modo": "grupo", "quantidade": 2, "acao": "fila"}],
        "falas": [{"personagem": "Léo", "texto": "fala"}]}]}
    linha = produtor.montar_linha(roteiro, [{"cena": 1, "personagem": "Léo", "texto": "fala",
                                             "duracao": 0.6}])[1:]
    vistos = []

    def compor(f, fundo, atores, **k):
        vistos.append([("fig" if a.get("figurante") else a.get("etiqueta")) for a in atores])
        return Image.new("RGB", (f.largura, f.altura))
    monkeypatch.setattr(montagem, "compor_quadro", compor)
    list(produtor.render_formato(roteiro, linha, {"Léo": {}}, montagem.Formato("short", 360, 640),
                                 fps=10, episodio_id=3))
    com_fig = [v for v in vistos if "fig" in v]
    assert com_fig, vistos[:3]
    for v in com_fig:
        assert v.index("Léo") > max(i for i, x in enumerate(v) if x == "fig")


# ---------------------------------------------------------------- multidão
def _roteiro_multidao(cenario="sala-de-aula"):
    return {"cenas": [{"id": 1, "cenario": cenario, "hora": "dia",
                       "figurantes": [{"modo": "multidao", "densidade": "cheia", "acao": "parados"}]},
                      {"id": 2, "cenario": cenario, "hora": "dia",
                       "figurantes": [{"modo": "multidao", "densidade": "cheia", "acao": "plateia"}]}]}


def test_preparar_multidoes_desenha_uma_vez():
    from PIL import Image

    from app.servicos import elenco_dinamico
    chamadas = []

    def desenhar(cenario, hora, densidade, destino):
        chamadas.append((cenario, hora, densidade))
        destino.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGBA", (64, 36), (0, 0, 0, 0)).save(destino)
        return destino

    r1 = elenco_dinamico.preparar_multidoes(_roteiro_multidao(), desenhar=desenhar)
    r2 = elenco_dinamico.preparar_multidoes(_roteiro_multidao(), desenhar=desenhar)
    assert chamadas == [("sala-de-aula", "dia", "cheia")]
    assert r1["desenhados"] == ["sala-de-aula-dia-cheia"] and r2["desenhados"] == []
    assert elenco_dinamico.caminho_multidao("sala-de-aula", "dia", "cheia").exists()


def test_multidao_falha_nao_derruba():
    from app.servicos import elenco_dinamico, imagem_ia

    def desenhar(*a):
        raise imagem_ia.ErroImagem("ComfyUI fora")

    r = elenco_dinamico.preparar_multidoes(_roteiro_multidao(), desenhar=desenhar)
    assert len(r["erros"]) == 1 and r["desenhados"] == []


def test_ator_multidao_balanca(tmp_path):
    from PIL import Image
    arq = tmp_path / "m.png"
    Image.new("RGBA", (160, 90), (10, 10, 10, 255)).save(arq)
    a0 = produtor.ator_multidao(arq, 0.0, horizontal=False)
    a1 = produtor.ator_multidao(arq, 0.75, horizontal=False)
    assert a0["y_rel"] != a1["y_rel"] and a0["pode_sair"]
    largo = produtor.ator_multidao(arq, 0.0, horizontal=True)
    # deitado: a faixa é repetida espelhada até cobrir a largura do quadro
    assert largo["imagem"].width >= 320
    assert largo["imagem"].width * (1080 * largo["altura_rel"]) / largo["imagem"].height >= 1920
    assert produtor.ator_multidao(tmp_path / "nao-existe.png", 0.0, horizontal=False) is None


def test_render_poe_multidao_atras_de_tudo(monkeypatch):
    from PIL import Image

    from app.servicos import elenco_dinamico, montagem
    arq = elenco_dinamico.caminho_multidao("sala-de-aula", "dia", "cheia")
    arq.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (160, 90), (10, 10, 10, 255)).save(arq)
    roteiro = {"titulo": "Teste", "cenas": [{
        "id": 1, "cenario": "sala-de-aula", "hora": "dia", "camera": "aberto",
        "personagens": [{"nome": "Léo", "emocao": "neutro"}],
        "figurantes": [{"modo": "grupo", "quantidade": 1, "acao": "fila"},
                       {"modo": "multidao", "densidade": "cheia", "acao": "parados"}],
        "falas": [{"personagem": "Léo", "texto": "fala"}]}]}
    linha = produtor.montar_linha(roteiro, [{"cena": 1, "personagem": "Léo", "texto": "fala",
                                             "duracao": 0.6}])[1:]
    vistos = []

    def compor(f, fundo, atores, **k):
        vistos.append(atores)
        return Image.new("RGB", (f.largura, f.altura))
    monkeypatch.setattr(montagem, "compor_quadro", compor)
    list(produtor.render_formato(roteiro, linha, {"Léo": {}}, montagem.Formato("short", 360, 640),
                                 fps=10, episodio_id=3))
    com = [a for a in vistos if a and a[0].get("figurante") and a[0]["imagem"].height == 90]
    assert com, "a multidão não entrou em primeiro"


def _gente(largura: int, altura: int, caixa: tuple[int, int, int, int]) -> "Image.Image":
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))
    ImageDraw.Draw(img).rectangle(caixa, fill=(90, 80, 70, 255))
    return img


def test_multidao_recorta_o_vazio_e_cobre_a_largura(tmp_path):
    # 16:9 com a gente só no terço de baixo (o resto transparente, como sai do tirar_fundo)
    caminho = tmp_path / "m.png"
    _gente(1600, 900, (0, 600, 1599, 899)).save(caminho)
    for horizontal, (lq, aq) in ((False, (1080, 1920)), (True, (1920, 1080))):
        produtor._cache_multidao.clear()
        a = produtor.ator_multidao(caminho, 0.0, horizontal=horizontal)
        img = a["imagem"]
        assert img.getchannel("A").getextrema() == (255, 255)      # nada de borda vazia
        assert produtor.MULTIDAO_ALTURA_MIN <= a["altura_rel"] <= produtor.MULTIDAO_ALTURA_MAX
        largura_px = img.width * (aq * a["altura_rel"]) / img.height
        assert largura_px >= lq                                    # cobre o quadro inteiro


def test_multidao_estreita_e_repetida_e_vazia_some(tmp_path):
    estreita = tmp_path / "e.png"
    _gente(300, 400, (0, 0, 299, 399)).save(estreita)
    produtor._cache_multidao.clear()
    a = produtor.ator_multidao(estreita, 1.0, horizontal=True)
    assert produtor.MULTIDAO_ALTURA_MIN <= a["altura_rel"] <= produtor.MULTIDAO_ALTURA_MAX
    assert a["imagem"].width > 300                                  # foi repetida
    assert a["imagem"].width * (1080 * a["altura_rel"]) / a["imagem"].height >= 1920
    vazia = tmp_path / "v.png"
    from PIL import Image
    Image.new("RGBA", (64, 64), (0, 0, 0, 0)).save(vazia)
    assert produtor.ator_multidao(vazia, 0.0, horizontal=False) is None
