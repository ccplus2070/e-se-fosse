"""Geração de imagem local e gratuita, pelo ComfyUI. É o caminho PRINCIPAL.

Usa a sua própria placa de vídeo e não custa nada por imagem, o que importa
quando o canal gera dezenas de desenhos por episódio. O Gemini (pago) só entra
quando este caminho falha (ver imagem_ia._gerar).

Caminhos, escolhidos pelo que estiver instalado:

  flux2-klein  FLUX.2 [klein] 4B (Apache 2.0): gera do zero e edita a partir
               da folha do personagem, mantendo o traço. É o recomendado.
  qwen-edit    Qwen-Image-Edit: fluxo não montado; a versão Q3_K_M é bloqueada.
  sdxl         img2img: não muda a pose; só para comparar_imagem.py.

LICENÇA: no render final só entra checkpoint da lista de uso comercial
(LICENCAS_COMERCIAIS). FLUX.1 [dev], FLUX.2 [dev] e FLUX.2 [klein] 9B são
de licença NÃO comercial e são recusados, mesmo que estejam instalados.
"""
from __future__ import annotations

import io
import json
import time
import uuid
from typing import Any

import httpx
from PIL import Image

from .. import config


class ErroComfy(RuntimeError):
    pass


class ErroLicenca(ErroComfy):
    """Modelo sem licença comercial no render final. NÃO cai no Gemini pago:
    é problema de instalação, e pagar cada imagem esconderia o problema."""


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


# --------------------------------------------------------------------------- #
# Licenças: lista do que PODE (o resto é recusado no render final)
# --------------------------------------------------------------------------- #
# Conferido em 29/11/2026 nas páginas oficiais da Black Forest Labs:
#   https://help.bfl.ai/articles/9272590838-self-serve-dev-license-overview-pricing
#   https://github.com/black-forest-labs/flux2 (tabela de modelos e licenças)
#   https://huggingface.co/black-forest-labs/FLUX.2-klein-4B
#   https://huggingface.co/black-forest-labs/FLUX.1-schnell
# Casa por pedaço do nome do arquivo, sem diferenciar maiúscula, "-", "_" e ".".

LICENCAS_NAO_COMERCIAIS: dict[str, str] = {
    # a ordem importa: "klein 9b" e "dev" são conferidos ANTES da lista boa
    "klein9b": "FLUX Non-Commercial (FLUX.2 [klein] 9B)",
    "kleinbase9b": "FLUX Non-Commercial (FLUX.2 [klein] Base 9B)",
    "flux2dev": "FLUX [dev] Non-Commercial (FLUX.2 [dev])",
    "flux1dev": "FLUX [dev] Non-Commercial (FLUX.1 [dev])",
    "kontext": "FLUX [dev] Non-Commercial (FLUX.1 Kontext [dev])",
    "krea": "FLUX [dev] Non-Commercial (FLUX.1 Krea [dev])",
    "fluxdev": "FLUX [dev] Non-Commercial",
}
LICENCAS_COMERCIAIS: dict[str, str] = {
    "flux2klein4b": "Apache 2.0 · https://huggingface.co/black-forest-labs/FLUX.2-klein-4B",
    "flux2kleinbase4b": "Apache 2.0 · https://huggingface.co/black-forest-labs/FLUX.2-klein-base-4B",
    "flux1schnell": "Apache 2.0 · https://huggingface.co/black-forest-labs/FLUX.1-schnell",
    "qwenimageedit": "Apache 2.0 · https://huggingface.co/Qwen/Qwen-Image-Edit-2509",
}


def _compacto(nome: str) -> str:
    return "".join(c for c in (nome or "").lower() if c.isalnum())


def licenca_do_modelo(modelo: str) -> dict[str, Any]:
    """{"comercial": True/False/None, "licenca": texto}. None = desconhecido."""
    alvo = _compacto(modelo)
    for pedaco, licenca in LICENCAS_NAO_COMERCIAIS.items():
        if pedaco in alvo:
            return {"comercial": False, "licenca": licenca}
    extra = config.carregar()["imagem"].get("modelos_comerciais_extra") or {}
    for pedaco, licenca in {**LICENCAS_COMERCIAIS,
                            **{_compacto(k): v for k, v in extra.items()}}.items():
        if pedaco and pedaco in alvo:
            return {"comercial": True, "licenca": licenca}
    return {"comercial": None, "licenca": "desconhecida"}


