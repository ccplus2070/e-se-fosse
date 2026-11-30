# Estúdio no Docker Desktop (este PC, Windows)

Documentação técnica do modo em que o painel **e** o desenho grátis rodam em containers no
próprio PC do Julio (Windows 11 + RTX 5070), com o código vindo do GitHub. Ligado em 30/11/2026.

> Os outros modos continuam valendo: `rodar-local.ps1` (Python direto no Windows) e o notebook
> Linux (`implantar.ps1`). **Nunca rode dois ao mesmo tempo**: todos usam a porta 8810.

## Arquitetura

```
 Navegador / estudio.ps1 / GrokBot
        │  http://127.0.0.1:8810  (só este PC)
        ▼
 ┌──────────────── Docker Desktop (WSL2) ─────────────────┐
 │  e-se-fosse            (imagem e-se-fosse/estudio)      │
 │   painel + API do agente + roteiro + voz + montagem     │
 │        │ http://comfyui:8188  (rede interna)            │
 │        ▼                                                 │
 │  e-se-fosse-comfyui    (imagem e-se-fosse/comfyui)      │
 │   ComfyUI + FLUX.2 klein 4B na RTX 5070 (CUDA 12.8)     │
 └─────────────────────────────────────────────────────────┘
        │ volumes (pastas do D:, fora da imagem)
        ▼
 D:\Youtube\e-se-fosse\dados       episódios, elenco, bibliotecas, banco, config.json
 D:\Youtube\e-se-fosse\segredos    chaves de API (chaves.json)
 D:\Youtube\e-se-fosse\roteiros    roteiros prontos
 D:\Youtube\e-se-fosse\comfyui\models   modelos do ComfyUI (~12 GB)
```

| Container | Imagem | Porta no PC | Reinicia sozinho |
|---|---|---|---|
| `e-se-fosse` | `e-se-fosse/estudio` (Dockerfile da raiz) | `127.0.0.1:8810` (painel), `127.0.0.1:8812` (login do YouTube) | sim (`unless-stopped`) |
| `e-se-fosse-comfyui` | `e-se-fosse/comfyui` (`comfyui/Dockerfile`) | `127.0.0.1:8188` (só depuração) | sim |

- O código entra **na imagem** (build); os dados, as chaves e os modelos entram por **volume**:
  reconstruir a imagem nunca apaga episódio, elenco nem biblioteca.
- `.dockerignore` (raiz) tira `.venv`, `dados`, `segredos`, `comfyui` e `.git` do build do painel;
  `comfyui/.dockerignore` tira `models` e `output` do build do ComfyUI (senão iriam ~12 GB).
- Dentro do container `ESTUDIO_DENTRO_DOCKER=1`: as chaves vêm de `segredos/chaves.json` (o cofre do
  Windows não existe lá) e o ComfyUI de `ESTUDIO_COMFYUI_URL=http://comfyui:8188`.
- Segurança: o painel só responde pelo nome `127.0.0.1`/`localhost` (`app/seguranca.py`); sem
  `ESTUDIO_TOKEN` ele roda como no modo local. Para abrir na rede: `ESTUDIO_BIND=0.0.0.0` +
  `ESTUDIO_LAN=1` + `ESTUDIO_TOKEN` (ver docs/GROKBOT.md).

## Instalação (uma vez)

1. **WSL2 e Docker Desktop** (precisa de administrador; o Windows pede confirmação):
   `winget install -e --id Microsoft.WSL` e `winget install -e --id Docker.DockerDesktop`.
2. **Reiniciar o PC.** Abrir o Docker Desktop, aceitar os termos, esperar "Engine running".
   Marque "Start Docker Desktop when you sign in": assim os containers voltam sozinhos.
3. **Chaves para o container.** No modo local elas ficam no cofre do Windows; o container lê
   `segredos/chaves.json` (fora do Git e do build). Copiar sem exibir os valores:
   `.\.venv\Scripts\python.exe chaves_para_docker.py`. Depois, deixe só o seu usuário ler a pasta:
   `icacls segredos /inheritance:r /grant:r "$env:USERDOMAIN\$env:USERNAME:(OI)(CI)F" /grant:r "SYSTEM:(OI)(CI)F"`.
   Chave nova se põe pelo painel (Ajustes › Chaves), que no container já grava nesse arquivo.
4. **Modelo do ComfyUI** (~12 GB, uma vez): `.\comfyui.ps1 modelo`.
5. **Código do GitHub e subir tudo:**

```powershell
cd D:\Youtube\e-se-fosse
git pull                                        # o código é o do GitHub (branch em uso)
docker compose --profile gpu up -d --build      # painel + ComfyUI
```

## Dia a dia

| Para | Comando |
|---|---|
| Ver se está tudo no ar | `docker ps` · `.\comfyui.ps1` · `.\estudio.ps1 diagnostico -Fresco` |
| Abrir o painel | http://127.0.0.1:8810 |
| Atualizar depois de mudar o código | `git pull` e `docker compose up -d --build estudio` |
| Registro do painel | `docker logs --tail 80 e-se-fosse` |
| Registro do ComfyUI | `.\comfyui.ps1 registro` |
| Liberar a placa de vídeo | `.\comfyui.ps1 desligar` (o painel segue; desenho cai no Gemini) |
| Parar tudo | `docker compose --profile gpu stop` |
| Voltar ao modo local | `docker compose stop estudio` e depois `.\rodar-local.ps1` |

Fluxo de atualização (o GitHub é a fonte do código):

```
editar → testar (pytest) → git commit → git push → git pull (se outro lugar mexeu)
       → docker compose up -d --build estudio   # nova imagem, mesmos dados
```

## Claude Code e o Docker MCP Toolkit

O Claude Code deste PC está ligado ao gateway MCP do Docker (perfil **ClaudeCode**):

```powershell
docker mcp client connect claude-code --profile claudecode --global
docker mcp client ls --global      # claude-code: connected  (MCP_DOCKER)
```

O perfil começa vazio: servidores MCP se adicionam no Docker Desktop (MCP Toolkit › perfil
ClaudeCode) ou com `docker mcp profile server`. Depois de mudar, reabra o Claude Code.

## Problemas comuns

| Sinal | Causa | O que fazer |
|---|---|---|
| `docker: command not found` no PowerShell | PATH antigo da sessão | abrir outro terminal, ou `$env:Path = 'C:\Program Files\Docker\Docker\resources\bin;' + $env:Path` |
| "Docker Desktop não está aberto" | motor parado | abrir o Docker Desktop e esperar "Engine running" |
| Porta 8810 ocupada | `rodar-local.ps1` ainda ligado | `.\rodar-local.ps1 -Parar` |
| Diagnóstico: "ComfyUI não está rodando em http://comfyui:8188" | container do ComfyUI parado ou ainda construindo | `.\comfyui.ps1 ligar` |
| Roteiro ou desenho falham com "sem chave" | `segredos/chaves.json` sem a chave | Ajustes › Chaves (grava no arquivo) |
| ComfyUI não acha a placa | RTX 50 exige CUDA 12.8 | imagem com `ARG CUDA=cu128` (padrão); driver NVIDIA atualizado no Windows |
| Vetorizar arte falha no container | dependência faltando | `vtracer` está no requirements.txt; `docker compose build estudio` |

Ver também: [COMFYUI.md](COMFYUI.md) (desenho grátis) e [GROKBOT.md](GROKBOT.md) (API do agente).
