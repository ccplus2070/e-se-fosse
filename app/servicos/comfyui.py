"""Geração de imagem local e gratuita, pelo ComfyUI.

Usa a sua própria placa de vídeo. É mais lento que o Gemini, mas não custa nada
por imagem, o que importa quando o canal gera dezenas de desenhos por episódio.

Dois caminhos, escolhidos pelo que estiver instalado:

  qwen-edit  Qwen-Image-Edit: recebe a folha do personagem e devolve ele em
             outra pose, mantendo o traço. É o melhor para consistência.
  sdxl       Juggernaut XL com img2img: funciona com o que já está instalado,
             mas segura menos o personagem entre poses.
"""
from __future__ import annotations

import copy
import io
import json
import time
import uuid
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

from .. import config


class ErroComfy(RuntimeError):
    pass


def _url() -> str:
    return config.carregar()["imagem"].get("comfyui_url", "http://127.0.0.1:8188").rstrip("/")


def no_ar() -> bool:
    try:
        return httpx.get(f"{_url()}/system_stats", timeout=5).status_code == 200
    except Exception:
        return False


def _modelos_disponiveis() -> dict[str, list[str]]:
    """Pergunta ao ComfyUI o que ele tem instalado."""
    try:
        r = httpx.get(f"{_url()}/object_info", timeout=20)
        info = r.json()
    except Exception as erro:
        raise ErroComfy(f"ComfyUI não respondeu: {str(erro)[:100]}") from erro

    def opcoes(no: str, campo: str) -> list[str]:
        try:
            v = info[no]["input"]["required"][campo][0]
            return list(v) if isinstance(v, list) else []
        except (KeyError, IndexError, TypeError):
            return []

    return {
        "checkpoints": opcoes("CheckpointLoaderSimple", "ckpt_name"),
        "unet": opcoes("UNETLoader", "unet_name"),
        "gguf": opcoes("UnetLoaderGGUF", "unet_name"),
        "clip": opcoes("CLIPLoader", "clip_name"),
        "vae": opcoes("VAELoader", "vae_name"),
        "nos": sorted(info.keys()),
    }


def caminho_disponivel() -> dict[str, Any]:
    """Diz qual dos dois caminhos dá para usar agora."""
    if not no_ar():
        return {"ok": False, "modo": None,
                "detalhe": f"ComfyUI não está rodando em {_url()}"}
    try:
        m = _modelos_disponiveis()
    except ErroComfy as erro:
        return {"ok": False, "modo": None, "detalhe": str(erro)}

    # FLUX.2 klein primeiro: na comparação ele foi 11x mais rápido que o Qwen
    # e segurou o personagem melhor até que o Gemini. Licença Apache 2.0.
    flux = [x for x in m["unet"] if "flux-2-klein" in x.lower()]
    flux_clip = [x for x in m["clip"] if "qwen_3" in x.lower()]
    flux_vae = [x for x in m["vae"] if "flux2" in x.lower()]
    if flux and flux_clip and flux_vae and "ReferenceLatent" in m["nos"]:
        return {"ok": True, "modo": "flux2", "modelo": flux[0],
                "clip": flux_clip[0], "vae": flux_vae[0],
                "detalhe": f"FLUX.2 klein pronto ({flux[0]}) · grátis, ~55s por imagem"}

    qwen = [x for x in (m["gguf"] + m["unet"]) if "qwen" in x.lower() and "edit" in x.lower()]
    clip = [x for x in m["clip"] if "qwen" in x.lower()]
    vae = [x for x in m["vae"] if "qwen" in x.lower()]
    falta_no = [n for n in ("UnetLoaderGGUF", "TextEncodeQwenImageEdit") if n not in m["nos"]]

    if qwen and clip and vae and not falta_no:
        return {"ok": True, "modo": "qwen-edit", "modelo": qwen[0],
                "clip": clip[0], "vae": vae[0],
                "detalhe": f"Qwen-Image-Edit pronto ({qwen[0]})"}
    if qwen:
        faltando = []
        if not clip:
            faltando.append("codificador de texto do Qwen")
        if not vae:
            faltando.append("VAE do Qwen")
        if falta_no:
            faltando.append("nós: " + ", ".join(falta_no))
        detalhe_qwen = "Qwen achado, mas falta " + "; ".join(faltando)
    else:
        detalhe_qwen = ""

    sdxl = [x for x in m["checkpoints"] if x.endswith((".safetensors", ".ckpt"))]
    if sdxl:
        return {"ok": True, "modo": "sdxl", "modelo": sdxl[0],
                "detalhe": f"SDXL pronto ({sdxl[0]}). Segura menos o personagem "
                           f"entre poses que o Qwen-Image-Edit."}
    return {"ok": False, "modo": None,
            "detalhe": "ComfyUI no ar, mas sem nenhum modelo de imagem instalado."}


