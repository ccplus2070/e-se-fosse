# Ouvido: confere as vozes (Whisper) na placa de vídeo do PC.
# Usa a imagem do ComfyUI (PyTorch + CUDA 12.8, já tem transformers): nada novo no Windows.
#   docker compose --profile gpu up -d --build ouvido
FROM e-se-fosse/comfyui
WORKDIR /ouvido
COPY servidor.py .
EXPOSE 8190
CMD ["python", "servidor.py"]
