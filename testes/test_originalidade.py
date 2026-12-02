"""Variação entre episódios: a mesa vê a estrutura dos últimos e a conferência avisa repetição."""
from __future__ import annotations

import json

from app import banco
from app.servicos import debate_roteiro as dr, roteirista


def _gravar(titulo, comentario, degrau):
    banco.iniciar()
    rot = {"titulo": titulo, "comentario": comentario,
           "cenas": [{"id": 1, "cenario": "recreio", "capitulo": f"{degrau} 1",
                      "falas": [{"personagem": "Léo", "texto": "oi"}]}]}
    with banco.conectar() as con:
        con.execute("INSERT INTO episodio (titulo, tema, roteiro, criado_em, alterado_em) VALUES (?, ?, ?, ?, ?)",
                    (titulo, titulo, json.dumps(rot, ensure_ascii=False), "2026-12-01", "2026-12-01"))


def test_impressoes_dos_ultimos_episodios():
    _gravar("E se A?", "Comenta PASTEL", "DIA")
    _gravar("E se B?", "Comenta FILA", "TENTATIVA")
    itens = roteirista.impressoes_recentes(brutas=True)
    assert [x["titulo"] for x in itens] == ["E se B?", "E se A?"]
    assert itens[0]["palavra"] == "FILA" and itens[0]["degrau"] == "TENTATIVA"
    texto = roteirista.impressoes_recentes(excluir="E se B?")
    assert len(texto) == 1 and "degrau: DIA" in texto[0]


def test_conferencia_avisa_formula_repetida():
    for t in ("E se 1?", "E se 2?", "E se 3?"):
        _gravar(t, "Comenta PASTEL", "DIA")
    novo = {"titulo": "E se 4?", "comentario": "Comenta PASTEL",
            "cenas": [{"id": i, "capitulo": f"DIA {i}", "falas": []} for i in (1, 2, 3)]}
    avisos = roteirista.conferir_boas_praticas(novo)
    assert any("PASTEL" in a for a in avisos) and any("varie a escada" in a for a in avisos)


def test_revisor_recebe_recentes_e_da_nota_de_originalidade():
    p = dr.montar_prompt({"titulo": "t"}, "tema", "Escola", [], "REGRAS", "Claude", recentes="- E se A? — degrau: DIA")
    assert "OS ÚLTIMOS EPISÓDIOS" in p and "originalidade" in p
    assert "originalidade" in dr._limpar_parecer({"notas": {}})["notas"]
