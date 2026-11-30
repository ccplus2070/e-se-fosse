"""Baixa o FLUX.2 klein 4B (Apache 2.0) para o ComfyUI.

Cabe folgado nos 12 GB: modelo 7,8 GB + codificador de 3,8 GB.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from baixar_qwen import baixar, tamanho_remoto  # reaproveita o download

# no Docker o ComfyUI fica em /comfyui; no Windows, na pasta do usuário
COMFY = Path(os.environ.get("COMFYUI_DIR") or Path.home() / "ComfyUI")

ALVOS = [
    ("modelo FLUX.2 klein 4B",
     "Comfy-Org/Flux-2-Klein-4B",
     "split_files/diffusion_models/flux-2-klein-4b.safetensors",
     COMFY / "models" / "diffusion_models"),
    ("codificador de texto (leve)",
     "Comfy-Org/Flux-2-Klein-4B",
     "split_files/text_encoders/qwen_3_4b_fp4_flux2.safetensors",
     COMFY / "models" / "text_encoders"),
    ("VAE do FLUX.2",
     "Comfy-Org/Flux-2-Klein-4B",
     "split_files/vae/flux2-vae.safetensors",
     COMFY / "models" / "vae"),
]


def main() -> None:
    so_listar = "--listar" in sys.argv
    total = 0
    for nome, repo, arquivo, destino in ALVOS:
        alvo = destino / Path(arquivo).name
        tam = tamanho_remoto(repo, arquivo)
        tem = alvo.exists() and alvo.stat().st_size > 1_000_000
        print(f"{nome}: {Path(arquivo).name} ({tam/1e9:.1f} GB)"
              + ("  [já tem]" if tem else ""))
        if not tem:
            total += tam
        if not so_listar:
            baixar(repo, arquivo, destino)
        print()
    if so_listar and total:
        print(f"falta baixar: {total/1e9:.1f} GB")


if __name__ == "__main__":
    main()
