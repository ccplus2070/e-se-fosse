"""Diálogo curto (1–4 palavras) e escalada em dias, do modelo de Short."""
import json
from pathlib import Path

from app.servicos import roteirista

RAIZ = Path(__file__).resolve().parents[1]


def _roteiro(cenas: int = 3) -> dict:
    return {
        "titulo": "E se o lanche virasse chefe?",
        "titulo_feed": "O lanche virou chefe da escola",
        "pergunta": "Você obedeceria?",
        "comentario": "Comenta LANCHE",
        "gancho": "Próximo: e se a prova falasse?",
        "cenas": [{"id": i + 1, "cenario": "sala-de-aula",
                   "personagens": [{"nome": "Léo", "emocao": "feliz"}],
                   "falas": [{"personagem": "Léo", "texto": "Oi"}]} for i in range(cenas)],
    }


def test_fala_de_personagem_longa_vira_aviso():
    r = _roteiro()
    r["cenas"][0]["falas"][0]["texto"] = "eu acho sinceramente que isso aqui não vai dar certo de jeito nenhum hoje"
    avisos = roteirista.conferir_boas_praticas(r)
    assert any("acima de 10" in a for a in avisos), avisos


def test_fala_curta_nao_gera_aviso_de_dialogo():
    r = _roteiro()
    avisos = roteirista.conferir_boas_praticas(r)
    assert not any("acima de 10" in a for a in avisos), avisos


def test_narrador_pode_falar_mais_que_o_personagem():
    r = _roteiro()
    r["cenas"][0]["personagens"].append({"nome": "Narrador", "emocao": "feliz"})
    r["cenas"][0]["falas"].append(
        {"personagem": "Narrador", "texto": "E se o lanche da escola virasse o novo chefe da turma"})
    avisos = roteirista.conferir_boas_praticas(r)
    assert not any("acima de 10" in a for a in avisos), avisos


def test_sem_dias_em_tres_cenas_vira_aviso():
    avisos = roteirista.conferir_boas_praticas(_roteiro(3))
    assert any("degraus de escalada" in a for a in avisos), avisos


def test_com_dias_marcados_nao_avisa():
    r = _roteiro(3)
    for i, cena in enumerate(r["cenas"]):
        cena["capitulo"] = f"DIA {i + 1}"
    assert not any("escalada em dias" in a for a in roteirista.conferir_boas_praticas(r))


def test_duas_cenas_nao_exigem_dias():
    assert not any("escalada em dias" in a
                   for a in roteirista.conferir_boas_praticas(_roteiro(2)))


def test_narrador_e_cortado_em_doze_palavras():
    roteiro = json.loads((RAIZ / "roteiros" / "antigos" / "ep02-prova-fase.json").read_text(encoding="utf-8"))
    nomes = {"Narrador"} | {p["nome"] for c in roteiro["cenas"] for p in c.get("personagens", [])}
    cena = roteiro["cenas"][0]
    cena.setdefault("personagens", []).append({"nome": "Narrador", "emocao": "feliz"})
    cena["falas"].insert(0, {"personagem": "Narrador",
                             "texto": " ".join(["palavra"] * 18)})
    roteirista.conferir(roteiro, nomes)
    texto = cena["falas"][0]["texto"]
    assert len(texto.split()) == roteirista.MAX_PALAVRAS_NARRADOR
    assert texto.endswith("…")


def test_prompt_pede_dialogo_de_verdade_e_dias():
    prompt = roteirista.montar_prompt("um tema", [{"nome": "Léo", "papel": "menino"}])
    assert "1 a 4 palavras" not in prompt
    assert "RESPONDE à fala anterior" in prompt and "TIRADAS" in prompt and "HISTÓRIA PRIMEIRO" in prompt
    assert "DIA 1" in prompt


def test_frases_soltas_viram_aviso():
    r = _roteiro()
    r["cenas"][0]["falas"] = [{"personagem": "Léo", "texto": "Já escureceu!"}, {"personagem": "Mel", "texto": "Achei!"},
                              {"personagem": "Léo", "texto": "Cheiro de pastel!"}, {"personagem": "Mel", "texto": "No meu tempo…"}]
    avisos = roteirista.conferir_boas_praticas(r)
    assert any("frase solta" in a for a in avisos), avisos
