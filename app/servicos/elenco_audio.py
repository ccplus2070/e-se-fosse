"""Direção de áudio automática.

O app decide sozinho, a partir da descrição do personagem e do cenário:
  - qual perfil de voz cada personagem recebe (idade, sexo, energia, timbre);
  - se o personagem é bicho, e nesse caso como ele "fala";
  - qual som de ambiente roda por trás de cada cena;
  - quais efeitos sonoros entram em cada ação.

Nada disso precisa de decisão humana: o usuário só ouve e troca se não gostar.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, asdict, field
from typing import Any

TOM_DE_FALA = {"aguda": 5, "grave": -5}


def tom_da_fala(valor: Any) -> str:
    """Tom temporário da fala, independente da voz fixa do personagem."""
    nome = str(valor or "").strip().lower()
    nome = {"fina": "aguda", "grossa": "grave"}.get(nome, nome)
    return nome if nome in TOM_DE_FALA else "normal"

# --------------------------------------------------------------------------- #
# Perfis de voz
# --------------------------------------------------------------------------- #


@dataclass
class PerfilVoz:
    """Como a voz do personagem deve soar. Vira prompt de criação de voz + ajustes."""

    rotulo: str
    sexo: str = "neutro"            # masculino | feminino | neutro
    idade: str = "jovem"            # crianca | jovem | adulto | idoso
    energia: str = "media"          # baixa | media | alta
    altura: float = 0.0             # semitons de ajuste de tom (pitch)
    velocidade: float = 1.0
    exagero: float = 0.6            # Chatterbox: 0.5 normal, 0.7+ expressivo
    estabilidade: float = 0.35      # ElevenLabs: baixo = mais emoção
    especie: str = "humano"         # humano | cachorro | gato | ave | outro
    descricao: str = ""
    voz_edge: str = ""             # prompt para criar a voz por descrição

    def como_dict(self) -> dict[str, Any]:
        return asdict(self)


# Pistas na descrição do personagem -> ajustes no perfil.
PISTAS_SEXO = {
    "feminino": ["menina", "garota", "mulher", "senhora", "vovó", "vovo", "professora",
                 "tia", "mãe", "mae", "blogueira", "dona", "vizinha", "colega elétrica",
                 "aluna", "amiga", "irmã", "irma", "cadela", "gata", "filha"],
    "masculino": ["menino", "garoto", "homem", "senhor", "vovô", "professor",
                  "tio", "pai", "moço", "moco", "velho", "rapaz", "vizinho",
                  "aluno", "amigo", "irmão", "irmao", "filho", "cão", "cao"],
}

PISTAS_IDADE = {
    "crianca": ["criança", "crianca", "menino", "menina", "garoto", "garota", "guri", "guria", "bebê", "bebe", "aluno pequeno"],
    "idoso": ["velho", "idoso", "vovó", "vovo", "vovô", "senhor", "senhora", "aposentado", "rabugento"],
    "adulto": ["professor", "professora", "pai", "mãe", "mae", "tia", "tio", "fiscal",
               "policial", "dono", "chefe", "vizinho", "motorista"],
}

PISTAS_ENERGIA_ALTA = ["hiperativ", "elétric", "eletric", "agitad", "barulhent", "animad",
                       "frenétic", "frenetic", "ansios", "pânico", "panico", "acelerad",
                       "grita", "rápido", "rapido", "empolgad"]
PISTAS_ENERGIA_BAIXA = ["pregui", "cansad", "lent", "apátic", "apatic", "zen", "entediad",
                        "desinteressad", "calm", "sonolent", "resmungã", "resmunga"]

ESPECIES = {
    "cachorro": ["cachorro", "cão", "cao", "vira-lata", "vira lata", "cadela", "dog", "pastor", "poodle"],
    "gato": ["gato", "gata", "felino"],
    "ave": ["pombo", "galo", "galinha", "ganso", "pato", "papagaio", "ave", "pássaro", "passaro", "tucano"],
    "roedor": ["esquilo", "rato", "capivara", "hamster", "porquinho"],
    "outro": ["sapo", "bode", "cabra", "guaxinim", "vaca", "porco", "macaco", "jacaré", "jacare"],
}

# Vocalização e tom por espécie. Bicho não fala frase comprida: solta som curto
# e, quando fala, sai com a voz bem deslocada de tom, que é o que faz graça.
VOZ_ANIMAL = {
    "cachorro": {"vocalizacao": ["au", "auau", "rrrf", "ãff"], "altura": 5.0, "velocidade": 1.12, "exagero": 0.85},
    "gato": {"vocalizacao": ["miau", "mrrrau", "fsss"], "altura": 7.0, "velocidade": 1.05, "exagero": 0.8},
    "ave": {"vocalizacao": ["cruu", "pi-pi", "quá", "cocoricó"], "altura": 9.0, "velocidade": 1.25, "exagero": 0.9},
    "roedor": {"vocalizacao": ["tc-tc", "iii", "nhac"], "altura": 11.0, "velocidade": 1.3, "exagero": 0.9},
    "outro": {"vocalizacao": ["béé", "ué", "hmpf"], "altura": -3.0, "velocidade": 0.9, "exagero": 0.75},
}

# Voz de DESENHO, não de locutor: os extremos são exagerados de propósito.
# Criança bem aguda e acelerada, idoso bem grave e arrastado. É isso que dá
# cara de desenho animado e diferencia o canal de vídeo narrado por IA.
AJUSTE_IDADE = {
    "crianca": (10.0, 1.20),
    "jovem": (4.0, 1.10),
    "adulto": (0.0, 1.0),
    "idoso": (-8.0, 0.82),
}
AJUSTE_SEXO = {"feminino": 5.0, "masculino": -5.0, "neutro": 0.0}
AJUSTE_ENERGIA = {"alta": (0.30, 1.22), "media": (0.0, 1.0), "baixa": (-0.20, 0.80)}

# Emoção também mexe no tom e na velocidade: personagem em pânico fala
# mais agudo e mais rápido, triste fala mais grave e mais devagar.
AJUSTE_EMOCAO = {
    "panico": (3.5, 1.18), "susto": (4.0, 1.20), "surpresa": (2.5, 1.08),
    "empolgado": (2.0, 1.14), "feliz": (1.5, 1.06), "bravo": (-2.0, 1.10),
    "irritado": (-2.0, 1.08), "triste": (-3.0, 0.84), "neutro": (0.0, 1.0),
}

# Teto de segurança: além disso a voz vira chiado e fica ruim de ouvir.
LIMITE_TOM = 16.0
LIMITE_VELOCIDADE = (0.70, 1.45)


def ajustar_por_emocao(perfil: "PerfilVoz", emocao: str) -> "PerfilVoz":
    """Aplica a emoção da fala por cima do perfil fixo do personagem."""
    dt, dv = AJUSTE_EMOCAO.get((emocao or "neutro").lower(), (0.0, 1.0))
    novo = PerfilVoz(**perfil.como_dict())
    novo.altura = max(-LIMITE_TOM, min(LIMITE_TOM, perfil.altura + dt))
    novo.velocidade = max(LIMITE_VELOCIDADE[0],
                          min(LIMITE_VELOCIDADE[1], perfil.velocidade * dv))
    novo.exagero = min(0.95, perfil.exagero + (0.1 if dt > 1 else 0.0))
    return novo


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return texto.lower()


def _achou(texto: str, pistas: list[str]) -> bool:
    """Pedaço de palavra vale (pistas como "hiperativ" e "pregui" são começos de palavra)."""
    alvo = _normalizar(texto)
    return any(_normalizar(p) in alvo for p in pistas)


def _achou_palavra(texto: str, pistas: list[str]) -> bool:
    """Palavra inteira (com plural): "tia" não pode casar dentro de "simpatia"."""
    alvo = _normalizar(texto)
    return any(re.search(rf"(?<![a-z]){re.escape(_normalizar(p))}s?(?![a-z])", alvo) for p in pistas)


def escolher_perfil(personagem: dict[str, Any]) -> PerfilVoz:
    """Decide o perfil de voz a partir do que já está escrito sobre o personagem."""
    texto = " ".join(str(personagem.get(c, "")) for c in
                     ("nome", "papel", "descricao", "prompt_arte", "bordoes"))
    # Sexo e idade saem da ficha, não dos bordões: "Epa, crianças!" não diz a idade de quem fala.
    texto_ficha = " ".join(str(personagem.get(c, "")) for c in ("nome", "papel", "descricao", "prompt_arte"))

    # A espécie sai do papel e da descrição, nunca do nome: gente pode se chamar
    # Tucano, Gata ou Pombo sem ser bicho.
    texto_especie = " ".join(str(personagem.get(c, "")) for c in
                             ("papel", "descricao", "prompt_arte"))
    especie = "humano"
    for nome_especie, pistas in ESPECIES.items():
        if _achou_palavra(texto_especie, pistas):
            especie = nome_especie
            break

    # Correção manual ganha da adivinhação: o usuário pode fixar na tela.
    sexo = str(personagem.get("voz_sexo") or "auto").lower()
    if sexo not in ("masculino", "feminino", "neutro"):
        sexo = "neutro"
        for nome_sexo, pistas in PISTAS_SEXO.items():
            if _achou_palavra(texto_ficha, pistas):
                sexo = nome_sexo
                break

    idade = str(personagem.get("voz_idade") or "auto").lower()
    if idade not in ("crianca", "jovem", "adulto", "idoso"):
        idade = "jovem"
        for nome_idade, pistas in PISTAS_IDADE.items():
            if _achou_palavra(texto_ficha, pistas):
                idade = nome_idade
                break

    if _achou(texto, PISTAS_ENERGIA_ALTA):
        energia = "alta"
    elif _achou(texto, PISTAS_ENERGIA_BAIXA):
        energia = "baixa"
    else:
        energia = "media"

    voz_edge = str(personagem.get("voz_edge") or "")
    if _achou(texto, ["narrador", "voz do episodio", "voz do episódio"]):
        return PerfilVoz(
            rotulo="narrador", sexo=sexo, idade="adulto", energia="media",
            voz_edge=voz_edge, altura=-1.0, velocidade=1.02, exagero=0.55, estabilidade=0.5,
            descricao="narrador de desenho animado, voz clara e calorosa, fala com o espectador, "
                      "ritmo ágil sem ser apressado, português do Brasil",
        )

    altura, velocidade = AJUSTE_IDADE[idade]
    altura += AJUSTE_SEXO[sexo]
    delta_exagero, fator_velocidade = AJUSTE_ENERGIA[energia]
    velocidade *= fator_velocidade
    exagero = min(0.95, 0.6 + delta_exagero)

    if especie != "humano":
        traco = VOZ_ANIMAL[especie]
        altura += traco["altura"]
        velocidade *= traco["velocidade"]
        exagero = traco["exagero"]

    perfil = PerfilVoz(
        rotulo=str(personagem.get("nome", "personagem")).lower().replace(" ", "-"),
        sexo=sexo, idade=idade, energia=energia,
        altura=round(altura, 2), velocidade=round(velocidade, 3),
        exagero=round(exagero, 2),
        estabilidade=0.45 if energia == "baixa" else (0.25 if energia == "alta" else 0.35),
        especie=especie,
        voz_edge=voz_edge,
    )
    perfil.descricao = _descrever(perfil, personagem)
    return perfil


def _descrever(p: PerfilVoz, personagem: dict[str, Any]) -> str:
    """Prompt em português para criar a voz por descrição (sem clonar pessoa real)."""
    idade = {"crianca": "voz de criança", "jovem": "voz jovem",
             "adulto": "voz adulta", "idoso": "voz idosa"}[p.idade]
    sexo = {"feminino": "feminina", "masculino": "masculina", "neutro": ""}[p.sexo]
    energia = {"alta": "acelerada e empolgada", "media": "natural",
               "baixa": "arrastada e sem pressa"}[p.energia]
    partes = [f"{idade} {sexo}".strip(), energia, "português do Brasil", "tom de desenho animado"]
    if p.especie != "humano":
        partes.append(f"personagem {p.especie}, timbre engraçado e esganiçado")
    papel = str(personagem.get("papel", "")).strip()
    if papel:
        partes.append(f"papel: {papel}")
    return ", ".join(x for x in partes if x)


def fala_de_animal(texto: str, especie: str) -> dict[str, Any]:
    """Como um bicho entrega a fala.

    Fala curta sai como vocalização pura. Fala longa vira vocalização + a frase
    com a voz deslocada, que é a piada de "cachorro que fala".
    """
    traco = VOZ_ANIMAL.get(especie, VOZ_ANIMAL["outro"])
    palavras = len(re.findall(r"\w+", texto or ""))
    som = traco["vocalizacao"][0]
    if palavras <= 2:
        return {"modo": "vocalizacao", "texto": som, "altura": traco["altura"]}
    return {"modo": "vocalizacao_e_fala", "texto": f"{som}… {texto}", "altura": traco["altura"]}


# --------------------------------------------------------------------------- #
# Som de ambiente e efeitos
# --------------------------------------------------------------------------- #

# Cada cenário tem uma cama sonora que roda baixinho por baixo da cena inteira.
# Volumes 30% mais baixos: o fundo estava abafando a fala.
AMBIENTES = {
    "escola": {"camada": "corredor-escola", "elementos": ["conversa distante", "cadeira arrastando", "sinal ao longe"], "volume": 0.13},
    "sala-de-aula": {"camada": "sala-de-aula", "elementos": ["lápis no papel", "ventilador", "tosse"], "volume": 0.11},
    "recreio": {"camada": "patio", "elementos": ["criançada", "bola quicando", "apito"], "volume": 0.17},
    "rua": {"camada": "rua-bairro", "elementos": ["carro passando", "pássaro", "portão"], "volume": 0.14},
    "casa": {"camada": "sala-de-casa", "elementos": ["relógio", "TV ao fundo", "geladeira"], "volume": 0.10},
    "praca": {"camada": "praca", "elementos": ["vento nas árvores", "crianças ao longe", "pombo"], "volume": 0.13},
    "quarto": {"camada": "quarto", "elementos": ["ventilador", "notificação de celular"], "volume": 0.08},
    "noite": {"camada": "noite", "elementos": ["grilo", "vento"], "volume": 0.11},
}

# Palavra na descrição da cena -> efeito sonoro que entra junto com a ação.
EFEITOS = [
    (["corre", "correndo", "disparo", "sai voando"], "passos-rapidos"),
    (["cai", "caiu", "tomba", "derruba", "despenca"], "tombo"),
    (["bate", "batida", "soco", "esbarra"], "pancada"),
    (["pula", "pulo", "salta"], "boing"),
    (["aperta", "botão", "botao", "clica"], "clique"),
    (["grita", "berra", "susto"], "susto"),
    (["late", "latido", "cachorro"], "latido"),
    (["miau", "gato", "mia"], "miado"),
    (["sino", "sinal", "campainha"], "sinal-escola"),
    (["porta", "abre", "fecha"], "porta"),
    (["papel", "caderno", "prova"], "folha"),
    (["celular", "mensagem", "notificação", "notificacao"], "notificacao"),
    (["explode", "explosão", "explosao", "bum"], "explosao-cartoon"),
    (["some", "sumiu", "desaparece", "puf"], "puf"),
    (["aparece", "surge", "plim"], "plim"),
]

# Momento da história -> trilha. O ritmo muda por ato: é isso que segura a atenção.
TRILHAS = {
    "abertura": {"faixa": "bagunca-feliz", "bpm": 128, "volume": 0.15},
    "confusao": {"faixa": "correria", "bpm": 150, "volume": 0.18},
    "tensao": {"faixa": "conta-regressiva", "bpm": 110, "volume": 0.14},
    "virada": {"faixa": "triunfo", "bpm": 140, "volume": 0.21},
    "final": {"faixa": "coracao", "bpm": 92, "volume": 0.17},
}


def escolher_ambiente(cena: dict[str, Any]) -> dict[str, Any]:
    """Decide a cama sonora da cena a partir do cenário ou da descrição."""
    for campo in ("ambiente_sonoro", "cenario"):
        nome = _normalizar(str(cena.get(campo, ""))).strip().replace(" ", "-")
        if nome in AMBIENTES:
            return {"nome": nome, **AMBIENTES[nome]}
    texto = _normalizar(" ".join(str(cena.get(c, "")) for c in ("cenario", "descricao_visual", "local")))
    for nome, dados in AMBIENTES.items():
        if _normalizar(nome.replace("-", " ")) in texto or _normalizar(nome) in texto:
            return {"nome": nome, **dados}
    for nome, dados in AMBIENTES.items():
        if any(_normalizar(e.split()[0]) in texto for e in dados["elementos"]):
            return {"nome": nome, **dados}
    return {"nome": "rua", **AMBIENTES["rua"]}


def escolher_efeitos(cena: dict[str, Any]) -> list[str]:
    """Efeitos sonoros da cena, a partir do que a descrição diz que acontece."""
    texto = _normalizar(" ".join(str(cena.get(c, "")) for c in ("descricao_visual", "acao", "sfx")))
    achados: list[str] = []
    for pistas, efeito in EFEITOS:
        if any(_normalizar(p) in texto for p in pistas) and efeito not in achados:
            achados.append(efeito)
    return achados[:4]


def escolher_trilha(indice: int, total: int) -> dict[str, Any]:
    """Trilha pelo ponto da história: abertura, confusão, tensão, virada, final."""
    if total <= 1:
        return {"momento": "abertura", **TRILHAS["abertura"]}
    posicao = indice / (total - 1)
    if posicao < 0.15:
        momento = "abertura"
    elif posicao < 0.5:
        momento = "confusao"
    elif posicao < 0.75:
        momento = "tensao"
    elif posicao < 0.92:
        momento = "virada"
    else:
        momento = "final"
    return {"momento": momento, **TRILHAS[momento]}


def dirigir_episodio(cenas: list[dict[str, Any]], personagens: dict[str, dict]) -> dict[str, Any]:
    """Monta o mapa de áudio do episódio inteiro, pronto para a montagem."""
    perfis = {nome: escolher_perfil(p).como_dict() for nome, p in personagens.items()}
    total = len(cenas)
    plano = []
    for i, cena in enumerate(cenas):
        ambiente = escolher_ambiente(cena)
        trilha = escolher_trilha(i, total)
        falas = []
        for fala in cena.get("falas", []):
            quem = fala.get("personagem", "")
            perfil = perfis.get(quem, {})
            item = {"personagem": quem, "texto": fala.get("texto", ""),
                    "emocao": fala.get("emocao", "neutro"), "perfil": perfil,
                    "tom_voz": tom_da_fala(fala.get("tom_voz"))}
            if perfil.get("especie", "humano") != "humano":
                item["animal"] = fala_de_animal(fala.get("texto", ""), perfil["especie"])
            falas.append(item)
        plano.append({
            "cena": cena.get("id", i + 1),
            "ambiente": ambiente,
            "trilha": trilha,
            "efeitos": escolher_efeitos(cena),
            "falas": falas,
            # pausa cômica antes da virada de cada cena de piada
            "pausa_comica": 0.5 if cena.get("piada") else 0.0,
        })
    return {"perfis": perfis, "cenas": plano}
