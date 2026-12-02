# Mitigações de riscos — E Se Fosse 2

Base: cópia de `F:\e-se-fosse-2` feita às 22:00 de 29/11/2026 (pode estar desatualizada).
Código mitigado em `mitigado/`; diff unificado em `mitigacoes.patch` (aplicar na raiz do projeto com `git apply mitigacoes.patch` ou `patch -p1`).
Verificação: `python -m pytest -q testes` → **67 testes passando**; `py_compile` em todos os .py; patch aplicado numa cópia limpa de `src/` dá resultado idêntico a `mitigado/`.

> Atenção: se o seu `dados/config.json` já existe, ele vale por cima dos padrões novos. Em Ajustes, confira `voz.provedor=edge`, `voz.cair_para_edge=true`, `imagem.provedor=comfyui`, `imagem.comfyui_modelo=flux-2-klein-4b-fp8.safetensors`. A chave antiga `imagem.dirigir_por_fala` (que pode estar gravada como `true`) agora é ignorada.

## O que o patch faz

| Risco | Mitigação | Onde |
|---|---|---|
| Voz padrão | **Edge TTS** é o padrão (`voz.provedor=edge`) e a reserva no render final (`voz.cair_para_edge=true`) | `config.py`, `voz.py` |
| VoiceStudio reinicia em laço | Voz decidida 1x por episódio (`provedor_do_episodio`); queda no meio refaz TODAS as falas no Edge, sem misturar vozes | `voz.py`, `produtor.gerar_vozes` |
| Motor de voz não comercial (regra 19) | Render final recusa motor não comercial ANTES de gastar com imagem; lista de Ajustes `modelos_nao_comerciais` passa a valer | `voz.py`, `producao.py`, `diagnostico.py` |
| Voz de rascunho indo ao ar | Cada .wav ganha `.origem.json`; render final só reaproveita áudio comercial do mesmo provedor | `produtor.py` |
| Desenho só no Gemini pago | **ComfyUI é o caminho principal** (FLUX.2 [klein] 4B); Gemini só se o ComfyUI falhar, sempre com `registrar_gasto` e teto | `imagem_ia._gerar`, `comfyui.py` |
| FLUX com licença não comercial | Lista de checkpoints comerciais (`LICENCAS_COMERCIAIS`); render final recusa os outros com erro em português; erro de licença **não** cai no Gemini; rascunho só avisa | `comfyui.conferir_licenca`, `caminho_disponivel` |
| Regra 18 × um desenho por fala (v2) | A montagem usa o desenho do Desenhista (`desenhos/cena-XX-<personagem>.png`) na cena inteira e o fundo `cena-XX-fundo.png`; câmera (zoom, pan, corte no falante) segue igual; a etapa "Desenhos de cada cena" chama o Desenhista; o jeito antigo só volta com `imagem.voltar_desenho_por_fala=true` (padrão falso; a chave antiga `dirigir_por_fala` é ignorada) | `produtor.render_formato`, `imagem_do_ator`, `fundo_da_cena`, `producao.py`, `config.py` |
| Boca trocando o desenho inteiro | Gancho `imagem.camada_boca` ("modulo:funcao", para o Rhubarb): a boca é camada por cima; se o gancho devolver outro tamanho ou falhar, fica o desenho da cena | `produtor.com_boca` |
| SDXL img2img não muda pose | Fora da produção (`permitir_sdxl_img2img=false`); só `comparar_imagem.py` liga | `comfyui.py` |
| Qwen-Image-Edit Q3_K_M | `imagem.modelos_bloqueados=["q3_k_m"]`; `baixar_qwen.py` exige `--mesmo-assim` | `comfyui.py`, `baixar_qwen.py` |
| Gemini inventa objetos | Prompt com lista fechada de objetos ("only these objects… no other props") | `imagem_ia.momento_da_cena` |
| Nomes do elenco / marcas no prompt de arte | `limpar_prompt_arte` troca nomes por "the character"/"another character" e tira marcas | `imagem_ia.py` |
| Gasto sem controle (não existia `registrar_gasto`) | Toda imagem paga (só o Gemini de reserva) passa por `gastos.registrar_gasto` + teto diário (`imagem.teto_usd_dia`, 10 US$); `GET /api/gastos`; item "Custos" no diagnóstico | `gastos.py`, `imagem_ia._gerar`, `main.py` |
| Duas produções ao mesmo tempo (painel + terminal) | Trava entre processos em `dados/.trabalho-pesado.lock` (dono = `pid` + `boot_id` + máquina; trava de boot anterior ou de processo morto sai sozinha no `startup`/`fila.recuperar`, evento `trava.liberada`) | `trava.py`, `produtor.produzir`, `producao.produzir_episodio` |
| Elenco repetido (todo papel vivido pela turma fixa) | O roteiro cria coadjuvante, apoio e figurante (`categoria`, `lugar`) e põe figurantes por cena (`grupo`, `multidao`, `criado`); o Léo fala sempre e no máximo 4 falam no Short | `roteirista.py`, `producao.cadastrar_novos`, `vetor/figurantes.py`, `produtor.atores_figurantes` |
| Duas produções ao mesmo tempo (painel + terminal) | Trava entre processos em `dados/.trabalho-pesado.lock` | `trava.py`, `produtor.produzir`, `producao.produzir_episodio` |
| Marca registrada | Uma lista só (`marcas.py`), palavra inteira, com/sem acento; conferência do roteiro, tema, arte e upload usam a mesma | `marcas.py`, `roteirista.py`, `producao.py`, `publicar.py` |
| Roteiro à mão sem conferência | `produzir.py` confere (só barra, não reescreve); `--sem-conferir` para pular | `produzir.py` |
| Regras 60% / 14 palavras | 60% de falas de personagem virou erro (IA reescreve); corte em 14 palavras (era 16) | `roteirista.conferir` |
| Upload privado até auditoria / publicação sem aprovação | `--publico` recusado sem `youtube.auditoria_aprovada`; público exige `--aprovar` (grava hash do vídeo; novo render invalida) | `publicar.py` |
| `selfDeclaredMadeForKids` | Continua `False`; recusa se Ajustes disser `feito_para_criancas=true`; teste garante | `publicar.py`, testes |
| Painel sem senha exposto | Docker preso em `127.0.0.1:8811`; middleware só aceita Host `127.0.0.1`/`localhost`/`[::1]`, sem exceção por variável; `/api/arquivo` não serve `youtube-token.json`, banco, lock, gastos; `is_relative_to` no lugar de `startswith` | `docker-compose.yml`, `main.py` |
| Healthcheck derrubando container | Healthcheck folgado (timeout 30 s, 10 tentativas) e comentário: sem autoheal | `Dockerfile` |
| Diagnóstico travando o painel | Partes síncronas (Gemini, ComfyUI, ffmpeg) em `asyncio.to_thread` | `diagnostico.tudo` |
| `testar_fila.py` batia na v1 | Porta 8811 | `testar_fila.py` |
| Segredos versionados | `.gitignore` com token/cliente do YouTube, `.env`, banco, gastos | `.gitignore` (juntar com o seu, se já houver) |

