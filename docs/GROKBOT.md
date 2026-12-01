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

**Identifique-se.** Toda chamada fica registrada em Integração › Atividade do Grok.
- No `estudio.ps1`, defina `$env:ESTUDIO_AGENTE = "grok"` e, a cada trabalho,
  `$env:ESTUDIO_TAREFA = "o que está fazendo"`.
- Chamando a API direto, mande os cabeçalhos `X-Estudio-Agente` e `X-Estudio-Tarefa`.

O prompt oficial fica em `docs/PROMPT-GROK.md` e as mudanças em `docs/GROK-NOVIDADES.md`. Os
dois aparecem em Integração e no `/grok`.

```powershell
.\estudio.ps1 versao -Json     # confira "api_agente": "1"
.\estudio.ps1 resumo -Json     # saúde, fila, 7 dias, gasto, alertas
```

Códigos de saída: **0** ok · **1** erro da API (veja `mensagem` e `como_resolver`) ·
**2** estúdio fora do ar · **3** sem acesso (ssh ou token) · **4** uso errado.

## 3. Rotina sugerida

- **8h:** `resumo`. Conte ao Julio os alertas.
- **A cada hora:** `eventos` (guarda sozinho o último visto). Reaja a
  `trabalho.falhou`, `checkpoint.reprovado`, `publicacao.*`, `gasto.teto_*`,
  `tarefa.falhou` e `personagem.precisa_axila` (axila para marcar: avise o Julio).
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
| `laudo <id>` | tudo para recomendar a publicação (inclui a resolução: rascunho 720p não publica, produza `-Final`) |
| `galeria [-Ordem recentes\|antigos\|titulo\|duracao]` · `baixar <url> [-Para pasta]` · `arquivar <pasta>` · `restaurar <pasta>` | galeria, com data/hora de cada vídeo |
| `agenda [-Dias 7]` · `agendar <id> "2026-12-02 08:00"` | fila de 7 dias |
| `pedir-publicacao <id> [-Formato short] [-Privacidade public] [-Quando "..."]` | pedido |
| `publicacao <id>` · `enviar <id> <pedido>` · `cancelar-pedido <id> <pedido>` | publicação |
| `gastos [-Dias 7]` · `metricas [-Episodio id]` · `registrar-metricas -Arquivo m.json` | gastos e métricas |
| `ajustes` · `ajustar chave=valor [chave=valor…]` | ajustes da lista branca |
| `radar` · `radar -Coletar` · `radar -Temas 5` | radar de virais |
| `banco [-Tipo vetor\|imagem] [-Personagem Léo] [-Busca x]` | banco de imagens |
| `vetor` | personagens vetoriais, quem está em uso, desenho (arte original ou simplificado), movimentos e apelidos |
| `arte` · `arte <slug> -Vetorizar [-Pecas cabecas,bracos,roupa]` | peças da arte do canal por personagem; vetorizar só o que falta |
| `biblioteca` | cenários, objetos, efeitos, expressões e movimentos que já existem: **consulte antes de escrever roteiro** |
| `versao` · `ligar` · `desligar` | utilidades |
| `manual` | link do Manual do Grok (`/grok`) e do OpenAPI do agente |
| `analises` · `conferencia <id>` | portal de análises (normal do canal, alertas, vídeos) e conferência do render |
| `gerentes [-Rodar]` · `papeis` · `contexto [-Json]` | gerentes: relatórios e pendentes; pedir rodada do Gemini (1 a cada 6 h); o que cada papel olha; retrato do painel |
| `relatorio <qualidade\|estudio> -Arquivo r.json` · `propor <papel> -Arquivo p.json` | entregar relatório como gerente (`{resumo, propostas[], fontes[]}`) ou uma proposta solta: nascem **pendentes** |
| `validar <id>` | nota de um pilar novo no YouTube (demanda, abertura, curto); não aprova |
| `moldes [-Quebrar]` | moldes dos virais do radar; `-Quebrar` quebra até 3 outliers novos |
| `pedidos [-Coletar]` · `tiktok` · `pilares` | pedidos do público, números do TikTok, pilares disponíveis |

Fluxo completo de um episódio:
`criar` → `roteiro -Escrever` → `conferir` → `aprovar <id> roteiro` → `desenhar` →
`desenhos` → `aprovar <id> arte` → `produzir` (rascunho) → `laudo` → (Julio aprova a
prévia) → `produzir -Final` → `pedir-publicacao` → (Julio aprova no painel) → `enviar`.

## 4b. Desenho: vetor ou imagem

Cada personagem é desenhado de um de dois jeitos (escolha do Julio, no painel, em
Elenco › personagem › "Como é desenhado"):

