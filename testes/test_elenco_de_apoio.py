"""Elenco de apoio e figurantes: níveis de personagem, roteiro e produção."""
from __future__ import annotations

from app import banco


def _personagem(nome: str) -> dict:
    with banco.conectar() as con:
        return dict(con.execute("SELECT * FROM personagem WHERE nome = ?", (nome,)).fetchone())


def test_migracao_marca_seu_tiao_coadjuvante():
    banco.iniciar()
    with banco.conectar() as con:
        con.execute("INSERT INTO personagem (nome, papel, descricao, criado_em) "
                    "VALUES ('Seu Tião', 'Zelador mago', 'x', '2026-11-30')")
        banco._migrar(con)
    tiao, leo = _personagem("Seu Tião"), _personagem("Léo")
    assert (tiao["categoria"], tiao["lugar"]) == ("coadjuvante", "escola")
    assert (leo["categoria"], leo["lugar"]) == ("fixo", "")
    assert banco.esquema() == 11
    assert banco.CATEGORIAS == ("fixo", "coadjuvante", "apoio", "figurante")


# ------------------------------------------------------------------ roteiro
from app.servicos import roteirista  # noqa: E402

NOMES = {"Léo", "Mel", "Bolinha", "Tucano", "Dona Sônia", "Seu Jorge", "Narrador"}


def _roteiro(falas: list[tuple[str, str]], **extra) -> dict:
    base = {"titulo": "E se a feira falasse?", "pergunta": "Compra?", "gancho": "Próximo...",
            "cenas": [{"id": 1, "cenario": "sala-de-aula", "personagens": [],
                       "falas": [{"personagem": n, "texto": t} for n, t in falas[:3]]},
                      {"id": 2, "cenario": "sala-de-aula", "personagens": [],
                       "falas": [{"personagem": n, "texto": t} for n, t in falas[3:6]]}]}
    base.update(extra)
    return base


def _elenco() -> list[dict]:
    return [{"nome": "Léo", "papel": "Protagonista", "categoria": "fixo"},
            {"nome": "Mel", "papel": "Colega", "categoria": "fixo"},
            {"nome": "Seu Tião", "papel": "Zelador", "categoria": "coadjuvante", "lugar": "escola"}]


def test_prompt_nao_proibe_criar():
    p = roteirista.montar_prompt("E se o Léo fosse comprar peixe?", _elenco(), pilar="Escola")
    assert "use só estes nomes" not in p
    for trecho in ("novos_personagens", "figurantes", "multidao", "Léo", "Seu Tião (escola)"):
        assert trecho in p, trecho


def test_reprova_sem_fala_do_leo():
    r = _roteiro([("Mel", "Oi"), ("Bolinha", "Au")])
    rel = roteirista.conferir(r, NOMES, exigir_elenco=True)
    assert not rel["ok"] and any("Léo" in e for e in rel["erros"])
    rel = roteirista.conferir(_roteiro([("Mel", "Oi"), ("Bolinha", "Au")]), NOMES - {"Léo"},
                              exigir_elenco=True)
    assert not any("Léo" in e for e in rel["erros"])
    # roteiro antigo, feito à mão: vira só aviso
    rel = roteirista.conferir(_roteiro([("Mel", "Oi"), ("Bolinha", "Au")]), NOMES)
    assert rel["ok"] and any("Léo" in a for a in rel["avisos"])


def test_reprova_mais_de_4_falando_no_short():
    cinco = [("Léo", "a"), ("Mel", "b"), ("Bolinha", "c"), ("Tucano", "d"), ("Seu Jorge", "e")]
    rel = roteirista.conferir(_roteiro(cinco), NOMES, exigir_elenco=True)
    assert any("falando" in e for e in rel["erros"])
    rel = roteirista.conferir(_roteiro(cinco[:4] + [("Narrador", "f")]), NOMES, exigir_elenco=True)
    assert not any("falando" in e for e in rel["erros"])


def test_fala_de_figurante_sai_com_aviso():
    r = _roteiro([("Léo", "Quero peixe"), ("Cliente Apressado", "Licença!")])
    rel = roteirista.conferir(r, NOMES | {"Cliente Apressado"}, figurantes={"Cliente Apressado"})
    assert rel["ok"], rel["erros"]
    assert all(f["personagem"] != "Cliente Apressado" for c in r["cenas"] for f in c["falas"])
    assert any("figurante" in a for a in rel["avisos"])


def test_figurantes_malformados_sao_descartados():
    r = _roteiro([("Léo", "Oi")])
    r["cenas"][0]["figurantes"] = ["x", 3, {"modo": "voar"},
                                   {"modo": "grupo", "quantidade": 9, "acao": "fila"}]
    rel = roteirista.conferir(r, NOMES)
    assert r["cenas"][0]["figurantes"] == [{"modo": "grupo", "quantidade": 4, "acao": "fila"}]
    assert any("figurante" in a for a in rel["avisos"])


