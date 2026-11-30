"""Biblioteca de cenários: os de fábrica + os que as histórias criam, para reaproveitar.

Cada cenário tem um id (kebab-case, ex.: "biblioteca-magica"), um nome em português e a
descrição em inglês que o desenhista entende. Os de fábrica ficam em imagem_ia.CENARIOS;
os novos ficam em dados/cenarios/biblioteca.json, com o episódio que pediu. A imagem de cada
cenário (por hora do dia e orientação) fica em dados/cenarios/<id>-<hora>-<h|v>.png e é
desenhada UMA vez: os próximos episódios reaproveitam.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .. import config

ID_OK = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")
MAX_NOVOS = 2                       # por episódio, como os personagens novos
NOMES_FABRICA = {"sala-de-aula": "Sala de aula", "corredor-escola": "Corredor da escola",
                 "recreio": "Recreio", "rua": "Rua", "casa": "Casa", "quarto": "Quarto",
                 "praca": "Praça"}


def _arquivo() -> Path:
    return config.CENARIOS / "biblioteca.json"


def _criados() -> dict[str, dict[str, Any]]:
    try:
        dados = json.loads(_arquivo().read_text("utf-8"))
        return {k: v for k, v in dados.items() if ID_OK.match(k) and isinstance(v, dict) and v.get("descricao")}
    except (OSError, ValueError):
        return {}


def listar() -> dict[str, dict[str, Any]]:
    """{id: {nome, descricao, origem: fabrica|historia, episodio?, criado_em?}}"""
    from .imagem_ia import CENARIOS
    saida = {k: {"nome": NOMES_FABRICA.get(k, k), "descricao": d, "origem": "fabrica"}
             for k, d in CENARIOS.items()}
    for k, v in _criados().items():
        saida.setdefault(k, {**v, "origem": "historia"})
    return saida


def ids() -> list[str]:
    return list(listar())


def descricao(id_: str, padrao: str = "rua") -> str:
    todos = listar()
    return (todos.get(id_) or todos[padrao])["descricao"]


def normalizar_id(texto: str) -> str:
    from .produtor import apelido
    return apelido(texto)[:40].strip("-")


def novos_do_roteiro(roteiro: dict[str, Any]) -> list[dict[str, str]]:
    """Os cenários que a história declarou em "novos_cenarios", limpos (no máximo 2)."""
    saida: list[dict[str, str]] = []
    existentes = set(ids())
    for c in (roteiro.get("novos_cenarios") or [])[:MAX_NOVOS]:
        if not isinstance(c, dict):
            continue
        id_ = normalizar_id(str(c.get("id") or c.get("nome") or ""))
        desc = str(c.get("descricao") or "").strip()[:400]
        if not ID_OK.match(id_ or "") or not desc or id_ in existentes:
            continue
        saida.append({"id": id_, "nome": str(c.get("nome") or id_)[:60], "descricao": desc})
    return saida


def registrar(novo: dict[str, str], episodio_id: int | None = None) -> bool:
    """Guarda um cenário novo na biblioteca. Não sobrescreve um que já existe."""
    from datetime import datetime
    if novo["id"] in listar():
        return False
    criados = _criados()
    criados[novo["id"]] = {"nome": novo.get("nome") or novo["id"], "descricao": novo["descricao"],
                           "episodio": episodio_id,
                           "criado_em": datetime.now().astimezone().isoformat(timespec="minutes")}
    config.CENARIOS.mkdir(parents=True, exist_ok=True)
    _arquivo().write_text(json.dumps(criados, ensure_ascii=False, indent=1), "utf-8")
    return True


def imagem(id_: str, hora: str, sufixo: str) -> Path:
    return config.CENARIOS / f"{id_}-{hora}-{sufixo}.png"


def faltando(roteiro: dict[str, Any]) -> list[tuple[str, str]]:
    """(cenário, hora) que o episódio usa e ainda não têm imagem na biblioteca."""
    usados = sorted({(c.get("cenario") or "rua", c.get("hora") or "dia") for c in roteiro.get("cenas", [])})
    return [(i, h) for i, h in usados if not (imagem(i, h, "h").exists() and imagem(i, h, "v").exists())]
