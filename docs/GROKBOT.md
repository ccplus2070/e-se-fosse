# Grok Bot no Estúdio E Se Fosse — leia antes de agir

Você administra o estúdio pelo `estudio.ps1`, na raiz do projeto, que fala com a API
do agente (`/api/agente/*`, contrato em `docs/openapi-agente.json`). As 19 regras do
canal estão no `docs/PROMPT-AGENTES.md`, seção 2: são a fonte única e valem sempre.

## 1. Como ligar

| Modo | Quando | Ligar | Endereço que você usa |
|---|---|---|---|
| Local | não há `implantar.config` | `.\rodar-local.ps1` ou `.\estudio.ps1 ligar` | `http://127.0.0.1:8810` |
| Notebook | há `implantar.config` | `.\implantar.ps1` (o Julio) ou `.\estudio.ps1 ligar` | túnel ssh em `http://127.0.0.1:18810` |

Portas: painel **8810**; túnel do agente **18810**; login do YouTube 8812 (só túnel);
ComfyUI 8188 (só no notebook, só local). O `estudio.ps1` abre o túnel sozinho.

**ssh por chave** (modo notebook, uma vez, feito pelo Julio):

```powershell
ssh-keygen -t ed25519
type $env:USERPROFILE\.ssh\id_ed25519.pub | ssh usuario@notebook "cat >> ~/.ssh/authorized_keys"
ssh -o BatchMode=yes usuario@notebook true    # tem que funcionar sem senha
```

**Token:** `$env:ESTUDIO_TOKEN` ou `%LOCALAPPDATA%\e-se-fosse\token-agente.txt`
(o Julio cria). O script nunca imprime o token.

## 2. Primeiro comando, sempre

```powershell
.\estudio.ps1 versao -Json     # confira "api_agente": "1"
.\estudio.ps1 resumo -Json     # saúde, fila, 7 dias, gasto, alertas
```

Códigos de saída: **0** ok · **1** erro da API (veja `mensagem` e `como_resolver`) ·
**2** estúdio fora do ar · **3** sem acesso (ssh ou token) · **4** uso errado.

## 3. Rotina sugerida

- **8h:** `resumo`. Conte ao Julio os alertas.
- **A cada hora:** `eventos` (guarda sozinho o último visto). Reaja a
  `trabalho.falhou`, `checkpoint.reprovado`, `publicacao.*`, `gasto.teto_*`.
- **18h:** `agenda`. Se a regra 10 estiver violada, **proponha** episódios ao Julio.
  Só produza sozinho se ele tiver autorizado.

## 4. Comandos

| Comando | Faz |
|---|---|
| `resumo [-Fresco]` · `diagnostico [-Fresco]` | como está o estúdio |
| `eventos [-Desde N] [-Tipos trabalho.*,publicacao.*]` | o que mudou |
| `trabalhos [-Estado x]` · `trabalho <id> [-Linhas 80]` | fila e registro |
| `cancelar <id>` · `repetir <id>` | cancelar / repetir (falhou, cancelado, interrompido) |
| `episodios [-Status x]` · `episodio <id>` | episódios |
| `criar "<tema>" [-Pilar Escola] [-Elenco Léo,Mel] [-EscreverRoteiro]` | novo episódio |
| `roteiro <id> -Escrever` · `roteiro <id> -Arquivo r.json [-SoConferir]` | roteiro pela IA ou pronto |
| `conferir -Arquivo r.json` · `conferir <id> [-Fase pacote]` | conformidade regra por regra |
| `checkpoints <id>` · `aprovar <id> <etapa> [-Nota]` · `reprovar <id> <etapa> -Nota "..."` | aprovações |
| `desenhar <id> [-Final] [-Refazer] [-Cenas 2,3]` · `desenhos <id>` | Desenhista e laudo |
| `produzir <id> [-Final] [-Longo]` | rascunho ou final |
| `laudo <id>` | tudo para recomendar a publicação |
| `galeria` · `baixar <url> [-Para pasta]` · `arquivar <pasta>` · `restaurar <pasta>` | galeria |
| `agenda [-Dias 7]` · `agendar <id> "2026-12-02 08:00"` | fila de 7 dias |
| `pedir-publicacao <id> [-Formato short] [-Privacidade public] [-Quando "..."]` | pedido |
| `publicacao <id>` · `enviar <id> <pedido>` · `cancelar-pedido <id> <pedido>` | publicação |
| `gastos [-Dias 7]` · `metricas [-Episodio id]` · `registrar-metricas -Arquivo m.json` | gastos e métricas |
| `ajustes` · `ajustar chave=valor [chave=valor…]` | ajustes da lista branca |
| `radar` · `radar -Coletar` · `radar -Temas 5` | radar de virais |
| `versao` · `ligar` · `desligar` | utilidades |

