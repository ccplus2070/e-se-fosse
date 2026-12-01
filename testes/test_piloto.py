"""Piloto: continuar a novelinha aberta em vez de abrir sempre outro sketch."""
from __future__ import annotations

import argparse
import asyncio
import json
import sys

import pytest

import piloto
from app import banco
from app.erros import ErroEstudio
from app.servicos import episodios, producao, produtor, roteirista, serie, trabalhos
from app.servicos.fila import fila


def _plano(quantos: int = 3, nome: str = "A escola travou") -> dict:
    return serie.limpar_plano({
        "serie": nome, "premissa": "A escola vira um jogo e ninguém sai",
        "episodios": [{"numero": i + 1, "premissa": f"dia {i + 1}",
                       "gancho": f"Próximo: e se o dia {i + 2} chegasse?"}
                      for i in range(quantos)]})


def _serie(quantos: int = 3, nome: str = "A escola travou") -> tuple[list[dict], dict]:
    """Cria a novelinha inteira, com a bíblia, como o painel faz."""
    banco.iniciar()
    plano = _plano(quantos, nome)
    criados = []
    for item in plano["episodios"]:
        ep, _ = episodios.criar(item["premissa"], "Escola", formato="novelinha",
                                serie_nome=plano["serie"], serie_numero=item["numero"])
        criados.append(ep)
    for ep in criados:
        episodios._arquivo_do_plano(ep["id"]).write_text(
            json.dumps(plano, ensure_ascii=False), "utf-8")
    return criados, plano


def _pronto(*ids: int) -> None:
    with banco.conectar() as con:
        for eid in ids:
            con.execute("UPDATE episodio SET status = 'pronto' WHERE id = ?", (eid,))


def _quantos_episodios() -> int:
    with banco.conectar() as con:
        return con.execute("SELECT COUNT(*) c FROM episodio").fetchone()["c"]


def _novelinhas() -> list[dict]:
    """Só as novelinhas (o banco nasce com um sketch de demonstração)."""
    with banco.conectar() as con:
        return [dict(r) for r in con.execute(
            "SELECT * FROM episodio WHERE formato = 'novelinha'"
            " ORDER BY serie_numero").fetchall()]


def _args(**extra) -> argparse.Namespace:
    base = dict(pilar="", tema="", radar=False, longo=False, rascunho=True,
                sketch=False, episodios=3)
    base.update(extra)
    return argparse.Namespace(**base)


# ------------------------------------------------------- quem é o próximo
def test_sem_novelinha_aberta_nao_tem_proximo():
    banco.iniciar()
    assert episodios.serie_em_andamento() is None


def test_escolhe_o_proximo_na_ordem_da_serie():
    criados, _ = _serie()
    _pronto(criados[0]["id"])
    alvo = episodios.serie_em_andamento()
    assert alvo["episodio"]["id"] == criados[1]["id"]
    assert alvo["episodio"]["serie_numero"] == 2
    assert alvo["aviso"] == ""


def test_serie_completa_nao_tem_proximo():
    criados, _ = _serie()
    _pronto(*(e["id"] for e in criados))
    assert episodios.serie_em_andamento() is None


def test_serie_aberta_mais_antiga_vem_primeiro():
    primeira, _ = _serie(2, "Primeira")
    _serie(2, "Segunda")
    alvo = episodios.serie_em_andamento()
    assert alvo["episodio"]["id"] == primeira[0]["id"]


def test_buraco_na_serie_para_a_producao_em_vez_de_avisar():
    criados, _ = _serie()
    _pronto(criados[1]["id"])          # saiu o 2 e o 1 ainda não
    # produzir o 1 agora gravaria um gancho que promete o que já foi ao ar
    with pytest.raises(ErroEstudio, match="buraco") as erro:
        episodios.serie_em_andamento()
    assert erro.value.codigo == "SERIE_COM_BURACO"


def test_duas_series_de_mesmo_nome_ficam_separadas():
    primeira, _ = _serie(2, "Mesma")
    segunda, _ = _serie(2, "Mesma")
    with banco.conectar() as con:
        con.execute("UPDATE episodio SET serie_id = 'primeira' WHERE serie = 'Mesma' AND id IN (?,?)",
                    (primeira[0]["id"], primeira[1]["id"]))
        con.execute("UPDATE episodio SET serie_id = 'segunda' WHERE serie = 'Mesma' AND id IN (?,?)",
                    (segunda[0]["id"], segunda[1]["id"]))
    _pronto(primeira[0]["id"])
    _pronto(segunda[0]["id"])

    alvo = episodios.serie_em_andamento()
    assert alvo["episodio"]["id"] == primeira[1]["id"]


def test_serie_sem_biblia_e_erro_claro():
    criados, _ = _serie()
    episodios._arquivo_do_plano(criados[0]["id"]).unlink()
    with pytest.raises(ErroEstudio, match="novelinha.json"):
        episodios.serie_em_andamento()


def test_episodio_sem_numero_e_erro_claro():
    criados, _ = _serie()
    with banco.conectar() as con:
        con.execute("UPDATE episodio SET serie_numero = 0 WHERE id = ?", (criados[0]["id"],))
    with pytest.raises(ErroEstudio, match="número"):
        episodios.serie_em_andamento()


