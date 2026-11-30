"""Gera a arte do canal pela IA: folhas, kits dos personagens e cenários.

    python gerar_arte.py folhas             só a folha de referência de cada um
    python gerar_arte.py kit Léo Bolinha    kit completo desses personagens
    python gerar_arte.py cenarios           os cenários
    python gerar_arte.py tudo               tudo (gasta mais)
    --forcar                                refaz o que já existe
"""
from __future__ import annotations

import sys
import time

from app import banco, config
from app.servicos import imagem_ia

PRINCIPAIS = ["Léo", "Bolinha", "Dona Sônia", "Mel", "Tucano", "Seu Jorge"]
CENARIOS = [("sala-de-aula", "dia"), ("corredor-escola", "dia"), ("recreio", "dia"),
            ("rua", "dia"), ("rua", "tarde"), ("casa", "tarde")]


def apelido(nome: str) -> str:
    from app.servicos.produtor import apelido as a
    return a(nome)


def elenco() -> dict[str, dict]:
    banco.iniciar()
    with banco.conectar() as con:
        return {p["nome"]: dict(p) for p in con.execute("SELECT * FROM personagem").fetchall()}


def main() -> None:
    forcar = "--forcar" in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    acao = args[0] if args else "folhas"
    alvos = args[1:]
    todos = elenco()

    if acao in ("folhas", "tudo"):
        nomes = alvos or PRINCIPAIS
        for nome in nomes:
            p = todos.get(nome)
            if not p or not (p.get("prompt_arte") or p.get("descricao")):
                print(f"  pulando {nome}: sem descrição de arte")
                continue
            destino = config.PERSONAGENS / apelido(nome) / "referencia.png"
            inicio = time.time()
            try:
                imagem_ia.folha_referencia(p, destino, forcar)
                print(f"  folha de {nome}: {destino.name} ({round(time.time() - inicio)}s)")
            except imagem_ia.ErroImagem as erro:
                print(f"  folha de {nome} FALHOU: {erro}")

    if acao in ("kit", "tudo"):
        nomes = alvos or PRINCIPAIS
        for nome in nomes:
            p = todos.get(nome)
            if not p:
                print(f"  {nome} não está no elenco")
                continue
            pasta = config.PERSONAGENS / apelido(nome)
            print(f"  kit de {nome}…")
            inicio = time.time()
            try:
                r = imagem_ia.kit_personagem(p, pasta, forcar=forcar)
                print(f"    {len(r['gerados'])}/{r['total']} imagens "
                      f"({round(time.time() - inicio)}s)")
                for e in r["erros"][:3]:
                    print(f"    erro: {e}")
            except imagem_ia.ErroImagem as erro:
                print(f"    FALHOU: {erro}")

    if acao in ("cenarios", "tudo"):
        for tipo, hora in CENARIOS:
            for proporcao, sufixo in (("16:9", "h"), ("9:16", "v")):
                destino = config.CENARIOS / f"{tipo}-{hora}-{sufixo}.png"
                try:
                    imagem_ia.cenario(tipo, hora, destino, proporcao, forcar)
                    print(f"  cenário {destino.name}")
                except imagem_ia.ErroImagem as erro:
                    print(f"  cenário {tipo}-{hora}-{sufixo} FALHOU: {erro}")


if __name__ == "__main__":
    main()