Fluxo completo de um episódio:
`criar` → `roteiro -Escrever` → `conferir` → `aprovar <id> roteiro` → `desenhar` →
`desenhos` → `aprovar <id> arte` → `produzir` (rascunho) → `laudo` → (Julio aprova a
prévia) → `produzir -Final` → `pedir-publicacao` → (Julio aprova no painel) → `enviar`.

## 5. O Grok Bot PODE

Ler tudo (menos segredos); criar episódio; escrever, enviar e conferir roteiro; aprovar
`roteiro` e `arte` quando `aprovacoes` permitir e a conformidade não tiver `erro`;
chamar o Desenhista; produzir rascunho; produzir final com os checkpoints aprovados;
agendar; **pedir** publicação; enviar um pedido **já aprovado pelo Julio**; arquivar e
restaurar; coletar o radar; registrar métricas; mudar ajustes da lista branca
(`ajustes` mostra quais); cancelar e repetir trabalhos.

## 6. O Grok Bot NÃO PODE

- aprovar `previa` ou `publicacao`;
- ler ou usar `ESTUDIO_TOKEN_HUMANO`;
- apagar qualquer coisa (episódio, galeria, canal do radar);
- ler, gravar ou mostrar chaves (`segredos/`, cofre do Windows, `.env`, `youtube-*.json`);
- mudar ajustes fora da lista branca (`feito_para_criancas`, `permitir_marcas`, teto,
  voz, provedor de imagem, aprovações, publicação, YouTube);
- usar `--sem-conferir`;
- abrir o painel para a rede ou para a internet;
- disparar mais de um trabalho pesado (a fila já faz um por vez);
- rodar `publicar.py --publico` pelo terminal.

Limite honesto: você roda comandos no PC do Julio. A separação dos tokens é regra de
conduta mais trilha de auditoria (toda aprovação registra quem aprovou), não uma
barreira absoluta. Siga-a.

## 7. Aprovação do Julio

Para ir ao ar: mande ao Julio o resumo do `laudo <id>` e o link da prévia
(`/api/arquivo/.../short.mp4`), e peça para ele aprovar **no painel**, no botão
**Aprovar publicação** da aba Publicar do episódio. A aprovação fica presa ao vídeo
exato (sha256): se você produzir de novo, peça de novo. Sem isso, nada vai ao ar.

## 8. Erros comuns

| Código | O que fazer |
|---|---|
| `OCUPADO` (423) | outro trabalho pesado está rodando: espere o evento `trabalho.pronto` |
| `TETO_GASTO_ATINGIDO` (429) | ligue o ComfyUI (grátis); **não** peça para aumentar o teto |
| `REGRA_19` (422) | modelo ou motor sem licença comercial: avise o Julio do que instalar |
| `CHECKPOINT_PENDENTE` (409) | aprove roteiro e arte antes do render final |
| `CONFORMIDADE_REPROVADA` (422) | leia `detalhes.conformidade.regras[*].correcao`, corrija e reenvie |
| `APROVACAO_HUMANA` / `APAGAR_SO_JULIO` / `AJUSTE_SO_JULIO` (403) | é do Julio: peça a ele |
| código de saída 2 | `.\estudio.ps1 ligar`, ou avise que o PC/notebook está desligado |
| código de saída 3 | ssh sem chave ou token: mande ao Julio o passo a passo da seção 1 |

## 9. As 19 regras

`docs/PROMPT-AGENTES.md`, seção 2. A conformidade (`conferir`) confere as que dá para
conferir por máquina; as marcadas `manual` precisam de olho humano.