# ----------------------------------------------------------- o piloto
def test_piloto_continua_a_serie_pelo_caminho_do_painel(monkeypatch):
    criados, _ = _serie()
    _pronto(criados[0]["id"])
    chamadas = {}

    async def produzir(trab, eid, *, rascunho=True, longo=False):
        chamadas.update(eid=eid, longo=longo, trabalho=trab.id)
        return {"pasta": "ep002-x", "duracao": 41.0, "publicar_em": "2026-12-02T08:00-03:00"}

    def nao_escreve(*_a, **_k):
        raise AssertionError("novelinha aberta não devia ser roteirizada como sketch")

    monkeypatch.setattr(producao, "produzir_episodio", produzir)
    monkeypatch.setattr(roteirista, "escrever", nao_escreve)
    antes = _quantos_episodios()
    feito = asyncio.run(piloto.um_episodio(_args(), [], 1, 1))

    assert chamadas["eid"] == criados[1]["id"] and chamadas["longo"] is False
    assert _quantos_episodios() == antes        # não abriu outra linha no banco
    assert feito["pasta"] == "ep002-x"
    # o trabalho fica concluído: a fila não deixa "rodando" pendurado
    assert fila.ver(chamadas["trabalho"]).estado == "pronto"


def test_piloto_conta_o_que_a_producao_nao_terminou(monkeypatch):
    criados, _ = _serie()

    async def falhou(trab, eid, **_k):
        raise RuntimeError("sem voz")

    monkeypatch.setattr(producao, "produzir_episodio", falhou)
    with pytest.raises(RuntimeError, match="sem voz"):
        asyncio.run(piloto.um_episodio(_args(), [], 1, 1))
    # a série continua pendente: a próxima execução tenta o mesmo episódio
    assert episodios.serie_em_andamento()["episodio"]["id"] == criados[0]["id"]


def test_render_final_confere_os_checkpoints_antes(monkeypatch):
    criados, _ = _serie()
    ordem = []

    async def conferir(eid):
        ordem.append(("conferir", eid))

    async def produzir(trab, eid, **_k):
        ordem.append(("produzir", eid))
        return {"pasta": "p", "duracao": 1.0, "publicar_em": "x"}

    monkeypatch.setattr(trabalhos, "conferir_final", conferir)
    monkeypatch.setattr(producao, "produzir_episodio", produzir)
    asyncio.run(piloto.um_episodio(_args(rascunho=False), [], 1, 1))
    assert ordem == [("conferir", criados[0]["id"]), ("produzir", criados[0]["id"])]


def test_sketch_ignora_a_novelinha_aberta(monkeypatch):
    _serie()

    async def escrever(*_a, **_k):
        return {"titulo": "E se a prova falasse?", "cenas": [
            {"id": 1, "personagens": [],
             "falas": [{"personagem": "Narrador", "texto": "Falou."}]}],
            "_revisao": {}, "novos_personagens": []}

    async def produzir(rot, pasta, pers, **_k):
        return {"duracao": 30.0}

    monkeypatch.setattr(roteirista, "escrever", escrever)
    monkeypatch.setattr(produtor, "produzir", produzir)
    antes = _quantos_episodios()
    asyncio.run(piloto.um_episodio(_args(sketch=True), [], 1, 1))
    assert _quantos_episodios() == antes + 1


# --------------------------------------------- novelinha nova, sem série
def test_sem_serie_abre_novelinha_e_produz_o_primeiro(monkeypatch):
    banco.iniciar()
    chamadas = {}

    async def plano(*_a, **k):
        chamadas.update(k)
        return _plano(k["episodios"])

    async def produzir(trab, eid, *, rascunho=True, longo=False):
        chamadas["eid"] = eid
        return {"pasta": "ep001-x", "duracao": 40.0, "publicar_em": "x"}

    def nao_escreve(*_a, **_k):
        raise AssertionError("novelinha nova não devia ser roteirizada como sketch")

    monkeypatch.setattr(roteirista, "planejar_serie", plano)
    monkeypatch.setattr(producao, "produzir_episodio", produzir)
    monkeypatch.setattr(roteirista, "escrever", nao_escreve)
    asyncio.run(piloto.um_episodio(_args(), [], 1, 1))

    eps = _novelinhas()
    assert [e["serie_numero"] for e in eps] == [1, 2, 3]
    assert chamadas["eid"] == eps[0]["id"]        # produz o 1, não o 3


def test_novelinha_nova_respeita_a_quantidade_pedida(monkeypatch):
    banco.iniciar()
    visto = {}

    async def plano(*_a, **k):
        visto.update(k)
        return _plano(k["episodios"])

    async def produzir(trab, eid, **_k):
        return {"pasta": "p", "duracao": 1.0, "publicar_em": "x"}

    monkeypatch.setattr(roteirista, "planejar_serie", plano)
    monkeypatch.setattr(producao, "produzir_episodio", produzir)
    asyncio.run(piloto.um_episodio(_args(episodios=2), [], 1, 1))
    assert visto["episodios"] == 2
    assert len(_novelinhas()) == 2


