"""Banco de imagens: tudo o que o estúdio já desenhou, num lugar só.

Cada item diz se é VETOR (desenho por código, animável) ou IMAGEM (gerada
por IA), de onde veio (código, vetorizado, ComfyUI, Gemini), a licença,
o personagem e o episódio. Serve a tela "Banco de imagens" e o agente.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from .. import banco, config

EXTENSOES = {".png", ".jpg", ".jpeg", ".svg"}


def _url(arq: Path) -> str:
    return "/api/arquivo/" + arq.resolve().relative_to(config.DADOS.resolve()).as_posix()


def _item(arq: Path, categoria: str, **extra: Any) -> dict[str, Any]:
    est = arq.stat()
    return {"id": arq.resolve().relative_to(config.DADOS.resolve()).as_posix(), "nome": arq.stem,
            "url": _url(arq), "tipo": "vetor" if arq.suffix.lower() == ".svg" else "imagem",
            "categoria": categoria, "mb": round(est.st_size / 2**20, 3),
            "alterado": datetime.fromtimestamp(est.st_mtime).astimezone().isoformat(timespec="seconds"),
            "origem": "IA", "licenca": "", "personagem": None, "episodio": None, **extra}


def _personagem_da_pasta() -> dict[str, str]:
    from .produtor import apelido
    try:
        with banco.conectar() as con:
            return {apelido(r["nome"]): r["nome"] for r in con.execute("SELECT nome FROM personagem").fetchall()}
    except Exception:
        return {}


def quadros_das_sequencias(nome: str) -> dict[str, list[Path]]:
    """Agrupa quadros de um mesmo movimento, em ordem numérica."""
    from .produtor import apelido

    grupos: dict[str, list[tuple[int, Path]]] = {}
    for arquivo in (config.PERSONAGENS / apelido(nome)).glob("seq-*.png"):
        m = re.fullmatch(r"seq-([a-z0-9]+(?:-[a-z0-9]+)*)-(\d+)", arquivo.stem)
        if m and arquivo.is_file():
            grupos.setdefault(m[1], []).append((int(m[2]), arquivo))
    return {id_: [arq for _, arq in sorted(quadros)]
            for id_, quadros in sorted(grupos.items()) if len(quadros) > 1}


def sequencias_personagem(nome: str) -> list[dict[str, Any]]:
    return [{"id": id_, "quadros": [_url(arq) for arq in arquivos]}
            for id_, arquivos in quadros_das_sequencias(nome).items()]


def _categoria_personagem(nome: str) -> str:
    if nome.startswith("referencia"):
        return "folha do personagem"
    if nome.startswith("momento-"):
        return "ação de fala"
    if nome.startswith("boca-"):
        return "boca"
    if nome.startswith("seq-") or "-seq-" in nome:
        return "sequência"
    return "pose"


def _laudos() -> dict[str, dict[str, Any]]:
    """destino → item do laudo do Desenhista (origem, modelo, aprovado)."""
    saida: dict[str, dict[str, Any]] = {}
    if not config.EPISODIOS.exists():
        return saida
    for laudo in config.EPISODIOS.glob("*/desenhos/laudo-desenhista.json"):
        try:
            for it in json.loads(laudo.read_text("utf-8")).get("itens", []):
                saida[str(Path(it.get("destino", "")).resolve())] = it
        except (OSError, ValueError):
            continue
    return saida


def listar() -> list[dict[str, Any]]:
    from .comfyui import licenca_do_modelo
    from .vetor import escolha, personagens as vetor_personagens

    itens: list[dict[str, Any]] = []
    nomes = _personagem_da_pasta()

    # ---------------------------------------------------------------- elenco (imagem)
    if config.PERSONAGENS.exists():
        for pasta in sorted(p for p in config.PERSONAGENS.iterdir() if p.is_dir()):
            for arq in sorted(pasta.iterdir()):
                if arq.suffix.lower() in EXTENSOES and not arq.name.startswith("."):
                    itens.append(_item(arq, _categoria_personagem(arq.stem),
                                       personagem=nomes.get(pasta.name, pasta.name)))

    # ---------------------------------------------------------------- desenhos de cena
    laudos = _laudos()
    if config.EPISODIOS.exists():
        for arq in sorted(config.EPISODIOS.glob("*/desenhos/*")):
            if arq.suffix.lower() not in EXTENSOES:
                continue
            it = laudos.get(str(arq.resolve()), {})
            origem = it.get("origem") or {}
            modelo = origem.get("modelo", "")
            ctx = it.get("contexto") or {}
            itens.append(_item(
                arq, "cenário da cena" if arq.stem.endswith("-fundo") else "desenho de cena",
                episodio=arq.parent.parent.name, personagem=ctx.get("personagem"),
                origem={"comfyui": "ComfyUI", "gemini": "Gemini"}.get(origem.get("provedor", ""), "IA"),
                modelo=modelo, licenca=licenca_do_modelo(modelo)["licenca"] if modelo else "",
                aprovado=it.get("aprovada")))
        for arq in sorted(config.EPISODIOS.glob("*/saida/*.png")):
            itens.append(_item(arq, "capa", episodio=arq.parent.parent.name, origem="montagem",
                               licenca="própria"))

    # ---------------------------------------------------------------- cenários
    if config.CENARIOS.exists():
        for arq in sorted(config.CENARIOS.iterdir()):
            if arq.suffix.lower() in EXTENSOES:
                itens.append(_item(arq, "cenário"))

    # ---------------------------------------------------------------- vetores
    tipos = escolha.tipos()
    from .vetor.render import boneco_da_arte
    for nome in escolha.disponiveis():
        s = vetor_personagens.spec(nome) or {}
        # quem tem o boneco da arte original aparece com ele (o simplificado sai de cena)
        origem = ("arte original" if boneco_da_arte(nome) is not None
                  else "vetorizado" if s.get("origem") == "vetorizado" else "código")
        itens.append({"id": f"vetor:{nome}", "nome": nome, "tipo": "vetor",
                      "categoria": "personagem vetorial", "personagem": nome, "episodio": None,
                      "url": f"/api/vetor/svg/{nome}?expressao=feliz",
                      "animacao": f"/api/vetor/personagens/{nome}",
                      "origem": origem,
                      "licenca": "própria", "mb": 0, "alterado": None,
                      "em_uso": tipos.get(nome) == "vetor"})
    # ---------------------------------------------------------------- arte do canal vetorizada (por partes)
    from .vetor import arte
    for p in arte.personagens():
        man = arte.carregar(p["slug"]) or {}
        por_arquivo = {k: e for e, k in man.get("expressoes", {}).items()}
        for svg in arte.cabecas_svg(p["slug"]):
            itens.append(_item(svg, "cabeça vetorial", origem="vetorizado", licenca="própria",
                               personagem=nomes.get(p["slug"], p["slug"]), slug=p["slug"],
                               expressao=por_arquivo.get(svg.stem), peca="cabeca"))
        roupa = arte.pasta_arte(p["slug"]) / "roupa.svg"
        if roupa.exists():
            itens.append(_item(roupa, "roupa (corpo)", origem="vetorizado", licenca="própria",
                               personagem=nomes.get(p["slug"], p["slug"]), slug=p["slug"], peca="roupa"))
        pasta_bracos = arte.pasta_arte(p["slug"]) / "bracos"
        if pasta_bracos.exists():
            for svg in sorted(pasta_bracos.glob("braco_*.svg")):
                itens.append(_item(svg, "braço + manga", origem="vetorizado", licenca="própria",
                                   personagem=nomes.get(p["slug"], p["slug"]), slug=p["slug"], peca="braco"))
        pasta_pernas = arte.pasta_arte(p["slug"]) / "pernas"
        if pasta_pernas.exists():
            for svg in sorted(pasta_pernas.glob("perna_*.svg")):
                itens.append(_item(svg, "perna", origem="vetorizado", licenca="própria",
                                   personagem=nomes.get(p["slug"], p["slug"]), slug=p["slug"], peca="perna"))
    # objetos na mão (biblioteca: desenhados uma vez pela IA e vetorizados) e efeitos animados (código)
    from .vetor import efeitos, objetos as objs
    catalogo = objs.catalogo()
    for id_ in objs.prontos():
        meta = catalogo.get(id_, {})
        itens.append({**_item(objs.pasta() / f"{id_}.svg", "objeto na mão", origem="vetorizado",
                              licenca="própria"),
                      "nome": meta.get("nome") or id_, "peca": "objeto", "objeto": id_,
                      "descricao": meta.get("descricao", "")})
    for nome in efeitos.EFEITOS:
        itens.append({"id": f"efeito:{nome}", "nome": nome, "tipo": "vetor", "categoria": "efeito animado",
                      "personagem": None, "episodio": None, "url": f"/api/vetor/efeito/{nome}",
                      "origem": "código", "licenca": "própria", "mb": 0, "alterado": None})
    return itens


def consultar(tipo: str = "", categoria: str = "", personagem: str = "", episodio: str = "",
              busca: str = "", limite: int = 2000) -> dict[str, Any]:
    todos = listar()
    resumo = {"total": len(todos),
              "vetor": sum(1 for i in todos if i["tipo"] == "vetor"),
              "imagem": sum(1 for i in todos if i["tipo"] == "imagem"),
              "categorias": {}}
    for i in todos:
        resumo["categorias"][i["categoria"]] = resumo["categorias"].get(i["categoria"], 0) + 1
    termo = busca.lower().strip()
    itens = [i for i in todos
             if (not tipo or i["tipo"] == tipo) and (not categoria or i["categoria"] == categoria)
             and (not personagem or (i.get("personagem") or "") == personagem)
             and (not episodio or (i.get("episodio") or "") == episodio)
             and (not termo or termo in f"{i['nome']} {i.get('personagem') or ''} {i.get('episodio') or ''}".lower())]
    return {"resumo": resumo, "itens": itens[:limite]}
