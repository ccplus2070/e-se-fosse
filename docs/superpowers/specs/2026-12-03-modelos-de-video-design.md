# Modelos de vídeo no painel: desenho

Data: 03/12/2026 · Pedido do Julio · Parte 1 de 4

## Intenção

O Julio quer produzir, no mesmo canal (o E se fosse?), três **modelos de vídeo** bem diferentes, cada um com o
próprio jeito de escrever e de desenhar ("cada um com suas próprias skills"):

1. **E se fosse?** (o de hoje): desenho do ComfyUI + 2,5D.
2. **Histórias em nanquim** (nome provisório): história de comédia em caricatura de traço de pena e cor chapada,
   desenhada por um motor nosso em Python. Inspirado no que a skill "História em nanquim" entrega, mas **escrito
   do zero** (a licença da skill proíbe copiar o código ou as regras dela).
3. **O que estamos criando?** (nome provisório): junta peça com peça ("H2O + cálcio + penas + enxergar a 3 km…")
   e no fim revela: "Incrível… criamos uma ÁGUIA!". Para qualquer pessoa: curiosidade **verdadeira**, a graça de
   adivinhar e uma pitada de humor (o humor fica na narração e nas reações, nunca no fato). Cria bichos, objetos,
   comidas, fenômenos, lugares.

Por enquanto **não haverá canais novos**: os três saem no E se fosse?. Mais tarde, um modelo poderá ganhar canal
próprio; o painel já fica preparado para isso.

Todos seguem os **critérios anti-desmonetização** que o Julio colou (conteúdo inautêntico: vídeo em massa,
repetitivo, com cara de fábrica): variação real, direitos, avisos do YouTube, ritmo.

## O programa inteiro (uma parte de cada vez, cada uma com desenho próprio)

1. **Painel com modelos** (este documento): seletor na barra lateral, episódio com modelo, agenda alternando,
   cartão "Antes de publicar".
2. **Motor de desenho em Python**: caricatura, traço de pena, cor chapada, poses e expressões no tempo da fala,
   cenários com vida no fundo. Base: o motor vetorial que já existe (`app/servicos/vetor/`). Roda no servidor,
   sem o PC da noite.
3. **Modelo Histórias em nanquim** (ideias, roteiro, ficha, folha de quadros, render).
4. **Modelo O que estamos criando?** (ideias, fatos conferidos, peças, revelação).

Depois da parte 2, um teste lado a lado: um episódio do E se fosse? feito com o motor novo × o atual. O Julio
decide se o E se fosse? passa a usar o motor (pediu: "atualiza o motor para o nosso atual se isso for melhor").
Partes do motor que servem ao E se fosse? sem trocar o visual (céu passando o tempo, vida no fundo, objeto em
ação) entram nele já na parte 2.

## Metas da parte 1

- Na barra lateral, **um seletor de modelo** no topo. Trocar o modelo troca o painel inteiro: menu, ideias,
  episódios, melhorias, Hoje.
- Todo episódio sabe **de qual modelo é**. Os de hoje são todos do E se fosse?.
- **Melhorias por modelo**: as considerações da Revisão viram instruções do modelo daquele episódio; os agentes
  de um modelo só leem as instruções dele.
- **Agenda única do canal**, mostrando o modelo de cada vídeo, e alternando os modelos.
- **Cartão "Antes de publicar"** na aba Publicar de todo episódio, com a lista anti-desmonetização; o que dá para
  conferir sozinho já vem conferido.
- O E se fosse? continua funcionando exatamente como hoje.

## Fora da parte 1 (não-metas)

- Desenhar, escrever ou produzir vídeos dos modelos novos (partes 2 a 4). Na parte 1 eles aparecem no seletor
  como **"em construção"**: dá para escolher, o menu muda, e as telas dizem o que vai chegar.
- Contas de YouTube por modelo / canais novos (ficam preparados, não feitos).
- Mudar o visual ou o fluxo do E se fosse?.

## Anti-metas (falharia mesmo funcionando)

- Um modelo "vazar" no outro: instrução do nanquim aparecendo no roteiro do E se fosse?, ou a lista de episódios
  misturando modelos sem dizer.
