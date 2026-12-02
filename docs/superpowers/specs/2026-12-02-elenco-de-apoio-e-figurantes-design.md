# Elenco de apoio e figurantes — design

Data: 2 de dezembro de 2026 · Projeto: Estúdio "E Se Fosse?" · Branch: `elenco-de-apoio`

## Intenção

Hoje toda história é vivida pelo mesmo elenco fixo, inclusive quando o enredo pede
outra pessoa. Nos 4 episódios com falas, Léo, Mel e Bolinha aparecem em todos, e o
ep2 põe 6 personagens falando num Short de ~45 s. O Julio quer que **o elenco
principal fique** (o Léo é o protagonista), mas que a história traga **quem o lugar
e o enredo pedem**. Exemplo: o Léo vai comprar peixe. Aparece o **peixeiro**
(coadjuvante, com falas), a **senhora da fila** fala com ele (elenco de apoio) e há
**gente na fila e na feira** (figurantes), que se mexe um pouco. Assim o lugar
parece vivo.

A decisão do Julio: o roteirista passa a conhecer essas possibilidades, o motor cria
os personagens, e para figurantes existem **os três caminhos**. **O roteiro escolhe**
o melhor em cada cena.

## Os quatro níveis de personagem

| Nível | Quem é | Fala? | Como nasce | Fica guardado? |
|---|---|---|---|---|
| **Fixo** | Léo e a turma (Mel, Bolinha, Tucano, Dona Sônia, Seu Jorge, Narrador) | sim | já existe | sim |
| **Coadjuvante** | quem a história precisa para andar (o peixeiro) | sim | `novos_personagens` (já existe) | sim, ligado a um lugar |
| **Apoio** | participação pequena que o enredo usa (a senhora da fila) | 1 ou 2 falas | `novos_personagens` | sim, ligado a um lugar |
| **Figurante** | gente que deixa o lugar vivo | **não** | um dos 3 modos abaixo | depende do modo |

O Seu Tião, criado no ep7, passa a ser **coadjuvante**, com o lugar `escola`.

## Figurantes: três modos, o roteiro escolhe

| Modo | O que é | Quando o roteiro usa | Custo |
|---|---|---|---|
| **`grupo`** | Bonecos vetoriais genéricos **gerados por código** a partir de parâmetros, como o elenco fixo: pele, cabelo, estilo do cabelo, roupa, calça, sapato, porte (adulto, idoso, criança). Ficam menores, atrás do elenco, respirando (`parado`), e de vez em quando fazem um gesto do catálogo (`olhar_de_lado`, `assentir`, `dar_de_ombros`, `acenar`, `andar` quando a cena é de passagem). | Poucas pessoas e perto: fila, sala de espera, ônibus, balcão. **É o padrão.** | Zero desenho de IA |
| **`multidao`** | Uma **camada transparente** com várias pessoas para um lugar e uma hora, desenhada uma vez (ComfyUI primeiro, Gemini de reserva dentro do teto) e guardada na biblioteca de cenários. Fica entre o fundo e os personagens e balança de leve (sobe e desce em ~3 s, com uma pequena diferença entre a esquerda e a direita). | Muita gente e longe: feira cheia, arquibancada, pátio no recreio, show. | 1 desenho por lugar e hora, uma vez só |
| **`criado`** | Um figurante **com cara própria**, que a história inventa, sem voz e sem falas. É vetorizado como o coadjuvante. | Quando a figura importa para a piada ou para o visual (o cliente que leva o último peixe). | 1 vetorização por figurante novo |

Uma cena pode **combinar** modos: multidão ao fundo e 2 do grupo na fila, por exemplo.

## O que muda no roteiro

### Instrução da IA (`roteirista.REGRAS` e `montar_prompt`)
- Sai a frase **"ELENCO DISPONÍVEL (use só estes nomes)"**. Entra o elenco em três blocos:
  1. **Elenco fixo:** a ficha atual. O Léo é o protagonista e **aparece e fala em todo episódio**.
  2. **Elenco de apoio já criado:** coadjuvantes e apoio da biblioteca, com o lugar de
     cada um. "Se a história voltar a esse lugar, prefira quem já existe."
  3. **Como criar:** quando o lugar ou o enredo pedem alguém que não existe (vendedor,
     motorista, cliente, avó), **crie** em `novos_personagens` com a `categoria` e o
     `lugar`, em vez de pôr um personagem fixo nesse papel.
