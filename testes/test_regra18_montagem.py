"""Regra 18 na montagem: o desenho do Desenhista vale a cena inteira."""
import asyncio

import pytest
from PIL import Image

from app import banco, config
from app.servicos import desenhista, direcao, imagem_ia, montagem, producao, produtor
from app.servicos.fila import fila

PEQUENO = montagem.Formato("short", 90, 160)


def _roteiro():
    return {"titulo": "Teste", "quadro0": {"texto": "E se?"}, "cenas": [{
        "id": 1, "cenario": "sala-de-aula", "hora": "dia",
        "personagens": [{"nome": "Léo", "emocao": "neutro"}],
        "falas": [{"personagem": "Léo", "texto": f"fala {i}", "acao_visual": a}
                  for i, a in enumerate(["pointing", "eating a banana", "jumping"])]}]}


def _linha(roteiro):
    falas = [{"cena": 1, "personagem": "Léo", "texto": f"fala {i}", "duracao": 0.6}
             for i in range(3)]
    return produtor.montar_linha(roteiro, falas)[1:]     # só a cena, sem quadro0


def _preparar_desenhos():
    pasta = config.EPISODIOS / "ep001-teste"
    (pasta / "desenhos").mkdir(parents=True)
    Image.new("RGBA", (200, 400), (255, 0, 0, 255)).save(pasta / "desenhos" / "cena-01-leo.png")
    # degradê: assim dá para ver a câmera andando (zoom/pan mudam o recorte)
    fundo = Image.linear_gradient("L").resize((1344, 768)).convert("RGB")
    fundo.save(pasta / "desenhos" / "cena-01-fundo.png")
    # desenhos por fala do jeito antigo: NÃO podem aparecer com a regra 18
    pers = config.PERSONAGENS / produtor.apelido("Léo")
    pers.mkdir(parents=True, exist_ok=True)
    for i, cor in enumerate([(0, 255, 0, 255), (0, 0, 255, 255), (255, 255, 0, 255)]):
        Image.new("RGBA", (200, 400), cor).save(pers / f"momento-01-f{i}.png")
    return pasta


def _imagens_do_leo(monkeypatch, pasta, roteiro):
    vistas = []

    def compor(f, fundo, atores, **k):
        for a in atores:
            if a.get("etiqueta") == "Léo":
                vistas.append(a["imagem"].getpixel((100, 200)))
        return Image.new("RGB", (f.largura, f.altura))
    monkeypatch.setattr(montagem, "compor_quadro", compor)
    produtor._cache_desenho.clear()
    produtor._cache_momento.clear()
    list(produtor.render_formato(roteiro, _linha(roteiro), {"Léo": {}}, PEQUENO, fps=10, pasta=pasta))
    return vistas


def test_tres_falas_do_mesmo_personagem_usam_uma_imagem(monkeypatch):
    pasta = _preparar_desenhos()
    roteiro = _roteiro()
    vistas = _imagens_do_leo(monkeypatch, pasta, roteiro)
    assert len(vistas) > 10
    assert set(vistas) == {(255, 0, 0, 255)}          # só o desenho do Desenhista


def test_modo_antigo_so_com_a_chave_nova(monkeypatch, ajustes):
    pasta = _preparar_desenhos()
    ajustes(imagem={"dirigir_por_fala": True})        # chave antiga: ignorada
    assert set(_imagens_do_leo(monkeypatch, pasta, _roteiro())) == {(255, 0, 0, 255)}
    ajustes(imagem={"voltar_desenho_por_fala": True})
    cores = set(_imagens_do_leo(monkeypatch, pasta, _roteiro()))
    assert {(0, 255, 0, 255), (0, 0, 255, 255), (255, 255, 0, 255)} <= cores


def test_padrao_e_regra_18():
    assert config.carregar()["imagem"]["voltar_desenho_por_fala"] is False
    assert produtor.desenho_por_fala_ligado() is False


def test_camera_continua_andando_com_o_fundo_do_desenhista(monkeypatch):
    pasta = _preparar_desenhos()
    fundos = []

    def compor(f, fundo, atores, **k):
        fundos.append(fundo.tobytes())
        return Image.new("RGB", (f.largura, f.altura))
    monkeypatch.setattr(montagem, "compor_quadro", compor)
    roteiro = _roteiro()
    list(produtor.render_formato(roteiro, _linha(roteiro), {"Léo": {}}, PEQUENO, fps=10, pasta=pasta))
    assert len(set(fundos)) > 3                        # zoom/pan/corte mudam o quadro
    base = produtor.fundo_da_cena(roteiro["cenas"][0], pasta, PEQUENO)
    assert base.size == (90, 160)
    assert base.getpixel((45, 5)) != base.getpixel((45, 155))      # é o desenho, não o genérico


