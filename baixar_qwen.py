"""Baixa o Qwen-Image-Edit para o ComfyUI, na versão que cabe em 12 GB de VRAM.

    python baixar_qwen.py --listar     só mostra o que falta e o tamanho
    python baixar_qwen.py              baixa o que falta
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import httpx

# no Docker o ComfyUI fica em /comfyui; no Windows, na pasta do usuário
COMFY = Path(os.environ.get("COMFYUI_DIR") or Path.home() / "ComfyUI")
HF = "https://huggingface.co"

# Q4_0 (11.9 GB) encheria os 12 GB da placa sozinho e sobraria nada para o resto.
# Q3_K_M (9.8 GB) deixa folga, MAS no teste deformou o personagem e levou ~5 min
# por imagem. Por isso o painel bloqueia "q3_k_m" (imagem.modelos_bloqueados) e
# este script só baixa com --mesmo-assim.
ALVOS = [
    ("modelo",
     "QuantStack/Qwen-Image-Edit-2509-GGUF",
     "Qwen-Image-Edit-2509-Q3_K_M.gguf",
     COMFY / "models" / "unet"),
    ("codificador de texto",
     "Comfy-Org/Qwen-Image_ComfyUI",
     "split_files/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors",
     COMFY / "models" / "text_encoders"),
    ("VAE",
     "Comfy-Org/Qwen-Image_ComfyUI",
     "split_files/vae/qwen_image_vae.safetensors",
     COMFY / "models" / "vae"),
]


def tamanho_remoto(repo: str, arquivo: str) -> int:
    try:
        r = httpx.head(f"{HF}/{repo}/resolve/main/{arquivo}",
                       follow_redirects=True, timeout=40)
        return int(r.headers.get("content-length") or 0)
    except Exception:
        return 0


def baixar(repo: str, arquivo: str, destino: Path) -> bool:
    destino.mkdir(parents=True, exist_ok=True)
    alvo = destino / Path(arquivo).name
    esperado = tamanho_remoto(repo, arquivo)

    if alvo.exists() and alvo.stat().st_size > 1_000_000:
        atual = alvo.stat().st_size
        if not esperado or abs(atual - esperado) < 1_000_000:
            print(f"    já está aqui ({atual/1e9:.1f} GB)")
            return True
        print(f"    incompleto ({atual/1e9:.1f} de {esperado/1e9:.1f} GB), baixando de novo")

    url = f"{HF}/{repo}/resolve/main/{arquivo}?download=true"
    temp = alvo.with_suffix(alvo.suffix + ".parcial")
    inicio = time.time()
    baixado = 0
    marca = 0
    try:
        with httpx.stream("GET", url, follow_redirects=True, timeout=180) as r:
            if r.status_code >= 400:
                print(f"    FALHOU: HTTP {r.status_code}")
                return False
            total = int(r.headers.get("content-length") or esperado or 0)
            with open(temp, "wb") as f:
                for bloco in r.iter_bytes(4 * 1024 * 1024):
                    f.write(bloco)
                    baixado += len(bloco)
                    if baixado - marca >= 500 * 1024 * 1024:
                        marca = baixado
                        pct = f"{100 * baixado / total:5.1f}%" if total else "     "
                        mbs = baixado / 1e6 / max(1, time.time() - inicio)
                        print(f"    {pct}  {baixado/1e9:5.1f} GB  {mbs:4.0f} MB/s", flush=True)
    except Exception as erro:
        print(f"    FALHOU: {str(erro)[:120]}")
        return False

    temp.replace(alvo)
    print(f"    pronto ({baixado/1e9:.1f} GB em {(time.time()-inicio)/60:.0f} min)")
    return True


def main() -> None:
    so_listar = "--listar" in sys.argv
    if not so_listar and "--mesmo-assim" not in sys.argv:
        raise SystemExit(
            "O Qwen-Image-Edit Q3_K_M deformou o personagem e levou ~5 min por imagem no "
            "teste, e o painel não usa esse modelo (imagem.modelos_bloqueados).\n"
            "Para baixar mesmo assim (só para testar): python baixar_qwen.py --mesmo-assim")
    print(f"ComfyUI: {COMFY}\n")
    total_falta = 0
    for nome, repo, arquivo, destino in ALVOS:
        alvo = destino / Path(arquivo).name
        tam = tamanho_remoto(repo, arquivo)
        tem = alvo.exists() and alvo.stat().st_size > 1_000_000
        print(f"{nome}: {Path(arquivo).name} ({tam/1e9:.1f} GB)"
              + ("  [já tem]" if tem else ""))
        if not tem:
            total_falta += tam
        if not so_listar:
            baixar(repo, arquivo, destino)
        print()
    if so_listar and total_falta:
        print(f"falta baixar: {total_falta/1e9:.1f} GB")


if __name__ == "__main__":
    main()