| Tipo | O que é | Custo | Quem gera |
|---|---|---|---|
| **vetor** | esqueleto comum animado por código: o corpo aponta, cai, come, pula; pisca e mexe a boca | zero | o próprio estúdio, a cada quadro |
| **imagem** | desenho gerado por IA (1 imagem por personagem por cena) | ComfyUI grátis; Gemini pago | o Desenhista |

O que muda para você:

- **Personagem vetorial não passa pelo Desenhista** e não gasta imagem. O laudo e a
  conformidade (regra 18) contam isso: vetor é o mesmo personagem sempre, por construção.
- O **movimento** do vetor vem da `acao_visual` de cada fala (via diretor de cena).
  O catálogo do SQLite guarda duração e quadros-chave e é consultado pelo painel e pela API.
  Para ações novas, use descrições como `stirring with a spoon` (declare o `objeto`),
  `nodding`, `shaking their head`, `glancing sideways`, `shrugging`,
  `recoiling`, `whispering`, `holding up` ou `levitating`.
  Prefira dar uma ação principal a cada fala. Use `levitating` quando a história
  realmente pedir que o personagem saia do chão. Para ações de corpo inteiro, use
  `walking`, `crouching`, `sitting down`, `standing up`, `spinning`,
  `dropping`, `raising one arm` ou `stumbling and falling`. A frase
  `stumbling and falling` seleciona o movimento completo, com desequilíbrio,
  queda e pose final no chão.
  `biblioteca` também lista `sequencias_imagem` por personagem, com os quadros na
  ordem de reprodução. Caminhada, braço erguido e susto podem reaproveitar os
  quadros de animação já disponíveis para aquele personagem.
- Para encenar uma ação independente da fala, use `cenas[].acoes`. Cada entrada
  recebe `personagem`, `movimento`, `inicio` e `fim` de 0 a 1 na cena,
  `dx`/`dy` opcionais em frações do quadro, `objeto` na mão e
  `manter_pose` para sustentar o final. Atores diferentes podem agir juntos.
  Em `apontar` ou `acenar`, a produção pode gerar posições da mão com o braço
  e a manga quando o personagem já tem as peças da arte original e a ação deixa
  a mão livre. O gerador usa os provedores configurados em Ajustes. A biblioteca
  salva os quadros vetorizados por personagem e movimento para reaproveitar em
  outros episódios. Consulte `variantes_arte_movimentos` em `biblioteca`.
  A produção mantém o braço e a manga originais até a aprovação da variante.
  Nas cabeças em que o motor localiza a boca, os visemas animam essa camada
  durante a fala e mantêm o desenho da expressão.
- Use `tom_voz` na fala quando a história pedir `aguda` ou `grave`.
  A alteração vale para essa fala e mantém a duração do áudio.
  Em `cenas[].objetos_cena`, declare o `objeto` da biblioteca, o intervalo
  e a posição inicial `x`/`y` e final `x_final`/`y_final`.
  A posição é medida pelo centro horizontal e pela base do objeto. `giro`,
  `giro_final` e `altura` são opcionais. O objeto fica onde chegou até o corte.
  Escreva `acao_visual` começando pelo verbo em inglês: `pointing…`, `falling…`,
  `eating…`, `jumping…`, `shouting…`. Veja os movimentos e apelidos em
  `.\estudio.ps1 vetor -Json`.
- Você **não troca** o tipo de arte de um personagem (403 `AJUSTE_SO_JULIO`): muda o
  visual do canal. Se achar que um personagem deveria virar vetor, sugira ao Julio.
- **Personagem e cenário nascem do enredo.** O roteiro declara até 2 `novos_personagens` e
  até 2 `novos_cenarios` por episódio. Na produção, o personagem novo é cadastrado, ganha
  voz e um kit (mesmo corpo, uma expressão por imagem) e é **vetorizado sozinho**: com o
  boneco completo, vira vetor (evento `personagem.vetorizado`). Se a manga encostar no corpo,
  fica imagem e sai `personagem.precisa_axila`: avise o Julio. O cenário novo entra na
  **biblioteca** (Elenco › Cenários, evento `cenario.criado`), é desenhado uma vez e serve aos
  próximos episódios. Prefira sempre um cenário que já existe; cena sem nada especial no
  fundo reaproveita a biblioteca e não paga desenho.
- **Tudo que dá para reaproveitar vai para biblioteca** (regra do Julio):
  - **Objeto na mão** (`"objeto"` na fala: banana, livro, varinha). Objeto novo vai em
    `novos_objetos` (até 3): desenhado uma vez, vetorizado e guardado (evento
    `objeto.criado`). O personagem segura na mão a cena inteira.
  - **Efeito animado** (`"efeito"` na fala): `explosao`, `fumaca`, `poeira`, `estrelas`,
    `suor`, `coracao`, `raio`, `splash`, `brilho`. Feito por código (custo zero), com o som
    junto. No máximo um por cena.
  - **Expressão**: se o roteiro pede uma emoção que o personagem vetor não tem (bravo,
    triste, empolgado…), o estúdio desenha só aquele rosto (no máximo 4 por episódio),
    vetoriza e guarda (evento `expressao.criada`). Sem ela, usa a mais parecida.
  - Veja o que existe em `.\estudio.ps1 vetor -Json` (`objetos`, `efeitos`).
