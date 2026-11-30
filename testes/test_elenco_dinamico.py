"""Personagens e cenários que nascem do enredo: biblioteca de cenários e boneco automático."""
from __future__ import annotations

from PIL import Image

from app import banco, config
from app.servicos import cenarios, desenhista, elenco_dinamico, roteirista
from test_arte_cabecas import boneco, boneco_com_bracos


def _roteiro(cenario="biblioteca-magica", arte=None):
    cena = {"id": 1, "cenario": cenario, "hora": "noite", "personagens": [{"nome": "Léo"}],
            "falas": [{"personagem": "Léo", "texto": "Que lugar é esse?", "acao_visual": "pointing up"}]}
    if arte is not None:
        cena["arte"] = arte
    return {"titulo": "E se?", "cenas": [cena],
            "novos_cenarios": [{"id": "Biblioteca Mágica", "nome": "Biblioteca mágica",
                                "descricao": "a huge magic library with floating books and tall shelves"}]}


def test_roteiro_aceita_cenario_novo_declarado_e_limpa_o_id():
    r = _roteiro(cenario="Biblioteca Mágica")
    roteirista.conferir(r, {"Léo"})
    assert r["cenas"][0]["cenario"] == "biblioteca-magica"
    assert r["novos_cenarios"][0]["id"] == "biblioteca-magica"
    r2 = {"titulo": "x", "cenas": [{"id": 1, "cenario": "lugar-que-ninguem-declarou", "falas": []}]}
    roteirista.conferir(r2, {"Léo"})
    assert r2["cenas"][0]["cenario"] == "sala-de-aula"                      # não declarado: o padrão


def test_cenario_novo_entra_na_biblioteca_uma_vez_e_o_prompt_passa_a_oferecer():
    banco.iniciar()
    desenhados = []

    def desenhar(id_, hora, destino, proporcao):
        desenhados.append((id_, hora, proporcao))
        destino.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (32, 18), (10, 20, 30)).save(destino)

    r = _roteiro()
    roteirista.conferir(r, {"Léo"})
    feito = elenco_dinamico.preparar_cenarios(r, 7, desenhar)
    assert feito["novos"] == ["biblioteca-magica"] and feito["desenhados"] == ["biblioteca-magica-noite"]
    assert sorted(p for *_, p in desenhados) == ["16:9", "9:16"]
    b = cenarios.listar()["biblioteca-magica"]
    assert b["origem"] == "historia" and b["episodio"] == 7 and "floating books" in b["descricao"]
    # próximo episódio: já existe, não desenha de novo nem duplica
    assert elenco_dinamico.preparar_cenarios(_roteiro(), 8, desenhar) == {"novos": [], "desenhados": [], "erros": []}
    assert len(desenhados) == 2
    assert "biblioteca-magica" in roteirista.montar_prompt("tema", [{"nome": "Léo"}])
    with banco.conectar() as con:
        tipos = [l["tipo"] for l in con.execute("SELECT tipo FROM evento").fetchall()]
    assert tipos.count("cenario.criado") == 1


def test_falha_ao_desenhar_nao_derruba_o_episodio():
    def quebra(*a, **k):
        raise RuntimeError("ComfyUI fora")
    r = _roteiro()
    roteirista.conferir(r, {"Léo"})
    feito = elenco_dinamico.preparar_cenarios(r, 1, quebra)
    assert feito["novos"] == ["biblioteca-magica"] and feito["erros"]


def test_desenhista_reaproveita_a_biblioteca_e_so_pinta_fundo_especial(tmp_path):
    destino = cenarios.imagem("rua", "dia", "h")
    destino.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (32, 18), (1, 2, 3)).save(destino)
    elenco = {"Léo": {"nome": "Léo"}}
    comum = {"titulo": "x", "cenas": [{"id": 1, "cenario": "rua", "hora": "dia", "personagens": []}]}
    pedidos = desenhista.planejar_episodio(comum, elenco, tmp_path / "ep")
    assert not [p for p in pedidos if p.tipo == "cenario"]                   # não paga outro fundo
    assert (tmp_path / "ep" / "desenhos" / "cena-01-fundo.png").exists()      # copiou o da biblioteca
    especial = {"titulo": "x", "cenas": [{"id": 1, "cenario": "rua", "hora": "dia", "personagens": [],
                                           "arte": {"cenario": "the street flooded with water"}}]}
    pedidos = desenhista.planejar_episodio(especial, elenco, tmp_path / "ep2")
    assert [p.tipo for p in pedidos] == ["cenario"]                         # o enredo pede: pinta


def _cadastrar(nome: str, im: Image.Image) -> None:
    from app.servicos.produtor import apelido
    banco.iniciar()
    with banco.conectar() as con:
        con.execute("INSERT INTO personagem (nome, papel, criado_em) VALUES (?, 'teste', '2026-11-30')", (nome,))
    pasta = config.PERSONAGENS / apelido(nome)
    pasta.mkdir(parents=True, exist_ok=True)
    im.save(pasta / "neutro-A.png")
    im.save(pasta / "falando-A.png")


def _tipo(nome: str) -> str:
    with banco.conectar() as con:
        return con.execute("SELECT arte_tipo FROM personagem WHERE nome = ?", (nome,)).fetchone()["arte_tipo"]


def test_personagem_novo_vira_boneco_vetor_sozinho():
    _cadastrar("Zeca", boneco_com_bracos())
    r = elenco_dinamico.vetorizar_personagem("Zeca")
    assert r["vetor"] is True and _tipo("Zeca") == "vetor"
    from app.servicos.vetor import escolha, render
    assert escolha.tipos()["Zeca"] == "vetor" and render.boneco_da_arte("Zeca") is not None


def test_sem_vao_no_braco_fica_imagem_e_avisa_o_julio():
    _cadastrar("Colado", boneco())
    r = elenco_dinamico.vetorizar_personagem("Colado")
    assert r["vetor"] is False and "axila" in r["motivo"] and _tipo("Colado") != "vetor"
    with banco.conectar() as con:
        tipos = [l["tipo"] for l in con.execute("SELECT tipo FROM evento").fetchall()]
    assert "personagem.precisa_axila" in tipos
