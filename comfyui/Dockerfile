# ComfyUI para o desenho grátis (Qwen-Image-Edit, SDXL ou FLUX.2 klein).
# Os modelos NÃO ficam na imagem: vêm do volume ./comfyui/models.
# Baixe com:  docker compose exec estudio python baixar_qwen.py
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends git libgl1 libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /comfyui

# Trocar a versão: docker compose build --build-arg COMFYUI_REF=v0.3.xx comfyui
ARG COMFYUI_REF=master
RUN git clone https://github.com/comfyanonymous/ComfyUI.git . \
 && git checkout "${COMFYUI_REF}"

# PyTorch com CUDA (a placa vem do host pelo nvidia-container-toolkit ou, no Windows, pelo
# Docker Desktop + WSL2). CUDA 12.8: é o mínimo das placas RTX 50 (Blackwell, sm_120);
# com cu124 a RTX 5070 não roda. Placa mais antiga: --build-arg CUDA=cu124.
ARG CUDA=cu128
RUN pip install --no-cache-dir torch torchvision torchaudio \
      --index-url https://download.pytorch.org/whl/${CUDA} \
 && pip install --no-cache-dir -r requirements.txt

# nó para carregar modelos GGUF (o Qwen quantizado que cabe em 12 GB)
RUN git clone --depth 1 https://github.com/city96/ComfyUI-GGUF custom_nodes/ComfyUI-GGUF \
 && pip install --no-cache-dir -r custom_nodes/ComfyUI-GGUF/requirements.txt

EXPOSE 8188
CMD ["python", "main.py", "--listen", "0.0.0.0", "--port", "8188"]
