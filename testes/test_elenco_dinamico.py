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


def _banana(prompt: str) -> Image.Image:
    from PIL import ImageDraw
    im = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse((60, 100, 240, 200), fill=(250, 220, 60, 255), outline=(0, 0, 0, 255), width=8)
    return im


def test_objeto_novo_entra_na_biblioteca_e_vai_na_mao_do_boneco():
    import xml.etree.ElementTree as ET

    from app.servicos.vetor import objetos, render
    banco.iniciar()
    r = {"titulo": "x", "cenas": [{"id": 1, "cenario": "rua", "falas": [
        {"personagem": "Zeca", "texto": "Quer banana?", "objeto": "Banana Grande"}]}],
         "novos_objetos": [{"id": "Banana Grande", "nome": "Banana", "descricao": "a big yellow banana",
                            "tamanho": "grande"}]}
    roteirista.conferir(r, {"Zeca"})
    assert r["cenas"][0]["falas"][0]["objeto"] == "banana-grande"
    pedidos = []
    feito = elenco_dinamico.preparar_objetos(r, 3, lambda id_: pedidos.append(id_) or objetos.criar(id_, _banana))
    assert feito["novos"] == ["banana-grande"] and feito["desenhados"] == ["banana-grande"] and pedidos
    assert objetos.prontos() == ["banana-grande"] and objetos.catalogo()["banana-grande"]["episodio"] == 3
    assert elenco_dinamico.preparar_objetos(r, 4, lambda id_: pedidos.append(id_))["desenhados"] == []  # reaproveita
    o = objetos.carregar("banana-grande")
    assert o and o["tamanho"] == objetos.TAMANHOS["grande"]
    _cadastrar("Zeca", boneco_com_bracos())
    elenco_dinamico.vetorizar_personagem("Zeca")
    sem = render.svg("Zeca", "comer", 0.4)
    com = render.svg("Zeca", "comer", 0.4, objeto="banana-grande")
    ET.fromstring(com)
    assert len(com) > len(sem) and o["svg"][:60] in com                    # o objeto está no desenho
    from app.servicos import banco_imagens
    itens = banco_imagens.consultar(categoria="objeto na mão")["itens"]
    assert [i["nome"] for i in itens] == ["Banana"]


def test_roteiro_limpa_objeto_e_efeito_que_nao_existem():
    r = {"titulo": "x", "cenas": [{"id": 1, "cenario": "rua", "falas": [
        {"personagem": "Léo", "texto": "Explodiu!", "efeito": "explosão", "objeto": "disco-voador"},
        {"personagem": "Léo", "texto": "Hã?", "efeito": "arco-iris"}]}]}
    rel = roteirista.conferir(r, {"Léo"})
    f1, f2 = r["cenas"][0]["falas"]
    assert f1["efeito"] == "explosao" and "objeto" not in f1 and "efeito" not in f2
    assert any("disco-voador" in a for a in rel["avisos"]) and any("arco-iris" in a for a in rel["avisos"])


def test_efeitos_animados_tempo_e_desenho_valido():
    import xml.etree.ElementTree as ET

    from app.servicos.vetor import efeitos
    assert efeitos.progresso("explosao", 0.45) == 0.5 and efeitos.progresso("explosao", 2) is None   # único
    assert 0 <= efeitos.progresso("suor", 5.0) < 1                                                   # repete
    assert efeitos.nome_do_efeito("Tonto") == "estrelas" and efeitos.nome_do_efeito("nada") is None
    for nome in efeitos.EFEITOS:
        for p in (0, 0.3, 0.7, 1):
            ET.fromstring(f'<svg xmlns="http://www.w3.org/2000/svg">{efeitos.desenhar(nome, p, 10, 20, 500)}</svg>')
        ET.fromstring(efeitos.previa_svg(nome))


def test_montagem_acha_objeto_e_efeito_da_fala():
    from app.servicos import produtor
    cena = {"falas": [{"personagem": "Léo", "texto": "Oi", "objeto": "banana"},
                      {"personagem": "Mel", "texto": "Bum!", "efeito": "explosao"}]}
    bloco = {"falas": [{"personagem": "Léo", "texto": "Oi", "inicio": 1.0, "fim": 2.0},
                       {"personagem": "Mel", "texto": "Bum!", "inicio": 2.0, "fim": 3.0}]}
    assert produtor.objeto_na_cena(cena, "Léo") == "banana" and produtor.objeto_na_cena(cena, "Mel") is None
    nome, p = produtor.efeito_agora(cena, bloco, bloco["falas"][1], 2.45)
    assert nome == "explosao" and abs(p - 0.5) < 1e-9
    assert produtor.efeito_agora(cena, bloco, bloco["falas"][1], 4.0) is None          # já acabou
    assert produtor.efeito_agora(cena, bloco, bloco["falas"][0], 1.5) is None          # fala sem efeito


