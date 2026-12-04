"""O roteirista do canal: a IA escreve o episódio inteiro e decide tudo.

Dado um tema (ou nem isso), devolve o roteiro pronto no formato que o produtor
consome: cenas, falas, elenco, câmera, cenário, palavra-chave, onomatopeia,
pergunta ao público, gancho e as três capas.

Dois caminhos, escolhidos em Ajustes:
  cli  roda `claude -p` e usa a assinatura que você já paga (padrão)
  api  usa a chave da Anthropic
"""
from __future__ import annotations

import asyncio
import json
import re
import shutil
from typing import Any

from .. import config
from . import elenco_audio, marcas, pilares, serie, variacao

CENARIOS_VALIDOS = ["sala-de-aula", "corredor-escola", "recreio", "rua", "casa", "quarto", "praca"]
EMOCOES = ["neutro", "feliz", "panico", "surpresa", "triste", "bravo", "empolgado"]
CAMERAS = ["close", "medio", "aberto"]

# Elenco de apoio e figurantes. O fixo é o elenco do canal; coadjuvante e apoio
# nascem das histórias e ficam guardados com o lugar (o peixeiro é da feira);
# figurante não fala. Em cada cena o roteiro escolhe como pôr gente ao fundo.
PROTAGONISTA = "Léo"
CATEGORIAS_NOVAS = ("coadjuvante", "apoio", "figurante")
MAX_NOVOS_FALANTES = 2
MAX_FIGURANTES_CRIADOS = 2
MODOS_FIGURANTE = ("grupo", "multidao", "criado")
ACOES_FIGURANTE = ("parados", "fila", "passando", "plateia", "conversando")
DENSIDADES_MULTIDAO = ("pouca", "cheia")
MAX_GRUPO = 4
MAX_FALANTES = {"short": 4, "longo": 6}
# Diálogo de desenho: frases curtas, mas inteiras (até 10 palavras), que respondem
# à fala anterior. O limite de 1 a 4 palavras virou frase solta sem sentido (ep 12,
# 02/12/2026). Narrador lê o título em até 12; 14 é o teto da legenda na tela.
MAX_PALAVRAS_DIALOGO = 10
MAX_PALAVRAS_NARRADOR = 12
MAX_PALAVRAS_FALA = 14


class ErroRoteiro(RuntimeError):
    pass


class IdeiaDescartada(ErroRoteiro):
    """A mesa deu nota abaixo de 8 mesmo depois das reescritas: o roteiro não é salvo."""


class RoteiroReprovado(ErroRoteiro):
    """O provedor respondeu, mas a conferência do roteiro reprovou a resposta."""


# --------------------------------------------------------------------------- #
# As regras do canal, que a IA tem de seguir
# --------------------------------------------------------------------------- #

REGRAS = """\
REGRAS DO CANAL (obrigatórias)
- Público de 10 a 16 anos. Português do Brasil, frases curtas, linguagem de escola.
- Humor leve. Sem violência, sem palavrão, sem susto, sem tema adulto.
- TOM: HUMOR DE 5ª SÉRIE. O objetivo é a criança dar RISADA, não achar "inteligente".
  Besteira assumida, do jeito que a turma do fundão conta no recreio:
  * tombo, escorregão, cara na porta, cadeira que quebra (ninguém se machuca de verdade);
  * vergonha na frente da turma: voz que desafina, calça rasgada, falar "mãe" para a professora;
  * nojinho leve: pum na hora do silêncio, arroto, chulé, meleca, baba, lancheira podre;
  * exagero absurdo: o pum que derruba a sala, a fila que dá volta no planeta;
  * alguém sendo burro com toda a confiança, e o plano dando MUITO errado;
  * piada que repete e cresce (a mesma desgraça três vezes, cada uma pior);
  * trocadilho bobo e apelido de zoação entre amigos (sem humilhar ninguém de verdade).
  Frase que só informa ("Missão noventa e nove!") não é piada. Cada cena precisa de um
  momento em que dá para rir alto, e o final é a besteira MAIOR do vídeo.
- NUNCA incentivar compra nem pedir dinheiro (nada de "me dá dinheiro", "compra isso").
- Nenhuma marca registrada na fala nem na descrição visual. Nada de logo ou arte oficial.
- Mostrar, não narrar: pelo menos 60% das falas são de personagens, não do narrador.
- O primeiro quadro ("quadro0") dura no máximo 1 segundo; o que ele mostra segue o MOLDE.
- A primeira fala entra em seguida, sem cartela longa: o vídeo tem de começar acontecendo.
- O título do feed ("titulo_feed") não começa com "E se", tem até 50 caracteres e nenhum #;
  o formato dele segue o MOLDE.
- Nada de "inscreva-se" no meio do vídeo, nem "obrigado por assistir" no fim, nem
  aviso de que o vídeo vai acabar: quem assiste vai embora nesse segundo.
- Quem chega pelo feed entende a situação em 1 segundo; a abertura, a estrutura e o
  final seguem o MOLDE DESTE EPISÓDIO, que vem mais abaixo e muda a cada vídeo.
- Tema com porta de entrada: UMA pessoa que todo mundo conhece (mãe, pai, avó,
  professora, irmão, vizinho) + UM verbo simples. Quem não é do nicho tem de
  entender a graça sem explicação; nada de piada que só gamer entende.
- Quando o MOLDE pede comentário, ele é UMA palavra em MAIÚSCULA ligada à piada
  ("Comenta PASTEL"), de preferência como brincadeira da própria história.
- Cada cena tem no máximo 3 personagens e de 3 a 5 falas.
- HISTÓRIA PRIMEIRO, contada pela imagem (o "descricao_visual" de cada cena):
  * cena 1 mostra a VONTADE do personagem principal com o corpo, sem explicar
    (barriga roncando, olho grudado no pastel, mão no bolso contando moeda);
  * o problema do título vira PIADA VISUAL que cresce: a fila dá curvas pelo pátio,
    a câmera vai até o vendedor e volta, o relógio gira, dia vira noite, crescem barba e teia;
  * mostre o tempo passando na imagem (relógio rodando, sol e lua, calendário voando);
  * o final RESPONDE à vontade da cena 1 com uma virada: chega a vez dele e acabou,
    o último da frente leva o último pastel, a cantina fecha na cara dele.
  Exemplo de estrutura (não copie o tema): "E se a fila da cantina nunca andasse?" →
  barriga roncando no fim de uma fila enorme → fila em curvas, câmera vai e volta →
  relógio girando, dia e noite → finalmente chega a vez → "Acabou!" e a porta fecha.
- A CENA NÃO É SÓ PERSONAGEM + FUNDO. Use tudo o que faz a piada ser vista:
  * "insertos": quadros desenhados de uma SITUAÇÃO, que cortam a cena por 1 a 2,5 s
    (a fila dando curvas pelo pátio vista de cima, o relógio da parede girando,
    close da barriga roncando, o sol e a lua passando pela janela, a placa FECHADO
    batendo na cara). Até 2 por cena, só quando ajudam a piada;
  * "objetos_cena" e "novos_objetos": coisas que entram, caem, voam ou crescem na cena;
  * "efeito", "onomatopeia" e "palavra_chave" no momento do soco.
  O vídeo inteiro continua entre 35 e 60 segundos: inserto não é enfeite.
- DIÁLOGO DE DESENHO ANIMADO, com TIRADAS e ZOAÇÃO, não frases soltas:
  * bate-volta: um provoca, o outro devolve com uma tirada esperta; zoar o amigo
    (sem humilhar) é o que faz rir;
  * cada fala RESPONDE à fala anterior (pergunta → resposta, ideia → reação, exagero → réplica);
  * os personagens conversam ENTRE SI sobre o problema da história; ninguém fala sozinho para o nada;
  * só ouvindo, sem ver a imagem, dá para entender o que está acontecendo e por quê;
  * cada cena tem UMA piada completa: preparação numa fala, a graça (a tirada) na seguinte;
  * prefira a resposta inesperada à óbvia ("Já escureceu!" → "Relaxa, amanhã é sábado.");
  * cada personagem fala do seu jeito (o da ficha): um exagera, outro é o pé no chão, outro reclama.
- Fala de personagem: frase curta e inteira, de 3 a 10 palavras. Uma reação de 1 ou 2
  palavras ("Oi?!", "Sério?") só quando responde a algo que acabou de ser dito.
  Nada de frase pela metade, nem fala que muda de assunto sem motivo.
- O narrador lê o título e fecha o pedido de comentário: até 12 palavras.
- VARIE A FÓRMULA de um episódio para o outro (vídeo com cara de fábrica é o que o
  YouTube desmonetiza como conteúdo repetitivo): mude a escada (dias, tentativas,
  plano A/B/C, contagem regressiva, mentira que cresce, troca de papéis), quem
  conta a piada final, a palavra do comentário e o jeito de abrir.
- A escalada tem degraus: marque "capitulo" em cada cena ("DIA 1", "TENTATIVA 2",
  "PLANO B", "10 MINUTOS DEPOIS"…), sem repetir o tipo de degrau dos últimos episódios. O lugar só
  muda quando a história explica (alguém diz por que agora estão ali); prefira 2 ou 3
  lugares no vídeo inteiro a um lugar novo por cena.
- Cada fala tem no máximo 14 palavras: é o teto da legenda na tela.
- Quando o enredo altera a voz, marque "tom_voz" como "aguda" ou "grave" em cada
  fala afetada. Omita o campo quando volta ao normal. Toque de campainha é efeito
  sonoro. Se ela disser palavras, escreva a fala da campainha como personagem.
- Toda fala tem uma ação física visível no campo "acao_visual" (em INGLÊS, até
  12 palavras): "eating a banana", "pointing at the door", "falling backwards".
  Se o personagem come uma banana, ele aparece COMENDO a banana, não só falando.
  Comece pelo verbo, um destes quando der: eating, drinking, running, jumping,
  falling, shaking, laughing, crying, sleeping, pointing, hiding, grabbing,
  writing, throwing, pushing, hugging, dancing, shouting. A ação é DESTA fala e
  deste personagem — nunca copie a descrição da cena.
- A mascote Bolinha (vira-lata) aparece em pelo menos uma cena. Ela só late: "Au au!", "Au… plim!".
- A última cena é a virada da piada e tem "piada": true.
- Preencha sempre "pergunta" (resposta de uma palavra) e "gancho"; quem decide se o vídeo
  termina nelas é o MOLDE.
"""