- O canal postar mais por dia por ter mais modelos. O limite de postagens é **do canal**, somando os três.
- Publicar sem passar pelo "Antes de publicar".

## Restrições

- Uma instalação, um banco SQLite, um login (decisão do Julio: painel único).
- Nada publica sem o Julio aprovar; nada produz sozinho (regras de sempre).
- Container reinicia no deploy: não subir com produção rodando.
- Testes: `pytest -q -p no:cacheprovider testes` (808 passando hoje) continuam passando.
- app.js e estilo.css em CRLF; .py em LF.

## Caminhos considerados

- **A) Modelo como peça que encaixa no painel atual (escolhido pelo Julio).** Cada episódio tem `modelo`; cada
  modelo é um pacote em código com nome, ícone, menu e os ganchos de ideias, roteiro e produção. Agenda,
  Melhorias, Revisão e "Antes de publicar" valem para todos sem refazer.
- B) Cada modelo como um programa separado que o painel chama: mais isolado, mas três instalações e três
  atualizações; não compensa para um canal só.
- C) Modelos novos também no ComfyUI + 2,5D: descartado; repete os problemas do ep. 15 (rosto que muda, boca
  parada), que é o motivo do motor em Python.

## Como fica (parte 1)

### Registro de modelos
`app/servicos/modelos.py` com um dicionário `MODELOS`, chave = id curto:

| id | nome | ícone | estado | nome dos vídeos | menu do Estúdio |
|---|---|---|---|---|---|
| `e-se-fosse` | E se fosse? | filme | pronto | Episódios | Hoje, Ideias, Episódios, Melhorias, Agenda |
| `nanquim` | Histórias em nanquim | pena | em construção | Histórias | Hoje, Ideias de história, Histórias, Melhorias, Agenda |
| `criando` | O que estamos criando? | frasco | em construção | Vídeos | Hoje, Ideias do que criar, Vídeos, Melhorias, Agenda |

Cada modelo também diz quais páginas de **Acervo** mostra (E se fosse?: Elenco, Galeria, Banco de imagens, Som;
os novos: Som por enquanto; Elenco/Cenários/Peças chegam nas partes 3 e 4). **Sistema** (Monitor, Integração,
Ajustes) e **Canal** (Análises) são iguais em todos. `GET /api/modelos` devolve a lista para o painel. O nome
"em construção" muda para "pronto" quando a parte do modelo chegar.

Ganchos por modelo (definidos na parte 1, usados nas partes 3 e 4): `ideias`, `escrever_roteiro`, `produzir`.
Para o E se fosse? eles apontam para o que já existe (sala de roteiristas, `episodios.escrever_roteiro`,
`producao.produzir_episodio`). Para os em construção, chamar um gancho devolve erro 409 "MODELO_EM_CONSTRUCAO".

### Banco
- `episodio.modelo TEXT NOT NULL DEFAULT 'e-se-fosse'` (pela migração de colunas que já existe em `banco._migrar`).
- `pedido_publicacao` não muda.
- Nova tabela `checagem_publicar(episodio_id, item, marcado_em, PRIMARY KEY(episodio_id, item))` para os itens
  que o Julio marca à mão.

### Painel
- Barra lateral: o seletor no topo (mock aprovado: `mock_canais.html`, lendo "modelo" onde está "canal"). Mostra
  ícone, nome, uma linha do estilo e quantos vídeos daquele modelo estão na fila. O modelo escolhido fica guardado
  no navegador (localStorage, com try/catch) e também vai na URL (`#/episodios?modelo=nanquim`), para um link
  abrir o modelo certo.
- Menus vêm do registro, não mais de `MENU_V1/V2` fixos (o V1 continua existindo para quem usa).
- Episódios, Hoje e Ideias filtram pelo modelo escolhido (`?modelo=` nas rotas de lista). Criar episódio usa o
  modelo escolhido.
- Telas de modelo em construção: um aviso simples "Este modelo chega na parte N" com o que ele vai fazer.
- **Agenda**: continua uma só (é do canal); cada vídeo ganha a etiqueta do modelo.
- **Análises**: um filtro "todos / por modelo".

