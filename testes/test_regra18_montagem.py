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


def test_ator_em_imagem_tem_pe_firme_sem_acao():
    fundo = Image.new("RGB", (720, 1280))
    formato = montagem.Formato("short", 720, 1280)
    ator = {"imagem": Image.new("RGBA", (60, 100), (255, 0, 0, 255))}
    quadros = [montagem.compor_quadro(formato, fundo, [ator], t=t)
               for t in (0.0, 0.3, 0.6)]
    assert len({quadro.tobytes() for quadro in quadros}) == 1


def test_pulo_da_fala_tem_um_apice_e_volta_a_pose_neutra():
    from app.servicos.diretor import movimento_do_ator

    inicio = movimento_do_ator("pular", 0)
    assert inicio == movimento_do_ator("pular", 1)
    assert inicio["y"] == 0
    assert movimento_do_ator("pular", 0.5)["y"] < movimento_do_ator("pular", 0.25)["y"] < 0
    assert movimento_do_ator("reacao", 0.125, reacao=True)["y"] == 0

def test_encenacao_move_ator_calado_e_objeto_sem_sumir_no_close(monkeypatch):
    from app.servicos.vetor import escolha, objetos

    roteiro = _roteiro()
    cena = roteiro["cenas"][0]
    cena["personagens"].append({"nome": "Mel"})
    cena["acoes"] = [{"personagem": "Mel", "movimento": "andar", "inicio": 0.1,
                       "fim": 0.9, "dx": 0.2}]
    cena["objetos_cena"] = [{"objeto": "bola", "inicio": 0.1, "fim": 0.8, "x": 0.2, "x_final": 0.8}]
    pasta = _preparar_desenhos()
    monkeypatch.setattr(escolha, "tipos", lambda: {})
    monkeypatch.setattr(objetos, "carregar", lambda id_: {
        "w": 10, "h": 10, "svg": '<circle cx="5" cy="5" r="5" fill="red"/>',
    })

    quadros = []

    def compor(f, fundo, atores, **kw):
        quadros.append(atores)
        return Image.new("RGB", (f.largura, f.altura))

    monkeypatch.setattr(montagem, "compor_quadro", compor)
    list(produtor.render_formato(roteiro, _linha(roteiro), {}, PEQUENO, fps=10, pasta=pasta))
    quadros = [a for a in quadros if a]
    assert all([a["etiqueta"] for a in q[:2]] == ["L\u00e9o", "Mel"] for q in quadros)
    assert len({q[0]["x_rel"] for q in quadros}) == 1
    assert quadros[-1][1]["x_rel"] - quadros[0][1]["x_rel"] == pytest.approx(0.2)
    assert quadros[-1][2]["x_rel"] == pytest.approx(0.8)
    assert any(len(q) == 3 and 0.2 < q[2]["x_rel"] < 0.8 for q in quadros)


def test_encenacao_recusa_acoes_sobrepostas_para_o_mesmo_ator():
    from app.servicos import conformidade

    roteiro = _roteiro()
    roteiro["cenas"][0]["acoes"] = [
        {"personagem": "L\u00e9o", "movimento": "andar", "inicio": 0.1, "fim": 0.8},
        {"personagem": "L\u00e9o", "movimento": "cair", "inicio": 0.6, "fim": 0.9},
    ]
    assert "encenacao" in conformidade.conferir_roteiro(roteiro)["reprovadas"]
def test_capa_pode_mostrar_a_cena_da_piada_em_roteiro_antigo(monkeypatch, tmp_path):
    from PIL import Image
    from app.servicos.vetor import escolha

    sala = {"id": 1, "descricao_visual": "Léo estranha a voz", "personagens": ["Léo", "Mel"]}
    patio = {"id": 5, "descricao_visual": "Léo late como cachorro e Bolinha reage",
             "personagens": ["Léo", "Mel", "Bolinha"]}
    roteiro = {"titulo": "A campainha", "cenas": [sala, patio], "mascote": "Bolinha",
               "capas": [{"texto": "VOZ DE CACHORRO", "personagem": "Léo"},
                         {"texto": "CAMPANHA", "cena": 1, "personagem": "Mel"}]}
    fundos, personagens = [], []

    def fundo(cena, pasta, formato):
        fundos.append(cena["id"])
        return Image.new("RGBA", (formato.largura, formato.altura), "#312940")

    def ator(nome, cena, pasta, vetores):
        personagens.append((cena["id"], nome))
        return Image.new("RGBA", (40, 80), "#d2ab65")

    monkeypatch.setattr(produtor, "fundo_da_cena", fundo)
    monkeypatch.setattr(produtor, "_ator_da_capa", ator)
    monkeypatch.setattr(escolha, "tipos", lambda: {})
    arquivos = produtor.gerar_capas(roteiro, tmp_path / "saida")
    assert fundos == [5, 1, 5]
    assert personagens == [(5, "Bolinha"), (5, "Léo"), (1, "Léo"), (1, "Mel"), (5, "Bolinha"), (5, "Léo")]
    assert all(Image.open(a).size == (1280, 720) for a in arquivos)