ESTRUTURA = """\
Responda SOMENTE com um JSON válido, sem comentário e sem texto fora do JSON:

{
  "titulo": "E se ... ?",
  "titulo_feed": "a SITUAÇÃO em uma frase, sem começar com 'E se'",
  "pilar": "<repita o PILAR escolhido>",
  "mascote": "Bolinha",
  "hud_rotulo": "PALAVRA CURTA EM MAIÚSCULA que conte o progresso",
  "quadro0": {"texto": "TÍTULO CURTO EM MAIÚSCULA", "personagem": "<nome>",
              "emocao": "panico", "duracao": 0.9},
  "cenas": [
    {"id": 1,
     "cenario": "<um de: {CENARIOS}, ou o id de um cenário novo declarado em novos_cenarios>",
     "hora": "dia|tarde|roxo|noite",
     "ambiente_sonoro": "<opcional: escola|sala-de-aula|recreio|rua|casa|praca|quarto|noite>",
     "camera": "close|medio|aberto",
     "descricao_visual": "o que acontece na cena, uma frase em português",
     "arte": [{"personagem": "<nome>",
               "desenho": "IN ENGLISH: how this character looks in this scene, including "
                          "any transformation the story gives them (three arms, castle "
                          "towers on the shoulders, a door on the belly) and the objects "
                          "they carry. One sentence."}],
     "personagens": [{"nome": "<nome>", "emocao": "<um de: %(emocoes)s>"}],
     "acoes": [{"personagem": "<nome>", "movimento": "andar", "inicio": 0.1,
                "fim": 0.55, "dx": 0.25}],
     "figurantes": [{"modo": "grupo|multidao|criado", "quantidade": 3,
                     "acao": "parados|fila|passando|plateia|conversando",
                     "densidade": "<só na multidao: pouca|cheia>",
                     "nome": "<só no criado: o nome declarado em novos_personagens>"}],
     "objetos_cena": [{"objeto": "<id da biblioteca>", "inicio": 0.2, "fim": 0.8,
                       "x": 0.4, "y": 0.8, "x_final": 0.65, "y_final": 0.9, "acao": "cai"}],
     "falas": [{"personagem": "<nome>", "texto": "fala curta",
                "emocao": "<emoção>",
                "tom_voz": "<normal|aguda|grave; use quando o enredo muda a voz nesta fala>",
                "intensidade": "<1 a 5: 1 contido, 3 animado, 5 explosão de desenho animado>",
                "ritmo": "<lento|normal|rapido>",
                "enfase": "<a UMA palavra da fala que deve estourar (opcional)>",
                "acao_visual": "o que o corpo faz, em INGLÊS: eating a banana",
                "objeto": "<opcional: id do objeto na mão: {OBJETOS} ou um de novos_objetos>",
                "efeito": "<opcional: {EFEITOS}>"}],
     "insertos": [{"depois_da_fala": "<índice da fala (0 = depois da primeira; -1 = antes de todas)>",
                   "desenho": "IN ENGLISH: the situation drawn full frame, one sentence: a huge snaking queue of kids around the schoolyard seen from above",
                   "duracao": 1.6, "movimento": "zoom|pan_esq|pan_dir|parado",
                   "legenda": "<opcional, até 4 palavras em MAIÚSCULA: 3 DIAS DEPOIS>"}],
     "capitulo": "DIA 1 (quando a história escala em dias)",
     "resolvidos": 0,
     "palavra_chave": "ATÉ 3 PALAVRAS (opcional)",
     "onomatopeia": "PUF! (opcional)",
     "piada": false}
  ],
  "pergunta": "pergunta ao público de uma palavra",
  "comentario": "Comenta PALAVRA (uma palavra só, em MAIÚSCULA)",
  "comentario_fixado": "pergunta para fixar nos comentários, que obriga a escolher um lado",
  "titulos_teste": ["3 títulos para o teste A/B do YouTube, até 50 caracteres, sem #: o titulo_feed, um que começa com 'E se' e um com UMA palavra em MAIÚSCULA"],
  "gancho": "Próximo: e se ...?",
  "capas": [{"texto": "ATÉ 4 PALAVRAS SOBRE O ACONTECIMENTO", "cena": 1, "personagem": "<nome na cena>",
             "coadjuvante": "<opcional: outro da cena que explica a piada>",
             "objeto": "<opcional: id de objeto da cena, quando for o foco>"}],
  "hashtags": ["#animação", "#escola", "#humor"],
  "novos_personagens": [
    {"nome": "<nome novo>", "categoria": "coadjuvante|apoio|figurante",
     "lugar": "<onde ele vive: feira, escola, padaria...>", "papel": "<papel curto>",
     "descricao": "<personalidade em uma frase>",
     "nunca_faz": "<limite do personagem>",
     "bordoes": "<fala típica>",
     "prompt_arte": "<aparência em INGLÊS, para desenhar>"}
  ],
  "novos_cenarios": [
    {"id": "<id-curto-sem-acento>", "nome": "<nome em português>",
     "descricao": "<o lugar em INGLÊS, 4 a 6 objetos grandes, sem pessoas>"}
  ],
  "novos_objetos": [
    {"id": "<id-curto-sem-acento>", "nome": "<nome em português>",
     "descricao": "<o objeto em INGLÊS, uma frase: a yellow banana>",
     "tamanho": "pequeno|medio|grande"}
  ]
}

ENTONAÇÃO (é você quem dirige a voz): cada fala tem "intensidade" de 1 a 5, "ritmo" e "enfase".
Desenho animado vive de contraste: varie a intensidade entre as falas (não deixe tudo em 3), use 5
no susto, no grito e no fecho da piada, 1 ou 2 na fala sem graça proposital ou sussurrada, "rapido"
na correria e na empolgação, "lento" no suspense e no velho rabugento. A "enfase" é UMA palavra da
própria fala, a que leva o soco da piada. Use "!" e "?" de verdade: a voz sobe e explode com eles.

O campo "arte" diz COMO o personagem está na cena; "acao_visual" diz o que ele FAZ
em cada fala. O desenho de cada fala junta os dois. Regras do "arte":
- Uma entrada por personagem que APARECE na cena, no máximo 2.
- Escreva em INGLÊS, porque é o que o desenhista entende.
- Descreva o personagem SOZINHO. Nunca cite outro personagem ali: cada um é
  desenhado separado.
- Se a história transforma o personagem, DIGA ISSO: "with three arms", "with small
  castle towers growing from his shoulders", "with a locker door on his back".
  Sem isso o desenho sai com dois braços e a piada se perde.
- Liste os objetos: "holding a black cauldron with green potion".
- Nunca escreva o nome de um personagem nosso em "desenho" nem em "acao_visual":
  o desenhista entende "Tucano" como o pássaro tucano.

QUEM ESTÁ NA HISTÓRIA: o lugar e o enredo decidem quem aparece. Se o Léo vai comprar peixe,
aparece o peixeiro; se ele conversa com uma senhora na fila, ela entra; e a fila tem gente.
Não ponha um personagem fixo num papel que pede outra pessoa (vendedor, motorista, cliente,
avó, porteiro): crie essa pessoa em "novos_personagens" com a "categoria":
- "coadjuvante": a história precisa dele para andar (o peixeiro). Tem falas e voz.
- "apoio": participação pequena que o enredo usa (a senhora da fila). Uma ou duas falas.
- "figurante": não fala; só aparece (o cliente que leva o último peixe).
No máximo 2 coadjuvante/apoio e 2 figurantes por episódio. Diga o "lugar" de cada um: quem
já existe num lugar volta quando a história voltar lá. O painel cadastra, desenha, vetoriza
no traço do canal e dá voz automaticamente. Se não precisar, deixe a lista vazia.

FIGURANTES (gente ao fundo, sem falas, mexendo um pouco): em cada cena, "figurantes" diz
como o lugar fica vivo. Escolha o modo:
- "grupo": poucas pessoas perto (fila, balcão, sala de espera, ônibus). "quantidade" 1 a 4.
  É o padrão.
- "multidao": muita gente ao longe (feira cheia, arquibancada, pátio no recreio, show).
  "densidade" pouca ou cheia.
- "criado": um figurante com cara própria que importa para a piada (declarado em
  novos_personagens com categoria figurante). Use o "nome" dele.
"acao" é parados, fila, passando, plateia ou conversando. Pode combinar modos na mesma cena.
Lugar vazio de verdade (quarto, banheiro) não tem figurantes: omita a lista. Em cena de
close os figurantes não aparecem.

FALAS: o Léo é o protagonista e fala em todo episódio. No máximo 4 personagens falam num
Short (6 no vídeo longo), fora o Narrador.

Se a história se passa num LUGAR que não está na lista de cenários, declare em
"novos_cenarios" (no máximo 2 por episódio) e use o id dele no "cenario" das cenas. O estúdio
desenha uma vez e guarda na biblioteca para os próximos episódios. Prefira um cenário que já
existe quando ele servir. Se não precisar, deixe a lista vazia.

ENCENAÇÃO: quando a história depende de ação física, use "acoes" com o nome do ator,
o movimento do catálogo ({MOVIMENTOS}) e início/fim como frações entre 0 e 1 do tempo
da cena. Cada ator pode agir enquanto outro fala. Só marque quem realmente age.
Use dx e dy opcionais para deslocamento relativo ao quadro. Para um objeto fora da mão,
use "objetos_cena" com o id, intervalo, x/y (posição da base) e posição final. Reutilize
o mesmo id da biblioteca. "acao" diz como o objeto entra: "surge" (cresce com mola), "pulo"
(quica até parar), "gira" (entra girando), "cai" (cai do alto e faz boing) ou "desliza". Omita essas listas quando não houver ação independente.
OBJETO NA MÃO: quando o personagem usa um objeto (come uma banana, lê um livro, segura a
varinha), ponha o id em "objeto" na fala; ele segura o objeto a cena inteira. Objeto que não
está na lista vai em "novos_objetos" (no máximo 3 por episódio): o estúdio desenha uma vez e
guarda. EFEITO ANIMADO: quando algo acontece de forma visível (explode, sai fumaça, fica
tonto, sua de nervoso, se apaixona, leva choque, cai na água, brilha), ponha em "efeito" na
fala. Use com moderação: no máximo um efeito por cena.
""" % {"emocoes": "|".join(EMOCOES)}


def cenarios_validos() -> list[str]:
    """Os de fábrica + os que as histórias já criaram (biblioteca em cenarios.py)."""
    from . import cenarios
    return cenarios.ids()


# Sátira é permitida, mas tem limite. Estas regras mantêm a paródia do lado seguro:
# zoamos a SITUAÇÃO conhecida, nunca a obra em si.
REGRAS_SATIRA = """\
REGRAS DA SÁTIRA (obrigatórias, para não tomar bloqueio de direitos autorais)
- Satirize o CLICHÊ, nunca a obra. Vale "o escolhido que descobre que tem poderes",
  "o herói que corre do dinossauro", "o grupo preso numa casa assombrada".
- NUNCA escreva o nome do filme, da série ou do jogo. Nem no título, nem na fala.
- NUNCA use personagem de outra obra. Quem vive a cena é SEMPRE o nosso elenco.
- NUNCA descreva o visual característico de uma obra (uniforme, logo, nave, arma icônica).
- NUNCA copie fala famosa. Escreva uma fala nova com o mesmo espírito.
- O ambiente é o nosso: escola, rua, casa. O clichê invade o nosso mundo.
- Exemplo bom: "E se a sala de aula virasse um filme de zumbi?" com a Dona Sônia
  trancando a porta com carteira. Exemplo ruim: citar o nome de uma série de zumbi.
"""