## Já estava mitigado (sem mudança)
- Cache do navegador: `index.html` com `?v=<mtime>` e `no-store`.
- Apagar episódio: `DELETE` exige `confirmar=sim`; arquivar existe.
- Fila do painel: um trabalho por vez (`fila.py`).
- Chaves de API: cofre do Windows (keyring) ou variável de ambiente; nenhuma chave escrita no código.

## Decisões do Julio (aplicadas)
1. **Imagens:** ComfyUI local é o principal; Gemini só reserva. Teto de US$ 10/dia vale só para o Gemini pago (`imagem.teto_usd_dia`).
2. **Voz:** Edge TTS é o padrão e pode ser reserva no render final. (A licença de uso comercial do Edge TTS continua sem documento oficial claro: risco aceito pelo Julio.)
3. **FLUX na produção com trava de licença:** só checkpoints da lista comercial passam no render final.
4. **Painel:** só em 127.0.0.1 (porta 8811), sem `ESTUDIO_HOSTS`.

## Modelo FLUX recomendado: FLUX.2 [klein] 4B (Apache 2.0)
Destilado (4 passos), cabe em ~8,4 GB de VRAM em fp8. ComfyUI 0.9 ou mais novo.

| Arquivo | Pasta do ComfyUI |
|---|---|
| `flux-2-klein-4b-fp8.safetensors` | `models/diffusion_models` |
| `qwen_3_4b.safetensors` | `models/text_encoders` |
| `flux2-vae.safetensors` | `models/vae` |

| Modelo | Licença | Render final |
|---|---|---|
| FLUX.2 [klein] 4B / [klein] Base 4B | Apache 2.0 | liberado |
| FLUX.1 [schnell] | Apache 2.0 | liberado |
| FLUX.2 [klein] 9B / Base 9B | FLUX Non-Commercial | bloqueado |
| FLUX.2 [dev], FLUX.1 [dev], Kontext [dev], Krea [dev] | FLUX [dev] Non-Commercial (canal monetizado não é "uso não comercial") | bloqueado |

Fontes: https://huggingface.co/black-forest-labs/FLUX.2-klein-4B · https://github.com/black-forest-labs/flux2 · https://huggingface.co/black-forest-labs/FLUX.2-klein-9B · https://github.com/black-forest-labs/flux2/blob/main/model_licenses/LICENSE-FLUX-DEV · https://huggingface.co/black-forest-labs/FLUX.1-schnell · https://help.bfl.ai/articles/9272590838-self-serve-dev-license-overview-pricing · https://docs.comfy.org/tutorials/flux/flux-2-klein · https://huggingface.co/Comfy-Org/Flux-2-Klein-4B

Outro modelo com licença conferida por você: `imagem.modelos_comerciais_extra = {"trecho-do-nome": "licença + link"}`.

## Agente novo: Desenhista
Desenha no ComfyUI local as folhas do elenco e **1 imagem por personagem por cena** (regra 18), confere e redesenha. O Diretor de arte passa a escrever e revisar os prompts; o Desenhista executa.

