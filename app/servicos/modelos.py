"""Modelos de vídeo do canal (spec 2026-12-03-modelos-de-video-design.md).

Cada modelo é um jeito próprio de escrever e desenhar, com o próprio menu no painel. Todos saem no mesmo canal
por enquanto: agenda, conta do YouTube e "Antes de publicar" são do canal. Um modelo "em construção" aparece
no seletor, mas os ganchos dele (ideias, roteiro, produção) recusam com 409 até a parte dele chegar.
"""
from __future__ import annotations

from typing import Any, Callable

from .. import banco
from ..erros import ErroEstudio

PADRAO = "e-se-fosse"
PRONTO = "pronto"
EM_CONSTRUCAO = "em construção"

_SISTEMA_ACERVO_ESF = [["elenco", "Elenco", "pessoas"], ["galeria", "Galeria", "imagem"],
                       ["banco", "Banco de imagens", "arquivo"], ["som", "Som", "musica"]]

MODELOS: dict[str, dict[str, Any]] = {
    "e-se-fosse": {
        "id": "e-se-fosse", "nome": "E se fosse?", "icone": "filme", "estilo": "desenho IA + 2,5D",
        "estado": PRONTO, "nome_videos": "Episódios", "chega_na_parte": None,
        "menu_estudio": [["", "Hoje", "casa"], ["ideias", "Ideias", "lampada"], ["episodios", "Episódios", "filme"],
                         ["melhorias", "Melhorias", "varinha"], ["agenda", "Agenda", "calendario"]],
        "acervo": _SISTEMA_ACERVO_ESF,
        "promessa": "",
    },
    "nanquim": {
        "id": "nanquim", "nome": "Histórias em nanquim", "icone": "lapis", "estilo": "caricatura por código",
        "estado": EM_CONSTRUCAO, "nome_videos": "Histórias", "chega_na_parte": 3,
        "menu_estudio": [["", "Hoje", "casa"], ["ideias", "Ideias de história", "lampada"],
                         ["episodios", "Histórias", "filme"], ["melhorias", "Melhorias", "varinha"],
                         ["agenda", "Agenda", "calendario"]],
        "acervo": [["som", "Som", "musica"]],
        "promessa": "Histórias de comédia em caricatura de traço de pena e cor chapada, desenhadas pelo nosso "
                    "motor em Python: personagens que mudam de pose e expressão no tempo da fala.",
    },
    "criando": {
        "id": "criando", "nome": "O que estamos criando?", "icone": "varinha", "estilo": "montagem peça a peça",
        "estado": EM_CONSTRUCAO, "nome_videos": "Vídeos", "chega_na_parte": 4,
        "menu_estudio": [["", "Hoje", "casa"], ["ideias", "Ideias do que criar", "lampada"],
                         ["episodios", "Vídeos", "filme"], ["melhorias", "Melhorias", "varinha"],
                         ["agenda", "Agenda", "calendario"]],
        "acervo": [["som", "Som", "musica"]],
        "promessa": "Junta peça com peça (fatos verdadeiros) até revelar o que foi criado: \"Incrível… criamos "
                    "uma ÁGUIA!\". Curiosidade, a graça de adivinhar e uma pitada de humor.",
    },
}


def validar(mid: str | None) -> str:
    """None ou vazio = o modelo padrão. Desconhecido: ValueError."""
    mid = (mid or "").strip() or PADRAO
    if mid not in MODELOS:
        raise ValueError(f"Modelo '{mid}' não existe. Use um destes: {', '.join(MODELOS)}.")
    return mid


def ler(mid: str) -> dict[str, Any]:
    return MODELOS[validar(mid)]


def validar_ou_400(mid: str | None) -> str:
    try:
        return validar(mid)
    except ValueError as erro:
        raise ErroEstudio(400, "MODELO_DESCONHECIDO", str(erro), f"Use um destes: {', '.join(MODELOS)}.") from None


def _ganchos_e_se_fosse() -> dict[str, Callable]:
    from . import episodios, producao, sala_roteiristas
    return {"ideias": sala_roteiristas.rodar, "escrever_roteiro": episodios.escrever_roteiro,
            "produzir": producao.produzir_episodio}


def exigir_pronto(mid: str | None) -> str:
    """Recusa (409) trabalho de um modelo em construção; devolve o id válido."""
    m = ler(validar(mid))
    if m["estado"] != PRONTO:
        raise ErroEstudio(409, "MODELO_EM_CONSTRUCAO", f"O modelo '{m['nome']}' ainda está em construção.",
                          f"Ele chega na parte {m['chega_na_parte']} do plano.")
    return m["id"]


def gancho(mid: str, nome: str) -> Callable:
    """A função do modelo para `nome` (ideias | escrever_roteiro | produzir)."""
    m = ler(mid)
    if nome not in ("ideias", "escrever_roteiro", "produzir"):
        raise ValueError(f"Gancho '{nome}' não existe.")
    if m["estado"] != PRONTO:
        def recusa(*_a: Any, **_k: Any) -> Any:
            raise ErroEstudio(409, "MODELO_EM_CONSTRUCAO", f"O modelo '{m['nome']}' ainda está em construção.",
                              f"Ele chega na parte {m['chega_na_parte']} do plano.")
        return recusa
    return _ganchos_e_se_fosse()[nome]


def lista_publica() -> list[dict[str, Any]]:
    """Para o painel: cada modelo com quantos vídeos dele estão na fila de postagem."""
    contagem: dict[str, int] = {}
    try:
        with banco.conectar() as con:
            for r in con.execute("SELECT modelo, COUNT(*) AS n FROM episodio "
                                 "WHERE publicar_em IS NOT NULL AND publicar_em > ? GROUP BY modelo",
                                 (banco.agora()[:16],)).fetchall():
                contagem[r["modelo"]] = r["n"]
    except Exception:   # banco ainda sem a coluna (antes de iniciar): conta zero
        contagem = {}
    return [{**m, "na_fila": contagem.get(mid, 0)} for mid, m in MODELOS.items()]
