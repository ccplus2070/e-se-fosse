"""Produz episódios a partir dos roteiros em roteiros/.

    python produzir.py                 todos os roteiros
    python produzir.py ep01            só esse
    python produzir.py ep01 --rascunho resolução menor, mais rápido
    python produzir.py ep01 --sem-conferir  pula a conferência das regras (evite)
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

import copy

from app import banco, config
from app.servicos import produtor, roteirista

RAIZ = Path(__file__).parent
ROTEIROS = RAIZ / "roteiros"


def elenco() -> dict[str, dict]:
    banco.iniciar()
    with banco.conectar() as con:
        return {p["nome"]: dict(p) for p in con.execute("SELECT * FROM personagem").fetchall()}


async def principal() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    rascunho = "--rascunho" in sys.argv
    # os modelos antigos (feitos à mão) ficam em roteiros/antigos/: entram por nome
    arquivos = sorted([*ROTEIROS.glob("*.json"), *(ROTEIROS / "antigos").glob("*.json")])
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
        print(f"\n=== {roteiro.get('titulo', arquivo.stem)}")
        # Roteiro escrito à mão também passa pela conferência (marca, pedido de
        # inscrição ou dinheiro, 60% de falas de personagem). Antes, só o que a
        # IA escrevia era conferido. A conferência roda numa cópia: aqui ela só
        # barra, não reescreve o seu arquivo.
        nomes = set(personagens) | {"Narrador"} | {
            str(p.get("nome", "")) for p in roteiro.get("novos_personagens") or []}
        for cena in roteiro.get("cenas", []):
            nomes |= {f.get("personagem", "") for f in cena.get("falas", [])}
        rel = roteirista.conferir(copy.deepcopy(roteiro), nomes)
        if not rel["ok"] and "--sem-conferir" not in sys.argv:
            print(f"  RECUSADO: {'; '.join(rel['erros'])}\n"
                  f"  Corrija {arquivo.name} (ou rode com --sem-conferir, por sua conta).")
            continue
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

    # Este caminho não passa pela produção do painel: se ele mexeu em algum
    # episódio de novelinha, o completo pode ter ficado com o Short antigo.
    # Refaz o que estiver faltando ou velho, antes de encerrar.
    from app.servicos import producao
    try:
        refeitas = await producao.atualizar_completos()
    except Exception as erro:
        print(f"\ncompleto: não deu para conferir ({str(erro)[:120]})")
    else:
        if refeitas:
            print(f"\ncompletos refeitos: {', '.join(refeitas)}")


if __name__ == "__main__":
    asyncio.run(principal())
