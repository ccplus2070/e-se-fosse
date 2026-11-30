"""Elenco e cenários que nascem do enredo.

Quando a história pede alguém ou algum lugar que o estúdio ainda não tem:
- CENÁRIO novo: entra na biblioteca (cenarios.py), é desenhado UMA vez (horizontal e vertical)
  e fica para os próximos episódios. Cenário da biblioteca sem imagem também é desenhado aqui.
- PERSONAGEM novo: depois do kit desenhado (folha + expressões, todas com o mesmo corpo), é
  vetorizado por partes (cabeças, braço + manga, roupa, pernas). Com o boneco completo, passa
  a ser vetor sozinho: anima no traço do canal, sem gastar imagem por cena. Se não der (manga
  colada sem vão, bicho), fica como imagem e o Julio é avisado (marcar a axila no painel).

Nada aqui apaga: só cria o que falta.
"""
from __future__ import annotations

from typing import Any, Callable

from .. import banco
from . import cenarios, eventos, imagem_ia

POSES_KIT_VETOR = ("neutro", "falando", "feliz", "panico", "surpresa")
BOCAS_KIT_VETOR = ("A", "D")


def preparar_cenarios(roteiro: dict[str, Any], episodio_id: int | None = None,
                      desenhar: Callable[..., Any] | None = None,
                      progresso: Callable[[float, str], None] | None = None) -> dict[str, Any]:
    """Registra os cenários novos do roteiro e desenha os que o episódio usa e faltam na biblioteca."""
    desenhar = desenhar or imagem_ia.cenario
    criados = []
    for novo in cenarios.novos_do_roteiro(roteiro):
        if cenarios.registrar(novo, episodio_id):
            criados.append(novo["id"])
            eventos.publicar("cenario.criado", f"Cenário novo na biblioteca: {novo['nome']}.", "bom",
                             episodio_id=episodio_id, dados=novo)
    faltam = cenarios.faltando(roteiro)
    feitos, erros = [], []
    for i, (id_, hora) in enumerate(faltam):
        try:
            for proporcao, sufixo in (("16:9", "h"), ("9:16", "v")):
                destino = cenarios.imagem(id_, hora, sufixo)
                if not destino.exists():
                    desenhar(id_, hora, destino, proporcao)
            feitos.append(f"{id_}-{hora}")
        except Exception as erro:            # ComfyUI fora, teto do Gemini: segue com o reserva
            erros.append(f"{id_}-{hora}: {str(erro)[:80]}")
        if progresso:
            progresso((i + 1) / max(1, len(faltam)), f"{id_} ({hora})")
    return {"novos": criados, "desenhados": feitos, "erros": erros}


def vetorizar_personagem(nome: str) -> dict[str, Any]:
    """Vetoriza o kit do personagem e, com o boneco completo, passa ele para vetor."""
    from .produtor import apelido
    from .vetor import arte, boneco_arte
    slug = apelido(nome)
    try:
        if not (arte.carregar(slug) or {}).get("itens"):
            arte.vetorizar_cabecas(slug)
        if len((arte.carregar_bracos(slug) or {}).get("lados", {})) < 2:
            arte.vetorizar_bracos(slug)
        if arte.carregar_roupa(slug) is None:
            arte.vetorizar_roupa(slug)
    except FileNotFoundError as erro:
        return {"nome": nome, "vetor": False, "motivo": str(erro)}
    except ValueError as erro:
        motivo = str(erro)
        if "axila" in motivo:
            eventos.publicar("personagem.precisa_axila",
                             f"{nome}: a manga encosta no corpo. Marque a axila no painel "
                             "(Banco de imagens › Vetorizar a arte › Marcar axilas).", "aviso",
                             dados={"personagem": nome, "slug": slug})
        return {"nome": nome, "vetor": False, "motivo": motivo}
    boneco_arte._cache.pop(slug, None)
    if boneco_arte.carregar(slug) is None:
        return {"nome": nome, "vetor": False, "motivo": "boneco incompleto (falta cabeça neutra?)"}
    with banco.conectar() as con:
        con.execute("UPDATE personagem SET arte_tipo = 'vetor' WHERE nome = ?", (nome,))
    eventos.publicar("personagem.vetorizado", f"{nome} ganhou o boneco no traço do canal (vetor).", "bom",
                     dados={"personagem": nome, "slug": slug})
    return {"nome": nome, "vetor": True, "motivo": ""}
