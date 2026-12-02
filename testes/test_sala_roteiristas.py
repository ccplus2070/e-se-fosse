import asyncio
import json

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
            return {"notas": [{"id": i, "humor": 9 if n == 0 else 5, "gancho": 8, "originalidade": 7, "cabe": 9,
                               "titulo_melhor": "E se a merenda tivesse senha do wi-fi?", "comentario": "boa"}
                              for n, i in enumerate(ids)]}
        return _ideias(prov)
    monkeypatch.setattr(roteirista, "_pedir", pedir)
    s = asyncio.run(sala.rodar("Escola", 3, ELENCO, []))
    assert s["participantes"] == ["Gemini", "DeepSeek"] and not s["ao_vivo"]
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