- **Desenho grátis primeiro:** o ComfyUI (placa de vídeo do PC do Julio) é o prioritário; o
  Gemini só entra se ele estiver fora. Se o `diagnostico` mostrar "ComfyUI não está rodando",
  **avise o Julio** (`.\comfyui.ps1 ligar`, ver docs/COMFYUI.md); você não liga nem desliga.
- **Arte do canal vetorizada, por partes.** Passo 1 pronto: as **cabeças**. O estúdio
  separa a cabeça de cada desenho original e vetoriza no traço do canal (categoria
  `cabeça vetorial`, origem `vetorizado` no banco). Cada expressão é uma peça que gira no
  pescoço. Desenho com mão no rosto fica de fora. Quem roda e quem tira uma cabeça
  ("Não usar") é o Julio, no painel (Banco de imagens › Vetorizar a arte).
  Passos 2 a 4 prontos, a partir do desenho neutro: **braço + manga** (por cima da roupa,
  gira no ombro), **roupa** (completa sem as mangas, fechada com linha reta que a manga
  esconde) e **pernas** (atrás da roupa, giram no quadril; a barra esconde o topo; na
  calça, um enchimento do quadril tapa o gancho). Camadas, de trás para a frente:
  quadril → pernas → pescoço → roupa → braços → cabeça. Personagem sem vão entre braço e
  corpo (Tucano) precisa da axila marcada à mão (botão "Marcar axilas", um clique de cada
  lado). **Nos vídeos:** personagem marcado como vetor (Elenco) que tem todas as peças usa
  esse boneco no lugar do vetor simplificado, com os mesmos movimentos da biblioteca
  (vetor/boneco_arte.py); sem as peças, continua o simplificado.
- **O que você pode fazer com a arte:** ver o que cada personagem tem (`arte`, GET
  `/api/agente/vetor/arte`, campo `falta`) e vetorizar **só o que falta** — personagem novo
  (`arte <slug> -Vetorizar`, POST `/api/agente/vetor/arte/{slug}/vetorizar`, 202 + tarefa,
  evento `arte.vetorizada`). Refazer peça que já existe dá 409 `PECA_JA_EXISTE`: é do Julio,
  no painel. Se a tarefa falhar pedindo "marque a axila à mão", avise o Julio: marcar axila e
  tirar cabeça ("Não usar") são só dele. Depois de vetorizar, **mostre** ao Julio (Banco de
  imagens) antes de sugerir que o personagem vire vetor.

**Banco de imagens:** `.\estudio.ps1 banco [-Tipo vetor|imagem] [-Personagem Léo]`
lista tudo o que já foi desenhado, com tipo, categoria, origem (código, vetorizado,
ComfyUI, Gemini), licença, personagem e episódio. Use antes de pedir desenho novo:
muitas vezes já existe.

## 5. O Grok Bot PODE

Ler tudo (menos segredos); criar episódio; escrever, enviar e conferir roteiro; aprovar
`roteiro` e `arte` quando `aprovacoes` permitir e a conformidade não tiver `erro`;
chamar o Desenhista; produzir rascunho; produzir final com os checkpoints aprovados;
agendar; **pedir** publicação; enviar um pedido **já aprovado pelo Julio**; arquivar e
restaurar; coletar o radar; registrar métricas, curva e ficha do experimento; ler as
análises, a conferência dos vídeos, os pedidos do público e os números do TikTok;
**assumir o papel de Gerente de Qualidade ou de Estúdio** e propor melhorias (ver as
seções "Análises, qualidade e público" e "Gerentes do estúdio"); mudar ajustes da lista branca
(`ajustes` mostra quais); cancelar e repetir trabalhos; consultar o banco de imagens
e os movimentos vetoriais.

## 6. O Grok Bot NÃO PODE

- aprovar `previa` ou `publicacao`;
- ler ou usar `ESTUDIO_TOKEN_HUMANO`;
- apagar qualquer coisa (episódio, galeria, canal do radar);
- ler, gravar ou mostrar chaves (`segredos/`, cofre do Windows, `.env`, `youtube-*.json`);
- mudar ajustes fora da lista branca (`feito_para_criancas`, `permitir_marcas`, teto,
  voz, provedor de imagem, aprovações, publicação, YouTube) nem o tipo de arte
  (vetor/imagem) de um personagem;
