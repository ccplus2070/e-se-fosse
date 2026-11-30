# ComfyUI — o desenho grátis do estúdio

O ComfyUI é o **provedor prioritário** de desenho: roda na placa de vídeo, não paga nada por
imagem e usa o modelo **FLUX.2 klein 4B (licença Apache 2.0, uso comercial livre)**. O Gemini
(pago) é só a **reserva**: entra quando o ComfyUI está fora do ar, sempre dentro do teto diário.

```
pedido de desenho ─► ComfyUI (grátis, local)
                       │ fora do ar?
                       └─► Gemini (pago, com teto de US$/dia) ─► sem saldo? desenho do estúdio (reserva)
```

## O que ele desenha

Com o elenco em vetor, a placa só trabalha no que é **novo** (o resto vem das bibliotecas):

| Quem pede | O quê |
|---|---|
| Personagem novo da história | folha + kit de expressões (mesmo corpo), depois vetorizado |
| Cenário novo / sem imagem | uma vez, em 16:9 e 9:16, guardado na biblioteca |
| Objeto novo (`novos_objetos`) | uma vez, vetorizado e guardado |
| Expressão que falta (bravo, triste…) | só aquele rosto, vetorizado e guardado |
| Desenhista | fundo de cena que o enredo muda; personagens que ainda são imagem (ex.: Bolinha) |

## Ajustes (Ajustes › Produção)

| Chave | Padrão | Para quê |
|---|---|---|
| `imagem.provedor` | `comfyui` | ComfyUI primeiro. **Deixe assim.** |
| `imagem.gemini_reserva` | `true` | Cai no Gemini quando o ComfyUI está fora. `false` = sem reserva paga (a produção segue com o desenho do estúdio). |
| `imagem.teto_usd_dia` | `10` | Limite diário do Gemini. |
| `imagem.comfyui_url` | `http://127.0.0.1:8188` | Onde o estúdio procura o ComfyUI (no notebook, o compose troca por `http://comfyui:8188`). |
| `imagem.comfyui_modelo` | `flux-2-klein-4b-fp8.safetensors` | Preferido; sem ele, usa qualquer `klein` instalado. |

**Licença (regra 19):** no render final só entra modelo comercial. O FLUX.2 klein **9B** é não
comercial e é bloqueado; erro de licença **não** cai no Gemini (é instalação errada, avise o Julio).

## Neste PC (Windows, RTX 5070)

O ComfyUI roda num container do **Docker Desktop** (com WSL2), sem instalar Python nem PyTorch no
Windows, ao lado do container do painel. Os modelos ficam em `comfyui\models` (fora do Git).
Arquitetura e instalação completas em [DOCKER-WINDOWS.md](DOCKER-WINDOWS.md).

**Primeira vez**
1. Reinicie o PC depois de instalar o WSL2 e o Docker Desktop.
2. Abra o **Docker Desktop**, aceite os termos e espere "Engine running".
3. `.\comfyui.ps1 ligar`: constrói a imagem (≈10 min, só na 1ª vez) e sobe o container.
4. `.\comfyui.ps1 modelo`: baixa o FLUX.2 klein 4B (≈12 GB, uma vez só).
5. `.\comfyui.ps1 situacao` e `.\estudio.ps1 diagnostico -Fresco` (deve mostrar
   `[ok] Desenho: ComfyUI local`).

**No dia a dia**

| Comando | Faz |
|---|---|
| `.\comfyui.ps1` | está no ar? placa, memória livre e modelo |
| `.\comfyui.ps1 ligar` | sobe o container (o Docker Desktop precisa estar aberto) |
| `.\comfyui.ps1 desligar` | libera a placa de vídeo (para jogar, editar vídeo…) |
| `.\comfyui.ps1 registro` | últimas linhas do ComfyUI, para ver erro |

O container tem `restart: unless-stopped`: com o Docker Desktop abrindo junto com o Windows, o
ComfyUI volta sozinho depois de reiniciar o PC.

**Placa RTX 50 (Blackwell):** precisa de PyTorch com **CUDA 12.8** (`ARG CUDA=cu128` no
`comfyui/Dockerfile`). Com placa mais antiga: `docker compose build --build-arg CUDA=cu124 comfyui`.

## No notebook (Linux)

`docker compose --profile gpu up -d --build` sobe o estúdio **e** o ComfyUI (precisa de NVIDIA +
`nvidia-container-toolkit`). Sem placa NVIDIA, suba só `docker compose up -d --build`: o desenho vai
pelo Gemini (reserva).

## Problemas comuns

| Sinal | O que fazer |
|---|---|
| Diagnóstico: "ComfyUI não está rodando" | `.\comfyui.ps1 ligar` (abra o Docker Desktop antes) |
| `.\comfyui.ps1`: "Docker Desktop não está aberto" | abra o Docker Desktop e espere "Engine running" |
| "FLUX.2 [klein] instalado, mas faltam …" | `.\comfyui.ps1 modelo` (baixa o que falta) |
| Erro de licença / `REGRA_19` | modelo não comercial instalado: use o 4B; avise o Julio |
| `TETO_GASTO_ATINGIDO` | o ComfyUI caiu e o Gemini bateu o teto: ligue o ComfyUI (não aumente o teto) |
| Falta de memória da placa | feche jogos/editores; `.\comfyui.ps1 desligar` e `ligar` |

O GrokBot não liga nem desliga o ComfyUI: se o diagnóstico mostrar "ComfyUI fora do ar", ele avisa o
Julio (o desenho segue pelo Gemini, dentro do teto).