def bloco_elenco(personagens: list[dict[str, Any]]) -> str:
    """O elenco em três blocos: fixo, apoio já criado (com o lugar) e como criar."""
    fixos = [p for p in personagens if (p.get("categoria") or "fixo") == "fixo"]
    apoio = [p for p in personagens if p.get("categoria") in ("coadjuvante", "apoio")]
    figurantes = [p for p in personagens if p.get("categoria") == "figurante"]
    partes = [f"ELENCO FIXO (o {PROTAGONISTA} é o protagonista):\n{_ficha_elenco(fixos)}"]
    if apoio:
        linhas = [f"- {p['nome']} ({p.get('lugar') or 'qualquer lugar'}): {p.get('papel', '')}. "
                  f"{p.get('descricao', '')}" for p in apoio]
        partes.append("ELENCO DE APOIO JÁ CRIADO (se a história voltar a esse lugar, prefira "
                      "quem já existe):\n" + "\n".join(linhas))
    if figurantes:
        partes.append("FIGURANTES JÁ CRIADOS (não falam): " + ", ".join(
            f"{p['nome']} ({p.get('lugar') or 'qualquer lugar'})" for p in figurantes))
    partes.append("Quem não está aqui e a história pede: crie em novos_personagens "
                  "(coadjuvante, apoio ou figurante).")
    return "\n\n".join(partes)


def figurantes_do_roteiro(roteiro: dict, personagens: list[dict[str, Any]] | None = None) -> set[str]:
    """Nomes que não falam: figurantes já cadastrados e os que a história criou."""
    nomes = {p["nome"] for p in (personagens or []) if p.get("categoria") == "figurante"}
    nomes |= {p["nome"] for p in roteiro.get("novos_personagens") or []
              if isinstance(p, dict) and p.get("categoria") == "figurante"}
    return nomes


def _normalizar_figurantes(cena: dict, figurantes: set[str], avisos: list[str]) -> None:
    """Deixa cena["figurantes"] só com itens válidos (descarta o resto com aviso)."""
    itens = cena.get("figurantes")
    # figurante listado entre os personagens da cena vai para o fundo (sem etiqueta)
    no_fundo = [p for p in cena.get("personagens", [])
                if (p.get("nome") if isinstance(p, dict) else p) in figurantes]
    if no_fundo:
        cena["personagens"] = [p for p in cena["personagens"] if p not in no_fundo]
        itens = list(itens) if isinstance(itens, list) else ([itens] if itens else [])
        ja = {i.get("nome") for i in itens if isinstance(i, dict)}
        for p in no_fundo:
            nome = p.get("nome") if isinstance(p, dict) else p
            if nome not in ja:
                itens.append({"modo": "criado", "nome": nome, "acao": "parados"})
    if itens is None:
        return
    if not isinstance(itens, list):
        itens = [itens]
    limpos = []
    for item in itens:
        modo = str(item.get("modo") or "").strip().lower() if isinstance(item, dict) else ""
        if modo not in MODOS_FIGURANTE:
            avisos.append(f"cena {cena['id']}: figurante inválido descartado")
            continue
        acao = str(item.get("acao") or "parados").strip().lower()
        limpo: dict[str, Any] = {"modo": modo}
        if modo == "grupo":
            try:
                quantidade = int(item.get("quantidade") or 2)
            except (TypeError, ValueError):
                quantidade = 2
            limpo["quantidade"] = max(1, min(MAX_GRUPO, quantidade))
        elif modo == "multidao":
            densidade = str(item.get("densidade") or "cheia").strip().lower()
            limpo["densidade"] = densidade if densidade in DENSIDADES_MULTIDAO else "cheia"
        else:
            nome = str(item.get("nome") or "").strip()
            if nome not in figurantes:
                avisos.append(f"cena {cena['id']}: figurante criado '{nome}' não declarado, tirado")
                continue
            limpo["nome"] = nome
        limpo["acao"] = acao if acao in ACOES_FIGURANTE else "parados"
        limpos.append(limpo)
    if limpos:
        cena["figurantes"] = limpos
    else:
        cena.pop("figurantes", None)


def _ficha_elenco(personagens: list[dict[str, Any]]) -> str:
    linhas = []
    for p in personagens:
        linhas.append(
            f"- {p['nome']} ({p.get('papel','')}): {p.get('descricao','')} "
            f"Bordões: {p.get('bordoes','')} Nunca: {p.get('nunca_faz','')}")
    return "\n".join(linhas)


def _bloco_serie(novelinha: dict[str, Any]) -> str:
    """O que este episódio deve ao anterior e o que deve prometer ao próximo."""
    plano = novelinha["plano"]
    eps = plano["episodios"]
    numero = int(novelinha["numero"])
    este = serie.episodio_do_plano(plano, numero)
    nome = plano["serie"]
    linhas = [f'FORMATO: NOVELINHA "{nome}" — episódio {numero} de {len(eps)}.',
              f"Série: {plano.get('premissa', '')}"]
    if numero > 1:
        linhas.append(f"O episódio {numero - 1} terminou prometendo: {eps[numero - 2]['gancho']}")
        linhas.append("Pague essa promessa na PRIMEIRA cena: quem clicou veio por ela.")
    linhas.append("CONTINUIDADE. Use os registros em ordem. O mais recente descreve o estado "
                  "ao terminar aquele capítulo. Um personagem só pode agir sobre um segredo "
                  "depois de presenciar a descoberta ou alguém contar a ele.")
    for registro in novelinha.get("memoria", []):
        linhas.append(json.dumps(registro, ensure_ascii=False))
    linhas.append('Inclua no JSON "continuidade": {"sabem":{"nome":"o que sabe e como soube"},'
                  '"pendencias":["questão que ainda precisa de resposta"]}. Registre o estado completo '
                  'ao fim deste capítulo, incluindo personagens ausentes com conhecimento relevante. '
                  'Retire questões resolvidas. No último capítulo, resolva as pendências da trama.')
    linhas.append(f"A história deste episódio: {este['premissa']}")
    if numero < len(eps):
        linhas.append(f"O episódio {numero + 1} será: {eps[numero]['premissa']}")
        linhas.append("Feche a piada e, na última fala, transforme essa premissa em pergunta: "
                      f'o campo "gancho" é essa pergunta, começando por "Próximo: e se", com no '
                      f"máximo {serie.MAX_PALAVRAS_GANCHO} palavras. Ela é a última coisa que se ouve.")
        linhas.append("O gancho não substitui o pedido de comentário: aquele vai na descrição.")
    else:
        linhas.append("Este é o episódio FINAL: feche a história, sem gancho de próximo.")
    return "\n".join(linhas) + "\n"


ORIGINALIDADE = (
    "Compare a premissa com os episódios anteriores. Dê ao protagonista uma escolha "
    "que só faz sentido sob a regra deste episódio. Mostre uma consequência visível "
    "dessa escolha e use-a na piada final. Se bastar trocar nomes, objeto ou cenário "
    "para contar uma história anterior, mude o conflito e o desfecho. "
    "Pode reutilizar elenco, cenários e gestos."
)


def montar_prompt(tema: str, personagens: list[dict[str, Any]], *,
                  pilar: str = "Escola", cenas: int = 5, tipo: str = "short",
                  anteriores: list[str] | None = None,
                  novelinha: dict[str, Any] | None = None,
                  molde: dict[str, str] | None = None) -> str:
    if tipo == "longo":
        forma = (
            f"Escreva um VÍDEO LONGO de 5 a 6 minutos, com {cenas} cenas.\n"
            "Formato: uma história guarda-chuva com mini-histórias dentro.\n"
            "- Um objetivo que só se resolve no fim e um prazo que aperta.\n"
            "- Cada mini-história é um capítulo: use o campo \"capitulo\" com o nome dele "
            "em cada cena (cenas do mesmo capítulo repetem o nome).\n"
            "- Coisas de um capítulo voltam nos seguintes e resolvem o final.\n"
            "- O campo \"resolvidos\" sobe a cada capítulo concluído.")
    else:
        forma = (
            f"Escreva um SHORT de 40 a 55 segundos, com {cenas} cenas.\n"
            "- A cena 1 é o gancho: a confusão já começou.\n"
            "- A última cena é a virada da piada.")

    historico = ""
    if anteriores:
        historico = ("\nEpisódios que já existem (não repita o tema e, se puder, "
                     "cite um deles de passagem):\n- " + "\n- ".join(anteriores[:10]))

    pedido = tema.strip() or "Escolha você um tema bom, no pilar indicado."
    extra = REGRAS_SATIRA if pilar.lower().startswith("sátira") or pilar.lower().startswith("satira") else ""
    orientacao = pilares.orientacao(pilar)
    return (
        f"Você é o roteirista do canal de desenho animado \"E Se Fosse?\".\n\n"
        f"{REGRAS}\n{extra}\n"
        f"{bloco_elenco(personagens)}\n"
        f"{historico}\n{ORIGINALIDADE}\n\n"
        f"PILAR: {pilar}\n{orientacao}\nTEMA: {pedido}\n\n{forma}\n\n"
        + (variacao.instrucoes(molde) + "\n" if molde else "")
        + (_bloco_serie(novelinha) + "\n" if novelinha else "")
        + _bloco_licoes_x()
        + _bloco_revisoes("roteirista")
        + "Antes de entregar, releia o episódio como uma sequência de causa e consequência. "
        "Mostre o desejo do protagonista no gancho. Cada tentativa muda a situação seguinte. "
        "Faça a virada aproveitar algo apresentado antes. Dê a cada personagem uma intenção "
        "e uma fala que combine com sua personalidade. Evite narrar o que o desenho já mostra. "
        "Mantenha os objetos e as transformações coerentes entre os planos. Na arte vertical, "
        "posicione o detalhe importante do cenário perto da ação. Use efeito de tela e som "
        "no instante em que reforçam uma ação visível.\n"
        + _estrutura())


def _bloco_revisoes(para: str) -> str:
    from . import revisoes
    return revisoes.bloco_prompt(para)


def _bloco_licoes_x() -> str:
    try:
        from . import licoes_x
        return licoes_x.bloco_prompt()
    except Exception:
        return ""


def _estrutura() -> str:
    """O formato do JSON com as bibliotecas de hoje (cenários, objetos e efeitos que já existem)."""
    from .vetor import efeitos, movimentos, objetos
    return (ESTRUTURA.replace("{CENARIOS}", "|".join(cenarios_validos()))
            .replace("{OBJETOS}", "|".join(sorted(objetos.catalogo())) or "(nenhum ainda)")
            .replace("{EFEITOS}", "|".join(efeitos.EFEITOS))
            .replace("{MOVIMENTOS}", "|".join(movimentos.MOVIMENTOS)))


# --------------------------------------------------------------------------- #
# Os dois caminhos
# --------------------------------------------------------------------------- #

