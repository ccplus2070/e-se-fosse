# Motor de desenho em Python (traço de pena): desenho

Data: 04/12/2026 · Pedido do Julio · Parte 2 de 4 do programa "modelos de vídeo"
(programa: `docs/superpowers/specs/2026-12-03-modelos-de-video-design.md`)

## Intenção

O Julio testou a skill "História em nanquim" (vídeo "a galinha da rainha", em `D:\Youtube\experimentos\galinha-do-prefeito`)
e quer **esse tipo de desenho no nosso estúdio, escrito do zero**: caricatura de traço de pena, cor chapada, luz
dura em diagonal, personagens que mudam de pose e expressão no tempo da fala, cenários com vida no fundo, tudo
desenhado por código (custo zero, mesmo rosto em todo plano). Os modelos "Histórias em nanquim" (parte 3) e
"O que estamos criando?" (parte 4) vão usar este motor.

**A licença da skill proíbe copiar o código, as regras ou os textos dela.** O motor nasce do nosso motor vetorial
(`app/servicos/vetor/`) e de técnica comum de animação; nenhum arquivo da skill é lido, copiado ou parafraseado
no repositório. Nomes de campos, catálogos e textos são nossos.

O que o Julio pediu ao assistir o teste, e que entra desde o começo:
- **legenda mais baixa** (no teste ficava a ~71% da altura);
- **sonoplastia de personagem**: resmungo ("Argh!") quando fica bravo, risada quando ri, feita **pela própria voz
  da personagem** (decisão do Julio: opção A, a mesma voz que narra/fala);
- personagem feminina com cara de mulher (cílios, boca pintada) e nada de repetir a figura da skill/referência;
- objeto na mão preso na mão (no teste, a galinha flutuava ao lado).

## Metas

1. **Estilo "pena"** num motor próprio, feito para esse estilo desde a base:
   - traço de pena: linha que engrossa no meio e afina nas pontas, tinta quase preta (nunca preto puro), linhas
     finas num tom mais quente e meio transparente;
   - cor chapada sem degradê, com **paleta de 4 a 5 cores travada por vídeo**; sombra e luz derivadas dela;
   - luz dura: cada forma dividida em dois tons por uma aresta diagonal;
   - textura de risquinhos/pontos/fileiras curtas (nunca hachura longa), padrões de tecido;
   - grão de papel leve e vinheta no quadro final.
2. **Personagem de caricatura por parâmetros** (ficha de elenco em JSON): corpo (grande, magro, baixo, médio),
   cabeça (largura/altura e o formato de cada faixa: crânio, bochecha, mandíbula, queixo), idade (rugas), nariz,
   olhos, sobrancelha, boca, cabelo, chapéu, bigode/barba, **cílios e boca pintada**, roupa (cor, padrão, gola,
   comprimento). Expressões: neutro, fala, alegria, raiva, choque, tristeza, medo, convencido. Poses com braços e
   mãos (aponta, segura, ergue, cruza os braços, bate, conta…) que entram com uma mola curta, com sobra de
   movimento (o corpo passa um pouco e volta), respiração leve parado e peso no andar. Boca na fala pelos
   fonemas (a lógica de tempo do `vetor/fala.py` é reaproveitada; o desenho da boca é novo, com formas de
   caricatura) e piscar.
3. **Objeto na mão preso à mão**: o objeto segue o osso da mão (posição e rotação), com deslocamento configurável.
4. **Cenários em camadas** (céu, fundo, meio, frente) com peças desenhadas no mesmo traço (paredes, pisos, janela
   com facho de luz, porta, casas, colinas, árvores, cerca, sol, lua, nuvens, estrelas, cofre, mesa, trono…) e
   **vida** animada (poeira, pássaros, estrelas piscando, fumaça, folhas, chuva). Luz do cenário: dia, noite,
   interior com um facho quente. A camada da frente passa desfocada.
