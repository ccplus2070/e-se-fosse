"""Testa TODAS as opções de desenho na mesma ação e monta uma folha para comparar.

    python testar_todos.py

Gera: comparacao/TODOS.jpg
"""
from __future__ import annotations

import time
from pathlib import Path

from PIL import Image, ImageDraw

from app import banco, config
from app.servicos import comfyui, imagem_ia
from app.servicos.produtor import apelido

# A mesma ação para todos, para a comparação ser justa.
ACAO_PT = ("segurando uma caneta azul erguida no ar com uma das mãos, "
           "olhando espantado para ela")
ACAO_EN = ("Redraw this exact character, keeping the same face, cap, hair, clothes "
           "and colors. Now he is holding a blue pen up in the air with one hand, "
           "looking amazed at it. Both feet on the ground. Plain white background, "
           "flat colors, thick black outline, no shading.")

SAIDA = Path("comparacao")


# --------------------------------------------------------------------------- #
# Fluxos do ComfyUI
# --------------------------------------------------------------------------- #

def fluxo_flux2(unet: str, clip: str, vae: str, imagem: str, prompt: str,
                passos: int = 20, guidance: float = 3.0, semente: int = 42) -> dict:
    """FLUX.2 klein: a referência entra pelo ReferenceLatent, que é o jeito
    desta família de modelos editar mantendo o personagem."""
    return {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": unet, "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": clip, "type": "flux2", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
        "4": {"class_type": "LoadImage", "inputs": {"image": imagem, "upload": "image"}},
        "5": {"class_type": "VAEEncode", "inputs": {"pixels": ["4", 0], "vae": ["3", 0]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "7": {"class_type": "ReferenceLatent", "inputs": {
            "conditioning": ["6", 0], "latent": ["5", 0]}},
        "8": {"class_type": "FluxGuidance", "inputs": {
            "conditioning": ["7", 0], "guidance": guidance}},
        "9": {"class_type": "CLIPTextEncode", "inputs": {
            "text": comfyui.NEGATIVO, "clip": ["2", 0]}},
        "10": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["8", 0], "negative": ["9", 0],
            "latent_image": ["5", 0], "seed": semente, "steps": passos, "cfg": 1.0,
            "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "11": {"class_type": "VAEDecode", "inputs": {"samples": ["10", 0], "vae": ["3", 0]}},
        "12": {"class_type": "SaveImage", "inputs": {
            "images": ["11", 0], "filename_prefix": "teste-flux2"}},
    }


def fluxo_qwen(unet: str, clip: str, vae: str, imagem: str, prompt: str,
               no_texto: str = "TextEncodeQwenImageEditPlus", passos: int = 20,
               cfg: float = 2.5, semente: int = 42) -> dict:
    campo = "image1" if "Plus" in no_texto else "image"
    pos = {"class_type": no_texto, "inputs": {
        "clip": ["2", 0], "vae": ["3", 0], "prompt": prompt, campo: ["4", 0]}}
    neg = {"class_type": no_texto, "inputs": {
        "clip": ["2", 0], "vae": ["3", 0], "prompt": comfyui.NEGATIVO, campo: ["4", 0]}}
    return {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": unet}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": clip, "type": "qwen_image", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
        "4": {"class_type": "LoadImage", "inputs": {"image": imagem, "upload": "image"}},
        "5": pos, "6": neg,
        "7": {"class_type": "VAEEncode", "inputs": {"pixels": ["4", 0], "vae": ["3", 0]}},
        "8": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["5", 0], "negative": ["6", 0],
            "latent_image": ["7", 0], "seed": semente, "steps": passos, "cfg": cfg,
            "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {
            "images": ["9", 0], "filename_prefix": "teste-qwen"}},
    }


def fluxo_sdxl(ckpt: str, imagem: str, prompt: str, forca: float) -> dict:
    f = comfyui._fluxo_sdxl_img2img(ckpt, imagem, prompt, forca=forca)
    return f


# --------------------------------------------------------------------------- #

