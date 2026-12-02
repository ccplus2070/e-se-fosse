# Motor 2,5D: renderiza os vídeos no estilo "câmera 3D" no Docker do PC (nada é instalado no Windows).
#   docker compose --profile gpu up -d --build motor25d
# A imagem do Playwright já traz o Chromium; aqui entram o ffmpeg, a fonte e o three.js.
FROM mcr.microsoft.com/playwright:v1.49.1-noble
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /motor
COPY package.json .
RUN PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm install --no-audit --no-fund
COPY servidor.mjs .
COPY web ./web
ENV PASTA_TRABALHOS=/trabalhos
EXPOSE 8191
CMD ["node", "servidor.mjs"]