- Orientação sobre figurantes, com os três modos e quando usar cada um (tabela acima, resumida).
- Limite por Short: **no máximo 4 personagens falando**, além do Narrador.

### Esquema JSON
- `novos_personagens[]` ganha `categoria` (`coadjuvante` | `apoio` | `figurante`) e
  `lugar` (o id do cenário ou uma palavra: `feira`, `escola`). Com
  `categoria: "figurante"` não há voz nem bordões.
- Cada cena ganha um campo opcional:

```json
"figurantes": [
  {"modo": "grupo", "quantidade": 3, "acao": "fila"},
  {"modo": "multidao", "densidade": "cheia"},
  {"modo": "criado", "nome": "Cliente Apressado", "acao": "passando"}
]
```

`acao` é um de `parados`, `fila`, `passando`, `plateia`, `conversando`.
`densidade` (só na multidão) é `pouca` ou `cheia`.

### Conferência (`roteirista.conferir` e normalização)
- **Reprova** se o Léo não tiver nenhuma fala.
- **Reprova** se mais de 4 personagens falarem (fora o Narrador).
- Um figurante (de qualquer modo) que aparece em `falas` tem a fala **removida**, com aviso.
- `quantidade` do grupo fica entre 0 e 4. Na câmera `close` os figurantes somem (não disputam o rosto).
- Os limites de criação continuam: até **2 `novos_personagens` falantes** por episódio
  e até **2 figurantes `criado`** por episódio, contados à parte.
- Nome de figurante e de apoio passa pelo mesmo filtro de marcas e nomes de outras obras (regra 19).

## O que muda no motor

### Banco (esquema 10 → 11)
- `personagem` ganha `categoria TEXT DEFAULT 'fixo'` e `lugar TEXT DEFAULT ''`.
- A migração marca os 7 de fábrica como `fixo` e o Seu Tião como `coadjuvante` / `escola`.
- `producao.py` (o bloco "personagens novos") grava `categoria` e `lugar`.
  Para `figurante` não chama `voz.escalar_personagem`.

### Grupo de figurantes (`vetor/figurantes.py`, novo)
- `gerar(semente, quantidade, porte)` devolve fichas no formato do `ELENCO` de
  `vetor/personagens.py`, com paletas fechadas de pele, cabelo e roupa e os estilos de
  cabelo que já existem. A **semente** é o id do episódio mais o id da cena, então o
  mesmo episódio sempre sai igual e cada episódio veste o grupo de outro jeito.
- Paletas mais apagadas que as do elenco (menos saturação), para não roubar o olhar.
- Os nomes internos (`figurante-3`) nunca aparecem em legenda nem etiqueta.

### Camada de multidão (`elenco_dinamico.preparar_multidoes`, novo)
- Para cada `(cenario, hora, densidade)` usado com `modo: multidao` e ainda sem
  imagem: desenha uma vez, recorta o fundo (transparente) e guarda em
  `dados/cenarios/<id>/multidao-<hora>-<densidade>.png`.
- A instrução de imagem é a inversa da do cenário: "only people, back and side views,
  small, no faces in focus, transparent / plain background, canal style".
- Passa por `gastos.conferir_teto` como qualquer imagem paga, com o ComfyUI primeiro.
- Se falhar, a cena segue sem a camada (aviso no laudo), sem derrubar a produção.

### Montagem do quadro (`produtor.py` e `montagem.compor_quadro`)
Ordem das camadas: **fundo → multidão → figurantes (grupo e criado) → elenco → textos.**
- Os figurantes entram como atores comuns, com `altura_rel` ≈ 0,6 da do elenco,
  `y_rel` um pouco acima (mais ao fundo) e **sem** `etiqueta` nem `contorno`.
- Posições pela `acao`: `fila` alinha em diagonal atrás de quem está na frente,
  `passando` usa `andar` com `dx`, `plateia` espalha numa linha, `parados` e
  `conversando` ficam em pares olhando um para o outro.