def test_novos_personagens_categoria_e_lugar():
    r = {"novos_personagens": [
        {"nome": "Seu Peixeiro", "categoria": "coadjuvante", "lugar": "feira"},
        {"nome": "Dona Fila", "categoria": "apoio", "lugar": "feira"},
        {"nome": "Terceiro", "categoria": "coadjuvante"},
        {"nome": "Cliente Apressado", "categoria": "figurante", "lugar": "feira"},
        {"nome": "Moço do Gelo", "categoria": "figurante"},
        {"nome": "Sem Categoria", "categoria": "rei"}]}
    novos = roteirista.novos_personagens(r, set())
    por = {n["nome"]: n for n in novos}
    assert set(por) == {"Seu Peixeiro", "Dona Fila", "Cliente Apressado", "Moço do Gelo"}
    assert (por["Seu Peixeiro"]["categoria"], por["Seu Peixeiro"]["lugar"]) == ("coadjuvante", "feira")
    assert por["Dona Fila"]["categoria"] == "apoio"
    assert por["Moço do Gelo"]["categoria"] == "figurante"


def test_figurante_em_personagens_vira_figurante_criado():
    r = _roteiro([("Léo", "Quero peixe")])
    r["cenas"][0]["personagens"] = [{"nome": "Léo"}, {"nome": "Cliente Apressado"}]
    roteirista.conferir(r, NOMES | {"Cliente Apressado"}, figurantes={"Cliente Apressado"})
    cena = r["cenas"][0]
    assert [p["nome"] for p in cena["personagens"]] == ["Léo"]
    assert cena["figurantes"] == [{"modo": "criado", "nome": "Cliente Apressado", "acao": "parados"}]


# ---------------------------------------------------------------- produção
def test_figurante_criado_sem_voz(monkeypatch):
    import asyncio
    from app.servicos import producao, voz
    banco.iniciar()
    chamados = []

    async def espiao(reg):
        chamados.append(reg["nome"])

    monkeypatch.setattr(voz, "escalar_personagem", espiao)
    novos = [{"nome": "Seu Peixeiro", "categoria": "coadjuvante", "lugar": "feira", "papel": "x",
              "descricao": "", "nunca_faz": "", "bordoes": "", "prompt_arte": ""},
             {"nome": "Cliente Apressado", "categoria": "figurante", "lugar": "feira", "papel": "x",
              "descricao": "", "nunca_faz": "", "bordoes": "", "prompt_arte": ""}]
    criados = asyncio.run(producao.cadastrar_novos(novos, producao._elenco()))
    assert [c["nome"] for c in criados] == ["Seu Peixeiro", "Cliente Apressado"]
    assert chamados == ["Seu Peixeiro"]
    cli = _personagem("Cliente Apressado")
    assert (cli["categoria"], cli["lugar"]) == ("figurante", "feira")
    assert _personagem("Seu Peixeiro")["categoria"] == "coadjuvante"


def test_figurante_criado_vale_sem_passar_a_lista():
    """Roteiro salvo pela API (sem o parâmetro figurantes): o figurante que a
    própria história declarou continua valendo."""
    r = _roteiro([("Léo", "Quero peixe")])
    r["novos_personagens"] = [{"nome": "Cliente Apressado", "categoria": "figurante"}]
    r["cenas"][0]["figurantes"] = [{"modo": "criado", "nome": "Cliente Apressado"}]
    roteirista.conferir(r, NOMES)
    assert r["cenas"][0]["figurantes"] == [{"modo": "criado", "nome": "Cliente Apressado",
                                            "acao": "parados"}]


def test_figurante_do_banco_nao_ganha_fala_pela_api():
    """Roteiro enviado pela API (Grok): figurante já cadastrado perde a fala, com aviso."""
    from fastapi.testclient import TestClient

    from app.main import app
    from testes.test_conformidade_e_roteiro import roteiro_bom
    banco.iniciar()
    with banco.conectar() as con:
        con.execute("INSERT INTO personagem (nome, papel, descricao, criado_em, categoria, lugar) "
                    "VALUES ('Moça da Fila', 'na fila', 'x', '2026-12-02', 'figurante', 'feira')")
    from app.servicos import episodios
    assert "Moça da Fila" in episodios.figurantes_cadastrados()
    r = roteiro_bom()
    r["cenas"][1]["falas"].insert(0, {"personagem": "Moça da Fila", "texto": "Anda logo!"})
    with TestClient(app, base_url="http://127.0.0.1:8810") as c:
        eid = c.post("/api/agente/episodios", json={"tema": "E se a fila andasse?"}).json()["episodio"]["id"]
        resp = c.put(f"/api/agente/episodios/{eid}/roteiro", json={"roteiro": r, "modo": "so_conferir"})
    assert resp.status_code == 200, resp.text
    corpo = resp.json()
    falas = [f["personagem"] for cena in corpo["roteiro_normalizado"]["cenas"] for f in cena["falas"]]
    assert "Moça da Fila" not in falas
    assert any("figurante" in a for a in corpo["avisos_normalizacao"])
