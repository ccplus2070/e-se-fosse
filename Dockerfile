# Estúdio E Se Fosse — painel, roteiro, voz, montagem e publicação.
# O desenho grátis (ComfyUI) roda em outro container: veja comfyui/Dockerfile.
FROM python:3.12-slim

# ffmpeg para montar o vídeo, fontes para a legenda
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ffmpeg fonts-dejavu-core fonts-liberation ca-certificates \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# o código inteiro (app/, scripts e roteiros); dados/ e segredos/ vêm de volumes
COPY . .

ENV PYTHONUNBUFFERED=1 \
    ESTUDIO_DENTRO_DOCKER=1 \
    COMFYUI_DIR=/comfyui

# 8810 = painel · 8812 = retorno do login do YouTube (só na primeira vez)
EXPOSE 8810 8812
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8810/api/estado')" || exit 1

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8810"]