def _extrair_json(texto: str) -> dict:
    texto = (texto or "").strip()
    if texto.startswith("```"):
        texto = re.sub(r"^```[a-zA-Z]*\n?|\n?```$", "", texto).strip()
    ini, fim = texto.find("{"), texto.rfind("}")
    if ini < 0 or fim <= ini:
        raise ErroRoteiro(f"A resposta não trouxe JSON: {texto[:200]}")
    try:
        return json.loads(texto[ini:fim + 1])
    except json.JSONDecodeError as erro:
        raise ErroRoteiro(f"JSON inválido: {erro}") from erro


async def _pelo_cli(prompt: str, modelo: str) -> dict:
    executavel = shutil.which("claude")
    if not executavel:
        raise ErroRoteiro("O comando `claude` não está no PATH. "
                          "Use o provedor 'api' em Ajustes, ou instale o Claude Code.")
    proc = await asyncio.create_subprocess_exec(
        executavel, "-p", prompt, "--model", modelo,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        saida, erro = await proc.communicate()
    except asyncio.CancelledError:
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
        await proc.communicate()
        raise
    if proc.returncode != 0:
        raise ErroRoteiro(f"claude -p falhou: {erro.decode('utf-8', 'ignore')[:300]}")
    return _extrair_json(saida.decode("utf-8", "ignore"))


async def _pelo_gemini(prompt: str, modelo: str) -> dict:
    """Texto pelo Gemini: tenta a chave do plano grátis (gemini_gratis) e depois a dos desenhos."""
    chaves = [c for c in dict.fromkeys([config.segredo("gemini_gratis"), config.segredo("gemini")]) if c]
    if not chaves:
        raise ErroRoteiro("Falta a chave do Gemini. Ajustes › Chaves.")
    ultimo: ErroRoteiro | None = None
    for chave in chaves:
        try:
            return await _gemini_com(chave, prompt, modelo)
        except ErroRoteiro as erro:
            ultimo = erro
    raise ultimo  # type: ignore[misc]


async def _gemini_com(chave: str, prompt: str, modelo: str) -> dict:
    try:
        from google import genai
        from google.genai import types
    except ImportError as erro:
        raise ErroRoteiro("pip install google-genai") from erro

    cliente = genai.Client(api_key=chave, http_options=types.HttpOptions(timeout=240_000))   # ms
    try:
        r = await asyncio.to_thread(
            cliente.models.generate_content,
            model=modelo,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=1.0,
                max_output_tokens=32768))   # 8192 cortava o JSON: o modelo gasta parte "pensando"
    except Exception as erro:
        texto = str(erro)
        if "credits are depleted" in texto or " 402" in texto:
            raise ErroRoteiro("Os créditos do Gemini acabaram (402). Recarregue em ai.studio, "
                              "ou troque o roteirista para Claude em Ajustes › Roteiro.") from erro
        if "RESOURCE_EXHAUSTED" in texto or " 429" in texto:
            raise ErroRoteiro("O Gemini chegou ao limite de uso (429). No plano grátis, o limite volta no dia seguinte.") from erro
        raise ErroRoteiro(f"Gemini falhou: {texto[:200]}") from erro
    return _extrair_json(r.text or "")


async def _pelo_deepseek(prompt: str, modelo: str) -> dict:
    """DeepSeek: API no formato da OpenAI, barata. Chave em Ajustes › Chaves (deepseek)."""
    chave = config.segredo("deepseek")
    if not chave:
        raise ErroRoteiro("Falta a chave do DeepSeek. Ajustes › Chaves.")
    import httpx
    try:
        async with httpx.AsyncClient(timeout=300) as cliente:
            r = await cliente.post("https://api.deepseek.com/chat/completions",
                                   headers={"Authorization": f"Bearer {chave}"},
                                   json={"model": modelo, "messages": [{"role": "user", "content": prompt}],
                                         "response_format": {"type": "json_object"},
                                         "max_tokens": 8192, "temperature": 1.0})
    except httpx.HTTPError as erro:
        raise ErroRoteiro(f"DeepSeek fora do ar: {type(erro).__name__}") from erro
    if r.status_code == 402:
        raise ErroRoteiro("Os créditos do DeepSeek acabaram (402). Recarregue em platform.deepseek.com.")
    if r.status_code >= 400:
        raise ErroRoteiro(f"DeepSeek falhou: {r.status_code} {r.text[:200]}")
    try:
        texto = r.json()["choices"][0]["message"]["content"] or ""
    except (ValueError, KeyError, IndexError) as erro:
        raise ErroRoteiro("DeepSeek não retornou uma resposta utilizável.") from erro
    return _extrair_json(texto)


async def _pelo_grok(prompt: str, modelo: str) -> dict:
    """Grok (xAI): Responses API, a mesma chave do Radar (Ajustes › Chaves › xAI). Sem modo JSON
    confirmado na documentação: o JSON é tirado do texto, como nos outros."""
    chave = config.segredo("xai")
    if not chave:
        raise ErroRoteiro("Falta a chave da xAI (Grok). Ajustes › Chaves.")
    import httpx
    try:
        async with httpx.AsyncClient(timeout=300) as cliente:
            r = await cliente.post("https://api.x.ai/v1/responses",
                                   headers={"Authorization": f"Bearer {chave}"},
                                   json={"model": modelo, "input": [{"role": "user", "content": prompt}],
                                         "max_output_tokens": 8192, "store": False})
    except httpx.HTTPError as erro:
        raise ErroRoteiro(f"Grok fora do ar: {type(erro).__name__}") from erro
    if r.status_code in (402, 429) and "credit" in r.text.lower():
        raise ErroRoteiro("Os créditos da xAI acabaram. Recarregue em console.x.ai.")
    if r.status_code >= 400:
        raise ErroRoteiro(f"Grok falhou: {r.status_code} {r.text[:200]}")
    try:
        dados = r.json()
    except ValueError as erro:
        raise ErroRoteiro("Grok não retornou uma resposta utilizável.") from erro
    texto = "".join(c.get("text") or "" for item in dados.get("output") or [] if item.get("type") == "message"
                    for c in item.get("content") or [] if c.get("type") == "output_text")
    _anotar_gasto_grok(dados, modelo)
    return _extrair_json(texto or str(dados.get("output_text") or ""))


def _anotar_gasto_grok(dados: dict, modelo: str) -> None:
    """A xAI devolve o custo em nano-dólares (usage.cost_in_nano_usd); sem ele, estima pelo preço."""
    try:
        from . import gastos
        uso = dados.get("usage") or {}
        custo = uso.get("cost_in_nano_usd")
        custo = (float(custo) / 1e9 if custo is not None else
                 int(uso.get("input_tokens") or 0) * 2e-6 + int(uso.get("output_tokens") or 0) * 6e-6)
        gastos.registrar_gasto("xai", modelo, custo, detalhe="roteiro/revisão")
    except Exception:
        pass


async def _pela_api(prompt: str, modelo: str) -> dict:
    chave = config.segredo("anthropic")
    if not chave:
        raise ErroRoteiro("Falta a chave da Anthropic. Ajustes › Chaves.")
    try:
        from anthropic import AsyncAnthropic
    except ImportError as erro:
        raise ErroRoteiro("pip install anthropic") from erro
    cliente = AsyncAnthropic(api_key=chave)
    # O Opus 5.5 sempre pensa antes de responder, e o raciocínio conta no max_tokens: com 8000
    # o roteiro longo estourava e voltava sem texto. Stream evita o timeout de pedido grande.
    async with cliente.messages.stream(
            model=modelo, max_tokens=32000,
            messages=[{"role": "user", "content": prompt}]) as fluxo:
        r = await fluxo.get_final_message()
    if r.stop_reason == "refusal":
        raise ErroRoteiro("O Claude recusou escrever este roteiro (filtro de segurança).")
    texto = "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
    if r.stop_reason == "max_tokens":
        raise ErroRoteiro("O Claude passou do limite de tamanho antes de terminar o roteiro.")
    return _extrair_json(texto)


# --------------------------------------------------------------------------- #
# Conferência: o painel não aceita roteiro fora das regras
# --------------------------------------------------------------------------- #

# As marcas vêm de marcas.py (a mesma lista do tema e da arte). Antes eram só
# três aqui e vinte em producao.py: "Pokémon" no roteiro passava.
PROIBIDO = [
    (r"inscrev", "pede inscrição no meio do vídeo"),
    (r"\bme d[áa] (dinheiro|grana|pix|robux)", "pede dinheiro"),
    (r"\bcompr[ae]\b.*\bagora\b", "incentiva compra"),
]


def _sem_nomes(texto: str, nomes_validos: set[str]) -> str:
    """Tira os nomes do elenco de um texto que vai para o desenhista.

    O nome de um personagem nosso dentro do prompt vira bicho: "Tucano" virava
    um tucano de verdade na imagem.
    """
    for nome in nomes_validos:
        texto = re.sub(rf"\b{re.escape(nome)}\b", "the other kid", texto,
                       flags=re.IGNORECASE)
    return texto


