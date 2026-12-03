# Estúdio 24 h no servidor (.24) e PC da noite

## Como fica
- **Servidor .24 (Docker, ligado sempre):** painel, estatísticas, roteiros (Gemini na nuvem), gerentes, radar,
  comentários, TikTok e agenda.
- **PC do Julio (Docker Desktop, à noite):** só o ComfyUI, com a placa de vídeo, acessado pelo Tailscale.
  Com `ESTUDIO_ESPERAR_PC=1`, desenho e produção ficam na fila até o ComfyUI responder.
  O laço confere a cada minuto e solta a fila sozinho.
- **Internet, pelo túnel `servidor-24` da Cloudflare:**
  - endereço do **Grok**: abre só `/grok*` e `/api/agente/*`, com token;
  - endereço do **painel**: atrás do Cloudflare Access, com o login do Julio. O estúdio confere a assinatura
    do JWT; não basta o cabeçalho.

## Atualização pelo GitHub (automática)
A pasta `/srv/e-se-fosse` do .24 é um clone do GitHub (repositório público, sem chave). Merge no `main`
vira produção em até 5 minutos:

- o `cron` do usuário `painel` roda `deploy/atualizar-servidor.sh` a cada 5 min (registro em
  `~/e-se-fosse-atualizar.log`);
- sem mudança no GitHub, não faz nada; com mudança, `git merge --ff-only` e
  `docker compose up -d --build estudio`;
- com produção ou desenho rodando (`dados/.trabalho-pesado.lock`), espera o próximo tique;
- se o build falhar, volta o código para o commit anterior, sobe de novo e não tenta o mesmo commit outra vez
  (`.git/atualizar-falhou`);
- `.env`, `docker-compose.override.yml`, `dados/` e `segredos/` ficam fora do Git e nunca são tocados.

Para subir na hora, sem esperar: `.\implantar.ps1 -GitHub` (ou, no .24,
`bash deploy/atualizar-servidor.sh --agora`, que não espera o trabalho pesado). Nunca edite código direto
no .24: o `--ff-only` trava a atualização até a mudança sair de lá.

Linha do cron (`crontab -e` como `painel`):
```
*/5 * * * * flock -n /tmp/e-se-fosse-atualizar.lock bash /srv/e-se-fosse/deploy/atualizar-servidor.sh >> /home/painel/e-se-fosse-atualizar.log 2>&1
```

## Variáveis no servidor (no `.env` de lá, nunca no Git)
| Variável | Para quê |
|---|---|
| `ESTUDIO_ESPERAR_PC=1` | desenho e vídeo esperam o PC |
| `ESTUDIO_COMFYUI_URL=http://<IP Tailscale do PC>:8188` | ComfyUI do PC |
| `ESTUDIO_TOKEN` | token do Grok (cabeçalho `X-Estudio-Token`) |
| `ESTUDIO_TOKEN_LEITURA` | chave só de leitura, aceita em `?chave=` (GET) |
| `ESTUDIO_TOKEN_HUMANO` | aprovações (opcional com o Access) |
| `ESTUDIO_HOST_AGENTE` | ex.: `estudio-grok.roterizacao.cloud` |
| `ESTUDIO_HOST_PAINEL` | ex.: `estudio.roterizacao.cloud` |
| `ESTUDIO_CF_EQUIPE`, `ESTUDIO_CF_AUD`, `ESTUDIO_EMAILS_ACESSO` | conferência do login do Access |
| `ESTUDIO_SEM_ROTINAS=1` | **enquanto for teste em paralelo**: sem gerentes automáticos |

O estúdio **recusa subir** se faltar token para o endereço do Grok ou o Access para o endereço do painel.

## Ordem da migração (sem desligar nada antes da hora)
1. Subir a cópia no .24 em modo de teste (`ESTUDIO_SEM_ROTINAS=1`), com os dados copiados do PC.
2. Ligar os dois endereços na Cloudflare e criar a aplicação do Access para o painel.
3. Testar à noite com o PC ligado: um desenho e um vídeo de ponta a ponta.
4. Só com o ok do Julio:
   - mudar os retornos de login (TikTok e YouTube) para o endereço novo;
   - tirar `ESTUDIO_SEM_ROTINAS`;
   - parar o painel do Windows (o ComfyUI continua).

## Ouvido do PC (conferência das vozes)
O Whisper que confere cada fala roda no PC, na placa de vídeo (`docker compose --profile gpu up -d --build ouvido`,
porta 8190 presa ao IP da Tailscale do PC pelo override local). No `.env` do .24:
`ESTUDIO_OUVIDO_URL=http://100.105.150.118:8190`. Com essa variável, o servidor nunca roda o Whisper:
sem o PC, a fala é conferida só pela duração.


## Motor 2,5D (PC)

O estilo "câmera 3D" renderiza no Docker do PC (`motor25d/`). No .24, defina no `docker-compose.override.yml`:

```yaml
      ESTUDIO_MOTOR25D_URL: http://100.105.150.118:8191
```

No PC: `docker compose --profile gpu up -d --build motor25d` e reinstale o porteiro (`porteiro-docker.ps1 -Instalar`) para ele cuidar do motor também.


## Voz (Chatterbox, PC)

No .24: `ESTUDIO_CHATTERBOX_URL: http://100.105.150.118:8192` no override. No PC: `docker compose --profile gpu up -d --build voz` e reinstale o porteiro. Referências de timbre: `dados/vozes/<personagem>.wav` (sem ela, nasce uma do Edge na primeira fala).