def modelos() -> dict:
    m = comfyui._modelos_disponiveis()
    achar = lambda lista, *chaves: next(
        (x for x in lista if all(k in x.lower() for k in chaves)), None)
    return {
        "qwen_unet": achar(m["gguf"] + m["unet"], "qwen", "edit"),
        "qwen_clip": achar(m["clip"], "qwen_2.5"),
        "qwen_vae": achar(m["vae"], "qwen"),
        "flux_unet": achar(m["unet"], "flux-2-klein"),
        "flux_clip": achar(m["clip"], "qwen_3_4b"),
        "flux_vae": achar(m["vae"], "flux2"),
        "sdxl": achar(m["checkpoints"], ".safetensors"),
    }


def main() -> None:
    banco.iniciar()
    with banco.conectar() as con:
        leo = dict(con.execute("SELECT * FROM personagem WHERE nome = ?", ("Léo",)).fetchone())

    SAIDA.mkdir(exist_ok=True)
    ref_caminho = config.PERSONAGENS / apelido("Léo") / "referencia.png"
    referencia = Image.open(ref_caminho).convert("RGBA")

    if not comfyui.no_ar():
        print("ComfyUI não está rodando. Suba antes.")
        return
    m = modelos()
    print("modelos achados:")
    for k, v in m.items():
        print(f"  {k:12} {v}")
    print()

    nome_ref = comfyui._enviar_imagem(referencia, "teste-todos.png")
    resultados: list[tuple[str, Image.Image, float, str]] = [
        ("referência", referencia, 0.0, "—")]

    testes = []
    if m["flux_unet"] and m["flux_clip"] and m["flux_vae"]:
        testes.append(("FLUX.2 klein", "grátis",
                       lambda: fluxo_flux2(m["flux_unet"], m["flux_clip"], m["flux_vae"],
                                           nome_ref, ACAO_EN)))
    if m["qwen_unet"] and m["qwen_clip"] and m["qwen_vae"]:
        testes.append(("Qwen EditPlus", "grátis",
                       lambda: fluxo_qwen(m["qwen_unet"], m["qwen_clip"], m["qwen_vae"],
                                          nome_ref, ACAO_EN)))
        testes.append(("Qwen cfg4 30p", "grátis",
                       lambda: fluxo_qwen(m["qwen_unet"], m["qwen_clip"], m["qwen_vae"],
                                          nome_ref, ACAO_EN, passos=30, cfg=4.0)))
    if m["sdxl"]:
        testes.append(("SDXL força 0.75", "grátis",
                       lambda: fluxo_sdxl(m["sdxl"], nome_ref, ACAO_EN, 0.75)))

    for rotulo, custo, montar in testes:
        t0 = time.time()
        try:
            img = comfyui._rodar(montar(), espera_max=1200)
            seg = time.time() - t0
            img.save(SAIDA / f"todos-{rotulo.split()[0].lower()}-{int(t0)}.png")
            resultados.append((rotulo, img, seg, custo))
            print(f"  {rotulo:16} {seg:5.0f}s")
        except Exception as erro:
            print(f"  {rotulo:16} FALHOU — {str(erro)[:120]}")

    # Gemini, para comparar com o pago
    t0 = time.time()
    alvo = imagem_ia.momento_da_cena(leo, SAIDA, "todos-gemini", ACAO_EN, forcar=True)
    if alvo:
        resultados.append(("Gemini (pago)", Image.open(alvo).convert("RGBA"),
                           time.time() - t0, "US$ 0,067"))
        print(f"  {'Gemini':16} {time.time()-t0:5.0f}s")

    # folha
    h = 360
    folha = Image.new("RGB", (h * len(resultados), h + 44), "white")
    d = ImageDraw.Draw(folha)
    for i, (rot, img, seg, custo) in enumerate(resultados):
        w = int(img.width * h / img.height)
        peca = img.resize((w, h))
        folha.paste(peca, (i * h + (h - w) // 2, 44), peca if peca.mode == "RGBA" else None)
        d.text((i * h + 6, 8), rot, fill="black")
        d.text((i * h + 6, 26), (f"{seg:.0f}s · {custo}" if seg else custo), fill="#666666")
    destino = SAIDA / "TODOS.jpg"
    folha.save(destino, quality=92)
    print(f"\nfolha: {destino.resolve()}")


if __name__ == "__main__":
    main()
