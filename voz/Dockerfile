# Voz com entonação (Chatterbox Multilingual, licença MIT) na placa do PC.
# Usa o PyTorch da imagem do ComfyUI (CUDA 12.8, a RTX 5070 precisa dele): o Chatterbox entra sem
# dependências (--no-deps) para não trocar o PyTorch, e o resto é instalado à parte.
#   docker compose --profile gpu up -d --build voz
FROM e-se-fosse/comfyui
RUN pip install --no-cache-dir --no-deps chatterbox-tts \
 && pip install --no-cache-dir librosa s3tokenizer "transformers==4.46.3" "diffusers==0.29.0" \
    resemble-perth conformer safetensors pyloudnorm omegaconf soundfile spacy-pkuseg pykakasi
WORKDIR /voz
COPY servidor.py .
EXPOSE 8192
CMD ["python", "servidor.py"]
