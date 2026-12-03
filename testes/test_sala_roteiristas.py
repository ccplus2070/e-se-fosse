import asyncio

from app.servicos import debate_roteiro as dr
from app.servicos import roteirista, sala_roteiristas as sala

ELENCO = [{"nome": "Léo", "papel": "Protagonista"}, {"nome": "Mel", "papel": "Colega"}]


def _ideias(autor):
    return {"ideias": [
        {"titulo": f"E se o recreio virasse leilão {autor}?", "premissa": "p", "gancho": "g", "virada": "v",
         "final": "f", "elenco": ["Léo", "Pikachu"], "porque_engracado": "x"},
        {"titulo": "a merenda tivesse wi-fi", "premissa": "p2", "gancho": "g2", "virada": "v2", "final": "f2",
         "elenco": ["Mel"]}]}


def test_brainstorm_juri_e_ranking(tmp_path, monkeypatch):
    monkeypatch.setattr(sala.config, "DADOS", tmp_path)
    monkeypatch.setattr(dr, "_tem_chave", lambda p: p in ("gemini", "deepseek"))
    chamadas = []

    async def pedir(prompt, prov=None, modelo=None):
        chamadas.append(prov)
        if "jurado" in prompt:
            ids = [linha.split("]")[0][1:] for linha in prompt.splitlines() if linha.startswith("[")]
            return {"notas": [None] + [{"id": i, "humor": 9 if n == 0 else 5, "gancho": 8, "originalidade": 7, "cabe": 9,
                               "titulo_melhor": "E se a merenda tivesse senha do wi-fi?", "comentario": "boa"}
                              for n, i in enumerate(ids)]}
        return _ideias(prov)
    monkeypatch.setattr(roteirista, "_pedir", pedir)
    s = asyncio.run(sala.rodar("Escola", 3, ELENCO, []))
    assert s["participantes"] == ["DeepSeek", "Gemini"] and not s["ao_vivo"]
    assert len(s["ideias"]) == 3 and s["ideias"][0]["nota"] >= s["ideias"][-1]["nota"]
    todas = [i["titulo"] for i in s["ideias"]]
    assert all(t.startswith("E se ") and t.endswith("?") for t in todas)       # formato garantido
    assert all("Pikachu" not in i["elenco"] for i in s["ideias"])              # só gente do elenco
    assert any(i["titulos_alternativos"] for i in s["ideias"])
    assert all(v["de"] != i["autor"] for i in s["ideias"] for v in i["votos"])  # ninguém vota em si mesmo
    assert sala.ler_atual()["id"] == s["id"] and sala.historico()[0]["id"] == s["id"]


def test_ideia_vira_briefing_do_roteiro(tmp_path, monkeypatch):
    monkeypatch.setattr(sala.config, "EPISODIOS", tmp_path)
    sala.guardar_briefing(5, {"titulo": "E se?", "premissa": "a merenda tem wi-fi", "gancho": "SEM SINAL!",
                              "virada": "a senha é a nota da prova", "final": "o diretor esquece a senha"})
    texto = sala.ler_briefing(5)
    assert "wi-fi" in texto and "SEM SINAL" in texto and "diretor" in texto
    assert sala.ler_briefing(99) == ""


def test_marca_e_dinheiro_saem():
    assert sala._limpar_ideia({"titulo": "E se o Minecraft fosse real?"}, "X", set())["titulo"] != "E se o Minecraft fosse real?"
    assert sala._limpar_ideia({"titulo": "E se você me desse dinheiro no pix?"}, "X", set()) is None


def test_catalogo_compara_conflito_sem_forcar_resultado():
    ideia = {"titulo": "A campainha", "virada": "A campainha troca as vozes"}
    assert sala.comparar_catalogo(ideia, ["Recreio infinito"]) == []
    pares = sala.comparar_catalogo(ideia, ["Recreio infinito", "A campainha troca vozes"])
    assert len(pares) == 1 and "campainha" in pares[0]["termos"]


def test_ia_que_nao_responde_sai_e_a_sala_segue(tmp_path, monkeypatch):
    """O Gemini ficou 11 min pendurado e travou a sala inteira: agora sai por prazo e as outras seguem."""
    monkeypatch.setattr(sala.config, "DADOS", tmp_path)
    monkeypatch.setattr(sala, "TEMPO_IA", 0.05)
    monkeypatch.setattr(dr, "_tem_chave", lambda p: p in ("gemini", "deepseek"))

    async def pedir(prompt, prov=None, modelo=None):
        if prov == "gemini":
            await asyncio.sleep(5)
        if "jurado" in prompt:
            ids = [linha.split("]")[0][1:] for linha in prompt.splitlines() if linha.startswith("[")]
            return {"notas": [None] + [{"id": i, "humor": 7, "gancho": 7, "originalidade": 7, "cabe": 7} for i in ids]}
        return _ideias(prov)
    monkeypatch.setattr(roteirista, "_pedir", pedir)
    s = asyncio.run(sala.rodar("Escola", 2, ELENCO, []))
    assert s["fora"] == ["Gemini"] and not s["ao_vivo"] and s["ideias"]
    assert any("não respondeu" in m["texto"] for m in s["mensagens"])


def test_sala_ao_vivo_sem_tarefa_e_encerrada(tmp_path, monkeypatch):
    monkeypatch.setattr(sala.config, "DADOS", tmp_path)
    presa = {"id": "x", "ao_vivo": True, "mensagens": [], "ideias": []}
    assert sala.encerrar_se_parada(dict(presa), rodando=True)["ao_vivo"] is True
    s = sala.encerrar_se_parada(dict(presa, mensagens=[]), rodando=False)
    assert s["ao_vivo"] is False and "interrompida" in s["mensagens"][-1]["texto"]
    assert sala.ler_atual()["ao_vivo"] is False


def test_vez_marca_quem_responde_e_quando_fecha(tmp_path, monkeypatch):
    """O desenho da sala precisa saber de quem é a vez, até quando, e até quando a sala fecha."""
    monkeypatch.setattr(sala.config, "DADOS", tmp_path)
    monkeypatch.setattr(dr, "_tem_chave", lambda p: p in ("gemini", "deepseek"))
    vistos = []

    async def pedir(prompt, prov=None, modelo=None):
        vistos.append(dict(sala.ler_atual()["vez"]))
        if "jurado" in prompt:
            ids = [linha.split("]")[0][1:] for linha in prompt.splitlines() if linha.startswith("[")]
            return {"notas": [None] + [{"id": i, "humor": 7, "gancho": 7, "originalidade": 7, "cabe": 7} for i in ids]}
        return _ideias(prov)
    monkeypatch.setattr(roteirista, "_pedir", pedir)
    s = asyncio.run(sala.rodar("Escola", 2, ELENCO, []))
    assert [(v["quem"], v["fase"]) for v in vistos] == [
        ("DeepSeek", "ideias"), ("Gemini", "ideias"), ("DeepSeek", "votos"), ("Gemini", "votos")]
    assert s["vez"] is None and s["tempo_ia"] == sala.TEMPO_IA and s["fecha_ate"]


def test_cancelar_tarefa_que_roda():
    from app.servicos import tarefas

    async def cenario():
        async def demorada():
            await asyncio.sleep(30)
        tarefas.rodar("teste-cancelar", "Teste", demorada)
        await asyncio.sleep(0)
        assert await tarefas.cancelar("teste-cancelar") is True
        await asyncio.sleep(0)
        assert tarefas.estado("teste-cancelar")["estado"] == "cancelado"
        assert await tarefas.cancelar("teste-cancelar") is False
    asyncio.run(cenario())
