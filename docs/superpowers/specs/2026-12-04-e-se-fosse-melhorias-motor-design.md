# E se fosse? — melhorias com o motor novo (parte 2b)

Data: 04/12/2026. Continua a parte 2 (`2026-12-04-motor-de-desenho-design.md`), que deixou estas melhorias para cá.

## O que o Julio pediu

- As quatro melhorias: **vida no fundo**, **céu passando o tempo**, **objeto em ação**, **sons pela voz da personagem**.
- Nos dois estilos: **2D e 2,5D**.
- **Teste lado a lado** antes de valer: a mesma cena feita do jeito atual e do jeito novo, para ele escolher.
- O visual do E se fosse? **não muda**: as personagens, os cenários da IA, a legenda e o relógio continuam iguais. O traço retrô do motor pena **não** entra aqui (ele é dos canais novos). O que vem do motor é a lógica (tempo, molas, quando tocar um som), desenhada no estilo limpo do E se fosse?.

## Fora do escopo

- Trocar o desenho das personagens ou dos cenários.
- Produzir episódio sozinho: nada é produzido nem publicado sem o Julio aprovar.
- Causos Tortos e O Que Vai Virar? (partes 3 e 4).

## Chave liga/desliga

Tudo entra atrás de uma chave por episódio, `melhorias_motor` (padrão **ligada** depois que o Julio aprovar o lado a lado; até lá, **desligada**). Com a chave desligada, o vídeo sai igual ao de hoje, byte a byte no 2D (teste trava isso). É essa chave que o lado a lado usa.

## 1. Vida no fundo

**2D** (`app/servicos/produtor.py`, novo `app/servicos/vida.py`):
- Uma camada por quadro entre o fundo e os atores, desenhada com Pillow em cima do fundo já recortado pela câmera.
- Por tipo de cenário:
  - externos (rua, recreio, praça): 3 pássaros cruzando o céu, folhas caindo (até 12);
  - internos (sala de aula, casa, quarto, corredor): poeira na luz (até 30 pontinhos claros, bem transparentes);
  - noite: estrelas piscando no alto (só externos);
  - cozinha/fogão quando o cenário tiver: fumaça subindo (usa a mesma regra, opcional pelo tipo).
- Determinística: a posição de cada partícula vem de `semente(i)` e de `t`, nunca de `random` sem semente. O mesmo episódio sai igual duas vezes.
- Discreta: nada passa na frente do rosto de quem fala; a camada fica atrás dos atores e com opacidade baixa (≤ 0,6 para folhas e pássaros, ≤ 0,35 para poeira).
- Custo: no máximo +10% no tempo de render do 2D (medido no teste lado a lado).

**2,5D** (`motor25d/web/motor.js`): já tem nuvens, pássaros, folhas e poeira em `vivo()`. Entra só o que falta: estrelas à noite e fumaça na cozinha, e a quantidade vem do pacote (`vida`: `"normal"` ou `"nenhuma"`), para a chave desligada voltar ao de hoje.

## 2. Céu passando o tempo

O relógio da tela já anda de 8h30 a 18h ao longo do episódio (`relogio_ini`, `relogio_fim` no produtor). O céu passa a seguir esse mesmo relógio:

- **Luz:** um tom por cima do fundo, interpolado entre manhã (frio claro), meio-dia (neutro, sem tom), tarde (dourado) e fim de tarde (laranja-rosado). Força máxima 18% para o cenário da IA continuar reconhecível.
- **Nuvens (só externos):** 3 nuvens brancas e simples andando devagar no alto, na mesma direção o episódio todo.
- Cena com `hora: "noite"` no roteiro não recebe o tom de dia; fica com estrelas.
- Uma função só, `ceu.tom(minutos) -> (r, g, b, forca)`, serve os dois estilos: o 2D aplica no Pillow e o 2D/2,5D compartilham os mesmos números.

**2,5D:** o pacote ganha `ceu`: lista de `{t, cor, forca}` (um ponto por cena). O `motor.js` interpola e aplica na luz ambiente e na neblina (`cena.fog`). Nuvens já existem.

## 3. Objeto em ação

Hoje o objeto desliza em linha reta (`suavizar("inOut")`). Passa a ter uma **ação**:

| ação | o que faz |
|---|---|
| `surge` (padrão) | aparece crescendo com mola (passa um pouco do tamanho e volta) |
| `pulo` | entra pulando em arco e quica 2 vezes até parar |
| `gira` | entra girando uma volta inteira e para com mola |
| `cai` | cai do alto da tela e faz "boing" (achata e estica) ao bater |
| `desliza` | o jeito de hoje (para cenas antigas e para a chave desligada) |

- Campo novo `acao` em cada item de `objetos_cena` (`app/servicos/encenacao.py`). Valor desconhecido ou ausente vira `surge`; com a chave desligada, tudo vira `desliza`.
- As curvas (mola, quique, achatar/esticar) ficam num arquivo só, `app/servicos/mola.py`, usado pelo 2D e copiado em números para o pacote do 2,5D.
- `cai` e `pulo` tocam um som curto ao bater (os que já existem: tombo, plim).
- O roteirista (prompt) aprende o campo `acao` com uma linha e um exemplo.

**2,5D:** hoje o 2,5D não mostra objetos. O pacote ganha `objetos`: `{imagem, ini, fim, x, y, x_final, y_final, altura, acao}`; o `motor.js` desenha cada um como sprite plano (a mesma imagem do 2D) e anima com as mesmas curvas.

## 4. Sons pela voz da personagem

- Reações curtas ditas pela própria personagem: "Argh!" (raiva), risada (alegria), "Ai!" (dor/susto), "Uau!" (surpresa).
- Gatilho: a emoção que o roteiro já marca na fala ou na reação de quem **escuta**. Regras herdadas do motor pena (`pena/sonoplastia.py`, só a lógica):
  - no máximo 1 a cada 4 s no episódio todo;
  - nunca em cima da fala da própria personagem;
  - 6 dB abaixo da fala.
- A voz é a mesma do episódio (o provedor que o estúdio já usa para aquela personagem), com cache por texto+voz para não gerar de novo.
- Entra no `render_audio` do 2D. O 2,5D recebe o mesmo áudio misturado, então ganha os sons sem mudar o `motor.js`.
- Se a voz falhar para um som, o som é pulado (com aviso no log); o episódio não para.

## Teste lado a lado

- Uma rota/trabalho novo `comparar` no painel: escolhe um episódio já roteirizado e uma cena, e faz **dois vídeos curtos** (até 15 s) da mesma cena: chave desligada × chave ligada, nos dois estilos (2D e 2,5D, se o motor do PC estiver ligado).
- Saída: 2 (ou 4) mp4 e uma folha com quadros lado a lado; aparecem no painel para o Julio ver.
- Roda na fila dos pesados, nunca sozinho; não publica nada.
- Depois que o Julio aprovar, a chave `melhorias_motor` passa a vir ligada por padrão. Até lá fica desligada, e os episódios saem como hoje.

## Testes

- Chave desligada: quadro do 2D idêntico ao de hoje (comparação de pixels numa cena fixa).
- Determinismo: o mesmo quadro com a chave ligada sai igual duas vezes.
- Vida: em cena externa aparecem pássaros/folhas; em interna, poeira; nenhuma partícula sobre a caixa do rosto de quem fala.
- Céu: `ceu.tom` dá frio às 9h, neutro ao meio-dia, dourado às 16h, e força ≤ 18%; noite sem tom de dia.
- Objeto: cada ação começa fora/pequena e termina exatamente em `x_final, y_final` com escala 1; `surge` passa de 1 e volta; ação desconhecida vira `surge`.
- Sons: nunca dois em menos de 4 s; nenhum em cima da fala da própria personagem; voz falhando pula o som.
- Pacote 2,5D: tem `ceu`, `objetos`, `vida`; com a chave desligada, `vida: "nenhuma"`, sem `ceu` e sem `objetos`.
- `motor.js` passa no `node --check`.

## Implantação

- 2D: entra no servidor pelo merge de sempre (merge = deploy em até 5 min). Antes do merge, conferir que `/api/trabalhos` não tem trabalho rodando e pedir o OK do Julio.
- 2,5D: o motor do PC precisa ser reconstruído uma vez (`docker compose --profile gpu up -d --build motor25d`).