# --------------------------------------------------------------------------- #
# Envio e espera
# --------------------------------------------------------------------------- #

def _enviar_imagem(img: Image.Image, nome: str) -> str:
    """Sobe a referência para o ComfyUI e devolve o nome que ele deu."""
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    buf.seek(0)
    try:
        r = httpx.post(f"{_url()}/upload/image",
                       files={"image": (nome, buf, "image/png")},
                       data={"overwrite": "true"}, timeout=60)
    except Exception as erro:
        raise ErroComfy(f"Falhou ao enviar a referência: {str(erro)[:100]}") from erro
    if r.status_code >= 400:
        raise ErroComfy(f"Upload recusado ({r.status_code}).")
    return r.json().get("name", nome)


def _rodar(fluxo: dict[str, Any], espera_max: int = 900) -> Image.Image:
    """Manda o fluxo, espera terminar e devolve a imagem."""
    cliente_id = str(uuid.uuid4())
    try:
        r = httpx.post(f"{_url()}/prompt",
                       json={"prompt": fluxo, "client_id": cliente_id}, timeout=60)
    except Exception as erro:
        raise ErroComfy(f"ComfyUI não aceitou o pedido: {str(erro)[:120]}") from erro
    if r.status_code >= 400:
        raise ErroComfy(f"Fluxo recusado ({r.status_code}): {r.text[:300]}")
    pid = r.json().get("prompt_id")
    if not pid:
        raise ErroComfy("ComfyUI não devolveu o número do pedido.")

    inicio = time.time()
    while time.time() - inicio < espera_max:
        time.sleep(2)
        try:
            h = httpx.get(f"{_url()}/history/{pid}", timeout=20).json()
        except Exception:
            continue
        if pid not in h:
            continue
        saidas = h[pid].get("outputs", {})
        for no in saidas.values():
            for img in no.get("images", []):
                try:
                    bruto = httpx.get(f"{_url()}/view", params={
                        "filename": img["filename"], "subfolder": img.get("subfolder", ""),
                        "type": img.get("type", "output")}, timeout=60).content
                    return Image.open(io.BytesIO(bruto)).convert("RGBA")
                except Exception:
                    continue
        estado = h[pid].get("status", {})
        if estado.get("status_str") == "error":
            raise ErroComfy(f"Erro no fluxo: {json.dumps(estado)[:250]}")
        if estado.get("completed"):
            raise ErroComfy("O fluxo terminou sem devolver imagem.")
    raise ErroComfy(f"Passou de {espera_max}s sem terminar.")


# --------------------------------------------------------------------------- #
# Fluxos
# --------------------------------------------------------------------------- #

NEGATIVO = ("photo, photorealistic, 3d render, shading, gradient, texture, grain, "
            "blurry, extra limbs, deformed, text, watermark, signature, frame, border")


def _fluxo_sdxl_img2img(ckpt: str, referencia: str, prompt: str,
                        forca: float = 0.55, passos: int = 26) -> dict[str, Any]:
    """Parte da folha do personagem e muda só a pose. Força baixa segura o traço."""
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "2": {"class_type": "LoadImage", "inputs": {"image": referencia, "upload": "image"}},
        "3": {"class_type": "VAEEncode", "inputs": {"pixels": ["2", 0], "vae": ["1", 2]}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": NEGATIVO, "clip": ["1", 1]}},
        "6": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["4", 0], "negative": ["5", 0],
            "latent_image": ["3", 0], "seed": 1234, "steps": passos, "cfg": 6.0,
            "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": forca}},
        "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["1", 2]}},
        "8": {"class_type": "SaveImage", "inputs": {"images": ["7", 0],
                                                    "filename_prefix": "esefosse"}},
    }


