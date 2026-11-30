"""Vetor ou imagem: como cada personagem é desenhado.

Escolha por personagem (coluna personagem.arte_tipo, editável no painel):
  "imagem"  IA (ComfyUI/Gemini) — como sempre foi;
  "vetor"   esqueleto vetorial animado (só se existir a versão vetorial).
Se o personagem está marcado como vetor mas não tem versão vetorial, ele
cai na imagem (e o laudo diz isso).
"""
from __future__ import annotations

from ... import banco
from . import personagens

TIPOS = ("imagem", "vetor")


def disponiveis() -> list[str]:
    """Quem pode ser desenhado em vetor: tem o vetor simplificado ou o boneco da arte original."""
    from .render import boneco_da_arte
    try:
        with banco.conectar() as con:
            nomes = [l["nome"] for l in con.execute("SELECT nome FROM personagem").fetchall()]
    except Exception:
        nomes = []
    return sorted(set(personagens.disponiveis()) | {n for n in nomes if boneco_da_arte(n) is not None})


def tipos() -> dict[str, str]:
    """{nome: "vetor"|"imagem"} já considerando se a versão vetorial existe."""
    try:
        with banco.conectar() as con:
            linhas = con.execute("SELECT nome, arte_tipo FROM personagem").fetchall()
    except Exception:
        return {}
    vetoriais = set(disponiveis())
    return {l["nome"]: ("vetor" if l["arte_tipo"] == "vetor" and l["nome"] in vetoriais else "imagem")
            for l in linhas}


def eh_vetor(nome: str, cache: dict[str, str] | None = None) -> bool:
    return (cache if cache is not None else tipos()).get(nome) == "vetor"