def _sem_acento(texto: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", str(texto).lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def conferir_boas_praticas(roteiro: dict) -> list[str]:
    """Regras das aulas (título, 1ª fala, comentário de uma palavra, títulos do A/B).

    Conserta o que dá sem inventar conteúdo e devolve avisos do resto."""
    import re as _re
    avisos: list[str] = []
    feed = str(roteiro.get("titulo_feed") or "")
    if "#" in feed:
        roteiro["titulo_feed"] = feed = _re.sub(r"\s*#\S+", "", feed).strip()
        avisos.append("tirei # do titulo_feed (título sem hashtag)")
    if len(feed) > 50:
        avisos.append(f"titulo_feed com {len(feed)} caracteres (ideal até 50: o começo é o que aparece)")
    # a pergunta do título é dita logo na 1ª fala
    primeira = next((f for c in roteiro.get("cenas", []) for f in c.get("falas", [])), None)
    abre = (roteiro.get("molde") or {}).get("abertura", "pergunta") if isinstance(roteiro.get("molde"), dict) else "pergunta"
    if primeira and abre == "pergunta":
        chave = [p for p in _re.findall(r"[a-z]{4,}", _sem_acento(roteiro.get("titulo", "")))
                 if p not in ("fosse", "voce", "seria", "tivesse", "virasse")]
        dita = _sem_acento(primeira.get("texto", ""))
        if chave and not any(p in dita for p in chave):
            avisos.append("a 1ª fala não lê a pergunta do título (quem chega pelo feed precisa entender em 1 s)")
    # comentário de UMA palavra
    comentario = str(roteiro.get("comentario") or "")
    palavras = _re.findall(r"[A-Za-zÀ-ÿ0-9]+", comentario)
    if comentario and not any(len(p) > 1 and p.isupper() for p in palavras):
        if palavras and len(palavras) <= 3:
            ultima = palavras[-1]
            roteiro["comentario"] = comentario.replace(ultima, ultima.upper(), 1)
            avisos.append(f"pus em MAIÚSCULA a palavra do comentário ({ultima.upper()})")
        else:
            avisos.append("o comentário pedido não é uma palavra só em MAIÚSCULA")
    texto_todo = _sem_acento(" ".join(f.get("texto", "") for c in roteiro.get("cenas", [])
                                      for f in c.get("falas", [])))
    if "obrigad" in texto_todo and "assist" in texto_todo:
        avisos.append("tem \"obrigado por assistir\": no Short, isso é o segundo em que a pessoa sai")
    # 3 títulos para o teste A/B do YouTube
    testes = [str(t).strip() for t in (roteiro.get("titulos_teste") or []) if str(t).strip()]
    testes = [_re.sub(r"\s*#\S+", "", t).strip()[:70] for t in testes]
    if feed and feed not in testes:
        testes.insert(0, feed)
    titulo = str(roteiro.get("titulo") or "").strip()
    if titulo and titulo not in testes and len(testes) < 3:
        testes.append(titulo)
    roteiro["titulos_teste"] = testes[:3]
    if len(roteiro["titulos_teste"]) < 3:
        avisos.append("menos de 3 títulos para o teste A/B")
    # Fala de personagem longa demais vira monólogo. É aviso, não erro.
    longas = [f for c in roteiro.get("cenas", []) for f in c.get("falas", [])
              if str(f.get("personagem", "")).lower() != "narrador"
              and len(str(f.get("texto", "")).split()) > MAX_PALAVRAS_DIALOGO]
    if longas:
        maior = max(len(str(f.get("texto", "")).split()) for f in longas)
        avisos.append(f"{len(longas)} fala(s) de personagem acima de {MAX_PALAVRAS_DIALOGO} "
                      f"palavras (a maior tem {maior}): no desenho, frase curta e inteira segura o ritmo")
    # Frase solta: quase todas as falas com 1 a 3 palavras é diálogo que não se entende
    falas_p = [f for c in roteiro.get("cenas", []) for f in c.get("falas", [])
               if str(f.get("personagem", "")).lower() != "narrador"]
    curtinhas = [f for f in falas_p if len(str(f.get("texto", "")).split()) <= 3]
    if len(falas_p) >= 4 and len(curtinhas) > len(falas_p) / 2:
        avisos.append(f"{len(curtinhas)} de {len(falas_p)} falas com até 3 palavras: parece frase solta, "
                      "não diálogo. Faça os personagens responderem um ao outro")
    # Escalada em dias, quando a história tem cenas para escalar
    cenas = roteiro.get("cenas", [])
    if len(cenas) >= 3 and not any(str(c.get("capitulo") or "").strip() for c in cenas):
        avisos.append("sem degraus de escalada: marque capitulo (\"DIA 1\", \"TENTATIVA 2\"…) nas cenas")
    # Fórmula repetida: mesma palavra no comentário ou mesmo tipo de degrau dos últimos
    recentes = impressoes_recentes(excluir=str(roteiro.get("titulo") or ""), brutas=True)
    palavra = _palavra_comentario(roteiro)
    if palavra and palavra in {x["palavra"] for x in recentes}:
        avisos.append(f"a palavra do comentário ({palavra}) já foi usada num episódio recente: troque")
    degrau = _tipo_degrau(roteiro)
    if degrau and recentes[:3] and all(x["degrau"] == degrau for x in recentes[:3]):
        avisos.append(f"os 3 últimos episódios também escalam por {degrau}: varie a escada")
    return avisos


def _palavra_comentario(roteiro: dict) -> str:
    m = re.findall(r"\b[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2,}\b", str(roteiro.get("comentario") or ""))
    return m[-1] if m else ""


def _tipo_degrau(roteiro: dict) -> str:
    rotulos = [str(c.get("capitulo") or "").strip() for c in roteiro.get("cenas") or [] if isinstance(c, dict)]
    rotulos = [x for x in rotulos if x]
    if not rotulos:
        return ""
    return re.sub(r"[\d\s]+$", "", rotulos[0].upper()).strip() or rotulos[0].upper()


def novo_molde() -> dict[str, str]:
    """Sorteia o molde do próximo episódio sem repetir nenhuma parte do anterior."""
    return variacao.sortear(impressoes_recentes(limite=8, brutas=True))


def impressoes_recentes(limite: int = 6, excluir: str = "", brutas: bool = False) -> list:
    """A estrutura dos últimos roteiros (degrau, lugares, palavra do comentário, abertura),
    para a mesa cobrar variação. Sem banco ou sem roteiros, lista vazia."""
    from .. import banco
    try:
        with banco.conectar() as con:
            linhas = con.execute(
                "SELECT e.titulo, COALESCE(r.roteiro, e.roteiro) FROM episodio e "
                "LEFT JOIN episodio_roteiro r ON r.episodio_id = e.id ORDER BY e.id DESC LIMIT 40").fetchall()
    except Exception:
        return []
    saida: list = []
    vistos: set[str] = set()
    for titulo, bruto in linhas:
        try:
            dados = json.loads(bruto or "{}")
        except ValueError:
            continue
        nome = str(dados.get("titulo") or titulo or "").strip()
        if not isinstance(dados, dict) or not dados.get("cenas") or not nome or nome == excluir or nome in vistos:
            continue
        vistos.add(nome)
        cenas = [c for c in dados["cenas"] if isinstance(c, dict)]
        primeira = next((f.get("texto") for c in cenas for f in c.get("falas") or []
                         if isinstance(f, dict) and str(f.get("personagem", "")).lower() != "narrador"), "")
        item = {"titulo": nome, "molde": dados.get("molde"),
                "degrau": _tipo_degrau(dados), "palavra": _palavra_comentario(dados),
                "lugares": " → ".join(dict.fromkeys(str(c.get("cenario") or "?") for c in cenas)),
                "cenas": len(cenas), "abre": str(primeira or "")[:60]}
        saida.append(item if brutas else
                     f"{item['titulo']} — {item['cenas']} cenas; degrau: {item['degrau'] or 'nenhum'}; "
                     f"lugares: {item['lugares']}; comenta: {item['palavra'] or '?'}; abre: \"{item['abre']}\"; "
                     f"molde: {variacao.resumo(item['molde'])}")
        if len(saida) == limite:
            break
    return saida


MOVIMENTOS_INSERTO = ("zoom", "pan_esq", "pan_dir", "parado")
MAX_INSERTOS_CENA = 2


def limpar_insertos(cena: dict) -> list[dict]:
    """Até 2 por cena, 0,8 a 2,5 s, com desenho em texto. O resto é descartado."""
    saida: list[dict] = []
    n_falas = len(cena.get("falas") or [])
    for bruto in cena.get("insertos") or []:
        if not isinstance(bruto, dict) or not str(bruto.get("desenho") or "").strip():
            continue
        try:
            depois = int(bruto.get("depois_da_fala", 0))
        except (TypeError, ValueError):
            depois = 0
        try:
            dur = float(bruto.get("duracao", 1.6))
        except (TypeError, ValueError):
            dur = 1.6
        mov = str(bruto.get("movimento") or "zoom")
        saida.append({"depois_da_fala": max(-1, min(depois, max(0, n_falas - 1))),
                      "desenho": str(bruto["desenho"]).strip()[:300],
                      "duracao": round(max(0.8, min(2.5, dur)), 2),
                      "movimento": mov if mov in MOVIMENTOS_INSERTO else "zoom",
                      "legenda": str(bruto.get("legenda") or "").strip().upper()[:32]})
        if len(saida) == MAX_INSERTOS_CENA:
            break
    return saida


def conferir(roteiro: dict, nomes_validos: set[str],
             figurantes: set[str] | frozenset[str] = frozenset(),
             exigir_elenco: bool = False) -> dict[str, Any]:
    """Confere e conserta o que dá. Devolve o relatório.

    `figurantes`: nomes que não falam (a fala deles sai, com aviso).
    `exigir_elenco`: o Léo falando e o limite de quem fala viram erro (roteiro
    que a IA escreve agora); sem ele são só avisos (roteiros antigos à mão)."""
    # os figurantes que a própria história declarou valem mesmo sem a lista
    # (roteiro salvo pela API do agente ou pelo painel)
    figurantes = set(figurantes) | figurantes_do_roteiro(roteiro)
    avisos: list[str] = []
    erros: list[str] = []
    for cena in roteiro.get("cenas") or []:
        if isinstance(cena, dict) and "insertos" in cena:
            cena["insertos"] = limpar_insertos(cena)

    for campo in ("titulo", "cenas"):
        if not roteiro.get(campo):
            erros.append(f"falta o campo {campo}")
    if erros:
        return {"ok": False, "erros": erros, "avisos": avisos}

    texto_todo = json.dumps(roteiro, ensure_ascii=False).lower()
    for padrao, motivo in PROIBIDO:
        if re.search(padrao, texto_todo):
            erros.append(motivo)
    citadas = marcas.achar(texto_todo)
    if citadas and not config.carregar()["roteiro"].get("permitir_marcas", False):
        erros.append(f"cita marca registrada ({', '.join(citadas)}): troque pelo clichê "
                     f"(ex.: {marcas.MARCAS[citadas[0]]})")

    falas_personagem = falas_narrador = sem_acao = 0
    tem_mascote = False
    # cenário novo que a história declarou vale como os da biblioteca (com o id já limpo)
    from . import cenarios
    declarados = roteiro.get("novos_cenarios") or []
    novos_cen = cenarios.novos_do_roteiro(roteiro)
    roteiro["novos_cenarios"] = novos_cen
    ids_novos = {c["id"] for c in novos_cen}
    validos = set(cenarios_validos()) | ids_novos
    traduz = {str(c.get("id") or ""): cenarios.normalizar_id(str(c.get("id") or c.get("nome") or ""))
              for c in declarados if isinstance(c, dict)}
    # objetos e efeitos: da biblioteca ou declarados agora; o resto sai (com aviso)
    from .vetor import efeitos, objetos
    novos_obj = objetos.novos_do_roteiro(roteiro)
    roteiro["novos_objetos"] = novos_obj
    objetos_validos = set(objetos.catalogo()) | {o["id"] for o in novos_obj}
    for i, cena in enumerate(roteiro["cenas"], 1):
        cena.setdefault("id", i)
        for fala in cena.get("falas", []):
            if fala.get("objeto"):
                oid = objetos.normalizar_id(str(fala["objeto"]))
                if oid in objetos_validos:
                    fala["objeto"] = oid
                else:
                    avisos.append(f"cena {cena['id']}: objeto '{fala['objeto']}' não declarado, tirado")
                    fala.pop("objeto")
            if fala.get("efeito"):
                ef = efeitos.nome_do_efeito(fala["efeito"])
                if ef:
                    fala["efeito"] = ef
                else:
                    avisos.append(f"cena {cena['id']}: efeito '{fala['efeito']}' não existe, tirado")
                    fala.pop("efeito")
        if cena.get("cenario") in traduz and traduz[cena["cenario"]] in ids_novos:
            cena["cenario"] = traduz[cena["cenario"]]
        if cena.get("cenario") not in validos:
            avisos.append(f"cena {cena['id']}: cenário trocado para sala-de-aula")
            cena["cenario"] = "sala-de-aula"
        if cena.get("camera") not in CAMERAS:
            cena["camera"] = "medio"
        if cena.get("hora") not in ("dia", "tarde", "roxo", "noite"):
            cena["hora"] = "dia"

        elenco_cena = []
        for p in cena.get("personagens", []):
            nome = p.get("nome") if isinstance(p, dict) else p
            if nome in nomes_validos:
                emo = (p.get("emocao") if isinstance(p, dict) else None) or "neutro"
                elenco_cena.append({"nome": nome, "emocao": emo if emo in EMOCOES else "neutro"})
            else:
                avisos.append(f"cena {cena['id']}: personagem desconhecido '{nome}' removido")
        cena["personagens"] = elenco_cena[:3]

        falas = []
        for fala in cena.get("falas", []):
            nome = fala.get("personagem")
            if nome in figurantes:
                avisos.append(f"cena {cena['id']}: fala do figurante '{nome}' removida "
                              "(figurante não fala)")
                continue
            if nome not in nomes_validos:
                avisos.append(f"cena {cena['id']}: fala de '{nome}' removida")
                continue
            texto = " ".join(str(fala.get("texto", "")).split())
            # O teto da legenda (14) continua valendo, mas o narrador tem um limite
            # mais apertado: ele lê o título, não faz um parágrafo.
            limite = (MAX_PALAVRAS_NARRADOR if str(nome).lower() == "narrador"
                      else MAX_PALAVRAS_FALA)
            if len(texto.split()) > limite:
                texto = " ".join(texto.split()[:limite]) + "…"
                avisos.append(f"cena {cena['id']}: fala encurtada")
            if not texto:
                continue
            if nome.lower() == "narrador":
                falas_narrador += 1
            else:
                falas_personagem += 1
            if nome == roteiro.get("mascote"):
                tem_mascote = True
            # A ação desta fala vem escrita da IA: guardar é o que impede o
            # diretor de reinventar (e errar) a ação em cada vídeo novo.
            acao = _sem_nomes(" ".join(str(fala.get("acao_visual") or "").split()),
                              nomes_validos)
            if len(acao.split()) > 20:
                acao = " ".join(acao.split()[:20])
                avisos.append(f"cena {cena['id']}: acao_visual encurtada")
            sem_acao += not acao
            limpa = {"personagem": nome, "texto": texto,
                     "emocao": fala.get("emocao", "neutro")}
            tom = elenco_audio.tom_da_fala(fala.get("tom_voz"))
            if tom != "normal":
                limpa["tom_voz"] = tom
            if acao:
                limpa["acao_visual"] = acao
            for extra in ("objeto", "efeito"):          # já conferidos acima (biblioteca)
                if fala.get(extra):
                    limpa[extra] = fala[extra]
            falas.append(limpa)
            # quem fala precisa estar em cena
            if nome not in [p["nome"] for p in cena["personagens"]]:
                if len(cena["personagens"]) < 3:
                    cena["personagens"].append({"nome": nome, "emocao": "neutro"})
        cena["falas"] = falas[:3]

        # Como cada personagem está nesta cena (transformação, objetos). Junta-se
        # à acao_visual de cada fala na hora de desenhar.
        arte_ok = []
        for item in (cena.get("arte") or [])[:2]:
            quem = (item or {}).get("personagem")
            desenho = " ".join(str((item or {}).get("desenho", "")).split())
            if quem in nomes_validos and desenho:
                arte_ok.append({"personagem": quem,
                                "desenho": _sem_nomes(desenho, nomes_validos)[:400]})
        cena["arte"] = arte_ok

        if cena.get("palavra_chave"):
            cena["palavra_chave"] = " ".join(str(cena["palavra_chave"]).split()[:3]).upper()

    if sem_acao:
        avisos.append(f"{sem_acao} fala(s) sem acao_visual: o diretor vai deduzir")

    # figurantes da cena e quem fala: o Léo sempre, e não gente demais
    falantes: set[str] = set()
    for cena in roteiro["cenas"]:
        _normalizar_figurantes(cena, set(figurantes), avisos)
        falantes |= {f["personagem"] for f in cena.get("falas", [])
                     if str(f["personagem"]).lower() != "narrador"}
    cobrar = erros if exigir_elenco else avisos
    if PROTAGONISTA in nomes_validos and PROTAGONISTA not in figurantes \
            and PROTAGONISTA not in falantes:
        cobrar.append(f"o {PROTAGONISTA} é o protagonista e não fala no episódio: dê falas a ele")
    tipo = "longo" if len(roteiro["cenas"]) > 5 else "short"
    if len(falantes) > MAX_FALANTES[tipo]:
        cobrar.append(f"{len(falantes)} personagens falando ({', '.join(sorted(falantes))}); "
                     f"no máximo {MAX_FALANTES[tipo]} no {tipo}: os outros podem ser figurantes")

    total = falas_personagem + falas_narrador
    minimo = float(config.carregar()["roteiro"].get("min_falas_personagem", 0.6))
    if total and falas_personagem / total < minimo:
        # Era só aviso, então roteiro com narrador demais passava e o vídeo
        # virava "narrado". Agora é erro: a IA recebe o motivo e reescreve.
        erros.append(f"narrador fala demais ({falas_narrador} de {total}); "
                     f"pelo menos {int(minimo * 100)}% das falas são de personagens")
    if not tem_mascote and roteiro.get("mascote"):
        avisos.append("a mascote não aparece em nenhuma fala")
    if not any(c.get("piada") for c in roteiro["cenas"]):
        roteiro["cenas"][-1]["piada"] = True
        avisos.append("marquei a última cena como a da piada")
    if not roteiro.get("pergunta"):
        avisos.append("sem pergunta ao público")
    if not roteiro.get("gancho"):
        avisos.append("sem gancho do próximo")
    roteiro.setdefault("capas", [{"texto": roteiro["titulo"]}])
    if not roteiro.get("titulo_feed"):
        roteiro["titulo_feed"] = roteiro["titulo"]
        avisos.append("sem titulo_feed: usei o título de marca")
    if not roteiro.get("hashtags"):
        roteiro["hashtags"] = ["#animação", "#escola", "#humor"]
    roteiro["hashtags"] = [str(h).strip() for h in roteiro["hashtags"] if str(h).strip()][:5]
    # Novelinha: o formato vive do gancho que paga o episódio seguinte.
    formato = str(roteiro.get("formato") or "sketch")
    roteiro["formato"] = formato if formato in serie.FORMATOS else "sketch"
    if roteiro["formato"] == "novelinha":
        gancho = " ".join(str(roteiro.get("gancho") or "").split())
        numero = int(roteiro.get("serie_numero") or 0)
        total = int(roteiro.get("serie_total") or 0)
        if not str(roteiro.get("serie") or "").strip():
            erros.append("novelinha sem o nome da série")
        if not 1 <= numero <= serie.MAX_EPISODIOS:
            erros.append("novelinha sem o número do episódio (1 a 5)")
        elif total and numero < total and not gancho:
            erros.append(f"novelinha: o episódio {numero} não termina no gancho do {numero + 1}: "
                         "é a pergunta que faz voltar amanhã")
        if gancho and len(gancho.split()) > serie.MAX_PALAVRAS_GANCHO:
            avisos.append(f"o gancho do próximo passa de {serie.MAX_PALAVRAS_GANCHO} palavras: "
                          "ele é falado, não lido")
    avisos += conferir_boas_praticas(roteiro)

    return {"ok": not erros, "erros": erros, "avisos": avisos,
            "falas_personagem": falas_personagem, "falas_narrador": falas_narrador}


# --------------------------------------------------------------------------- #
# Entrada
# --------------------------------------------------------------------------- #

def novos_personagens(roteiro: dict, existentes: set[str]) -> list[dict[str, Any]]:
    """Personagens que a história inventou e o painel precisa cadastrar."""
    saida = []
    falantes = figurantes = 0
    for p in roteiro.get("novos_personagens") or []:
        if not isinstance(p, dict):
            continue
        nome = str(p.get("nome", "")).strip()
        if not nome or nome in existentes or nome in {s["nome"] for s in saida}:
            continue
        categoria = str(p.get("categoria") or "").strip().lower()
        if categoria not in CATEGORIAS_NOVAS:
            categoria = "coadjuvante"
        if categoria == "figurante":
            if figurantes >= MAX_FIGURANTES_CRIADOS:
                continue
            figurantes += 1
        else:
            if falantes >= MAX_NOVOS_FALANTES:
                continue
            falantes += 1
        saida.append({
            "nome": nome,
            "categoria": categoria,
            "lugar": " ".join(str(p.get("lugar") or "").split())[:40],
            "papel": str(p.get("papel", ""))[:80],
            "descricao": str(p.get("descricao", ""))[:400],
            "nunca_faz": str(p.get("nunca_faz", ""))[:200],
            "bordoes": str(p.get("bordoes", ""))[:160],
            "prompt_arte": str(p.get("prompt_arte", ""))[:400],
        })
    return saida


MODELO_PADRAO = {
    "cli": "claude-opus-5-5",
    "api": "claude-opus-5-5",
    "gemini": "gemini-3.8-flash",
    "deepseek": "deepseek-chat",
    "grok": "grok-4.7",
}


async def _pedir(prompt: str, provedor: str | None = None, modelo: str | None = None) -> dict:
    """Manda o prompt para o provedor escolhido em Ajustes (ou o indicado, como o revisor)."""
    cfg = config.carregar()["roteiro"]
    if provedor is None:
        provedor = cfg.get("provedor", "cli")
        modelo = cfg.get("modelo") or MODELO_PADRAO.get(provedor, "")
    modelo = modelo or MODELO_PADRAO.get(provedor, "")
    # modelo de um provedor não serve no outro: cai no padrão certo
    if provedor == "gemini" and not modelo.startswith("gemini"):
        modelo = MODELO_PADRAO["gemini"]
    if provedor in ("cli", "api") and not modelo.startswith("claude"):
        modelo = MODELO_PADRAO[provedor]
    if provedor == "deepseek" and not modelo.startswith("deepseek"):
        modelo = MODELO_PADRAO["deepseek"]
    if provedor == "grok" and not modelo.startswith("grok"):
        modelo = MODELO_PADRAO["grok"]

    if provedor == "gemini":
        return await _pelo_gemini(prompt, modelo)
    if provedor == "api":
        return await _pela_api(prompt, modelo)
    if provedor == "deepseek":
        return await _pelo_deepseek(prompt, modelo)
    if provedor == "grok":
        return await _pelo_grok(prompt, modelo)
    return await _pelo_cli(prompt, modelo)


_ERRO_AUTOR: dict[str, str] = {}     # por que a IA escolhida não escreveu (vai para a conversa da mesa)


async def _pedir_autor(prompt: str) -> tuple[dict, str]:
    """Pede o roteiro à IA escolhida; se ela cair (crédito, limite, fora do ar), a próxima escreve."""
    from . import debate_roteiro, registro
    dr = debate_roteiro
    escolhido = config.carregar()["roteiro"].get("provedor", "cli")
    try:
        return await _pedir(prompt), escolhido
    except ErroRoteiro as erro:
        ultimo = erro
        _ERRO_AUTOR[escolhido] = str(erro)[:160]
        registro.anotar(f"Roteirista {dr.NOME.get(escolhido, escolhido)} falhou: {str(erro)[:300]}", "aviso", "roteiro")
    base = "api" if escolhido == "cli" else escolhido
    for prov in dr.ORDEM_REVISORES:
        if prov == base or not dr._tem_chave(prov):
            continue
        try:
            return await _pedir(prompt, prov), prov
        except ErroRoteiro as erro:
            ultimo = erro
    raise ultimo


async def escrever(tema: str, personagens: list[dict[str, Any]], *, pilar: str = "Escola",
                   cenas: int = 5, tipo: str = "short",
                   anteriores: list[str] | None = None,
                   novelinha: dict[str, Any] | None = None,
                   tentativas: int = 3, correcao: str = "", briefing: str = "",
                   base: dict[str, Any] | None = None) -> dict[str, Any]:
    """`base`: refazer com as melhorias — a mesma história, reescrita seguindo as revisões do Julio
    (o molde da versão anterior fica; `correcao` vira as considerações dele sobre o vídeo)."""
    molde = novo_molde()
    if base and isinstance(base.get("molde"), dict):
        molde = {**molde, **{k: v for k, v in base["molde"].items() if v in variacao.PARTES.get(k, ())}}
    prompt = montar_prompt(tema, personagens, pilar=pilar, cenas=cenas,
                           tipo=tipo, anteriores=anteriores, novelinha=novelinha, molde=molde)
    if briefing:
        prompt += (f"\n\nIDEIA APROVADA NA SALA DE ROTEIRISTAS (escreva a partir dela, sem perder a graça): {briefing}")
    if base:
        anterior = {k: v for k, v in base.items() if not k.startswith("_") and k not in ("molde", "regras_julio")}
        prompt += ("\n\nREFAZER COM AS MELHORIAS: este episódio já tem um roteiro e o dono do canal assistiu o "
                   "vídeo. Mantenha a MESMA HISTÓRIA (título, premissa, elenco, virada e final), mas reescreva "
                   "para cumprir as REVISÕES DO JULIO acima"
                   + (f" e o que ele escreveu sobre o vídeo: \"{correcao}\"" if correcao else "")
                   + ". Melhore cenas, ações visíveis, insertos e falas; não troque a ideia.\n"
                   f"ROTEIRO ATUAL (JSON):\n{json.dumps(anterior, ensure_ascii=False)[:12000]}")
    elif correcao:
        prompt += (f"\n\nO ROTEIRO ANTERIOR FOI REPROVADO pelo dono do canal. Pedido dele: \"{correcao}\". "
                   "Escreva um roteiro novo que resolva isso, mantendo todas as regras.")
    nomes = {p["nome"] for p in personagens}
    ultimo = ""
    reprovado = False
    for n in range(tentativas):
        try:
            roteiro, autor_real = await _pedir_autor(prompt)
        except ErroRoteiro as erro:
            ultimo = str(erro)
            reprovado = False
            continue
        roteiro["_autor"] = autor_real
        roteiro["molde"] = molde                 # quem escolhe é o código, não a IA
        # os personagens que a história inventou passam a valer na conferência
        inventados = novos_personagens(roteiro, nomes)
        roteiro["novos_personagens"] = inventados
        if novelinha:
            # a série vem do plano, não do que a IA escreveu no JSON; e entra
            # ANTES de conferir, para o gancho obrigatório ser cobrado aqui
            roteiro.update(formato="novelinha", serie=novelinha["plano"]["serie"],
                           serie_numero=int(novelinha["numero"]),
                           serie_id=novelinha["plano"].get("serie_id", ""),
                           serie_total=len(novelinha["plano"]["episodios"]))
        rel = conferir(roteiro, nomes | {p["nome"] for p in inventados},
                       figurantes_do_roteiro(roteiro, personagens), exigir_elenco=True)
        if novelinha and not serie.memoria_valida(roteiro.get("continuidade")):
            rel["ok"] = False
            rel["erros"].append("Informe continuidade com sabem por personagem e lista de pendencias.")
        cortes = [aviso for aviso in rel["avisos"] if "fala encurtada" in aviso]
        if cortes and n + 1 < tentativas:
            prompt += "\n\nReescreva as falas longas mantendo frases completas e a piada. " + "; ".join(cortes)
            continue
        if rel["ok"]:
            roteiro["pilar"] = pilar
            roteiro["_revisao"] = rel
            try:
                from . import licoes_x
                roteiro["tecnicas_teste"] = licoes_x.ids_em_teste()
            except Exception:
                pass
            from . import revisoes
            roteiro["regras_julio"] = sorted(set(revisoes.ids_ativos("roteirista")) | set(revisoes.ids_ativos("mesa")))
            return await _debater(roteiro, prompt, tema, pilar, personagens, nomes, novelinha)
        ultimo = "; ".join(rel["erros"])
        reprovado = True
        prompt += f"\n\nA tentativa anterior foi recusada por: {ultimo}. Corrija e reenvie."
    erro_final = RoteiroReprovado if reprovado else ErroRoteiro
    raise erro_final(f"Não consegui um roteiro válido: {ultimo}")


async def _revisar(roteiro: dict, tema: str, pilar: str, personagens: list[dict[str, Any]],
                   revisor: str, autor: str, conversa: str = "") -> dict:
    from . import debate_roteiro as dr
    extra = {"conversa": conversa} if conversa else {}
    recentes = impressoes_recentes(excluir=str(roteiro.get("titulo") or ""))
    if recentes:
        extra["recentes"] = "\n".join(f"- {x}" for x in recentes)
    bruto = await _pedir(dr.montar_prompt(roteiro, tema, pilar, personagens, REGRAS, dr.NOME.get(autor, autor),
                                          **extra),
                         revisor, dr.MODELO_REVISOR.get(revisor))
    return dr._limpar_parecer(bruto)


def _fala_do_parecer(parecer: dict) -> str:
    notas = " · ".join(f"{k} {v:g}" for k, v in parecer["notas"].items())
    return f"Nota {parecer['nota']:g}/10 ({notas}). {parecer['comentario']}".strip()


async def _rodada(debate: dict, roteiro: dict, tema: str, pilar: str, personagens: list[dict[str, Any]],
                  revisores: list[str], autor: str) -> tuple[list[str], list[dict]]:
    """Cada revisor fala na sua vez, lendo o que os outros já disseram. Quem cai sai da mesa e o
    próximo da lista entra; para ao juntar MAX_REVISORES pareceres."""
    from . import debate_roteiro as dr
    presentes, pareceres = [], []
    for rev in revisores:
        if len(pareceres) >= dr.MAX_REVISORES:
            break
        nome = dr.NOME.get(rev, rev)
        if nome in debate.get("fora_da_mesa", []):
            continue
        try:
            conversa = dr.conversa_ate_aqui(debate, "roteiro") if pareceres else ""
            parecer = await _revisar(roteiro, tema, pilar, personagens, rev, autor,
                                     **({"conversa": conversa} if conversa else {}))
        except Exception as erro:
            dr.saiu(debate, nome, erro)
            continue
        dr.falar(debate, nome, "revisor", _fala_do_parecer(parecer), notas=parecer["notas"], nota=parecer["nota"],
                 dicas=parecer["dicas"], fase="roteiro")
        presentes.append(rev)
        pareceres.append(parecer)
    return presentes, pareceres


def _preparar_reescrita(outro: dict, roteiro: dict, nomes: set[str], personagens: list[dict[str, Any]],
                       novelinha: dict[str, Any] | None) -> tuple[dict, dict]:
    """Prepara a reescrita da mesa (personagens novos, série) e confere com as regras do elenco."""
    outro.pop("_autor", None)
    outro["novos_personagens"] = novos_personagens(outro, nomes)
    if "molde" in roteiro:                       # o molde é do código: a reescrita não troca
        outro["molde"] = roteiro["molde"]
    if novelinha:
        outro.update({k: roteiro[k] for k in ("formato", "serie", "serie_numero", "serie_id", "serie_total")
                      if k in roteiro})
    rel = conferir(outro, nomes | {p["nome"] for p in outro["novos_personagens"]},
                   figurantes_do_roteiro(outro, personagens), exigir_elenco=True)
    return outro, rel


async def _debater(roteiro: dict, prompt: str, tema: str, pilar: str, personagens: list[dict[str, Any]],
                   nomes: set[str], novelinha: dict[str, Any] | None) -> dict:
    """A mesa: quem escreveu + até três outras IAs. Revisam; nota abaixo de 8, o autor reescreve até
    MAX_REESCRITAS vezes e fica a versão de nota maior. Se ainda ficar abaixo de 8, o roteiro é salvo
    assim mesmo, marcado "abaixo da nota": a mesa opina, o Julio decide (03/12/2026). Depois a mesa
    discute a direção. Quem cai sai da mesa; nunca trava o roteiro."""
    from . import debate_roteiro as dr
    cfg = config.carregar()["roteiro"]
    autor = roteiro.pop("_autor", None) or cfg.get("provedor", "cli")
    revisores = dr.revisores_para(autor)
    if not revisores:
        return roteiro
    debate = dr.novo(autor, revisores[0])
    debate["participantes"] += [dr.NOME.get(r, r) for r in revisores]
    escolhido = cfg.get("provedor", "cli")
    A = debate["autor"]
    if autor != escolhido and dr.NOME.get(escolhido, escolhido) != A:
        motivo = _ERRO_AUTOR.pop(escolhido, "") or _ERRO_AUTOR.pop("api" if escolhido == "cli" else escolhido, "")
        dr.falar(debate, "Estúdio", "aviso", f"{dr.NOME.get(escolhido, escolhido)} não respondeu"
                 f"{f' ({motivo})' if motivo else ''}: {A} escreveu no lugar.", fase="roteiro")
    dr.falar(debate, A, "roteirista", dr.resumo_roteiro(roteiro), fase="roteiro")
    presentes, pareceres = await _rodada(debate, roteiro, tema, pilar, personagens, revisores, autor)
    if not pareceres:                               # ninguém conseguiu revisar: segue com o roteiro
        dr.falar(debate, "Estúdio", "decisao", "Nenhuma IA conseguiu revisar agora. Fica o roteiro original.",
                 fase="roteiro")
        debate["decisao"] = "sem revisão"
        dr.fechar(debate)
        roteiro["_debate"] = debate
        return roteiro
    debate["revisor"] = " + ".join(dr.NOME.get(r, r) for r in presentes)
    parecer = dr.juntar(pareceres)
    final = parecer                                  # parecer da melhor versão até agora
    original = roteiro
    tentativa = 0
    while final["nota"] < dr.NOTA_MINIMA and final["dicas"] and tentativa < dr.MAX_REESCRITAS:
        tentativa += 1
        parecer = final
        dicas = "\n".join(f"- {d}" for d in parecer["dicas"])
        novo_prompt = (prompt + f"\n\nA MESA ({debate['revisor']}) leu sua versão e deu nota {parecer['nota']:g}/10 "
                       f"(precisa de {dr.NOTA_MINIMA:g}): {parecer['comentario']}\nDicas:\n{dicas}\n"
                       "Reescreva o roteiro inteiro aplicando as dicas, mantendo todas as regras e o mesmo formato JSON.")
        try:
            try:
                outro = await _pedir(novo_prompt, autor)
            except ErroRoteiro as erro:                # o autor caiu: outra IA da mesa reescreve
                dr.saiu(debate, A, erro)
                substituto = presentes[0]
                A = dr.NOME.get(substituto, substituto)
                autor = substituto
                outro = await _pedir(novo_prompt, substituto)
            outro, rel = _preparar_reescrita(outro, roteiro, nomes, personagens, novelinha)
            if not rel["ok"]:
                # quebrou uma regra (gente demais falando, Léo sem fala…): o autor corrige uma vez
                dr.falar(debate, A, "roteirista", "A reescrita quebrou uma regra ("
                         + "; ".join(rel["erros"])[:200] + "). Corrigindo.", fase="roteiro")
                outro = await _pedir(novo_prompt + "\n\nSua reescrita foi recusada por: "
                                     + "; ".join(rel["erros"]) + ". Corrija só isso e reenvie o JSON inteiro.",
                                     autor)
                outro, rel = _preparar_reescrita(outro, roteiro, nomes, personagens, novelinha)
            if novelinha and not serie.memoria_valida(outro.get("continuidade")):
                raise ErroRoteiro("Reescrita sem continuidade válida.")
            if not rel["ok"]:
                raise ErroRoteiro("; ".join(rel["erros"])[:200])
        except Exception as erro:
            dr.falar(debate, A, "roteirista", f"Reescrita {tentativa} de {dr.MAX_REESCRITAS} não passou nas regras "
                     f"({str(erro)[:140]}). Fico com a versão anterior.", fase="roteiro")
            continue
        dr.falar(debate, A, "roteirista", f"Reescrita {tentativa} de {dr.MAX_REESCRITAS}. Apliquei as dicas: "
                 + "; ".join(parecer["dicas"])[:400] + " " + dr.resumo_roteiro(outro), reescrita=True, fase="roteiro")
        _, finais = await _rodada(debate, outro, tema, pilar, personagens, presentes, autor)
        nova = dr.juntar(finais) if finais else None
        if nova is None or nova["nota"] >= parecer["nota"]:
            outro["pilar"] = pilar
            outro["_revisao"] = rel
            roteiro = outro
            debate["reescrita_usada"] = True
            debate["reescritas"] = tentativa
            if nova is None:                           # ninguém revisou a reescrita: para aqui
                break
            final = nova
        else:
            dr.falar(debate, A, "roteirista", "A versão anterior teve nota maior: fico com ela.", fase="roteiro")
    debate["alteracao_pct"] = dr.alteracao_pct(original, roteiro) if roteiro is not original else 0
    nota = final["nota"]
    debate["nota_final"] = nota
    debate["reescritas"] = tentativa                # tentadas, mesmo as que ficaram piores
    debate.setdefault("reescrita_usada", False)
    debate["abaixo_da_nota"] = nota < dr.NOTA_MINIMA
    if debate["abaixo_da_nota"]:
        debate["decisao"] = dr.DECISAO_FRACA
        dr.falar(debate, "Estúdio", "decisao",
                 f"A mesa achou fraco: nota {nota:g}/10, abaixo de {dr.NOTA_MINIMA:g}, depois de "
                 f"{tentativa} reescrita(s). Fica salva a melhor versão para você ler e decidir.", fase="roteiro")
    else:
        debate["decisao"] = "aprovado"
        dr.falar(debate, "Estúdio", "decisao",
                 f"Roteiro: {debate['decisao']} com nota {nota:g}/10.", fase="roteiro")
    if cfg.get("mesa_direcao", True) is not False:
        roteiro = await _mesa_direcao(roteiro, debate, tema, autor, presentes, nomes)
    dr.falar(debate, "Estúdio", "decisao", "A mesa terminou. Vai para a sua revisão no painel.", fase="fim")
    dr.fechar(debate)
    roteiro["_debate"] = debate
    return roteiro


async def _mesa_direcao(roteiro: dict, debate: dict, tema: str, autor: str, presentes: list[str],
                        nomes: set[str]) -> dict:
    """As IAs que sobraram propõem a direção (câmera, desenho, emoção, ação, efeito); o autor decide.
    O texto das falas nunca muda aqui: sugestão de texto fica para o Julio."""
    from . import debate_roteiro as dr
    from .vetor import efeitos
    lista_efeitos = list(efeitos.EFEITOS)
    propostas: list[dict] = []
    dr.falar(debate, "Estúdio", "aviso", "Agora a mesa discute a direção: enquadramento, desenho, emoção e ação "
             "de cada fala. O texto aprovado não muda.", fase="direcao")
    for rev in presentes:
        nome = dr.NOME.get(rev, rev)
        if nome in debate.get("fora_da_mesa", []):
            continue
        try:
            bruto = await _pedir(dr.prompt_direcao(roteiro, tema, nome, dr.conversa_ate_aqui(debate, "direcao"),
                                                   EMOCOES, lista_efeitos), rev, dr.MODELO_REVISOR.get(rev))
        except Exception as erro:
            dr.saiu(debate, nome, erro)
            continue
        p = dr.limpar_proposta(bruto, nome)
        propostas.append(p)
        texto = p["comentario"] or "Sem ajustes."
        dr.falar(debate, nome, "diretor", texto, fase="direcao",
                 dicas=[f"cena {a['cena']}" + (f" fala {a['fala']}" if a["fala"] is not None else "")
                        + f" · {a['campo']}: {a['valor']}" for a in p["ajustes"]])
    ajustes = [a for p in propostas for a in p["ajustes"]]
    sugestoes = [s for p in propostas for s in p["sugestoes_texto"]]
    if sugestoes:
        debate["sugestoes_texto"] = sugestoes
    if not ajustes:
        dr.falar(debate, "Estúdio", "decisao", "Direção: a mesa não pediu mudanças.", fase="direcao")
        return roteiro
    A = dr.NOME.get(autor, autor)
    quem_decide = autor if A not in debate.get("fora_da_mesa", []) else (presentes[0] if presentes else autor)
    try:
        decisao = await _pedir(dr.prompt_decisao(roteiro, dr.NOME.get(quem_decide, quem_decide), ajustes,
                                                 dr.conversa_ate_aqui(debate, "direcao")), quem_decide)
        aceitos = [ajustes[i] for i in decisao.get("aceitos") or [] if isinstance(i, int) and 0 <= i < len(ajustes)]
        comentario = str(decisao.get("comentario") or "").strip()[:500]
    except Exception as erro:
        dr.saiu(debate, dr.NOME.get(quem_decide, quem_decide), erro)
        aceitos, comentario = [], "Sem quem decida: a direção fica como estava."
    novo, aplicados = dr.aplicar_direcao(roteiro, aceitos, EMOCOES, lista_efeitos)
    if aplicados:
        rel = conferir(novo, nomes | {p["nome"] for p in novo.get("novos_personagens") or []})
        if rel["ok"]:
            novo["_revisao"] = rel
            roteiro = novo
        else:
            aplicados = []
            comentario += " (Os ajustes quebrariam uma regra do canal: ficaram de fora.)"
    debate["direcao_aplicada"] = aplicados
    dr.falar(debate, dr.NOME.get(quem_decide, quem_decide), "coordena", comentario or "Decidido.", fase="direcao",
             dicas=[f"cena {a['cena']}" + (f" fala {a['fala']}" if a["fala"] is not None else "")
                    + f" · {a['campo']}: {a['valor']} (de {a['de']})" for a in aplicados])
    dr.falar(debate, "Estúdio", "decisao", f"Direção: {len(aplicados)} de {len(ajustes)} ajustes aceitos."
             + (f" {len(sugestoes)} sugestão(ões) de texto esperam você." if sugestoes else ""), fase="direcao")
    return roteiro


async def planejar_serie(tema: str, personagens: list[dict[str, Any]], *, pilar: str = "Escola",
                         episodios: int = serie.MAX_EPISODIOS,
                         anteriores: list[str] | None = None) -> dict[str, Any]:
    """A bíblia da novelinha: até cinco episódios em que um paga o gancho do outro."""
    pedido = tema.strip() or "Escolha você uma história boa, no pilar indicado."
    historico = ("\nJá existem: " + "; ".join(anteriores[:12])) if anteriores else ""
    orientacao = pilares.orientacao(pilar)
    prompt = (
        f"Você é o roteirista do canal de desenho animado \"E Se Fosse?\".{historico}\n\n"
        f"Vai nascer uma NOVELINHA de {episodios} episódios curtos (Shorts de 40 a 55 s), "
        f"pilar {pilar}. Cada episódio fecha a própria piada, mas termina na pergunta que só "
        f"o seguinte responde: é isso que faz quem assistiu voltar amanhã.\n\n"
        f"{REGRAS}\n\n{bloco_elenco(personagens)}\n\n"
        f"{orientacao}\n{ORIGINALIDADE}\nTEMA: {pedido}\n\n"
        "REGRAS DA NOVELINHA\n"
        "- A série tem uma premissa que cabe em uma frase e um lugar que cresce a cada dia.\n"
        "- Cada episódio sobe um degrau: o problema do anterior vira o começo do seguinte.\n"
        "- O gancho é a premissa do episódio seguinte escrita como pergunta "
        f"(\"Próximo: e se ...?\"), com no máximo {serie.MAX_PALAVRAS_GANCHO} palavras.\n"
        "- O último episódio fecha a história: gancho vazio.\n"
        "- Nada de marca registrada, nada de \"inscreva-se\".\n\n"
        "Responda SOMENTE com um JSON válido:\n"
        '{"serie": "nome curto da série", "premissa": "a história toda em uma frase",\n'
        ' "episodios": [{"numero": 1, "premissa": "o que acontece neste episódio",\n'
        '                "gancho": "Próximo: e se ...?"}]}')
    return serie.limpar_plano(await _pedir(prompt), episodios)


async def sugerir_temas(personagens: list[dict[str, Any]], pilar: str = "Escola",
                        quantos: int = 6, anteriores: list[str] | None = None) -> list[str]:
    historico = ("\nJá existem: " + "; ".join(anteriores[:12])) if anteriores else ""
    prompt = (
        f"Canal de desenho de humor para 10 a 16 anos, pilar {pilar}.\n"
        f"{pilares.orientacao(pilar)}\n"
        f"Elenco: {', '.join(p['nome'] for p in personagens)}.{historico}\n\n"
        f"{ORIGINALIDADE} Cada sugestão deve explorar um conflito diferente.\n"
        f"Dê {quantos} temas novos no formato \"E se ...?\", ligados à vida de quem assiste "
        f"(escola, família, jogos, Brasil). Sem marca registrada.\n"
        f"Responda só um JSON: {{\"temas\": [\"E se ...?\"]}}")
    dados = await _pedir(prompt)
    return [str(t) for t in dados.get("temas", [])][:quantos]
