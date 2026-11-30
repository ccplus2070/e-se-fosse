# Checklist de aceitação — integração do Grok Bot

Rodado em 30/11/2026, na branch `grokbot`, no Windows (modo local). O notebook
Linux ainda não existe (vai ser formatado), então o que depende dele ficou de fora.

| # | Item | Resultado | Como foi conferido |
|---|---|---|---|
| 1 | Branch `grokbot` com as mitigações (cherry-pick do bundle), 9 conflitos resolvidos pela tabela, pytest verde | **passou** | `python -m pytest -q testes`: 219 passando (67 do patch + 152 novos) |
| 2 | Porta 8810 em tudo; nenhuma menção a 8811 | **passou** | `git grep 8811`: só nos documentos históricos do Grok Bot |
| 3 | No notebook: `127.0.0.1:8810->8810`; `http://<ip>:8810` não abre; `iniciar.ps1` abre pelo túnel | **ficou de fora** | notebook ainda não instalado. Pronto no código: compose em `${ESTUDIO_BIND:-127.0.0.1}`, `iniciar.ps1` com túnel ssh |
| 4 | `/api/arquivo` não entrega `youtube-token.json` | **passou** | `test_seguranca_rede.py` (12 caminhos proibidos, inclusive `..`); a rota agora só entrega mídia |
| 5 | `estudio.ps1 resumo` < 5 s nos dois modos; `-Json` válido | **passou no local** · notebook de fora | ~1 s no local (`test_cli_ps1.py` e fluxo manual); notebook pendente |
| 6 | Do zero só pelo CLI, tudo gerando eventos | **parcial** | passou: `criar` → `roteiro -Arquivo` → `conferir` → `aprovar roteiro` → `desenhar` (entra na fila), com eventos. Não passou daí porque este PC não tem ComfyUI nem chave do Gemini (o Desenhista não consegue desenhar) e um render real leva minutos. O resto do fluxo (desenhos, aprovar arte, produzir, laudo) está coberto por testes com provedores falsos |
| 7 | `produzir -Final` com o FLUX 9B instalado → recusa dizendo o que instalar | **passou por teste** | `test_final_com_modelo_nao_comercial_da_422` e `test_trava_de_licenca_vale_para_o_fluxo_v3` (ComfyUI simulado listando o 9B). Sem teste com o modelo real instalado |
| 8 | `pedir-publicacao` → "Aprovar publicação" no painel → aprovação humana → `enviar` sobe privado com `publishAt` (ou recusa explicando a auditoria) | **passou por teste** | `test_publicacao_e_agenda.py` com YouTube falso: pedido grava o hash, agente não aprova, hash errado/novo render recusa, envio sobe privado com `selfDeclaredMadeForKids=false`, sem auditoria público/agendado = 422. Nenhum upload real (falta a credencial OAuth, e subiria vídeo de verdade) |
| 9 | Agente não consegue apagar, aprovar publicação, mudar `feito_para_criancas`/`permitir_marcas`/teto, nem ler chaves | **passou** | testes de segurança, checkpoints, ajustes e publicação + fluxo manual no CLI (403 em `aprovar previa` e `ajustar canal.feito_para_criancas`) |
| 10 | Reiniciar no meio de uma produção → `interrompido` + `repetir` | **passou por teste** | `test_reiniciar_vira_interrompido_com_evento` e `test_repetir_usa_os_mesmos_parametros`; não reiniciado com uma produção real |
| 11 | `docs/openapi-agente.json`, `docs/GROKBOT.md`, `docs/PROMPT-AGENTES.md` atualizados | **passou** | `test_openapi.py` confere que o arquivo está em dia e que toda rota do agente tem modelo, id e tag |
| 12 | `git status` limpo de `dados/`, `segredos/`, `.env`, `implantar.config`, tokens | **passou** | `git ls-files` sem nenhum desses; `.gitignore` cobre todos |

## O que fica para depois

- Rodar 3, 5 (notebook) e o fluxo 6 completo quando o notebook estiver com Docker e o ComfyUI com o FLUX.2 klein 4B.
- Item 7 com o modelo 9B instalado de verdade, e item 8 com um envio real **privado** quando houver a credencial OAuth.
- Coleta automática de métricas (YouTube Analytics): só a interface (`servicos/metricas_youtube.py`).
- Ainda propostos no `docs/MITIGACOES.md` e não feitos: token do YouTube no cofre, boca com Rhubarb, tela Direção mostrando o desenho por cena.

## Decisões do Julio implementadas como padrão (todas configuráveis)

1. Painel do notebook só em loopback + túnel ssh (`ESTUDIO_BIND`; `ESTUDIO_LAN=1` só com token).
2. Aprovações: roteiro e arte = Julio ou Grok Bot; prévia e publicação = só o Julio (`aprovacoes`).
3. `publicacao.agente_pode_subir_privado = false`.
4. Teto: US$ 10/dia **e** 40 imagens pagas/dia, vale o que bater primeiro.
5. Edge TTS como voz padrão e reserva; ComfyUI primeiro, com o fluxo FLUX testado (`imagem.fluxo_klein = "v3"`); Gemini só de reserva; Desenhista com 1 imagem por personagem por cena.