- usar `--sem-conferir`;
- abrir o painel para a rede ou para a internet;
- disparar mais de um trabalho pesado (a fila já faz um por vez);
- rodar `publicar.py --publico` pelo terminal;
- aprovar pedidos do público, propostas dos gerentes ou enviar ao TikTok (só o Julio, no painel).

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

## Análises, qualidade e público

O que o Grok lê e registra para acompanhar os vídeos depois de publicados. As regras, as
metas e o que cada número quer dizer estão em `docs/ANALISES.md`.

| Rota | Para quê |
|---|---|
| `GET /api/agente/analises` | portal: normal do canal (mediana), × normal de cada vídeo, outliers, prisão de views, diagnóstico de 48 h, degrau da curva com a fala que estava na tela, temas, cadência e bônus |
| `POST /api/agente/metricas` | registrar views, likes, comentários e inscritos por vídeo e dia (frações de 0 a 1) |
| `POST /api/agente/analises/extra` | registrar o que o Studio mostra e a API não traz: **continuaram assistindo**, duração média %, impressões, compartilhamentos, % do feed |
| `POST /api/agente/analises/curva` | registrar a curva de retenção (`[fração do vídeo, retenção]`, pelo menos 5 pontos) |
| `GET` e `POST /api/agente/analises/experimento/{id}` | ficha do experimento: **uma** variável por vídeo, hipótese antes de postar, resultado em D+2 e D+7 |
| `GET /api/agente/episodios/{id}/conferencia` | conferência automática do último render: trocas a cada 10 s, close, tela parada, buracos de som, volume e falas |
| `GET /api/agente/publico/pedidos` | ideias "e se…" dos comentários, agrupadas, e os votos. **Quem transforma em episódio é o Julio** |
| `POST /api/agente/publico/coletar` | ler os comentários dos vídeos publicados e ligar ao episódio os vídeos que o Julio subiu pelo Studio |
| `GET /api/agente/tiktok/estatisticas` | números do TikTok (perfil e vídeos públicos), só leitura |
| `GET /api/agente/radar` e `POST /api/agente/radar/coletar` | virais de outros canais ordenados por × normal do canal; o selo `formato_provado` marca o canal com 2 ou mais vídeos acima de 5× o próprio normal |

**O que o Grok não faz nesta parte:**
- enviar ao TikTok;
- aprovar pedidos do público;
- aprovar propostas dos gerentes;
- publicar.

## Gerentes do estúdio (consultoria)

O Grok pode **assumir o papel** de Gerente de Qualidade ou de Gerente de Estúdio:

**Pelo CLI (mais simples):** `.\estudio.ps1 papeis` → `.\estudio.ps1 contexto -Json > ctx.json` →
`.\estudio.ps1 moldes` → escreva `r.json` com `{resumo, propostas[]}` →
`.\estudio.ps1 relatorio estudio -Arquivo r.json` → `.\estudio.ps1 validar <id>` para cada pilar novo.

**Pela API:**

1. `GET /api/agente/consultoria/papeis`: o foco de cada papel, os tipos de proposta
   (`acao`, `ajuste`, `tema`, `novo_pilar`) e as regras e metas do canal.
2. `GET /api/agente/consultoria/contexto`: o retrato do painel, com as métricas do YouTube e
   do TikTok, a conferência dos vídeos, os episódios recentes, as falhas, os gastos, os
   pedidos do público e os pilares.
3. `POST /api/agente/consultoria/relatorios`, com `{papel, resumo, propostas[], fontes[]}`:
   o relatório completo como gerente. `POST /api/agente/consultoria/propostas` cria uma
   proposta solta.
4. `GET /api/agente/consultoria`: relatórios, pendentes e aprovadas (a fazer).
   `POST /api/agente/consultoria/rodar` pede uma rodada do Gemini (no máximo 1 a cada 6 h).

Outras leituras: `GET /api/agente/pilares` e `GET /api/agente/tiktok/estatisticas`.

**Moldes dos virais e validação de pilar** (ver docs/ANALISES.md, seção 9):

- `GET /api/agente/radar/moldes`: a estrutura do roteiro dos outliers do radar (gancho,
  degraus, virada, molde, o que não copiar). Use o **molde**, nunca o conteúdo, ao propor temas.
- `POST /api/agente/radar/moldes`: quebra até 3 outliers novos. É uma tarefa leve e custa
  centavos de Gemini.
- `POST /api/agente/consultoria/validar/{id}`: busca no YouTube uma proposta de pilar novo e
  grava a nota de demanda, abertura e vídeo curto. Validar **não** aprova.

Ao propor `novo_pilar`, mande `pilar.termos` com 2 ou 3 buscas que o público digitaria.

**Toda proposta nasce pendente. Aprovar, recusar ou marcar como feita é só no painel, pelo Julio**
(Análises › Gerentes). Nenhuma proposta pode mudar as regras do canal (seção 2) nem publicar.
