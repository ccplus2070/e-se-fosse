"""Compara o desenho pago (Gemini) com o grátis (ComfyUI), lado a lado.

    python comparar_imagem.py            usa o Léo
    python comparar_imagem.py Mel        usa outro personagem
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw

from app import banco, config
from app.servicos import comfyui, imagem_ia
from app.servicos.produtor import apelido

ACOES = [
    ("caneta", "holding a pen up in the air with one hand, looking amazed at it"),
    ("correndo", "running fast to the right, arms back, mouth open"),
    ("apontando", "pointing straight ahead with one arm, eyebrows raised"),
]


def main() -> None:
    nome = " ".join(sys.argv[1:]) or "Léo"
    banco.iniciar()
    with banco.conectar() as con:
        linha = con.execute("SELECT * FROM personagem WHERE nome = ?", (nome,)).fetchone()
    if linha is None:
        print(f"Não achei o personagem {nome}.")
        return
    p = dict(linha)

    pasta = config.PERSONAGENS / apelido(nome)
    ref_caminho = pasta / "referencia.png"
    if not ref_caminho.exists():
        print("Esse personagem ainda não tem folha de referência.")
        return
    referencia = Image.open(ref_caminho).convert("RGBA")

    saida = Path("comparacao")
    saida.mkdir(exist_ok=True)

    caminho = comfyui.caminho_disponivel(permitir_sdxl=True)   # só para comparar
    print(f"ComfyUI: {caminho['detalhe']}\n")

    linhas = [("referência", referencia, 0.0)]
    for chave, acao in ACOES:
        # ---- grátis, na sua placa
        if caminho["ok"]:
            prompt = (f"{imagem_ia.ESTILO} The same character as the input image, "
                      f"keeping the identical face, hair, clothes and colors. "
                      f"Now: {acao}. {imagem_ia.NO_CHAO} {imagem_ia.FUNDO_LIMPO}")
            t0 = time.time()
            try:
                img = comfyui.gerar(prompt, referencia=referencia, permitir_sdxl=True)
                seg = time.time() - t0
                img.save(saida / f"{chave}-comfyui.png")
                linhas.append((f"{chave} · ComfyUI", img, seg))
                print(f"  ComfyUI  {chave}: {seg:.0f}s")
            except comfyui.ErroComfy as erro:
                print(f"  ComfyUI  {chave}: FALHOU — {str(erro)[:120]}")

        # ---- pago, no Gemini
        t0 = time.time()
        alvo = imagem_ia.momento_da_cena(p, saida, f"gemini-{chave}", acao, forcar=True)
        if alvo:
            seg = time.time() - t0
            linhas.append((f"{chave} · Gemini", Image.open(alvo).convert("RGBA"), seg))
            print(f"  Gemini   {chave}: {seg:.0f}s")
        else:
            print(f"  Gemini   {chave}: falhou")

    # ---- folha de comparação
    h = 300
    larg = h * len(linhas)
    folha = Image.new("RGB", (larg, h + 30), "white")
    d = ImageDraw.Draw(folha)
    for i, (rotulo, img, seg) in enumerate(linhas):
        w = int(img.width * h / img.height)
        peca = img.resize((w, h))
        folha.paste(peca, (i * h + (h - w) // 2, 30), peca)
        d.text((i * h + 6, 8), f"{rotulo}" + (f" ({seg:.0f}s)" if seg else ""), fill="black")
    destino = saida / "comparacao.jpg"
    folha.save(destino, quality=92)
    print(f"\nfolha: {destino}")


if __name__ == "__main__":
    main()
