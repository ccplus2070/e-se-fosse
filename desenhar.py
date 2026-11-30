"""Chama o Desenhista pelo terminal (PowerShell).

    python desenhar.py roteiros\\ep01-professor-npc.json --rascunho
    python desenhar.py roteiros\\ep01-professor-npc.json            render final
    python desenhar.py roteiros\\ep01-professor-npc.json --refazer  ignora desenhos prontos

Desenha as folhas do elenco que faltam e 1 imagem por personagem por cena no
ComfyUI (http://127.0.0.1:8188), confere cada uma e redesenha as reprovadas.
O laudo fica em dados/episodios/<roteiro>/desenhos/laudo-desenhista.json.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from app import banco, config
from app.servicos import desenhista


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        raise SystemExit(__doc__)
    arquivo = Path(args[0])
    if not arquivo.exists():
        raise SystemExit(f"Roteiro não encontrado: {arquivo}")
    roteiro = json.loads(arquivo.read_text("utf-8"))
    banco.iniciar()
    with banco.conectar() as con:
        elenco = {p["nome"]: dict(p) for p in con.execute("SELECT * FROM personagem").fetchall()}
    pasta = config.EPISODIOS / arquivo.stem

    def andou(feitos: int, total: int, nome: str) -> None:
        print(f"  [{feitos}/{total}] {nome}")

    laudo = desenhista.desenhar_episodio(roteiro, elenco, pasta, rascunho="--rascunho" in sys.argv,
                                         progresso=andou, refazer="--refazer" in sys.argv)
    print(f"\n{laudo['aprovadas']} de {laudo['total']} aprovadas · Gemini hoje: "
          f"US$ {laudo['gasto_gemini_usd']:.2f}")
    for d in laudo["reprovadas"]:
        print(f"  revisar: {d}")
    print(f"laudo: {pasta / 'desenhos' / 'laudo-desenhista.json'}")


if __name__ == "__main__":
    main()
