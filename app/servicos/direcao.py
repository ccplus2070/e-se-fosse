"""A direção vista pelo painel.

O diretor escolhe sozinho o que aparece em cada fala. Aqui ficam duas coisas
que o painel precisa para você revisar ANTES de produzir:

  - o roteiro já escrito (para não gastar outra chamada de IA na produção);
  - as correções feitas à mão em cada fala: outra ação, outro prompt ou
    "não desenhe esta imagem".
"""
from __future__ import annotations

import copy
import json
from typing import Any

from .. import banco, config
from . import diretor
from .produtor import apelido, chave_momento


# --------------------------------------------------------------- roteiro pronto

def ler_roteiro(episodio_id: int) -> dict[str, Any] | None:
    with banco.conectar() as con:
        linha = con.execute(
            "SELECT roteiro FROM episodio_roteiro WHERE episodio_id = ?",
            (episodio_id,)).fetchone()
    if linha is None:
        return None
    try:
        dados = json.loads(linha["roteiro"] or "{}")
    except json.JSONDecodeError:
        return None
    return dados if dados.get("cenas") else None


def gravar_roteiro(episodio_id: int, roteiro: dict[str, Any]) -> None:
    with banco.conectar() as con:
        con.execute(
            "INSERT INTO episodio_roteiro (episodio_id, roteiro, criado_em)"
            " VALUES (?,?,?) ON CONFLICT(episodio_id) DO UPDATE SET"
            " roteiro = excluded.roteiro, criado_em = excluded.criado_em",
            (episodio_id, json.dumps(roteiro, ensure_ascii=False), banco.agora()))


def esquecer_roteiro(episodio_id: int) -> None:
    with banco.conectar() as con:
        con.execute("DELETE FROM episodio_roteiro WHERE episodio_id = ?", (episodio_id,))


# ------------------------------------------------------------------- correções

def ler_ajustes(episodio_id: int) -> dict[tuple[int, int], dict[str, Any]]:
    with banco.conectar() as con:
        linhas = con.execute(
            "SELECT cena, linha, acao, prompt, desligado FROM direcao_fala"
            " WHERE episodio_id = ?", (episodio_id,)).fetchall()
    return {(r["cena"], r["linha"]): {"acao": r["acao"], "prompt": r["prompt"],
                                      "desligado": bool(r["desligado"])}
            for r in linhas}


def gravar_ajustes(episodio_id: int, linhas: list[dict[str, Any]]) -> int:
    """Troca as correções do episódio pelas que vieram do painel."""
    ts = banco.agora()
    with banco.conectar() as con:
        con.execute("DELETE FROM direcao_fala WHERE episodio_id = ?", (episodio_id,))
        for l in linhas:
            acao = str(l.get("acao") or "").strip()
            prompt = str(l.get("prompt") or "").strip()
            desligado = bool(l.get("desligado"))
            if not acao and not prompt and not desligado:
                continue          # igual ao automático: não precisa guardar
            con.execute(
                "INSERT OR REPLACE INTO direcao_fala"
                " (episodio_id, cena, linha, acao, prompt, desligado, alterado_em)"
                " VALUES (?,?,?,?,?,?,?)",
                (episodio_id, int(l.get("cena") or 0), int(l.get("linha") or 0),
                 acao, prompt, int(desligado), ts))
    return len(ler_ajustes(episodio_id))


# --------------------------------------------------------------------- leitura

def _url(nome: str, arquivo) -> str:
    return f"/api/arquivo/personagens/{apelido(nome)}/{arquivo.name}"


def imagem_da_fala(nome: str, cena_id: int, linha: int, episodio_id: int | None = None):
    """O desenho de ação que já existe no disco, se existir."""
    pasta = config.PERSONAGENS / apelido(nome)
    chave = chave_momento(f"{cena_id:02d}-f{linha}", episodio_id)
    alvo = pasta / f"momento-{chave}.png"
    return alvo if alvo.exists() else None


def retrato(episodio_id: int) -> dict[str, Any]:
    """Tudo que a tela de direção mostra: roteiro, ação de cada fala, correções."""
    roteiro = ler_roteiro(episodio_id)
    ajustes = ler_ajustes(episodio_id)
    base = {"episodio": episodio_id, "tem_roteiro": bool(roteiro),
            "titulo": (roteiro or {}).get("titulo", ""), "cenas": [],
            "acoes": diretor.catalogo(), "ajustes": len(ajustes),
            "imagens": 0, "desligadas": 0}
    if not roteiro:
        return base

    # trabalha numa cópia: o painel não altera o roteiro guardado
    copia = copy.deepcopy(roteiro)
    diretor.planejar(copia, ajustes)

    for cena in copia.get("cenas", []):
        cena_id = int(cena.get("id", 0))
        falas = []
        for i, fala in enumerate(cena.get("falas", [])):
            nome = str(fala.get("personagem", ""))
            d = fala.get("_direcao") or {}
            ajuste = ajustes.get((cena_id, i)) or {}
            img = (imagem_da_fala(nome, cena_id, i, episodio_id)
                   if nome.lower() != "narrador" else None)
            if img:
                base["imagens"] += 1
            if fala.get("_sem_momento"):
                base["desligadas"] += 1
            falas.append({
                "linha": i, "personagem": nome,
                "texto": fala.get("texto", ""),
                "narrador": nome.lower() == "narrador",
                "acao": d.get("acao", ""),
                "movimento": d.get("movimento", "fala"),
                "objeto": d.get("objeto", ""),
                "prompt": d.get("prompt", ""),
                "desligado": bool(fala.get("_sem_momento")),
                "imagem": _url(nome, img) if img else None,
                "corrigida": (cena_id, i) in ajustes,
                "ajuste_acao": ajuste.get("acao", ""),
                "ajuste_prompt": ajuste.get("prompt", ""),
            })
        base["cenas"].append({
            "id": cena_id,
            "descricao_visual": cena.get("descricao_visual", ""),
            "cenario": cena.get("cenario", ""),
            "falas": falas,
        })
    return base