def _fluxo_flux2(unet: str, clip: str, vae: str, referencia: str, prompt: str,
                 passos: int = 20, guidance: float = 3.0,
                 semente: int = 42) -> dict[str, Any]:
    """FLUX.2 klein: a referência entra pelo ReferenceLatent, que é o jeito
    desta família de manter o personagem enquanto muda a pose."""
    return {
        "1": {"class_type": "UNETLoader", "inputs": {
            "unet_name": unet, "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": clip, "type": "flux2", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
        "4": {"class_type": "LoadImage", "inputs": {"image": referencia, "upload": "image"}},
        "5": {"class_type": "VAEEncode", "inputs": {"pixels": ["4", 0], "vae": ["3", 0]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "7": {"class_type": "ReferenceLatent", "inputs": {
            "conditioning": ["6", 0], "latent": ["5", 0]}},
        "8": {"class_type": "FluxGuidance", "inputs": {
            "conditioning": ["7", 0], "guidance": guidance}},
        "9": {"class_type": "CLIPTextEncode", "inputs": {
            "text": NEGATIVO, "clip": ["2", 0]}},
        "10": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["8", 0], "negative": ["9", 0],
            "latent_image": ["5", 0], "seed": semente, "steps": passos, "cfg": 1.0,
            "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "11": {"class_type": "VAEDecode", "inputs": {"samples": ["10", 0], "vae": ["3", 0]}},
        "12": {"class_type": "SaveImage", "inputs": {
            "images": ["11", 0], "filename_prefix": "esefosse-flux"}},
    }


def _fluxo_qwen_edit(unet: str, clip: str, vae: str, referencia: str,
                     prompt: str, passos: int = 20, cfg: float = 2.5,
                     semente: int = 42) -> dict[str, Any]:
    """Qwen-Image-Edit: recebe a folha do personagem e redesenha a pose.

    A semente é fixa de propósito: o mesmo personagem sai sempre igual.
    """
    return {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": unet}},
        "2": {"class_type": "CLIPLoader", "inputs": {
            "clip_name": clip, "type": "qwen_image", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
        "4": {"class_type": "LoadImage", "inputs": {"image": referencia, "upload": "image"}},
        "5": {"class_type": "TextEncodeQwenImageEdit", "inputs": {
            "clip": ["2", 0], "vae": ["3", 0], "image": ["4", 0], "prompt": prompt}},
        "6": {"class_type": "TextEncodeQwenImageEdit", "inputs": {
            "clip": ["2", 0], "vae": ["3", 0], "image": ["4", 0], "prompt": NEGATIVO}},
        "7": {"class_type": "VAEEncode", "inputs": {"pixels": ["4", 0], "vae": ["3", 0]}},
        "8": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["5", 0], "negative": ["6", 0],
            "latent_image": ["7", 0], "seed": semente, "steps": passos, "cfg": cfg,
            "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {
            "images": ["9", 0], "filename_prefix": "esefosse-qwen"}},
    }


def gerar(prompt: str, referencia: Image.Image | None = None,
          largura: int = 1024, altura: int = 1024) -> Image.Image:
    """Gera uma imagem no ComfyUI, usando o melhor caminho disponível."""
    caminho = caminho_disponivel()
    if not caminho["ok"]:
        raise ErroComfy(caminho["detalhe"])

    if referencia is None:
        raise ErroComfy("Este caminho precisa de uma folha de referência do personagem.")

    nome = _enviar_imagem(referencia, f"ref-{uuid.uuid4().hex[:8]}.png")

    if caminho["modo"] == "flux2":
        fluxo = _fluxo_flux2(caminho["modelo"], caminho["clip"],
                             caminho["vae"], nome, prompt)
        return _rodar(fluxo, espera_max=600)

    if caminho["modo"] == "qwen-edit":
        fluxo = _fluxo_qwen_edit(caminho["modelo"], caminho["clip"],
                                 caminho["vae"], nome, prompt)
        return _rodar(fluxo)

    fluxo = _fluxo_sdxl_img2img(caminho["modelo"], nome, prompt)
    return _rodar(fluxo)
