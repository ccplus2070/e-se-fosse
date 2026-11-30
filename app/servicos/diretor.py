"""O diretor de cena.

O roteiro diz o que é FALADO; o diretor diz o que se VÊ.

Para cada fala ele escolhe:
  - uma ação física (comer, apontar, cair, esconder o celular);
  - o objeto da ação (banana, bola, prova), quando a fala cita um;
  - o movimento que o corpo faz enquanto fala (mastigar, tremer, pular).

Antes a arte era uma pose por cena e a fala "estou comendo banana" aparecia
com o personagem parado. Agora cada fala tem o seu desenho e o corpo reage no
ritmo certo.

O traço não muda: os prompts continuam saindo do ESTILO do estúdio. O diretor
só descreve a ação que a arte deve mostrar.
"""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from typing import Any


def _norm(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


@dataclass(frozen=True)
class Acao:
    chave: str
    pistas: tuple[str, ...]
    modelo: str          # frase em inglês; {obj} é trocado pelo objeto
    movimento: str


# Verbos que desenham a cena. A ordem importa: o primeiro que casar vence.
ACOES: tuple[Acao, ...] = (
    Acao("erguer_braco", ("ergue o braço", "erguendo o braço", "levanta o braço"),
         "raising one arm", "erguer_braco"),
    Acao("andar", ("andar", "andando", "caminha", "caminhando"),
         "walking with alternating steps", "andar"),
    Acao("abaixar", ("abaixa", "abaixar", "abaixando", "agacha", "agachando"),
         "ducking down and straightening back up", "abaixar"),
    Acao("sentar", ("sentando", "senta no chão", "senta na cadeira"),
         "sitting down and staying seated", "sentar"),
    Acao("levantar", ("se levanta", "levantando do chão", "levanta da cadeira"),
         "standing up from a seated position", "levantar"),
    Acao("girar", ("girando", "gira no lugar", "dá uma volta no lugar"),
         "spinning in place with arms out", "girar"),
    Acao("soltar", ("solta", "soltando", "deixa cair", "deixando cair"),
         "dropping {obj} from an open hand", "soltar"),
    Acao("tropecar_e_cair", ("tropeça e cai", "tropeçando e caindo"),
         "stumbling and falling onto the floor, staying down", "tropecar_e_cair"),
    Acao("tropecar", ("tropeça e se equilibra", "tropeça sem cair", "tropeçando sem cair"),
         "stumbling and regaining balance", "tropecar"),
    Acao("assentir", ("assente", "assentindo"),
         "nodding once in agreement", "assentir"),
    Acao("negar", ("nega com a cabeça", "negando com a cabeça"),
         "shaking their head in disagreement", "negar"),
    Acao("olhar_de_lado", ("olha de lado", "olhando de lado", "olha de canto"),
         "glancing sideways, staying still", "olhar_de_lado"),
    Acao("dar_de_ombros", ("dá de ombros", "dando de ombros"),
         "shrugging with both hands open", "dar_de_ombros"),
    Acao("recuar", ("recua de susto", "se encolhe de susto"),
         "recoiling in surprise with both feet planted", "recuar"),
    Acao("sussurrar", ("sussurra", "sussurrando", "sussurrou"),
         "whispering, hand near the mouth", "sussurrar"),
    Acao("apresentar", ("exibe", "exibindo", "apresenta o objeto"),
         "holding up {obj} for others to see", "apresentar"),
    Acao("levitar", ("levita", "levitando", "flutua no ar", "flutuando no ar"),
         "levitating gently above the ground", "levitar"),
    Acao("mexer",
         ("mexer", "mexendo", "misturar", "misturando", "remexer", "remexendo"),
         "stirring with {obj}, moving the arm while keeping both feet planted", "mexer"),
    Acao("comer",
         ("comendo", "comer", "come", "comeu", "mastiga", "mastigando", "mordendo",
          "morde", "devora", "devorando", "engole", "merenda", "lancha", "almoca",
          "almocando", "janta"),
         "eating {obj} right now, holding it up to the mouth, chewing with an open "
         "mouth and crumbs flying", "comer"),
    Acao("beber",
         ("bebendo", "beber", "bebe", "sorve", "toma agua", "toma suco"),
         "drinking {obj}, head tilted back, eyes wide", "beber"),
    Acao("correr",
         ("corre", "correu", "correndo", "correr", "foge", "fugir", "fugiu",
          "dispara", "persegue", "sai voando"),
         "running fast to the side, arms back, legs stretched, speed lines behind",
         "correr"),
    Acao("pular",
         ("pula", "pulou", "pulando", "pular", "salta", "saltou", "quica"),
         "jumping high in the air, arms up, legs tucked under the body", "pular"),
    # "cai" sozinho fica de fora: "a prova cai na sexta" é data, não tombo.
    Acao("cair",
         ("caiu", "caindo", "cair", "despenca", "despencou", "tomba", "tombou",
          "escorrega", "escorregou", "tropeça", "tropeçou"),
         "falling backwards, arms flailing, one foot up in the air", "cair"),
    Acao("tremer",
         ("treme", "tremeu", "tremendo", "tremer", "sacode", "nervoso", "medo"),
         "shaking with fear, knees together, teeth chattering, sweat drops",
         "tremer"),
    Acao("rir",
         ("ri", "riu", "rindo", "gargalha", "gargalhou", "zomba", "morre de rir"),
         "laughing hard, holding the belly, head thrown back", "rir"),
    Acao("chorar",
         ("chora", "chorou", "chorando", "lágrima", "lagrima"),
         "crying, tears shooting out of the eyes, mouth open", "chorar"),
    Acao("dormir",
         ("dorme", "dormiu", "dormindo", "sono", "cochila"),
         "sleeping standing up, head tilted to one side, eyes closed", "dormir"),
    Acao("acenar", ("acena", "acenar", "acenando"),
         "waving hello with one hand", "acenar"),
    Acao("apontar",
         ("aponta", "apontou", "apontando", "mostra", "indica", "olha ali"),
         "pointing straight ahead with one arm, eyebrows raised", "apontar"),
    Acao("esconder",
         ("esconde", "escondeu", "esconder", "escondido", "escondendo", "se esconde"),
         "hiding {obj} behind the back, glancing sideways, sweat drops", "esconder"),
    Acao("pegar",
         ("pega", "pegou", "pegando", "agarra", "agarrou", "rouba", "roubou"),
         "grabbing {obj} with both hands, leaning forward", "pegar"),
    Acao("escrever",
         ("escreve", "escreveu", "escrevendo", "escrever", "anota", "anotou",
          "copiar", "copia", "rabisca"),
         "writing on {obj} with a pen, tongue out in concentration", "escrever"),
    Acao("jogar",
         ("joga", "jogou", "jogando", "jogar", "chuta", "chutou", "arremessa",
          "arremessou", "lança", "lançou", "lanca"),
         "throwing {obj} with a big wind-up, one leg forward", "jogar"),
    Acao("empurrar",
         ("empurra", "empurrou", "aperta", "força", "forca"),
         "pushing hard with both hands, leaning the whole body forward", "empurrar"),
    Acao("abracar",
         ("abraça", "abraçou", "abraçar", "abraco", "abraço", "consola", "consolou"),
         "hugging tightly, eyes closed, happy face", "abracar"),
    Acao("dancar",
         ("dança", "dançou", "danca", "dancou", "dançando", "comemora", "comemorou"),
         "dancing, arms up, hips to one side, big smile", "dancar"),
    Acao("gritar",
         ("grita", "gritou", "gritando", "gritar", "berra", "berrou", "susto",
          "assusta", "assustou", "alarme"),
         "shouting loudly, mouth wide open, hands cupped around the mouth", "gritar"),
)

# Objeto citado -> como ele aparece no desenho.
OBJETOS: tuple[tuple[str, str], ...] = (
    ("banana", "a banana"), ("sanduiche", "a sandwich"), ("sanduíche", "a sandwich"),
    ("lanche", "a snack"), ("bolo", "a piece of cake"), ("pizza", "a slice of pizza"),
    ("suco", "a juice box"), ("agua", "a glass of water"), ("água", "a glass of water"),
    ("bola", "a ball"), ("celular", "a phone"), ("livro", "a book"),
    ("caderno", "a notebook"), ("caneta", "a pen"), ("lapis", "a pencil"),
    ("lápis", "a pencil"), ("prova", "a test paper"), ("controle", "a game controller"),
    ("mochila", "a backpack"), ("cadeira", "a chair"), ("mesa", "a table"),
    ("porta", "the door"),
)

# Objeto padrão quando a ação pede um e a fala não disse qual.
PADRAO = {"mexer": "a spoon", "comer": "a snack", "beber": "a juice box", "pegar": "it",
          "escrever": "a notebook", "jogar": "a ball"}

# Nome que aparece no painel para o diretor escolher a ação à mão.
ROTULOS = {
    "erguer_braco": "Erguendo o braço", "andar": "Andando", "abaixar": "Abaixando", "sentar": "Sentando",
    "levantar": "Levantando", "girar": "Girando", "soltar": "Soltando objeto",
    "tropecar_e_cair": "Tropeçando e caindo",
    "tropecar": "Tropeçando e recuperando o equilíbrio",
    "assentir": "Assentindo", "negar": "Negando com a cabeça",
    "olhar_de_lado": "Olhando de lado", "dar_de_ombros": "Dando de ombros",
    "recuar": "Recuando de susto", "sussurrar": "Sussurrando",
    "apresentar": "Exibindo um objeto", "levitar": "Levitando",
    "mexer": "Mexendo com um objeto",
    "comer": "Comendo", "beber": "Bebendo", "correr": "Correndo",
    "pular": "Pulando", "cair": "Caindo", "tremer": "Tremendo",
    "rir": "Rindo", "chorar": "Chorando", "dormir": "Dormindo",
    "acenar": "Acenando", "apontar": "Apontando", "esconder": "Escondendo", "pegar": "Pegando",
    "escrever": "Escrevendo", "jogar": "Jogando", "empurrar": "Empurrando",
    "abracar": "Abraçando", "dancar": "Dançando", "gritar": "Gritando",
}


def catalogo() -> list[dict[str, str]]:
    """As ações que o painel oferece para corrigir o diretor."""
    return [{"chave": a.chave, "rotulo": ROTULOS.get(a.chave, a.chave),
             "modelo": a.modelo, "padrao": PADRAO.get(a.chave, "it")}
            for a in ACOES]


def acao_por_chave(chave: str) -> Acao | None:
    for acao in ACOES:
        if acao.chave == chave:
            return acao
    return None


def _tem_palavra(texto: str, pista: str) -> bool:
    """A pista aparece como palavra inteira, nunca dentro de outra.

    Sem isso "jogador" virava "jogando bola" e "a prova cai na sexta"
    virava a professora caindo no chão.
    """
    alvo = _norm(pista)
    if not alvo:
        return False
    return re.search(rf"(?<!\w){re.escape(alvo)}(?!\w)", texto) is not None


def _achar_acao(texto: str) -> Acao | None:
    for acao in ACOES:
        if any(_tem_palavra(texto, p) for p in acao.pistas):
            return acao
    return None


def _achar_objeto(texto: str) -> str:
    for pista, ingles in OBJETOS:
        if _tem_palavra(texto, pista):
            return ingles
    return ""


def _cita(descricao: str, personagem: Any) -> bool:
    """A descrição da cena é sobre essa personagem? (nome inteiro)

    Sem isso, "Mel sai correndo pela sala" fazia a Dona Sônia correr ao dizer
    "Melissa, senta", e o Bolinha correr ao latir.
    """
    nome = str(personagem or "").strip()
    return bool(nome) and _tem_palavra(_norm(descricao), nome)


# Verbo em inglês (quando o roteirista já escreveu acao_visual) -> movimento.
PISTAS_MOVIMENTO = (
    ("raising one arm", "erguer_braco"), ("raising an arm", "erguer_braco"),
    ("walking", "andar"), ("ducking", "abaixar"), ("crouching", "abaixar"),
    ("sitting down", "sentar"), ("standing up", "levantar"), ("spinning", "girar"),
    ("dropping", "soltar"), ("letting go", "soltar"),
    ("stumbling and falling", "tropecar_e_cair"), ("stumbling", "tropecar"),
    ("nodding", "assentir"), ("shaking their head", "negar"), ("shaking his head", "negar"),
    ("shaking her head", "negar"), ("glancing sideways", "olhar_de_lado"),
    ("shrugging", "dar_de_ombros"), ("recoiling", "recuar"), ("whispering", "sussurrar"),
    ("holding up", "apresentar"), ("levitating", "levitar"),
    ("stirring", "mexer"), ("mixing", "mexer"),
    ("eating", "comer"), ("chewing", "comer"), ("drinking", "beber"),
    ("running", "correr"), ("jumping", "pular"), ("falling", "cair"),
    ("shaking", "tremer"), ("laughing", "rir"), ("crying", "chorar"),
    ("sleeping", "dormir"), ("waving", "acenar"), ("grabbing", "pegar"), ("pointing", "apontar"), ("writing", "escrever"),
    ("throwing", "jogar"), ("pushing", "empurrar"), ("hugging", "abracar"),
    ("dancing", "dancar"), ("shouting", "gritar"), ("hiding", "esconder"),
)


def _movimento_por_texto(texto: str, acao: Acao | None) -> str:
    for pista, chave in PISTAS_MOVIMENTO:
        if pista in texto:
            return chave
    return acao.movimento if acao else "fala"


def dirigir_fala(fala: dict[str, Any], cena: dict[str, Any],
                 ajuste: dict[str, Any] | None = None) -> dict[str, Any]:
    """Decide o que aparece na tela durante esta fala.

    ajuste é a correção feita à mão no painel: a ação escolhida, um prompt
    escrito por você e/ou o pedido para não desenhar esta imagem.
    """
    # Ordem: correção à mão > ação escrita no roteiro > verbo na fala >
    # descrição da cena (só se for sobre quem fala) > pose de fala.
    # A descrição descreve o conjunto ("Léo percebe o loop e se assusta") e, se
    # entrasse sempre, todos os personagens da cena fariam a mesma ação.
    da_fala = _norm(fala.get("texto", ""))
    da_cena = _norm(cena.get("descricao_visual", ""))
    declarado = " ".join(str(fala.get("acao_visual") or "").split())
    acao = _achar_acao(da_fala)
    objeto = _achar_objeto(da_fala)
    if acao is None and not declarado and _cita(da_cena, fala.get("personagem")):
        # Fala sem ação própria: a descrição só vale se for sobre quem fala.
        acao = _achar_acao(da_cena)
        objeto = objeto or _achar_objeto(da_cena)

    if declarado:
        # O roteirista escreveu o que o corpo faz nesta fala: é a fonte.
        prompt = declarado
        do_prompt = _movimento_por_texto(_norm(declarado), None)
        if do_prompt != "fala":
            acao = acao_por_chave(do_prompt)
            movimento = do_prompt
        else:
            movimento = acao.movimento if acao else "fala"
    elif acao:
        prompt = acao.modelo.format(obj=objeto or PADRAO.get(acao.chave, "it"))
        movimento = acao.movimento
    else:
        prompt = ("talking to the others, gesturing with one hand, leaning slightly "
                  "toward them, mouth open mid-word")
        movimento = "fala"

    # -------------------------------------------------- correção feita à mão
    if ajuste:
        escolhida = acao_por_chave(str(ajuste.get("acao") or ""))
        if escolhida:
            acao = escolhida
            prompt = escolhida.modelo.format(
                obj=objeto or PADRAO.get(escolhida.chave, "it"))
            movimento = escolhida.movimento
        escrito = str(ajuste.get("prompt") or "").strip()
        if escrito:
            prompt = escrito

    return {"acao": acao.chave if acao else "", "objeto": objeto,
            "prompt": prompt, "movimento": movimento,
            "desligado": bool((ajuste or {}).get("desligado"))}


def planejar(roteiro: dict[str, Any],
             ajustes: dict[tuple[int, int], dict[str, Any]] | None = None) -> dict[str, Any]:
    """Marca a direção de cada fala dentro do roteiro.

    Sem ajustes é idempotente: o que já foi dirigido fica como está. Com
    ajustes (o que você corrigiu no painel) a direção é refeita na hora.
    """
    for cena in roteiro.get("cenas", []):
        for i, fala in enumerate(cena.get("falas", [])):
            ajuste = None
            if ajustes is not None:
                ajuste = ajustes.get((int(cena.get("id", 0)), i)) \
                    or {"desligado": False}
            if fala.get("_direcao") and ajustes is None:
                continue
            direcao = dirigir_fala(fala, cena, ajuste)
            fala["_direcao"] = direcao
            # acao_visual é só o que o roteirista escreveu. Gravar aqui o
            # prompt deduzido congelaria o palpite no roteiro salvo.
            fala["movimento"] = direcao["movimento"]
            if direcao.get("desligado"):
                fala["_sem_momento"] = True
            else:
                fala.pop("_sem_momento", None)
        cena["_reacao"] = any(
            f.get("movimento") in ("gritar", "cair", "tremer", "empurrar")
            for f in cena.get("falas", []))
    roteiro["_dirigido"] = True
    return roteiro


def movimento_do_ator(chave: str, p: float, reacao: bool = False) -> dict[str, float]:
    """Deslocamento e deformação do corpo no ponto p (0 a 1) da fala.

    Squash & stretch é o que dá cara de desenho: o corpo estica e achata no
    ritmo da ação, sem trocar a imagem e sem mudar o traço.
    """
    p = max(0.0, min(1.0, p))

    def onda(ciclos: float) -> float:
        return math.sin(p * math.pi * 2 * ciclos)

    m = {"x": 0.0, "y": 0.0, "escala": 1.0,
         "escala_x": 1.0, "escala_y": 1.0, "giro": 0.0}

    if chave == "comer":
        mastigar = abs(onda(3))
        m["y"] = -0.008 * mastigar
        m["escala_y"] = 1 + 0.020 * mastigar
        m["giro"] = 1.8 * onda(1.5)
    elif chave == "beber":
        m["giro"] = 4.0 * onda(1)
        m["y"] = -0.006 * abs(onda(2))
    elif chave == "correr":
        m["x"] = 0.030 * onda(4)
        m["y"] = -0.014 * abs(onda(4))
        m["giro"] = 6.0
        m["escala_x"] = 1.04          # esticado na direção da corrida
    elif chave == "pular":
        salto = math.sin(p * math.pi) ** 2
        m["y"] = -0.060 * salto
        m["escala_y"] = 1 + 0.055 * salto
        m["escala_x"] = 1 - 0.03 * salto
    elif chave == "cair":
        queda = min(1.0, p * 2)
        m["giro"] = 16.0 * queda
        m["y"] = 0.020 * queda
    elif chave == "tremer":
        m["x"] = 0.008 * math.sin(p * math.pi * 30)
        m["giro"] = 1.2 * math.sin(p * math.pi * 18)
    elif chave == "rir":
        pulso = abs(onda(3))
        m["escala_y"] = 1 + 0.032 * pulso
        m["y"] = -0.010 * pulso
        m["giro"] = 2.2 * onda(1.5)
    elif chave == "chorar":
        m["y"] = 0.010 * abs(onda(2))
        m["giro"] = -2.0
    elif chave == "dormir":
        m["giro"] = 7.0 + 1.5 * onda(0.5)
        m["y"] = 0.012
    elif chave == "apontar":
        m["giro"] = 3.0
        m["x"] = 0.010
    elif chave in ("pegar", "jogar"):
        m["giro"] = 9.0 * math.sin(p * math.pi)
    elif chave == "escrever":
        m["y"] = -0.004 * abs(onda(4))
        m["giro"] = 2.0
    elif chave == "esconder":
        m["giro"] = -4.0
        m["escala_x"] = 0.95
        m["escala_y"] = 0.97
        m["y"] = 0.006
    elif chave == "empurrar":
        m["giro"] = 11.0
        m["x"] = 0.020
    elif chave == "abracar":
        m["escala_x"] = 1.06
        m["y"] = -0.004
    elif chave == "dancar":
        m["x"] = 0.030 * onda(1)
        m["giro"] = 2.5 * onda(1)
    elif chave == "gritar":
        grito = abs(onda(4))
        m["escala_x"] = 1 + 0.020 * grito
        m["escala_y"] = 1 + 0.020 * grito
        m["x"] = 0.004 * math.sin(p * math.pi * 24)
    elif reacao:
        # Reação breve com os pés apoiados.
        m["giro"] = -3.0 * math.sin(math.pi * min(1.0, p * 4)) ** 2
    # A pose entra e sai suavemente nos limites da fala.
    borda = min(1.0, p * 8, (1 - p) * 8)
    peso = borda * borda * (3 - 2 * borda)
    for eixo in m:
        repouso = 1.0 if eixo.startswith("escala") else 0.0
        m[eixo] = repouso + (m[eixo] - repouso) * peso
    return m