def conferir_licenca(modelo: str, final: bool) -> str:
    """No render final, recusa o que não está na lista comercial. Devolve aviso."""
    lic = licenca_do_modelo(modelo)
    if lic["comercial"]:
        return ""
    motivo = (f"tem licença {lic['licenca']}" if lic["comercial"] is False
              else "não está na lista de licenças comerciais conferidas")
    if not final:
        return f"Rascunho com {modelo}, que {motivo}: o render final vai recusar."
    raise ErroLicenca(
        f"O modelo {modelo} {motivo}, e este é o render final de um canal monetizado. "
        "Instale o FLUX.2 [klein] 4B (Apache 2.0): flux-2-klein-4b-fp8.safetensors em "
        "ComfyUI/models/diffusion_models, qwen_3_4b.safetensors em text_encoders e "
        "flux2-vae.safetensors em vae. Se você conferiu outra licença comercial, "
        "acrescente o nome em Ajustes › imagem › modelos_comerciais_extra.")


def _bloqueado(modelo: str) -> bool:
    """Modelo na lista de Ajustes (imagem.modelos_bloqueados).

    Ali entram os que já sabemos que não servem: o Qwen-Image-Edit Q3_K_M
    deforma o personagem e leva 5 min por imagem; e qualquer peso de licença
    não comercial (o canal é monetizado). Casa por pedaço do nome do arquivo.
    """
    lista = config.carregar()["imagem"].get("modelos_bloqueados") or []
    alvo = (modelo or "").lower()
    return any(str(b).lower() in alvo for b in lista if b)