def test_pilar_da_rotacao_continua_valendo(monkeypatch):
    banco.iniciar()
    episodios.criar("E se a prova falasse?", "Escola")
    episodios.criar("E se o lanche fosse o chefe?", "Escola")
    with banco.conectar() as con:
        antes = con.execute("SELECT COUNT(*) c FROM episodio").fetchone()["c"]
    visto = {}

    async def plano(*_a, **k):
        visto.update(k)
        return _plano(2)

    async def produzir(trab, eid, **_k):
        return {"pasta": "p", "duracao": 1.0, "publicar_em": "x"}

    monkeypatch.setattr(roteirista, "planejar_serie", plano)
    monkeypatch.setattr(producao, "produzir_episodio", produzir)
    asyncio.run(piloto.um_episodio(_args(episodios=2), [], 1, 1))
    # a mesma rotação do sketch: o pilar sai do total de episódios do banco
    assert visto["pilar"] == piloto.PILARES[antes % len(piloto.PILARES)]


def test_pilar_do_argumento_vence_a_rotacao(monkeypatch):
    banco.iniciar()
    visto = {}

    async def plano(*_a, **k):
        visto.update(k)
        return _plano(2)

    async def produzir(trab, eid, **_k):
        return {"pasta": "p", "duracao": 1.0, "publicar_em": "x"}

    monkeypatch.setattr(roteirista, "planejar_serie", plano)
    monkeypatch.setattr(producao, "produzir_episodio", produzir)
    asyncio.run(piloto.um_episodio(_args(episodios=2, pilar="Sátira"), [], 1, 1))
    assert visto["pilar"] == "Sátira"


def test_radar_alimenta_a_novelinha(monkeypatch):
    banco.iniciar()
    visto = {}

    async def coletar(**_k):
        return {}

    async def temas(*_a, **_k):
        return [{"tema": "E se o sinal caísse?", "pilar": "Brasil",
                 "origem": "vídeo viral"}]

    async def plano(tema, *_a, **k):
        visto.update(k, tema=tema)
        return _plano(2)

    async def produzir(trab, eid, **_k):
        return {"pasta": "p", "duracao": 1.0, "publicar_em": "x"}

    monkeypatch.setattr(piloto.radar, "coletar", coletar)
    monkeypatch.setattr(piloto.radar, "temas_do_radar", temas)
    monkeypatch.setattr(roteirista, "planejar_serie", plano)
    monkeypatch.setattr(producao, "produzir_episodio", produzir)
    asyncio.run(piloto.um_episodio(_args(episodios=2, radar=True), [], 1, 1))
    assert visto["tema"] == "E se o sinal caísse?" and visto["pilar"] == "Brasil"


def test_radar_fora_do_ar_nao_impede_a_novelinha(monkeypatch):
    banco.iniciar()

    async def quebrado(**_k):
        raise RuntimeError("sem rede")

    async def plano(*_a, **k):
        return _plano(k["episodios"])

    async def produzir(trab, eid, **_k):
        return {"pasta": "p", "duracao": 1.0, "publicar_em": "x"}

    monkeypatch.setattr(piloto.radar, "coletar", quebrado)
    monkeypatch.setattr(roteirista, "planejar_serie", plano)
    monkeypatch.setattr(producao, "produzir_episodio", produzir)
    asyncio.run(piloto.um_episodio(_args(episodios=2, radar=True), [], 1, 1))
    assert len(_novelinhas()) == 2


def test_sem_provedor_de_roteiro_falha_sem_virar_sketch(monkeypatch):
    banco.iniciar()

    async def sem_provedor(*_a, **_k):
        raise roteirista.ErroRoteiro("o comando claude não está no PATH")

    def nao_escreve(*_a, **_k):
        raise AssertionError("não devia cair no sketch")

    monkeypatch.setattr(roteirista, "planejar_serie", sem_provedor)
    monkeypatch.setattr(roteirista, "escrever", nao_escreve)
    with pytest.raises(RuntimeError, match="planejar a série"):
        asyncio.run(piloto.um_episodio(_args(), [], 1, 1))
    assert _novelinhas() == []


# ------------------------------------------------------------- as flags
def test_episodios_fora_da_faixa_e_recusado(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["piloto.py", "--episodios", "6"])
    with pytest.raises(SystemExit):
        asyncio.run(piloto.principal())


@pytest.mark.parametrize("extra, esperado", [
    ([], False),
    (["--sketch"], True),
    (["--longo"], True),
    (["--tema", "E se a prova falasse?"], True),
])
def test_flags_que_pedem_sketch(monkeypatch, extra, esperado):
    visto = {}

    async def episodio(args, *_a):
        visto["sketch"] = args.sketch
        return {}

    monkeypatch.setattr(piloto, "elenco", lambda: [{"nome": "Léo"}])
    monkeypatch.setattr(piloto, "um_episodio", episodio)
    monkeypatch.setattr(sys, "argv", ["piloto.py", *extra])
    asyncio.run(piloto.principal())
    assert visto["sketch"] is esperado