### Melhorias por modelo
- `revisoes.json` ganha `modelo` em cada regra (as de hoje = `e-se-fosse`).
- `revisoes.aplicar` grava o modelo do episódio; `bloco_prompt(para, modelo)` e `ids_ativos(para, modelo)`
  filtram pelo modelo. Os chamadores atuais passam `e-se-fosse`.
- A página Melhorias mostra só as do modelo escolhido.

### Agenda alternando
Hoje `agenda.proximo_horario` pega a primeira vaga livre. Passa a receber o modelo do vídeo e **pula uma vaga**
quando ela deixaria **3 dias seguidos do mesmo modelo** e existe vídeo de **outro modelo pronto esperando vaga**.
Sem outro modelo pronto, continua pegando a primeira vaga (não abre buraco na fila de 7 dias). O limite do canal
não muda: 1 Short por dia + os longos nos dias de longo, somando todos os modelos.

### Cartão "Antes de publicar"
Na aba Publicar de cada episódio, acima do "Aprovar publicação". Itens (a lista do Julio):

| Grupo | Item | Como confere |
|---|---|---|
| Variação | Roteiro escrito ou revisado por você | sozinho: roteiro aprovado por você (checkpoint de roteiro) |
| Variação | Não é o mesmo de outro vídeo com palavra trocada | sozinho: molde (estrutura/abertura/final) diferente dos 3 últimos do mesmo modelo e título não parecido |
| Variação | Cenas, cenário ou personagens mudam | sozinho: cenários e elenco não idênticos ao vídeo anterior do mesmo modelo |
| Variação | Quem visse 3 vídeos diria que são diferentes | à mão |
| Direitos | Música e efeitos feitos em código ou com licença | sozinho: licença da trilha e dos efeitos (biblioteca de som / som sintético) + regra 19 da conformidade (vozes e desenhos) |
| Direitos | Sem trecho de vídeo de outro canal | sozinho: tudo é gerado pelo estúdio |
| Direitos | Sem logo ou personagem de outra empresa | sozinho: regra 2 da conformidade (marcas) |
| Avisos | "Feito para crianças" correto | sozinho: Ajustes › Canal (público 10–16 = não) |
| Avisos | Aviso de conteúdo sintético | sozinho: "não precisa: animação claramente desenhada" |
| Avisos | Título e capa mostram o que o vídeo tem | à mão |
| Ritmo | Não estou postando em massa | sozinho: no dia agendado, o canal não passa do limite (somando os modelos) |

Estados de cada item: conferido ✓ · precisa de você ☐ (caixinha) · problema ✗ (com o motivo). **"Aprovar
publicação" fica desligado** enquanto houver ✗ ou caixinha sem marcar. As marcas à mão ficam em
`checagem_publicar` e valem para aquele vídeo (se o vídeo for refeito, as marcas são apagadas). A conferência
fica em `app/servicos/antes_de_publicar.py` com `conferir(eid) -> {itens, pode_aprovar}`; rotas
`GET /api/episodios/{eid}/antes-de-publicar` e `PUT …/antes-de-publicar/{item}` `{marcado: bool}`. A rota de
aprovar publicação também confere `pode_aprovar` (o botão desligado não é a única barreira).

## Fica a critério de quem constrói

- Nome exato das funções internas e a forma de passar o modelo nas rotas (query string ou corpo), mantendo as
  rotas atuais funcionando sem o parâmetro (= `e-se-fosse`).
- O desenho visual fino do seletor e do cartão, seguindo o estilo do painel e o mock aprovado.
- O limiar de "título parecido" (ex.: mesmas 3 primeiras palavras ou semelhança alta).

## Pronto quando

- O seletor troca o painel inteiro; E se fosse? igual a hoje; modelos novos mostram "em construção".
- Episódios, Melhorias e Hoje respeitam o modelo; agenda mostra a etiqueta e alterna.
- "Antes de publicar" aparece em todo episódio, confere sozinho o que dá e trava a aprovação até tudo ok.
- Testes novos para: modelo padrão dos episódios antigos, filtro por modelo, melhorias por modelo, agenda
  alternando (com e sem outro modelo pronto), cada item automático do "Antes de publicar" e a trava na rota.