# ----------------------------------------------------------- gancho da boca
def test_boca_e_camada_e_nunca_troca_o_desenho():
    desenho = Image.new("RGBA", (100, 200), (255, 0, 0, 255))
    fala = {"texto": "oi"}

    def boca_boa(img, nome, fala, t):
        nova = img.copy()
        nova.putpixel((50, 40), (0, 0, 0, 255))
        return nova
    saiu = produtor.com_boca(desenho, "Léo", fala, 0.1, boca_boa)
    assert saiu.size == desenho.size and saiu.getpixel((50, 40)) == (0, 0, 0, 255)
    assert saiu.getpixel((10, 150)) == (255, 0, 0, 255)

    outro = lambda img, **k: Image.new("RGBA", (300, 300))
    assert produtor.com_boca(desenho, "Léo", fala, 0.1, outro) is desenho

    def quebra(img, **k):
        raise ValueError("rhubarb fora")
    assert produtor.com_boca(desenho, "Léo", fala, 0.1, quebra) is desenho
    assert produtor.com_boca(desenho, "Léo", None, 0.1, boca_boa) is desenho


# ---------------------------------------- etapa "Desenhos de cada cena"
def _episodio():
    banco.iniciar()
    with banco.conectar() as con:
        return con.execute("INSERT INTO episodio (titulo, tema, criado_em, alterado_em) "
                           "VALUES ('Teste', 'teste', '2026-11-30', '2026-11-30')").lastrowid


def _rodar_producao(monkeypatch, roteiro):
    chamadas = {"desenhista": 0, "momentos": 0, "produzir": None}

    def desenhar(rot, pers, pasta, eid, rascunho, progresso=None, refazer=False):
        chamadas["desenhista"] += 1
        return {"aprovadas": 2, "total": 2, "reprovadas": [], "gasto_gemini_usd": 0.0}

    def momentos(*a, **k):
        chamadas["momentos"] += 1
        return {"gerados": 3, "erros": 0, "pulados": 0, "total": 3}

    async def produzir(rot, pasta, pers, **k):
        chamadas["produzir"] = k
        return {"falas": 3, "duracao": 5.0, "capas": []}
    monkeypatch.setattr(desenhista, "desenhar_episodio", desenhar)
    from app.servicos import elenco_dinamico
    monkeypatch.setattr(elenco_dinamico, "preparar_cenarios",
                        lambda *a, **k: {"novos": [], "desenhados": [], "erros": []})
    monkeypatch.setattr(produtor, "gerar_momentos", momentos)
    monkeypatch.setattr(produtor, "produzir", produzir)
    monkeypatch.setattr(direcao, "ler_roteiro", lambda eid: roteiro)
    monkeypatch.setattr(direcao, "ler_ajustes", lambda eid: {})
    monkeypatch.setattr(direcao, "esquecer_roteiro", lambda eid: None)
    monkeypatch.setattr(producao, "_elenco", lambda: [])
    eid = _episodio()
    t = fila.novo("teste", episodio_id=eid)
    asyncio.run(producao.produzir_episodio(t, eid, rascunho=True))
    return chamadas, t


def test_etapa_desenhos_de_cada_cena_chama_o_desenhista(monkeypatch):
    chamadas, t = _rodar_producao(monkeypatch, _roteiro())
    assert chamadas["desenhista"] == 1 and chamadas["momentos"] == 0
    assert chamadas["produzir"]["desenhar"] is False     # não desenha de novo no render
    assert "2 de 2 aprovadas" in str(t.como_dict())


def test_etapa_no_modo_antigo_usa_desenho_por_fala(monkeypatch, ajustes):
    ajustes(imagem={"voltar_desenho_por_fala": True})
    chamadas, _ = _rodar_producao(monkeypatch, _roteiro())
    assert chamadas["desenhista"] == 0 and chamadas["momentos"] == 1


def test_licenca_errada_para_a_producao(monkeypatch):
    def recusa(*a, **k):
        raise imagem_ia.ErroLicencaImagem("FLUX.2 [dev] é não comercial: instale o klein 4B")
    monkeypatch.setattr(desenhista, "desenhar_episodio", recusa)
    from app.servicos import elenco_dinamico
    monkeypatch.setattr(elenco_dinamico, "preparar_cenarios",
                        lambda *a, **k: {"novos": [], "desenhados": [], "erros": []})
    monkeypatch.setattr(direcao, "ler_roteiro", lambda eid: _roteiro())
    monkeypatch.setattr(direcao, "ler_ajustes", lambda eid: {})
    monkeypatch.setattr(producao, "_elenco", lambda: [])
    eid = _episodio()
    with pytest.raises(imagem_ia.ErroLicencaImagem, match="klein"):
        asyncio.run(producao.produzir_episodio(fila.novo("x", episodio_id=eid), eid, rascunho=True))


def test_desenhista_repassa_erro_de_licenca():
    def gerar(*a, **k):
        raise imagem_ia.ErroLicencaImagem("não comercial")
    with pytest.raises(imagem_ia.ErroLicencaImagem):
        desenhista.desenhar(desenhista.Pedido("cenario", "x", config.DADOS / "c.png"), gerar=gerar)
