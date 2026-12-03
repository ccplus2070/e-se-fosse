#!/usr/bin/env bash
# Atualiza o estúdio do servidor pelo GitHub: se o main andou, puxa e reconstrói.
#
#   bash deploy/atualizar-servidor.sh            o cron roda assim (a cada 5 min)
#   bash deploy/atualizar-servidor.sh --agora    não espera o trabalho pesado acabar
#
# Seguro para rodar a toda hora:
# - sem mudança no GitHub, não faz nada (nem toca no Docker);
# - com produção ou desenho rodando (dados/.trabalho-pesado.lock), espera o
#   próximo tique: reiniciar no meio mataria o vídeo;
# - só avança em linha reta (--ff-only): mudança feita à mão no servidor
#   bloqueia a atualização e fica no registro, nunca é apagada;
# - .env, docker-compose.override.yml, dados/ e segredos/ ficam fora do Git.
set -euo pipefail

PASTA="$(cd "$(dirname "$0")/.." && pwd)"
SERVICO="${ESTUDIO_SERVICO:-estudio}"
RAMO="${ESTUDIO_RAMO:-main}"
cd "$PASTA"

FALHOU=.git/atualizar-falhou      # commit cujo build quebrou: não tenta de novo a cada tique

quando() { date '+%Y-%m-%d %H:%M:%S'; }

git fetch -q origin "$RAMO"
atual="$(git rev-parse HEAD)"
novo="$(git rev-parse "origin/$RAMO")"
if [ "$atual" = "$novo" ]; then
    exit 0
fi

if [ "${1:-}" != "--agora" ] && [ "$(cat "$FALHOU" 2>/dev/null)" = "$novo" ]; then
    exit 0      # já falhou neste commit; o próximo merge (ou --agora) tenta de novo
fi

if [ "${1:-}" != "--agora" ] && [ -e dados/.trabalho-pesado.lock ]; then
    echo "$(quando) main andou (${novo:0:7}), mas há trabalho pesado rodando: fica para o próximo tique"
    exit 0
fi

if ! git merge -q --ff-only "origin/$RAMO"; then
    echo "$(quando) ERRO: não deu para avançar até ${novo:0:7} (mudança local no servidor?). git status:"
    git status --short | head -20
    echo "$novo" > "$FALHOU"
    exit 1
fi

echo "$(quando) atualizando ${atual:0:7} -> ${novo:0:7}"
git log --oneline "${atual}..${novo}" | head -20
if docker compose up -d --build "$SERVICO"; then
    rm -f "$FALHOU"
    echo "$(quando) pronto: ${novo:0:7} no ar"
else
    echo "$(quando) ERRO: o build falhou; voltando o código para ${atual:0:7}"
    echo "$novo" > "$FALHOU"
    git reset -q --hard "$atual"
    docker compose up -d --build "$SERVICO" || true
    exit 1
fi