5. **Câmera por plano**: tipos de enquadramento (aberto, médio, close, reação, objeto) com zoom e desfoque de
   fundo próprios; empurrão lento contínuo (a câmera nunca para); "soco" de zoom numa palavra; transição sem
   corte seco (borrão ou zoom).
6. **Tudo pendurado no tempo das palavras**: a voz grátis (Edge) devolve o tempo de cada palavra; atos, objetos,
   sons e legenda usam `@palavra` em vez de segundos chutados.
7. **Legenda** de 1 a 3 palavras, amarela com contorno, centrada a **~80% da altura** (não mais baixo: o título
   e os botões do YouTube Shorts cobrem o fim da tela); se o rosto de alguém estiver ali, sobe só o necessário.
8. **Sonoplastia pela voz da personagem**: um ato pode pedir um som de voz (`risada`, `resmungo`, `grito`,
   `suspiro`, `hmpf`, `ufa`, `ai`); o motor gera a interjeição com a **voz daquela personagem** (o mesmo
   provedor/perfil de voz do estúdio; a Edge grátis no Laboratório), entonação da emoção, e mixa abaixo da fala.
   Expressões fortes (raiva, alegria grande) sem som pedido podem ganhar um automaticamente, no máximo 1 a cada
   ~4 s, para não virar barulho. Efeitos que não são voz (baque, chicote, plim) vêm do som sintético que já
   existe.
9. **Conferências do motor** (avisos antes de gastar o render): rosto ou objeto cortado pela borda, mesmo
   enquadramento duas vezes seguidas, plano parado (ninguém muda de pose), troca de imagem a cada ~2–2,5 s,
   segundo personagem reagindo em ≥ 1/4 dos planos, palavras por segundo da voz.
10. **Saídas**: ficha (elenco com expressões + cenários + paleta) em PNG; folha com um quadro por plano em PNG;
    teste de 10 s em 720p; prévia 720p; final 1080×1920 30 fps. O som entra por último (voz + sonoplastia +
    efeitos), mixado como o estúdio já faz (-14 LUFS).
11. **Laboratório no painel** (página do Sistema, igual em todos os modelos): escolher uma cena de exemplo (ou
    colar um JSON de cena), e ver a ficha, a folha de quadros e o teste de 10 s feitos pelo motor, para o Julio
    aprovar o visual antes das partes 3 e 4. Render roda como trabalho da fila (aparece no Monitor), no servidor.

## Não-metas

- Ideias, roteiro com a mesa e produção completa dos modelos novos (partes 3 e 4).
- Mudar o visual do E se fosse? Melhorias dele com o motor (céu passando o tempo, vida no fundo do 2,5D, objeto
  em ação) ficam na **parte 2b**, logo depois desta.
- Publicar qualquer coisa.

## Anti-metas

- Copiar a skill (código, catálogos, textos, nomes de campos, regras escritas).
- Rosto mudando entre planos; personagem que parece com o exemplo da skill.
- Legenda coberta pela interface do Shorts ou em cima de rosto.
- Sonoplastia que vira barulho (som em toda fala).
- Render que derruba o servidor (memória): o motor respeita um limite de processos.

## Restrições

- Python no servidor (container `e-se-fosse-24`), sem GPU, sem navegador. Raster por **resvg** (já usado pelo
  motor vetorial); composição com Pillow/numpy; vídeo com ffmpeg (já no container).
- Custo zero por vídeo (nenhuma IA de imagem). Voz do Laboratório: Edge grátis.
- Determinístico: a mesma cena gera o mesmo vídeo (sorteios com semente por peça).
- Não piorar a suíte (847 testes) nem o motor vetorial atual do E se fosse?.

## Caminhos considerados

O Julio pediu: **"vamos pelo melhor, não pelo mais rápido"**.

- A) Camada de estilo sobre o motor vetorial: mais rápido, mas o esqueleto e as peças de lá foram feitos para
  o boneco do E se fosse?; a caricatura (cabeça por faixas, traço de largura variável, luz em dois tons, poses
  com sobra de movimento) ficaria presa a essas formas. Descartado por qualidade.