def caminho_disponivel(permitir_sdxl: bool | None = None, final: bool = True) -> dict[str, Any]:
    """Diz qual caminho dá para usar agora, já com a licença conferida.

    permitir_sdxl: o SDXL img2img NÃO muda a pose (só repinta a folha), então
    fica fora da produção. O comparar_imagem.py liga só para comparar.
    final: no render final, só checkpoint de licença comercial.
    """
    cfg = config.carregar()["imagem"]
    if permitir_sdxl is None:
        permitir_sdxl = bool(cfg.get("permitir_sdxl_img2img", False))
    if not no_ar():
        return {"ok": False, "modo": None,
                "detalhe": f"ComfyUI não está rodando em {_url()}. Abra o ComfyUI e tente de novo."}
    try:
        m = _modelos_disponiveis()
    except ErroComfy as erro:
        return {"ok": False, "modo": None, "detalhe": str(erro)}

    # 1) FLUX.2 [klein]: o preferido de Ajustes, senão qualquer klein instalado.
    #    Na comparação do Julio, 11x mais rápido que o Qwen e segurou o
    #    personagem melhor até que o Gemini.
    klein = [x for x in m["unet"] if "klein" in x.lower() and not _bloqueado(x)]
    preferido = cfg.get("comfyui_modelo", "")
    if preferido in klein:
        klein.remove(preferido)
        klein.insert(0, preferido)
    # o comercial vem primeiro: com o 4B e o 9B instalados, o final usa o 4B
    klein.sort(key=lambda x: 0 if licenca_do_modelo(x)["comercial"] else 1)
    nos = set(m["nos"])
    tem_oficial = {"ReferenceLatent", "Flux2Scheduler", "EmptyFlux2LatentImage"} <= nos
    tem_v3 = {"ReferenceLatent", "FluxGuidance"} <= nos
    # "v3" = fluxo testado pelo Julio (KSampler, 20 passos, só com referência);
    # "oficial" = modelo da ComfyUI (4 passos, também gera sem referência).
    fluxo = cfg.get("fluxo_klein", "v3")
    if fluxo == "v3" and not tem_v3 and tem_oficial:
        fluxo = "oficial"
    if klein and (tem_oficial or tem_v3):
        texto = cfg.get("comfyui_texto", "qwen_3_4b.safetensors")
        vae = cfg.get("comfyui_vae", "flux2-vae.safetensors")
        # nome diferente do padrão: aceita o que a v3 achava pelo pedaço do nome
        if texto not in m["clip"]:
            texto = next((x for x in m["clip"] if "qwen_3" in x.lower()), texto)
        if vae not in m["vae"]:
            vae = next((x for x in m["vae"] if "flux2" in x.lower()), vae)
        faltam = [n for n, lista in ((texto, m["clip"]), (vae, m["vae"])) if n not in lista]
        if faltam:
            return {"ok": False, "modo": None,
                    "detalhe": f"FLUX.2 [klein] instalado, mas faltam {', '.join(faltam)} "
                               "(text_encoders / vae). Veja comfyui_texto e comfyui_vae em Ajustes."}
        try:
            aviso = conferir_licenca(klein[0], final)
        except ErroLicenca as erro:
            return {"ok": False, "modo": None, "detalhe": str(erro), "licenca": False}
        return {"ok": True, "modo": "flux2-klein", "modelo": klein[0], "texto": texto,
                "clip": texto, "vae": vae, "aviso": aviso, "fluxo": fluxo,
                "tem_oficial": tem_oficial,
                "detalhe": f"FLUX.2 [klein] pronto ({klein[0]}, "
                           f"{licenca_do_modelo(klein[0])['licenca']})"}
    if klein:
        return {"ok": False, "modo": None,
                "detalhe": "FLUX.2 [klein] instalado, mas este ComfyUI é antigo (faltam os nós "
                           "do FLUX.2). Atualize o ComfyUI para a versão 0.9 ou mais nova."}

    # 2) Qwen-Image-Edit (Apache 2.0). A versão Q3_K_M fica bloqueada em Ajustes.
    qwen = [x for x in (m["gguf"] + m["unet"])
            if "qwen" in x.lower() and "edit" in x.lower() and not _bloqueado(x)]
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

    sdxl = [x for x in m["checkpoints"]
            if x.endswith((".safetensors", ".ckpt")) and not _bloqueado(x)]
    if sdxl and not permitir_sdxl:
        return {"ok": False, "modo": None,
                "detalhe": f"Só há SDXL ({sdxl[0]}), e o img2img dele não muda a pose. "
                           "Fica fora da produção: instale o FLUX.2 [klein] 4B no ComfyUI."}
    if sdxl:
        return {"ok": True, "modo": "sdxl", "modelo": sdxl[0],
                "detalhe": f"SDXL pronto ({sdxl[0]}). Segura menos o personagem "
                           f"entre poses que o Qwen-Image-Edit."}
    return {"ok": False, "modo": None,
            "detalhe": "ComfyUI no ar, mas sem nenhum modelo de imagem instalado. "
                       "Instale o FLUX.2 [klein] 4B." + (f" ({detalhe_qwen})" if detalhe_qwen else "")}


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


