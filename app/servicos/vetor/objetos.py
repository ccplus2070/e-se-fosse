"""Biblioteca de objetos (props): banana, livro, celular, varinha… no traço do canal.

O roteiro diz o objeto de cada fala ("objeto": "banana"). Objeto que a biblioteca ainda não
tem é declarado em "novos_objetos" (com a descrição em inglês); a IA desenha UMA vez, o estúdio
vetoriza (mesmo vtracer das peças) e guarda em dados/vetores/objetos/<id>.svg + objetos.json.
O boneco segura o objeto na mão direita (da tela), que gira junto com o braço.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import numpy as np
from PIL import Image

from ... import config

ID_OK = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")
MAX_NOVOS = 3
# maior lado do objeto, em proporção da altura do personagem
TAMANHOS = {"pequeno": 0.17, "medio": 0.27, "grande": 0.48}   # no celular, menor que isso some


def pasta() -> Path:
    return config.DADOS / "vetores" / "objetos"


def _catalogo_arq() -> Path:
    return pasta() / "objetos.json"


def catalogo() -> dict[str, dict[str, Any]]:
    try:
        dados = json.loads(_catalogo_arq().read_text("utf-8"))
        return {k: v for k, v in dados.items() if ID_OK.match(k) and isinstance(v, dict)}
    except (OSError, ValueError):
        return {}


def _gravar(cat: dict[str, Any]) -> None:
    pasta().mkdir(parents=True, exist_ok=True)
    _catalogo_arq().write_text(json.dumps(cat, ensure_ascii=False, indent=1), "utf-8")


def normalizar_id(texto: str) -> str:
    from ..produtor import apelido
    return apelido(texto)[:40].strip("-")


def prontos() -> list[str]:
    """Objetos com desenho vetorizado (podem ir para a cena)."""
    return sorted(k for k, v in catalogo().items() if (pasta() / f"{k}.svg").exists() and v.get("w"))


def novos_do_roteiro(roteiro: dict[str, Any]) -> list[dict[str, str]]:
    saida, existentes = [], set(catalogo())
    for o in (roteiro.get("novos_objetos") or [])[:MAX_NOVOS]:
        if not isinstance(o, dict):
            continue
        id_ = normalizar_id(str(o.get("id") or o.get("nome") or ""))
        desc = str(o.get("descricao") or "").strip()[:300]
        if not ID_OK.match(id_ or "") or not desc or id_ in existentes:
            continue
        tam = o.get("tamanho") if o.get("tamanho") in TAMANHOS else "medio"
        saida.append({"id": id_, "nome": str(o.get("nome") or id_)[:60], "descricao": desc, "tamanho": tam})
    return saida


def registrar(novo: dict[str, str], episodio_id: int | None = None) -> bool:
    cat = catalogo()
    if novo["id"] in cat:
        return False
    cat[novo["id"]] = {"nome": novo.get("nome") or novo["id"], "descricao": novo["descricao"],
                       "tamanho": novo.get("tamanho", "medio"), "episodio": episodio_id,
                       "criado_em": datetime.now().astimezone().isoformat(timespec="minutes")}
    _gravar(cat)
    return True


def usados(roteiro: dict[str, Any]) -> list[str]:
    return sorted({normalizar_id(str(item["objeto"])) for c in roteiro.get("cenas", [])
                   for campo in ("falas", "acoes", "objetos_cena") for item in (c.get(campo) or [])
                   if isinstance(item, dict) and item.get("objeto")})


def faltando(roteiro: dict[str, Any]) -> list[str]:
    """Objetos do episódio que estão no catálogo mas ainda sem desenho."""
    cat, feitos = catalogo(), set(prontos())
    return [o for o in usados(roteiro) if o in cat and o not in feitos]


def criar(id_: str, gerar: Callable[[str], Image.Image] | None = None) -> dict[str, Any]:
    """Desenha (IA) e vetoriza o objeto do catálogo. `gerar(prompt) -> imagem RGBA sem fundo`."""
    from .. import imagem_ia
    from . import arte
    cat = catalogo()
    if id_ not in cat:
        raise KeyError(f"objeto '{id_}' não está no catálogo")
    prompt = (f"{imagem_ia.ESTILO_OBJETO} The object: {cat[id_]['descricao']}. "
              f"{imagem_ia.FUNDO_OBJETO}")
    if gerar is None:
        def gerar(p: str) -> Image.Image:
            return imagem_ia.tirar_fundo(imagem_ia._gerar([p], detalhe=f"objeto {id_}"))
    img = gerar(prompt).convert("RGBA")
    im = np.array(img)
    mascara = im[..., 3] > 40
    if mascara.sum() < 200:
        raise ValueError(f"objeto '{id_}': o desenho saiu vazio")
    v = arte.vetorizar(im, mascara)
    pasta().mkdir(parents=True, exist_ok=True)
    (pasta() / f"{id_}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {v["w"]} {v["h"]}">{v["svg"]}</svg>', "utf-8")
    cat[id_].update({"w": int(v["w"]), "h": int(v["h"]), "caminhos": v["caminhos"], "origem": "vetorizado"})
    _gravar(cat)
    return cat[id_]


_cache: dict[str, dict[str, Any] | None] = {}


def carregar(id_: str | None) -> dict[str, Any] | None:
    """O objeto pronto para desenhar na mão (svg interno, w, h, tamanho), ou None."""
    if not id_:
        return None
    id_ = normalizar_id(id_)
    arq = pasta() / f"{id_}.svg"
    chave = f"{arq}|{arq.stat().st_mtime_ns if arq.exists() else 0}"
    if chave in _cache:
        return _cache[chave]
    meta = catalogo().get(id_)
    obj = None
    if meta and meta.get("w") and arq.exists():
        miolo = re.sub(r"^<svg[^>]*>|</svg>\s*$", "", arq.read_text("utf-8").strip())
        obj = {"id": id_, "svg": miolo, "w": meta["w"], "h": meta["h"],
               "tamanho": TAMANHOS.get(meta.get("tamanho", "medio"), TAMANHOS["medio"])}
    _cache[chave] = obj
    return obj


def imagem(id_: str) -> Image.Image | None:
    """O mesmo objeto da biblioteca como camada independente na montagem."""
    from io import BytesIO

    import resvg_py

    objeto = carregar(id_)
    if objeto is None:
        return None
    w, h = objeto["w"], objeto["h"]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
           f'width="{w}" height="{h}">{objeto["svg"]}</svg>')
    return Image.open(BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg, height=480)))).convert("RGBA")
