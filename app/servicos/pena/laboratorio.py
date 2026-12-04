"""Laboratório do motor pena: roda uma cena (de exemplo ou colada) até ficha, folha, teste de 10 s ou prévia.

Nunca faz o vídeo final: aqui é para olhar e corrigir. O trabalho entra na mesma fila dos pesados, e a pasta
de cada cena é o sha256 dela, então a mesma cena reaproveita voz e sons já feitos.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from ... import config
from ...erros import ErroEstudio
from ..fila import Trabalho, fila
from . import cena as cena_mod
from . import render

EXEMPLOS = Path(__file__).parent / "exemplos"
ETAPAS = ("ficha", "folha", "teste", "previa")
ARQUIVOS = {"ficha": "ficha.png", "folha": "folha.png", "teste": "teste.mp4", "previa": "previa.mp4"}
_LID = re.compile(r"^[0-9a-f]{12}$")


def ler_exemplo(eid: str) -> dict:
    alvo = EXEMPLOS / f"{eid}.json"
    if not re.fullmatch(r"[a-z0-9_]+", eid or "") or not alvo.exists():
        raise ErroEstudio(404, "EXEMPLO_NAO_EXISTE", f"O exemplo '{eid}' não existe.",
                          "Liste em GET /api/laboratorio/exemplos.")
    return json.loads(alvo.read_text(encoding="utf-8"))


def _segundos(c: dict) -> float:
    """Estimativa a 3 palavras por segundo, mais a entrada e a folga de cada plano."""
    return round(sum(max(1.0, len(p["fala"]["texto"].split()) / 3.0) + cena_mod.ENTRADA_FALA_S + 0.25
                     for p in c.get("planos", [])), 1)


def exemplos() -> list[dict[str, Any]]:
    saida = []
    for arq in sorted(EXEMPLOS.glob("*.json")):
        c = json.loads(arq.read_text(encoding="utf-8"))
        saida.append({"id": arq.stem, "titulo": c.get("titulo", arq.stem), "planos": len(c.get("planos", [])),
                      "segundos_estimados": _segundos(c)})
    return saida


def _id(c: dict) -> str:
    return hashlib.sha256(json.dumps(c, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]


def pasta(lid: str) -> Path:
    if not _LID.match(lid or ""):
        raise ErroEstudio(404, "LABORATORIO_NAO_EXISTE", "Esse resultado do Laboratório não existe.",
                          "Use o lid devolvido por POST /api/laboratorio/render.")
    return config.DADOS / "laboratorio" / lid


def pedir(cena: dict | None, exemplo: str | None, etapa: str) -> Trabalho:
    """Valida e põe na fila. Exatamente um de `cena`/`exemplo`. O mesmo pedido já na fila volta o mesmo trabalho."""
    if (cena is None) == (exemplo is None):
        raise ErroEstudio(400, "CENA_OU_EXEMPLO", "Mande uma cena OU o nome de um exemplo (só um dos dois).",
                          'Ex.: {"exemplo": "comedia_coroa", "etapa": "folha"}.')
    if etapa not in ETAPAS:
        raise ErroEstudio(400, "ETAPA_INVALIDA", f"A etapa '{etapa}' não roda no Laboratório.",
                          f"Use: {', '.join(ETAPAS)}. O vídeo final sai pela produção, não daqui.")
    c = ler_exemplo(exemplo) if exemplo is not None else cena
    try:
        valida = cena_mod.validar(c)
    except cena_mod.ErroCena as erro:
        raise ErroEstudio(400, "CENA_INVALIDA", "A cena tem erros.", "Corrija cada item da lista e mande de novo.",
                          detalhes={"erros": erro.erros}) from erro
    lid = _id(c)
    for t in fila._trabalhos.values():
        if (t.tipo == "laboratorio" and t.estado in ("na_fila", "rodando")
                and t.parametros.get("lid") == lid and t.parametros.get("etapa") == etapa):
            return t
    destino = pasta(lid)
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "cena.json").write_text(json.dumps(c, ensure_ascii=False, indent=1), encoding="utf-8")
    t = fila.novo(f"Laboratório: {valida['titulo']} ({etapa})", etapas=[("laboratorio", "Laboratório")],
                  tipo="laboratorio", parametros={"lid": lid, "etapa": etapa, "exemplo": exemplo})

    async def tarefa(trab: Trabalho) -> dict:
        fila.comecar(trab, "laboratorio", etapa)
        res = await render.rodar(c, destino, etapa,
                                 progresso=lambda f, txt: fila.andar(trab, "laboratorio", f, txt))
        anterior = _ler_resultado(destino)
        arquivos = {**anterior.get("arquivos", {}), **{k: Path(v).name for k, v in res["arquivos"].items()}}
        config.gravar_json(destino / "resultado.json", {"arquivos": arquivos, "avisos": res["avisos"]},
                           ensure_ascii=False, indent=1)
        fila.terminar(trab, "laboratorio", f"{len(res['avisos'])} aviso(s)")
        return {"lid": lid, "arquivos": arquivos, "avisos": res["avisos"]}

    fila.enfileirar(t, tarefa)
    return t


def _ler_resultado(p: Path) -> dict:
    try:
        return json.loads((p / "resultado.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def resultado(lid: str) -> dict[str, Any]:
    p = pasta(lid)
    if not p.exists():
        raise ErroEstudio(404, "LABORATORIO_NAO_EXISTE", "Esse resultado do Laboratório não existe.",
                          "Use o lid devolvido por POST /api/laboratorio/render.")
    r = _ler_resultado(p)
    return {"id": lid, "arquivos": r.get("arquivos", {}), "avisos": r.get("avisos", [])}


def arquivo(lid: str, nome: str) -> Path:
    """Caminho de um arquivo permitido do resultado (só os da lista; nada de caminho de fora)."""
    alvo = pasta(lid) / nome
    if nome not in ARQUIVOS.values() or not alvo.exists():
        raise ErroEstudio(404, "ARQUIVO_NAO_EXISTE", f"O arquivo '{nome}' não existe neste resultado.",
                          f"Arquivos possíveis: {', '.join(ARQUIVOS.values())}.")
    return alvo
