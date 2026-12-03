"""Molde de cada episódio: estrutura, abertura, final, título e capa em rodízio.

O YouTube desmonetiza canal de "conteúdo repetitivo": a máquina compara os vídeos
entre si e, se todos têm a mesma abertura, o mesmo ritmo, o mesmo final e o mesmo
modelo de título e capa, manda para um revisor humano com pressa. Usar IA não é o
problema; o problema é todo vídeo sair do mesmo prompt.

Por isso o código (não a IA) sorteia o molde de cada episódio, e nunca repete no
episódio seguinte o que o anterior usou em nenhuma das cinco partes. Entre as
opções que sobram, a menos usada nos últimos episódios tem preferência.
"""
from __future__ import annotations

import random
from typing import Any

ESTRUTURAS = {
    "escada": (
        "ESCADA QUE PIORA: a mesma desgraça em 3 a 5 degraus, cada um mais absurdo e num lugar "
        "maior; marque \"capitulo\" nos degraus (DIA 1, 10 MINUTOS DEPOIS, NÍVEL 3…). "
        "Virada no fim e uma segunda virada curta."),
    "plano_burro": (
        "PLANO BURRO: o protagonista tem um objetivo e tenta PLANO A, PLANO B e PLANO C "
        "(\"capitulo\" com esses nomes); cada plano é mais idiota e dá mais errado que o anterior. "
        "O final é o plano que ninguém tentou, e é o mais simples (ou o pior de todos)."),
    "mentira": (
        "MENTIRA QUE CRESCE: alguém conta uma mentira pequena para escapar de algo e precisa "
        "sustentar uma mentira maior a cada cena, até ser desmascarado do jeito mais vergonhoso "
        "possível. Sem \"capitulo\" de dias; se quiser, numere as mentiras (MENTIRA 1, 2, 3)."),
    "contagem": (
        "CONTAGEM REGRESSIVA: há um prazo dito logo no começo (o sinal toca em 1 minuto, a mãe "
        "chega em 5 minutos) e cada cena é um pedaço do tempo acabando (\"capitulo\": 3 MINUTOS, "
        "2 MINUTOS, 10 SEGUNDOS). A virada acontece quando o tempo zera."),
}

ABERTURAS = {
    "pergunta": (
        "A PRIMEIRA fala lê a pergunta do título em voz alta (\"E se a sua mãe virasse admin da "
        "casa?\"). O quadro0 é um rosto reagindo com o título curto em MAIÚSCULA por cima."),
    "no_meio": (
        "COMEÇA NO MEIO DA CONFUSÃO: a primeira fala já é um grito ou reação de quem está no meio "
        "do problema (\"Por que a professora tá com três braços?!\"). Ninguém lê o título. O "
        "quadro0 é o rosto em pânico com UMA frase curta de grito, não o título."),
    "camera": (
        "FALANDO PARA A CÂMERA: o protagonista olha para quem assiste e se apresenta numa frase "
        "(\"Esse sou eu. E eu tive a pior ideia da minha vida.\"), e só então a história começa. "
        "O quadro0 é ele de cara para a câmera com até 4 palavras."),
    "desastre_primeiro": (
        "O DESASTRE PRIMEIRO: a primeira cena mostra o resultado final mais absurdo, alguém diz "
        "\"Calma, eu explico.\" e a cena seguinte tem \"capitulo\" de volta no tempo (\"1 HORA "
        "ANTES\"). O quadro0 é o desastre com até 4 palavras."),
}

FINAIS = {
    "comenta": (
        "FINAL COM PEDIDO DE COMENTÁRIO: a última cena fecha a piada e o \"comentario\" é UMA palavra "
        "em MAIÚSCULA ligada à piada (\"Comenta PASTEL\")."),
    "pergunta": (
        "FINAL COM PERGUNTA: a última cena fecha a piada e o vídeo termina na \"pergunta\" de resposta "
        "de uma palavra (\"Você contaria a verdade? Sim ou não?\"). Deixe \"comentario\" vazio."),
    "corte_seco": (
        "FINAL DE CORTE SECO: o vídeo acaba NA PIADA, na última fala de personagem, sem narrador e "
        "sem pedido. Capriche nessa última fala: ela é a última coisa que se ouve. Deixe "
        "\"comentario\" vazio; a \"pergunta\" vai só para a descrição."),
}

TITULOS = {
    "situacao": "titulo_feed é a SITUAÇÃO com a revelação: \"Sua professora só repete uma frase? Ela é NPC.\"",
    "numero": "titulo_feed tem um NÚMERO absurdo: \"Ele adiou 99 provas e olha no que deu\"",
    "maiuscula": "titulo_feed tem UMA palavra em MAIÚSCULA no meio: \"Meu irmão virou PIZZA na janta\"",
    "fala": "titulo_feed é uma FALA entre aspas de um personagem: \"\\\"Não abre essa porta!\\\"\"",
}

CAPAS = {
    "rosto": "capa: close do rosto do protagonista com a emoção forte e até 4 palavras",
    "objeto": "capa: o OBJETO ou a transformação absurda em destaque (\"objeto\" preenchido) e até 3 palavras",
    "dupla": "capa: dois personagens se encarando (\"coadjuvante\" preenchido) e até 3 palavras",
}

PARTES = {"estrutura": ESTRUTURAS, "abertura": ABERTURAS, "final": FINAIS, "titulo": TITULOS, "capa": CAPAS}


def sortear(recentes: list[dict[str, Any]], sorte: random.Random | None = None) -> dict[str, str]:
    """O molde do próximo episódio. `recentes` vem do mais novo para o mais antigo,
    cada um com o "molde" que usou (episódio antigo, sem molde, não conta)."""
    sorte = sorte or random.Random()
    moldes = [m for m in ((r.get("molde") if isinstance(r, dict) else None) for r in recentes)
              if isinstance(m, dict)]
    escolha: dict[str, str] = {}
    for parte, opcoes in PARTES.items():
        anterior = moldes[0].get(parte) if moldes else None
        livres = [k for k in opcoes if k != anterior]
        uso = {k: sum(1 for m in moldes if m.get(parte) == k) for k in livres}
        menor = min(uso.values())
        escolha[parte] = sorte.choice([k for k in livres if uso[k] == menor])
    return escolha


def instrucoes(molde: dict[str, str]) -> str:
    """O bloco do prompt que diz ao roteirista como ESTE episódio é montado."""
    return (
        "MOLDE DESTE EPISÓDIO (obrigatório; muda a cada episódio para o canal não parecer fábrica):\n"
        f"- Estrutura: {ESTRUTURAS[molde['estrutura']]}\n"
        f"- Abertura: {ABERTURAS[molde['abertura']]}\n"
        f"- Final: {FINAIS[molde['final']]}\n"
        f"- Título: {TITULOS[molde['titulo']]}\n"
        f"- Capa: {CAPAS[molde['capa']]}\n")


def resumo(molde: dict[str, Any] | None) -> str:
    if not isinstance(molde, dict):
        return "sem molde"
    return " · ".join(f"{p} {molde.get(p, '?')}" for p in PARTES)
