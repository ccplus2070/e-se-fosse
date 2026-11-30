"""Gera as sequências de movimento do elenco.

    python gerar_movimento.py                   sequências principais, todo o elenco
    python gerar_movimento.py Léo Bolinha       só esses
    python gerar_movimento.py --todas           todas as sequências
    python gerar_movimento.py --forcar          refaz o que já existe
"""
from __future__ import annotations

import sys
import time

from app import banco, config
from app.servicos import imagem_ia
from app.servicos.produtor import apelido

PRINCIPAIS = ["andar", "erguer-braco", "levar-susto"]
TODAS = list(imagem_ia.SEQUENCIAS)


def main() -> None:
    forcar = "--forcar" in sys.argv
    sequencias = TODAS if "--todas" in sys.argv else PRINCIPAIS
    alvos = [a for a in sys.argv[1:] if not a.startswith("--")]

    banco.iniciar()
    with banco.conectar() as con:
        elenco = [dict(p) for p in con.execute("SELECT * FROM personagem").fetchall()]
    if alvos:
        elenco = [p for p in elenco if p["nome"] in alvos]

    for p in elenco:
        if not (p.get("prompt_arte") or "").strip():
            continue
        pasta = config.PERSONAGENS / apelido(p["nome"])
        print(f"\n{p['nome']}")
        for seq in sequencias:
            inicio = time.time()
            try:
                r = imagem_ia.sequencia_personagem(p, pasta, seq, forcar)
                feitos = len(r["gerados"])
                print(f"  {seq}: {feitos} quadros "
                      f"({round(time.time() - inicio)}s)"
                      + (" — já existia" if feitos == 0 else ""))
                for e in r["erros"][:2]:
                    print(f"    erro: {e}")
            except imagem_ia.ErroImagem as erro:
                print(f"  {seq}: FALHOU — {str(erro)[:90]}")


if __name__ == "__main__":
    main()