- Especificação: `agentes/desenhista/DESENHISTA.md`.
- Código: `app/servicos/desenhista.py` (`planejar_episodio`, `conferir`, `desenhar`, `desenhar_episodio`).
- Terminal: `python desenhar.py roteiros\ep01.json [--rascunho] [--refazer]`.
- Painel (**endpoints novos**): `POST /api/episodios/{id}/desenhar` (vai para a fila) e `GET /api/episodios/{id}/desenhos` (laudo).
- Saída: `dados/episodios/<ep>/desenhos/` + `laudo-desenhista.json`.
- Prompts em inglês, sem nomes de personagem nem marcas; tentativas limitadas (`desenhista.tentativas`, padrão 3, máximo 6), cada redesenho leva a correção do problema e outra semente; guarda a melhor tentativa.
- Gemini só se o ComfyUI falhar (com gasto e teto); erro de licença não paga Gemini; usa a trava de trabalho pesado.

**Limites honestos:**
- A autoconferência automática é heurística (pixels): tamanho/proporção, cenário sem branco, fundo branco do personagem, pés na base, corpo inteiro, cores chapadas.
- "Obedece o enredo", "4 a 6 objetos", "placas em português" e "mesmo personagem da folha" **não** são conferidos sem um modelo de visão: ficam como pendência no laudo para o Diretor de arte. Há um gancho `desenhista.verificador_visual = "modulo:funcao"` para plugar um.
- Sem desenho do Desenhista para um personagem numa cena (ComfyUI fora, teto do Gemini), a montagem usa a pose do elenco e a etapa avisa. Erro de **licença** para a produção com a mensagem do que instalar.

## Desenhista na montagem (aprovado pelo Julio, feito)
- Etapa **"Desenhos de cada cena"** (`producao.py`): chama `desenhista.desenhar_episodio` (fundo + 1 desenho por personagem por cena, conferência e redesenho). Pelo terminal (`produzir.py`), o `produtor.produzir` chama o Desenhista sozinho.
- **Montagem** (`produtor.render_formato`): cada personagem usa o mesmo desenho na cena inteira (3 falas = 1 imagem); só a sequência de caminhada anima o corpo. O resto do movimento é balanço, giro e câmera, como antes.
- **Boca:** `imagem.camada_boca` é uma camada por cima, nunca troca o desenho.
- **Modo antigo:** `imagem.voltar_desenho_por_fala` (padrão `false`). Chave nova de propósito: a antiga ficou gravada como `true` em quem salvou os Ajustes.
- Testes: `testes/test_regra18_montagem.py` (3 falas do mesmo personagem → 1 imagem; chave antiga ignorada; câmera andando sobre o fundo do Desenhista; boca como camada; a etapa chama o Desenhista e não refaz no render; licença errada para a produção).

## Ainda proposto (não feito)
- Token OAuth do YouTube no cofre em vez de `dados/youtube-token.json`.
- `DELETE` só para episódio já arquivado.
- `publishAt` usando a fila de 7 dias.
- Implementar a camada da boca com Rhubarb (o gancho `imagem.camada_boca` já existe).
- A tela Direção do painel ainda mostra a miniatura por fala (modo antigo); trocar para mostrar o desenho por cena e o laudo do Desenhista.


## Conteúdo com cara de IA / repetitivo (dez/2026)

O risco real para desenho animado não é o aviso de "conteúdo sintético" (ele vale para o que parece
real), e sim a regra de monetização do YouTube contra **conteúdo repetitivo ou produzido em massa**.
O estúdio **não** esconde o uso de IA: não remove marca d'água (SynthID), metadado de origem nem tenta
enganar detector.

| Risco | Mitigação | Onde |
|---|---|---|
| Todo episódio com a mesma fórmula | Regra "VARIE A FÓRMULA" (escada, quem fecha, palavra do comentário, abertura); degrau livre ("DIA", "TENTATIVA", "PLANO") sem repetir o dos últimos | `roteirista.REGRAS` |
| Mesa não via os episódios anteriores | Revisor recebe a estrutura dos 6 últimos roteiros e dá nota de **originalidade** (7º critério; repetiu escada/fecho/palavra → no máximo 5) | `roteirista.impressoes_recentes`, `debate_roteiro.montar_prompt` |
| Repetição passando calada | Aviso na conferência: palavra do comentário já usada, ou 3 últimos com o mesmo tipo de degrau | `roteirista.conferir_boas_praticas` |
| Frases soltas / diálogo de robô | Diálogo de bate-volta com tiradas; critério **diálogo** na mesa (#53) | `roteirista.REGRAS`, `debate_roteiro` |
| Cara de imagem gerada | Personagens vetoriais da arte original; um desenho por cena (regra 18), sem desenho por fala; fundo sem boneco (#53) | `produtor`, `imagem_ia.ESTILO_CENARIO` |
| Sem toque humano | Prévia e publicação continuam só do Julio (checkpoints); ajuste pedido em frase vira refação | `checkpoints.py` |
