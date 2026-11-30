"""Testa jeitos diferentes de rodar o Qwen-Image-Edit, para achar o que funciona.

    python testar_qwen.py
"""
from __future__ import annotations

import time
from pathlib import Path

from PIL import Image, ImageDraw

from app import config
from app.servicos import comfyui
from app.servicos.produtor import apelido

ACAO = ("Redraw this exact character, keeping the same face, cap, hair, clothes and "
        "colors. Now he is holding a blue pen up in the air with one hand, looking "
        "amazed at it. Both feet on the ground. Plain white background.")


def fluxo(unet: str, clip: str, vae: str, imagem: str, prompt: str, *,
          no_texto: str, passos: int, cfg: float, sampler: str,
          escalonador: str, denoise: float) -> dict:
    """Monta o fluxo com o nó e os parâmetros pedidos."""
    pos = {"class_type": no_texto, "inputs": {"clip": ["2", 0], "vae": ["3", 0],
                                              "prompt": prompt}}
    neg = {"class_type": no_texto, "inputs": {"clip": ["2", 0], "vae": ["3", 0],
                                              "prompt": comfyui.NEGATIVO}}
    campo = "image1" if "Plus" in no_texto else "image"
    pos["inputs"][campo] = ["4", 0]
    neg["inputs"][campo] = ["4", 0]
    return {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": unet}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": clip, "type": "qwen_image", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
        "4": {"class_type": "LoadImage", "inputs": {"image": imagem, "upload": "image"}},
        "5": pos,
        "6": neg,
        "7": {"class_type": "VAEEncode", "inputs": {"pixels": ["4", 0], "vae": ["3", 0]}},
        "8": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["5", 0], "negative": ["6", 0],
            "latent_image": ["7", 0], "seed": 42, "steps": passos, "cfg": cfg,
            "sampler_name": sampler, "scheduler": escalonador, "denoise": denoise}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0],
                                                     "filename_prefix": "teste-qwen"}},
    }


VARIANTES = [
    ("A · EditPlus cfg2.5", dict(no_texto="TextEncodeQwenImageEditPlus", passos=20,
                                 cfg=2.5, sampler="euler", escalonador="simple",
                                 denoise=1.0)),
    ("B · EditPlus cfg4 30p", dict(no_texto="TextEncodeQwenImageEditPlus", passos=30,
                                   cfg=4.0, sampler="euler", escalonador="simple",
                                   denoise=1.0)),
    ("C · Edit normal", dict(no_texto="TextEncodeQwenImageEdit", passos=20, cfg=2.5,
                             sampler="euler", escalonador="simple", denoise=1.0)),
]


def main() -> None:
    caminho = comfyui.caminho_disponivel()
    if not caminho["ok"] or caminho["modo"] != "qwen-edit":
        print("Qwen não está pronto:", caminho["detalhe"])
        return
    print(caminho["detalhe"], "\n")

    ref_caminho = config.PERSONAGENS / apelido("Léo") / "referencia.png"
    referencia = Image.open(ref_caminho).convert("RGBA")
    nome = comfyui._enviar_imagem(referencia, "teste-ref.png")

    saida = Path("comparacao")
    saida.mkdir(exist_ok=True)
    resultados = [("referência", referencia, 0.0)]

    for rotulo, kw in VARIANTES:
        t0 = time.time()
        try:
            f = fluxo(caminho["modelo"], caminho["clip"], caminho["vae"],
                      nome, ACAO, **kw)
            img = comfyui._rodar(f, espera_max=900)
            seg = time.time() - t0
            img.save(saida / f"qwen-{rotulo.split()[0]}.png")
            resultados.append((rotulo, img, seg))
            print(f"  {rotulo}: {seg:.0f}s")
        except Exception as erro:
            print(f"  {rotulo}: FALHOU — {str(erro)[:140]}")

    h = 320
    folha = Image.new("RGB", (h * len(resultados), h + 26), "white")
    d = ImageDraw.Draw(folha)
    for i, (rot, img, seg) in enumerate(resultados):
        w = int(img.width * h / img.height)
        folha.paste(img.resize((w, h)), (i * h + (h - w) // 2, 26))
        d.text((i * h + 4, 6), f"{rot}" + (f" {seg:.0f}s" if seg else ""), fill="black")
    folha.save(saida / "qwen-variantes.jpg", quality=92)
    print(f"\nfolha: {saida / 'qwen-variantes.jpg'}")


if __name__ == "__main__":
    main()
