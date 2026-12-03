# Revisão do vídeo e biblioteca de regras do Julio

Data: 03/12/2026. Origem: o Julio assistiu o ep. 15 e apontou fundos vazios, insertos sem sentido
(sol e lua juntos, criança que não é o Léo), cena da sineta sem mostrar a sineta tocando e a voz
da Dona Sônia sem entonação.

## Por quê

O Julio é quem sabe como o vídeo deve ficar. Hoje o que ele observa se perde no chat: o próximo
episódio repete os mesmos erros. Ele quer assistir, escrever ao lado o que achou, e que essas
considerações ensinem os agentes a fazer os próximos vídeos — inclusive na criação do enredo, não só
na correção.

## Objetivos

- Assistir o vídeo pronto no painel e escrever ao lado, livremente, o que poderia ser melhor.
- A IA tira do texto **melhorias gerais** (biblioteca de regras), que o Julio vê, edita ou desliga.
- Os agentes consultam a biblioteca: sala de roteiristas (ideias), roteirista, mesa de revisão
  (nota e reescrita), desenhista (cenários e insertos).
- Anotação que nenhuma instrução resolve fica marcada **"precisa de programação"** e vira tarefa
  para o Claude no código.

## Fora deste trabalho (vêm depois, cada um com seu desenho)

Os itens que o ep. 15 mostrou e que são código, não instrução: insertos com a folha do personagem
e conferência de branco/coerência; cenários da biblioteca redesenhados; passagem de tempo animada;
fundo animado no 2,5D; referência de voz expressiva e marcação de entonação no roteiro.

## Anti-objetivos

- Detalhe de um episódio vazando para outro ("a sineta", "o Léo de pijama") como regra.
- Lista que cresce sem controle e lota os prompts.
- Regra entrando sem o Julio poder ver ou desligar.

## Abordagens consideradas

- **(A) A IA transforma as considerações em regras gerais** — escolhida pelo Julio, junto com a
  marcação "precisa de programação" (pedaço da C).
- (B) Anotação crua em todos os prompts: vaza detalhe do episódio e cresce sem controle.
- (C) Lista só para o Claude resolver no código: certeiro, mas nada melhora sozinho.

## Como funciona

### Tela: aba "Revisão" do episódio (só aparece quando há vídeo pronto)

Decisão do Julio (03/12/2026): **nada preso ao segundo do vídeo**. Apontar momento por momento
deixaria as lições presas àquele desenho; o que ele quer é dar a opinião geral e que ela vire
melhoria para os outros vídeos.

```
┌──────────┐   Suas considerações                 (escreva do seu jeito, quantas quiser)
│  vídeo   │   ┌──────────────────────────────────────────────────────────────┐
│  9:16    │   │ O fundo ficou simples demais… A voz da professora não tem…    │
│          │   └───────────────────────────────── [Transformar em melhorias] ─┘
└──────────┘   Melhorias para os próximos vídeos (5 tiradas deste vídeo)
 [2D | 2,5D]    cenário · Cenários nunca têm fundo branco ou vazio…    ativa  editar desligar
                ⚙ animação · Precisa de programação: no 2,5D, coisas do enredo ao fundo…
```

- Vídeo com seletor 2D / 2,5D quando existirem as duas versões (`short.mp4` e `short-outra.mp4`).
- Um campo de texto livre por episódio, salvo sozinho enquanto o Julio escreve.
- "Transformar em melhorias" manda o texto para a IA; as melhorias aparecem embaixo.
  Mandar de novo depois de editar o texto refaz as melhorias **deste** episódio (as de outros
  episódios não mudam); as que o Julio editou à mão ou desligou são mantidas.
- Embaixo do vídeo e do campo, ocupando a **largura toda** (grupos um embaixo do outro,
  pedido do Julio), **"O que os próximos vídeos vão seguir"** (pedido do Julio: ver o conjunto, não a
  lista do episódio): TODAS as instruções valendo, agrupadas por quem segue — Roteiro (roteirista,
  sala de ideias, mesa), Desenho e cenário (desenhista, diretor de arte), Voz e som, e "Esperando
  programação" à parte. O que saiu deste vídeo vem marcado **NOVO** (ou **REFORÇADA** quando
  repetiu uma instrução antiga) e aparece primeiro no grupo; o resto do grupo fica recolhido em
  "+ N instruções". No topo: "14 instruções valendo · 3 novas deste vídeo".
- Editar, desligar e o histórico de cada instrução ficam na página Melhorias (link no fim).

### Considerações → melhorias

Uma chamada à IA do estúdio (a mesma do roteiro, com a reserva de sempre) recebe o texto do Julio,
o resumo do roteiro do episódio e as regras que já existem (para não duplicar: se uma melhoria
repete uma regra antiga, reforça a antiga em vez de criar outra). Devolve uma lista; cada item:

- `area`: roteiro | desenho | cenario | animacao | voz | som | outro
- `regra`: uma frase geral, sem detalhes do episódio (a não ser personagem fixo do elenco
  quando a regra é dele, ex.: "a voz da Dona Sônia…")