def _fluxo_klein(caminho: dict[str, Any], prompt: str, referencia: str | None,
                 largura: int, altura: int, semente: int) -> dict[str, Any]:
    """FLUX.2 [klein] em formato de API, igual ao modelo oficial da ComfyUI
    (image_flux2_klein_image_edit_4b_distilled). Com referência, a folha do
    personagem entra pelo ReferenceLatent: é o que segura o traço."""
    base = "base" in caminho["modelo"].lower()      # Base: mais passos e CFG real
    fluxo: dict[str, Any] = {
        "1": {"class_type": "UNETLoader",
              "inputs": {"unet_name": caminho["modelo"], "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader",
              "inputs": {"clip_name": caminho["texto"], "type": "flux2", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": caminho["vae"]}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "7": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["6", 0]}},
        "11": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "12": {"class_type": "Flux2Scheduler",
               "inputs": {"steps": 24 if base else 4, "width": largura, "height": altura}},
        "13": {"class_type": "EmptyFlux2LatentImage",
               "inputs": {"width": largura, "height": altura, "batch_size": 1}},
        "14": {"class_type": "RandomNoise", "inputs": {"noise_seed": semente}},
        "16": {"class_type": "VAEDecode", "inputs": {"samples": ["15", 0], "vae": ["3", 0]}},
        "17": {"class_type": "SaveImage",
               "inputs": {"images": ["16", 0], "filename_prefix": "esefosse"}},
    }
    positivo, negativo = ["6", 0], ["7", 0]
    if referencia:
        fluxo["4"] = {"class_type": "LoadImage", "inputs": {"image": referencia}}
        fluxo["5"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["4", 0], "vae": ["3", 0]}}
        fluxo["8"] = {"class_type": "ReferenceLatent",
                      "inputs": {"conditioning": ["6", 0], "latent": ["5", 0]}}
        fluxo["9"] = {"class_type": "ReferenceLatent",
                      "inputs": {"conditioning": ["7", 0], "latent": ["5", 0]}}
        positivo, negativo = ["8", 0], ["9", 0]
    fluxo["10"] = {"class_type": "CFGGuider",
                   "inputs": {"model": ["1", 0], "positive": positivo,
                              "negative": negativo, "cfg": 5.0 if base else 1.0}}
    fluxo["15"] = {"class_type": "SamplerCustomAdvanced",
                   "inputs": {"noise": ["14", 0], "guider": ["10", 0], "sampler": ["11", 0],
                              "sigmas": ["12", 0], "latent_image": ["13", 0]}}
    return fluxo


def _do_tamanho(img: Image.Image, largura: int, altura: int) -> Image.Image:
    """A referência entra no tamanho do pedido (o klein trabalha em ~1 MP)."""
    copia = img.convert("RGB")
    copia.thumbnail((largura, altura))
    fundo = Image.new("RGB", (largura, altura), (255, 255, 255))
    fundo.paste(copia, ((largura - copia.width) // 2, (altura - copia.height) // 2))
    return fundo


def gerar(prompt: str, referencia: Image.Image | None = None,
          largura: int = 1024, altura: int = 1024,
          permitir_sdxl: bool | None = None, final: bool = True,
          semente: int | None = None) -> Image.Image:
    """Gera uma imagem no ComfyUI, usando o melhor caminho disponível."""
    from . import pc_noturno
    if pc_noturno.ativo() and not pc_noturno.esperar_pc("desenho avulso"):
        raise ErroComfy("O PC não ligou o ComfyUI a tempo (porteiro). Confira se o PC está ligado.")
    caminho = caminho_disponivel(permitir_sdxl, final=final)
    if not caminho["ok"]:
        if caminho.get("licenca") is False:
            raise ErroLicenca(caminho["detalhe"])
        raise ErroComfy(caminho["detalhe"])
    semente = semente if semente is not None else uuid.uuid4().int % (2 ** 48)

    if caminho["modo"] == "flux2-klein":
        nome = None
        if referencia is not None:
            nome = _enviar_imagem(_do_tamanho(referencia, largura, altura),
                                  f"ref-{uuid.uuid4().hex[:8]}.png")
        # fluxo testado pelo Julio: precisa da folha de referência
        if caminho.get("fluxo") == "v3" and nome:
            return _rodar(_fluxo_flux2(caminho["modelo"], caminho["texto"], caminho["vae"],
                                       nome, prompt, semente=semente), espera_max=600)
        if not caminho.get("tem_oficial", True):
            raise ErroComfy("Sem referência, o FLUX.2 [klein] precisa dos nós novos "
                            "(Flux2Scheduler). Atualize o ComfyUI para a 0.9 ou mais nova.")
        return _rodar(_fluxo_klein(caminho, prompt, nome, largura, altura, semente))

    if referencia is None:
        raise ErroComfy("Este caminho precisa de uma folha de referência do personagem.")

    nome = _enviar_imagem(referencia, f"ref-{uuid.uuid4().hex[:8]}.png")

    if caminho["modo"] == "qwen-edit":
        fluxo = _fluxo_qwen_edit(caminho["modelo"], caminho["clip"],
                                 caminho["vae"], nome, prompt)
        return _rodar(fluxo)

    fluxo = _fluxo_sdxl_img2img(caminho["modelo"], nome, prompt)
    return _rodar(fluxo)
