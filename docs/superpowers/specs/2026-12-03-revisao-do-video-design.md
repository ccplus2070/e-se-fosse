# Revisão do vídeo e biblioteca de regras do Julio

Data: 03/12/2026. Origem: o Julio assistiu o ep. 15 e apontou fundos vazios, insertos sem sentido
(sol e lua juntos, criança que não é o Léo), cena da sineta sem mostrar a sineta tocando e a voz
da Dona Sônia sem entonação.

## Por quê

O Julio é quem sabe como o vídeo deve ficar. Hoje o que ele observa se perde no chat: o próximo
episódio repete os mesmos erros. Ele quer assistir, anotar ao lado no momento exato, e que essas
anotações ensinem os agentes a fazer os próximos vídeos — inclusive na criação do enredo, não só
na correção.

## Objetivos

- Assistir o vídeo pronto no painel e anotar ao lado, presa ao segundo do vídeo.
- Cada anotação vira uma **regra geral** (biblioteca de regras), que o Julio vê, edita ou desliga.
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

- **(A) A IA transforma cada anotação numa regra geral** — escolhida pelo Julio, junto com a
  marcação "precisa de programação" (pedaço da C).
- (B) Anotação crua em todos os prompts: vaza detalhe do episódio e cresce sem controle.
- (C) Lista só para o Claude resolver no código: certeiro, mas nada melhora sozinho.

## Como funciona

### Tela: aba "Revisão" do episódio (só aparece quando há vídeo pronto)

```
┌──────────┐   Considerações                    [2D | 2,5D]
│  vídeo   │   [Anotar em 0:42]  escreva aqui…
│  9:16    │   0:42 · desenho · Sol e lua juntos não faz sentido…   [regra ✓] [desligar]
│  ▶ 0:42  │        Regra: "Passagem de tempo: sol se pondo e lua subindo; nunca os dois juntos."
└──────────┘   1:05 · voz · Dona Sônia sem entonação.   ⚙ precisa de programação
```

- Seletor 2D / 2,5D quando existirem as duas versões (`short.mp4` e `short-outra.mp4`).
- Focar o campo pausa o vídeo e guarda o segundo; "Anotar" salva. Clicar na anotação leva o vídeo
  ao segundo dela.
- A anotação aparece na hora; a regra chega uns segundos depois (a IA trabalha em segundo plano).
- Editar o texto da regra, desligar, apagar a anotação.

### Anotação → regra

Uma chamada à IA do estúdio (a mesma do roteiro, com a reserva de sempre) recebe a anotação, o
segundo, a fala/cena daquele momento do roteiro e devolve:

- `area`: roteiro | desenho | cenario | animacao | voz | som | outro
- `regra`: uma frase geral, sem nomes do episódio (a não ser personagem fixo do elenco quando
  a regra é dele, ex.: "a voz da Dona Sônia…")
- `para`: quais agentes leem — subconjunto de {ideias, roteirista, mesa, desenhista}
- `programacao`: true quando instrução não resolve (animação nova, efeito, voz de referência)

Se a IA falhar, a anotação fica salva sem regra e com um botão "gerar regra de novo".

### A biblioteca

- Guardada em `dados/revisoes/regras.json` (uma lista; cada item com id, episódio, segundo,
  anotação, área, regra, para, programacao, ativa, criada_em).
- Página "Revisões" no menu (ou em Ajustes): todas as regras, filtro por área, ligar/desligar,
  editar; as "precisa de programação" num grupo separado.
- Limite no prompt: até 12 regras ativas por agente, as mais recentes primeiro (o resto fica
  guardado, aparece com aviso "fora do prompt").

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

Já entram as observações do ep. 15 como anotações desse episódio (fundo branco/vazio; inserto
mostra a ação da fala com o personagem certo; passagem de tempo; voz da Dona Sônia), para o Julio
ver a tela funcionando com conteúdo real.

## Decisões do Claude (o Julio pode corrigir)

- A aba se chama "Revisão" e fica no episódio; a biblioteca fica numa página "Revisões".
- Até 12 regras por agente no prompt.
- Regra nova já nasce **ativa** (o Julio desliga se não servir) — é o que ele pediu: anotou, vale.
- Arquivo JSON, como as lições do X, em vez de tabela nova no banco.

## Fica para o construtor

Layout fino da aba (lado a lado no computador, empilhado no celular), textos dos botões, prompt
exato da conversão em regra, testes.