- `para`: quais agentes leem — subconjunto de {ideias, roteirista, mesa, desenhista}
- `programacao`: true quando instrução não resolve (animação nova, efeito, voz de referência)

Se a IA falhar, o texto fica salvo e o botão continua lá para tentar de novo.

### Botão "Refazer com as melhorias" (pedido do Julio)

Fica **ao lado** de "Transformar em melhorias" (pedido do Julio). Começa desativado e acende assim que as melhorias deste vídeo saem; se o texto das considerações muda depois disso, apaga de novo até transformar outra vez. Refaz **este** episódio já seguindo a biblioteca:

1. **Roteiro:** a mesma história (título, tema, molde e elenco ficam), mas reescrita pela mesa com
   as regras ativas no prompt, junto com as considerações do Julio deste vídeo. Passa pela nota da
   mesa como sempre.
2. **Fica pendente de revisão** — não produz sozinho (decisão de 03/12/2026). O Julio lê e aperta
   Produzir.
3. **Produção refaz os desenhos:** cenários especiais, insertos e cenas são redesenhados (hoje a
   produção reaproveita o que já existe na pasta). Vozes só se o texto da fala mudou.
4. O vídeo anterior fica guardado como "versão anterior" para comparar, até o novo ser aprovado.

As melhorias "precisa de programação" não mudam nada até o Claude programar; o botão avisa
quais ainda estão pendentes ("3 melhorias entram agora; 2 esperam programação").

### A biblioteca e o histórico (página "Melhorias" no menu)

Pedido do Julio: ver no painel, historicamente, tudo o que foi salvo.

- Duas abas: **Instruções valendo** (o mesmo agrupamento por quem segue, completo, com editar e
  desligar — é a "regra do canal" que vale para todo vídeo novo) e **Histórico**.
- **Histórico: linha do tempo**, mais recente em cima, agrupada por dia. Cada entrada mostra de qual
  episódio veio (link), a área, o texto da regra e o estado (ativa / desligada / precisa de
  programação / programada).
- **Histórico de cada melhoria** (abre ao clicar): criada (de qual vídeo e trecho das
  considerações), editada (texto antes → depois), desligada/ligada, reforçada (outro vídeo
  repetiu a mesma crítica), programada pelo Claude (com o PR), e **quais episódios já foram
  feitos com ela** (o roteiro guarda `regras_julio`).
- Filtros: área, estado, episódio de origem; busca por texto.
- No topo, números simples: ativas, desligadas, esperando programação, vídeos refeitos.
- Cada instrução tem **editar, excluir, histórico** e a chave liga/desliga (pedido do Julio).
  Excluir pede confirmação e tira a instrução da lista e dos prompts de vez; no Histórico fica a
  linha "excluída por você" com o texto, e dali dá para restaurar. Desligar é o "por enquanto".

Arquivos:
- Considerações: `dados/revisoes/consideracoes/<eid>.json` (texto, salvo_em, versões anteriores).
- Regras: `dados/revisoes/regras.json` (id, episodio_origem, area, regra, para, programacao,
  estado, editada_a_mao, criada_em, reforcos).
- Histórico: `dados/revisoes/historico.jsonl` (uma linha por acontecimento: em, regra_id, tipo,
  antes, depois, episodio_id, quem).
- Limite no prompt: até 12 regras ativas por agente, as mais reforçadas e recentes primeiro (o
  resto fica guardado e aparece com aviso "fora do prompt").

### Onde os agentes leem

Um bloco "REVISÕES DO JULIO (siga sempre)" com as regras ativas daquele agente, em:

| Agente | Onde entra |
|---|---|
| Sala de roteiristas (ideias) | `sala_roteiristas._prompt_brainstorm` e `_prompt_juri` |
| Roteirista | `roteirista.montar_prompt`, ao lado de `_bloco_licoes_x()` |
| Mesa (nota e reescrita) | `debate_roteiro.montar_prompt`; o revisor aponta regra descumprida e isso pesa na nota |
| Desenhista | prompts de cenário e inserto em `desenhista.planejar_episodio` |

O roteiro guarda os ids das regras que estavam ativas (`regras_julio`), para comparar depois.

### Primeiras regras

Já entram as observações do ep. 15 como considerações desse episódio (fundo branco/vazio; inserto
mostra a ação da fala com o personagem certo; passagem de tempo; voz da Dona Sônia), para o Julio
ver a tela funcionando com conteúdo real.

## Decisões do Claude (o Julio pode corrigir)

- A aba se chama "Revisão" e fica no episódio; a biblioteca e o histórico ficam na página "Melhorias" do menu.
- Até 12 regras por agente no prompt.
- Melhoria nova já nasce **ativa** (o Julio desliga se não servir) — é o que ele pediu: escreveu, vale.
- Arquivo JSON, como as lições do X, em vez de tabela nova no banco.
- "Refazer" mantém a história e reescreve; não inventa um roteiro novo do zero.
- Refazer redesenha tudo do episódio (não só o que a regra cita): é mais simples e o PC não cobra.

## Fica para o construtor

Layout fino da aba (lado a lado no computador, empilhado no celular), textos dos botões, prompt
exato da conversão em melhorias, testes.
