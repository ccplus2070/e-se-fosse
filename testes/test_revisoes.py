"""Revisão do vídeo: as considerações do Julio viram instruções que os vídeos novos seguem."""
import asyncio

import pytest

from app.servicos import revisoes


def _item(regra, para=("roteirista",), area="roteiro", programacao=False, reforca=None):
    return {"area": area, "regra": regra, "para": list(para), "programacao": programacao, "reforca": reforca}


def test_sem_arquivos_tudo_vazio():
    assert revisoes.regras() == []
    assert revisoes.ler_consideracoes(15) == {"texto": "", "salvo_em": None, "transformado_em": None, "versoes": []}
    assert revisoes.bloco_prompt("roteirista") == ""
    assert revisoes.historico() == []


def test_salvar_consideracoes_guarda_versao_anterior():
    revisoes.salvar_consideracoes(15, "primeira")
    revisoes.salvar_consideracoes(15, "segunda")
    c = revisoes.ler_consideracoes(15)
    assert c["texto"] == "segunda" and c["versoes"][-1]["texto"] == "primeira"


def test_aplicar_cria_regras_e_historico():
    novas = revisoes.aplicar(15, [_item("Fundo nunca branco.", ("desenhista",), "cenario"),
                                  _item("Animar fundo no 2,5D.", (), "animacao", programacao=True)])
    assert [r["estado"] for r in novas] == ["ativa", "programacao"]
    assert revisoes.historico()[0]["tipo"] == "criada"
    assert "Fundo nunca branco." in revisoes.bloco_prompt("desenhista")
    assert "Animar fundo" not in revisoes.bloco_prompt("desenhista")       # programação não vai ao prompt
    assert revisoes.bloco_prompt("roteirista") == ""


def test_transformar_de_novo_refaz_so_as_do_episodio_e_mantem_as_mexidas():
    a, b, c = revisoes.aplicar(15, [_item("A"), _item("B"), _item("C")])
    revisoes.editar(a["id"], "A editada")
    revisoes.mudar_estado(b["id"], "desligada")
    outro = revisoes.aplicar(16, [_item("de outro episódio")])[0]
    revisoes.aplicar(15, [_item("D")])
    textos = {r["regra"]: r["estado"] for r in revisoes.regras()}
    assert textos["A editada"] == "ativa"          # editada à mão: fica
    assert textos["B"] == "desligada"              # desligada: fica
    assert "C" not in textos                       # automática do mesmo episódio: refeita
    assert textos["D"] == "ativa" and textos[outro["regra"]] == "ativa"


def test_reforca_regra_antiga_em_vez_de_duplicar():
    velha = revisoes.aplicar(12, [_item("Ação citada aparece.")])[0]
    revisoes.aplicar(15, [_item("mesma coisa", reforca=velha["id"])])
    rs = revisoes.regras()
    assert len(rs) == 1 and rs[0]["reforcos"] == [15]
    assert any(h["tipo"] == "reforcada" for h in revisoes.historico())


def test_excluir_tira_do_prompt_e_restaurar_volta():
    r = revisoes.aplicar(15, [_item("Regra X")])[0]
    revisoes.mudar_estado(r["id"], "excluida")
    assert revisoes.bloco_prompt("roteirista") == ""
    assert all(x["id"] != r["id"] for x in revisoes.valendo())
    revisoes.mudar_estado(r["id"], "ativa")
    assert "Regra X" in revisoes.bloco_prompt("roteirista")
    tipos = [h["tipo"] for h in revisoes.historico()]
    assert "excluida" in tipos and "ativa" in tipos


def test_limite_de_12_por_agente():
    revisoes.aplicar(1, [_item(f"regra {i}") for i in range(15)])
    assert revisoes.bloco_prompt("roteirista").count("\n- ") == 12
    assert len(revisoes.ids_ativos("roteirista")) == 12


def test_estado_invalido_e_id_inexistente():
    with pytest.raises(ValueError):
        revisoes.mudar_estado("nao-existe", "ativa")
    r = revisoes.aplicar(1, [_item("x")])[0]
    with pytest.raises(ValueError):
        revisoes.mudar_estado(r["id"], "qualquer")


def test_transformar_usa_a_ia_e_grava(monkeypatch):
    from app.servicos import roteirista
    revisoes.salvar_consideracoes(15, "O fundo ficou branco. A voz da professora é monótona.")
    vistos = {}

    async def falso(prompt):
        vistos["prompt"] = prompt
        return {"melhorias": [
            {"area": "cenario", "regra": "Fundo nunca branco.", "para": ["desenhista", "mesa", "xpto"],
             "programacao": False},
            {"area": "voz", "regra": "Voz com entonação.", "para": [], "programacao": True},
            {"area": "zzz", "regra": "", "para": ["roteirista"]},          # vazia: ignorada
        ]}, "grok"
    monkeypatch.setattr(roteirista, "_pedir_autor", falso)
    novas = asyncio.run(revisoes.transformar(15))
    assert "monótona" in vistos["prompt"]
    assert [n["regra"] for n in novas] == ["Fundo nunca branco.", "Voz com entonação."]
    assert novas[0]["para"] == ["desenhista", "mesa"]
    assert revisoes.ler_consideracoes(15)["transformado_em"]