def test_expressao_que_falta_e_desenhada_so_ela_e_entra_no_boneco():
    from app.servicos.produtor import apelido
    from app.servicos.vetor import arte, boneco_arte
    _cadastrar("Zeca", boneco_com_bracos())
    arte.vetorizar_cabecas(apelido("Zeca"))
    pasta = config.PERSONAGENS / apelido("Zeca")
    boneco_com_bracos().save(pasta / "referencia.png")
    r = {"titulo": "x", "quadro0": {"personagem": "Zeca", "emocao": "panico"},
         "cenas": [{"id": 1, "personagens": [{"nome": "Zeca", "emocao": "bravo"}],
                    "falas": [{"personagem": "Zeca", "texto": "Grr", "emocao": "bravo"}]}]}
    faltam = elenco_dinamico.expressoes_faltando(r, {"Zeca"})
    assert faltam == {"Zeca": ["bravo", "panico"]}
    assert elenco_dinamico.expressoes_faltando(r, set()) == {}                      # só para quem é vetor
    chamadas = []

    def kit(ficha, pasta_, poses, bocas, forcar, textos):                         # o mesmo corpo, rosto novo
        chamadas.append(poses)
        for e in poses:
            boneco_com_bracos().save(pasta_ / f"{e}-A.png")
    feito = elenco_dinamico.gerar_expressoes("Zeca", ["bravo"], kit)
    assert chamadas == [("bravo",)] and feito["novas"] == ["bravo"]
    man = arte.carregar(apelido("Zeca"))
    assert man["expressoes"]["bravo"] == "bravo-A" and man["expressoes"]["neutro"] == "neutro-A"   # não refez as outras
    assert elenco_dinamico.expressoes_faltando(r, {"Zeca"}) == {"Zeca": ["panico"]}


def test_api_do_agente_mostra_a_biblioteca():
    from fastapi.testclient import TestClient

    from app.main import app
    from app.servicos.vetor import objetos
    banco.iniciar()
    cenarios.registrar({"id": "biblioteca-magica", "nome": "Biblioteca mágica", "descricao": "magic library"}, 5)
    Image.new("RGB", (8, 8)).save(cenarios.imagem("biblioteca-magica", "noite", "h"))
    objetos.registrar({"id": "banana", "nome": "Banana", "descricao": "a banana", "tamanho": "medio"})
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        d = c.get("/api/agente/biblioteca").json()
    b = d["cenarios"]["biblioteca-magica"]
    assert b["origem"] == "historia" and b["episodio"] == 5 and b["horas"] == ["noite"]
    assert d["cenarios"]["sala-de-aula"]["origem"] == "fabrica"
    assert d["objetos"]["banana"]["pronto"] is False and "explosao" in d["efeitos"]
    assert "desenho" not in d["efeitos"]["explosao"] and "fala" in d["movimentos"]
    assert d["limites_por_episodio"]["novos_objetos"] == 3


def test_versao_le_o_commit_sem_o_programa_git(tmp_path):
    from app.agente_api import _git_dos_arquivos
    git = tmp_path / ".git"
    (git / "refs" / "heads").mkdir(parents=True)
    (git / "HEAD").write_text("ref: refs/heads/main\n", "utf-8")
    (git / "refs" / "heads" / "main").write_text("8e173db7e86e855527bfb53db33040986b4ad970\n", "utf-8")
    assert _git_dos_arquivos(tmp_path) == "8e173db"
    (git / "refs" / "heads" / "main").unlink()
    (git / "packed-refs").write_text("# pack\nabcdef1234567890 refs/heads/main\n", "utf-8")
    assert _git_dos_arquivos(tmp_path) == "abcdef1"
    assert _git_dos_arquivos(tmp_path / "nada") == ""


def test_sem_vao_no_braco_fica_imagem_e_avisa_o_julio():
    _cadastrar("Colado", boneco())
    r = elenco_dinamico.vetorizar_personagem("Colado")
    assert r["vetor"] is False and "axila" in r["motivo"] and _tipo("Colado") != "vetor"
    with banco.conectar() as con:
        tipos = [l["tipo"] for l in con.execute("SELECT tipo FROM evento").fetchall()]
    assert "personagem.precisa_axila" in tipos