- Eles não podem cobrir o rosto de um personagem do elenco nem a faixa da legenda.
  Usa as `ocupadas` que o `compor_quadro` já calcula: o figurante é posto antes e,
  se colidir, vai para o lado ou sai.
- **Desempenho:** o `parado` é um loop de 3,2 s. Os quadros de cada figurante são
  renderizados **uma vez** por episódio (cache por figurante, movimento e quadro) e
  reaproveitados. Meta: o render de rascunho de um Short **não fica mais de 15% mais lento**.

### Conferência do vídeo e laudo
- O laudo de produção registra, por cena, os figurantes e o modo usado.
- A conferência do vídeo existente (ritmo, close, tela parada) não muda.
  Os figurantes não contam como "quem fala" no corte de câmera.

## Objetivos, não objetivos e anti-objetivos

**Objetivos**
- A história traz quem o lugar e o enredo pedem, com o Léo sempre no centro.
- Figurantes com um pouco de movimento nos três modos, escolhidos pelo roteiro.
- Coadjuvantes e apoio guardados por lugar e reaproveitados.

**Não objetivos (agora)**
- Voz ou fala de figurante, e boca sincronizada para eles.
- Rodízio automático do elenco fixo (fica para outra conversa, se os episódios ainda parecerem repetidos).
- Mudar a seção 2 de `docs/PROMPT-AGENTES.md` (regras do canal): proibido pelo pedido 001.

**Anti-objetivos (falhou, mesmo que funcione)**
- Figurante que rouba a atenção, cobre rosto ou legenda, ou deixa a cena poluída.
- Gasto acima do teto diário, ou o Gemini usado quando o ComfyUI está no ar.
- Personagem que lembra outra obra (regra 19).
- Short que fica visivelmente mais lento para renderizar.

## Abordagens consideradas

1. **Grupo fixo de bonecos genéricos.** Movimento bom e custo de desenho zero (gerado
   por código). Os rostos se repetem entre episódios, compensado pela roupa trocada.
2. **Camada de multidão por lugar.** Barata de programar e com a cara do lugar.
   Movimento em bloco, e cada lugar novo pede um desenho.
3. **Figurante criado pela história.** Cara própria. É o mais caro.

**Escolha do Julio:** os três, com o roteiro decidindo por cena. O grupo é o padrão,
a multidão serve para muita gente ao longe e o criado fica para quando a figura importa.

## Entregas (um PR por item, cada um com testes e a suíte verde)

1. **Níveis e roteiro:** banco 11 (`categoria`, `lugar`), instrução em três blocos,
   esquema com `categoria` e `lugar`, conferência (Léo fala, no máximo 4 falando,
   figurante sem fala) e o bloco "personagens novos" sem voz para figurante.
2. **Figurantes em grupo:** `vetor/figurantes.py`, o campo `figurantes` nas cenas,
   posições por `acao`, camadas, desvio de rosto e legenda, cache de quadros.
3. **Multidão:** `preparar_multidoes`, a biblioteca por cenário, a camada com balanço e a reserva sem camada.
4. **Figurante criado:** vetorização sem voz e o limite de 2 por episódio.

## Decisões minhas (para o Julio conferir)

- O Léo **fala** em todo episódio (o roteiro é reprovado se não falar), e no máximo 4 falam por Short.
- O figurante `criado` tem um limite **próprio** de 2 por episódio, fora dos 2 falantes.
- Coadjuvante e apoio guardados por `lugar`. O roteiro só **recebe a sugestão** de
  reaproveitar e não é obrigado.
- Na câmera `close` não há figurantes, e eles não entram nas capas.
- O limite de 4 falando vale para o Short. No formato longo (14 cenas) o limite é 6.
- O grupo de figurantes sai **mais apagado** que o elenco.
- Meta de desempenho: no máximo +15% no render de rascunho.
- Ordem de entrega: níveis e roteiro → grupo → multidão → criado.

## Fica com quem for construir

- As paletas exatas, os estilos de cabelo do grupo e as posições finas por `acao`.
- A técnica de recorte da camada de multidão (fundo chapado e remoção, ou geração com transparência).
- O ajuste do balanço da multidão (amplitude e período).
- O texto exato da instrução da IA, desde que cubra os pontos acima e passe na conferência atual.