def test_transformar_com_ia_torta_nao_muda_nada(monkeypatch):
    from app.servicos import roteirista
    revisoes.aplicar(15, [_item("antiga")])
    revisoes.salvar_consideracoes(15, "texto")

    async def torta(prompt):
        return {"nada": 1}, "grok"
    monkeypatch.setattr(roteirista, "_pedir_autor", torta)
    with pytest.raises(revisoes.ErroRevisao):
        asyncio.run(revisoes.transformar(15))
    assert [r["regra"] for r in revisoes.regras()] == ["antiga"]


def test_transformar_sem_texto_da_erro():
    with pytest.raises(revisoes.ErroRevisao):
        asyncio.run(revisoes.transformar(15))


def test_cada_agente_le_so_as_suas():
    from app.servicos import debate_roteiro, roteirista, sala_roteiristas
    revisoes.aplicar(15, [_item("REGRA-ROTEIRO", ("roteirista",)), _item("REGRA-MESA", ("mesa",)),
                          _item("REGRA-IDEIAS", ("ideias",)), _item("REGRA-DESENHO", ("desenhista",), "desenho")])
    p_rot = roteirista.montar_prompt("E se o pum falasse?", [])
    assert "REGRA-ROTEIRO" in p_rot and "REGRA-MESA" not in p_rot
    p_mesa = debate_roteiro.montar_prompt({"titulo": "x", "cenas": []}, "t", "Escola", [], "", "Grok")
    assert "REGRA-MESA" in p_mesa and "descumpre" in p_mesa and "REGRA-ROTEIRO" not in p_mesa
    assert "REGRA-IDEIAS" in sala_roteiristas._prompt_brainstorm("Escola", [], [], 3)
    assert "REGRA-IDEIAS" in sala_roteiristas._prompt_juri([], "Grok")
    from app.servicos import desenhista
    assert "REGRA-DESENHO" in desenhista._regras_julio()


def test_sem_regras_os_prompts_nao_mudam():
    from app.servicos import debate_roteiro, sala_roteiristas
    assert "REVISÕES DO JULIO" not in debate_roteiro.montar_prompt({"cenas": []}, "t", "Escola", [], "", "Grok")
    assert "REVISÕES DO JULIO" not in sala_roteiristas._prompt_brainstorm("Escola", [], [], 3)


def test_cena_surpresa_branca_e_reprovada_e_nao_pede_fundo_branco():
    """Ep. 15: o inserto caía na regra do personagem, que MANDA fundo branco."""
    from PIL import Image

    from app.servicos import desenhista, imagem_ia
    larg, alt = imagem_ia.TAMANHOS["9:16"]
    branca = Image.new("RGB", (larg, alt), (255, 255, 255))
    pedido = desenhista.Pedido("inserto", "x", __import__("pathlib").Path("x.png"), proporcao="9:16")
    chaves = {p["chave"] for p in desenhista.conferir(branca, pedido)["problemas"]}
    assert "branco" in chaves and "fundo" not in chaves


# ------------------------------------------------------------------ por modelo (parte 1)
def test_regra_antiga_vale_para_e_se_fosse():
    revisoes._gravar([{"id": "velha1", "episodio_origem": 15, "area": "cenario", "regra": "Fundo cheio.",
                       "para": ["roteirista"], "programacao": False, "estado": "ativa",
                       "editada_a_mao": False, "criada_em": "x", "reforcos": [], "pr": None}])
    assert "Fundo cheio." in revisoes.bloco_prompt("roteirista")
    assert "Fundo cheio." in revisoes.bloco_prompt("roteirista", "e-se-fosse")
    assert revisoes.bloco_prompt("roteirista", "nanquim") == ""
    assert revisoes.ids_ativos("roteirista", "nanquim") == []


def test_aplicar_grava_modelo_do_episodio():
    from app import banco
    from app.servicos import episodios
    banco.iniciar()
    ep, _ = episodios.criar("A galinha do prefeito", modelo="nanquim")
    novas = revisoes.aplicar(ep["id"], [{"area": "roteiro", "regra": "Mais caretas.", "para": ["roteirista"]}])
    assert novas[0]["modelo"] == "nanquim"
    assert "Mais caretas." in revisoes.bloco_prompt("roteirista", "nanquim")
    assert "Mais caretas." not in revisoes.bloco_prompt("roteirista")


def test_valendo_filtra_por_modelo():
    revisoes._gravar([
        {"id": "a", "regra": "A", "estado": "ativa", "para": ["roteirista"]},
        {"id": "b", "regra": "B", "estado": "ativa", "para": ["roteirista"], "modelo": "criando"}])
    assert [r["id"] for r in revisoes.valendo("e-se-fosse")] == ["a"]
    assert [r["id"] for r in revisoes.valendo("criando")] == ["b"]
    assert len(revisoes.valendo()) == 2


def test_melhorias_rota_filtra():
    from fastapi.testclient import TestClient

    from app import banco
    from app.main import app
    banco.iniciar()
    revisoes._gravar([
        {"id": "a", "regra": "A", "estado": "ativa", "para": ["roteirista"]},
        {"id": "b", "regra": "B", "estado": "ativa", "para": ["roteirista"], "modelo": "nanquim"}])
    c = TestClient(app, base_url="http://127.0.0.1:8810")
    assert [r["id"] for r in c.get("/api/melhorias?modelo=nanquim").json()["instrucoes"]] == ["b"]
    assert [r["id"] for r in c.get("/api/melhorias").json()["instrucoes"]] == ["a"]
    assert c.get("/api/melhorias?modelo=xyz").status_code == 400
