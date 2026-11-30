"""Produz episódios a partir dos roteiros em roteiros/.

    python produzir.py                 todos os roteiros
    python produzir.py ep01            só esse
    python produzir.py ep01 --rascunho resolução menor, mais rápido
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

from app import banco, config
from app.servicos import produtor

RAIZ = Path(__file__).parent
ROTEIROS = RAIZ / "roteiros"


def elenco() -> dict[str, dict]:
    banco.iniciar()
    with banco.conectar() as con:
        return {p["nome"]: dict(p) for p in con.execute("SELECT * FROM personagem").fetchall()}


async def principal() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    rascunho = "--rascunho" in sys.argv
    arquivos = sorted(ROTEIROS.glob("*.json"))
    if args:
        arquivos = [a for a in arquivos if any(x in a.stem for x in args)]
    if not arquivos:
        print("Nenhum roteiro encontrado em roteiros/")
        return

    personagens = elenco()
    config.garantir_pastas()
    for arquivo in arquivos:
        roteiro = json.loads(arquivo.read_text("utf-8"))
        pasta = config.EPISODIOS / arquivo.stem
        print(f"\n=== {roteiro['titulo']}")
        inicio = time.time()
        try:
            feito = await produtor.produzir(roteiro, pasta, personagens, rascunho=rascunho)
        except Exception as erro:
            print(f"  FALHOU: {type(erro).__name__}: {erro}")
            continue
        print(f"  {feito['duracao']}s · {feito['falas']} falas · "
              f"{round(time.time() - inicio)}s para produzir")
        for chave in ("short", "longo", "quadro0"):
            if chave in feito:
                print(f"  {chave}: {Path(feito[chave]).name}")
        print(f"  capas: {len(feito.get('capas', []))}")


if __name__ == "__main__":
    asyncio.run(principal())