- **B) Motor próprio do estilo pena, reaproveitando só as peças neutras (escolhido).** Esqueleto, corpo,
  cabeça, poses, cenário e câmera nascem para este estilo. Reaproveita o que não tem cara: tempo dos fonemas
  (`vetor/fala.py`), curvas de suavização (`vetor/movimentos.py`), raster por resvg, sons sintéticos e mixagem
  do estúdio, voz (`voz.py`). Mais trabalho, resultado melhor, e o motor vetorial do E se fosse? fica intacto.
- C) Animar em JavaScript num navegador invisível: exige navegador no servidor; descartado.

## Como fica

- Pacote novo `app/servicos/pena/`, um arquivo por responsabilidade: `traco.py` (linha de pena, formas,
  diagonal de luz, texturas, padrões), `paleta.py`, `esqueleto.py` (ossos, poses, mola com sobra),
  `cabeca.py` (caricatura por faixas, rosto, expressões, boca de fonema), `corpo.py` (tipos de corpo, roupa),
  `objetos.py` (objetos e mão que segura), `cenario.py` (peças e vida), `camera.py`, `cena.py` (lê e valida o
  JSON da cena, resolve `@palavra`), `conferir.py` (avisos), `quadro.py` (monta um quadro), `render.py`
  (quadros → vídeo, ficha, folha), `sonoplastia.py`.
- Reaproveita sem mudar: tempo dos fonemas de `vetor/fala.py`, suavização de `vetor/movimentos.py`, resvg,
  sons sintéticos, mixagem e `voz.py`. O motor vetorial do E se fosse? não é tocado.
- **Qualidade conferida por olho, não só por teste**: cada etapa do plano que muda o visual termina com uma
  imagem (ficha/folha) que eu olho e mostro ao Julio antes de seguir; a voz final passa pelo whisper que o
  estúdio já tem (fala por fala bate com o texto).
- **Formato da cena** (JSON, nosso): título, voz, paleta, elenco (fichas), cenários, e uma lista de planos;
  cada plano tem a fala, o cenário, o enquadramento, os atores (posição, escala, virado, andar, lista de atos
  `[quando, pose, ajustes, som_de_voz?]`), objetos (posição ou na mão, entrada, movimento) e câmera opcional.
  `quando` aceita fração do plano ou `@palavra` da fala do plano.
- **Voz e tempos**: Edge com marcas de palavra (WordBoundary). Sem marca, cai no alinhamento que o estúdio já tem.
- **Laboratório**: rota `GET /api/laboratorio/exemplos`, `POST /api/laboratorio/render {cena|exemplo, etapa:
  ficha|folha|teste}` (trabalho da fila), arquivos em `dados/laboratorio/<id>/`. Página "Laboratório" no grupo
  Sistema do menu. Pelo menos **2 cenas de exemplo nossas** (uma comédia curta de 2–3 personagens com uma
  personagem feminina e sonoplastia; uma cena de "montagem peça a peça" curta, para a parte 4).

## Fica a critério de quem constrói

- A matemática do traço (largura ao longo da linha, ponta), as cores derivadas, a forma exata das peças.
- O catálogo inicial de peças, objetos e poses (o suficiente para as 2 cenas de exemplo + o que é óbvio).
- Paralelismo do render (processos) dentro do limite de memória do servidor.
- Detalhes visuais da página do Laboratório, no estilo do painel.

## Pronto quando

- As 2 cenas de exemplo geram ficha, folha e teste de 10 s no servidor, pelo Laboratório, sem avisos.
- A personagem feminina parece mulher; objeto na mão preso à mão; legenda a ~80% e fora de rosto; a cena de
  comédia tem pelo menos uma risada e um resmungo pela voz da personagem, abaixo da fala.
- Mesma cena, mesmo vídeo (teste de determinismo); testes para: resolver `@palavra`, conferências (cada aviso),
  posição da legenda, limite de sonoplastia automática, objeto seguindo a mão, validação do JSON da cena.
- Suíte inteira verde; o E se fosse? produz como antes.
