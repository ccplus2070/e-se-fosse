"""A novelinha: até cinco episódios que se puxam por um gancho.

O sketch fecha na piada e no pedido de comentário — quem viu, viu. A novelinha
não: o episódio fecha a própria piada e termina na PERGUNTA do próximo. É esse
gancho falado que dá motivo para voltar amanhã, e é ele que faz os cinco
episódios virarem um "completo" depois.

Duas regras que valem mais que o resto:
  - o gancho de cada episódio é a premissa do seguinte, não um suspense solto;
  - novelinha e sketch não se misturam num compilado. Um compilado de sketch
    no meio de uma história de cinco dias quebra a promessa do gancho.
"""
from __future__ import annotations

from typing import Any

def memoria_valida(valor: Any) -> bool:
    if not isinstance(valor, dict):
        return False
    sabem, pendencias = valor.get("sabem"), valor.get("pendencias")
    return (isinstance(sabem, dict) and bool(sabem)
            and all(isinstance(v, str) and v.strip() for v in sabem.values())
            and isinstance(pendencias, list)
            and all(isinstance(v, str) and v.strip() for v in pendencias))


MAX_EPISODIOS = 5
MIN_EPISODIOS = 2
# O gancho é falado nos últimos segundos do vídeo, não lido: a mesma conta vale
# para o prompt que pede e para o aviso que confere.
MAX_PALAVRAS_GANCHO = 10
FORMATOS = ("sketch", "novelinha", "completo")


class ErroSerie(ValueError):
    """O plano da novelinha não serve para produzir."""


def limpar_plano(plano: dict[str, Any], episodios: int = MAX_EPISODIOS) -> dict[str, Any]:
    """Valida e normaliza a bíblia da série.

    O último episódio sai SEM gancho: se ele prometesse um próximo que não
    existe, o vídeo terminaria pedindo algo que o canal não paga.
    """
    nome = " ".join(str(plano.get("serie") or "").split())[:80]
    if not nome:
        raise ErroSerie("a série precisa de um nome curto")
    premissa = " ".join(str(plano.get("premissa") or "").split())[:400]
    if not premissa:
        raise ErroSerie(f"a série “{nome}” precisa de uma premissa em uma frase")
    lista = plano.get("episodios") or []
    # pedir 1 episódio não pode virar "use de 2 a 1"
    limite = max(MIN_EPISODIOS, min(int(episodios), MAX_EPISODIOS))
    if not MIN_EPISODIOS <= len(lista) <= limite:
        raise ErroSerie(f"a série tem {len(lista)} episódio(s): use de {MIN_EPISODIOS} "
                        f"a {limite}")
    total = len(lista)
    saida: list[dict[str, Any]] = []
    for i, item in enumerate(lista, 1):
        numero = int(item.get("numero") or i)
        if numero != i:
            raise ErroSerie(f"os episódios vão de 1 a {total}, em ordem (achei {numero} na posição {i})")
        texto = " ".join(str(item.get("premissa") or "").split())[:300]
        if not texto:
            raise ErroSerie(f"o episódio {i} está sem premissa")
        gancho = " ".join(str(item.get("gancho") or "").split())[:200]
        if i < total and not gancho:
            # sem gancho não há novelinha: o episódio seguinte fica sem motivo
            raise ErroSerie(f"o episódio {i} não termina em gancho para o {i + 1}")
        saida.append({"numero": i, "premissa": texto,
                      "gancho": gancho if i < total else ""})
    return {"serie": nome, "premissa": premissa, "episodios": saida}


def chave_da_serie(ep: dict[str, Any]) -> str:
    """Como agrupar os episódios de uma série: pela id, não pelo nome.

    O nome pode ser corrigido depois (ou repetido por outra história); a id é
    a mesma em todos os episódios que nasceram juntos. Episódio antigo, sem id,
    ainda cai no nome para não sumir do agrupamento.
    """
    return str(ep.get("serie_id") or ep.get("serie") or "").strip()


def episodio_do_plano(plano: dict[str, Any], numero: int) -> dict[str, Any]:
    """A parte do plano que este episódio usa, conferida contra o plano.

    A bíblia fica gravada na pasta de cada episódio e pode ser editada à mão:
    um número fora do plano tem de virar erro claro, não IndexError no prompt.
    """
    eps = plano.get("episodios") or []
    if not 1 <= numero <= len(eps):
        raise ErroSerie(f"o episódio {numero} não existe no plano da série "
                        f"“{plano.get('serie', '')}” ({len(eps)} episódios)")
    return eps[numero - 1]


def pode_juntar(episodios: list[dict[str, Any]]) -> tuple[bool, str]:
    """O "completo" só junta o que combina: mesmo formato e, na novelinha, a série inteira."""
    if len(episodios) < 2:
        return False, "um vídeo completo precisa de pelo menos dois episódios"
    formatos = {str(e.get("formato") or "sketch") for e in episodios}
    if len(formatos) > 1:
        return False, ("formatos diferentes: novelinha não entra no meio de compilado de "
                       "sketch (o gancho prometeria um episódio que não vem a seguir)")
    formato = formatos.pop()
    if formato == "completo":
        return False, "um completo não entra em outro completo"
    if formato != "novelinha":
        return True, ""
    series = {chave_da_serie(e) for e in episodios}
    if len(series) != 1 or not series.pop():
        return False, "novelinhas de séries diferentes não se juntam"
    numeros = [int(e.get("serie_numero") or 0) for e in episodios]
    if numeros != list(range(1, len(numeros) + 1)):
        return False, ("junte a série na ordem e sem pular episódio "
                       f"(números {numeros}); o gancho de um é a abertura do outro")
    return True, ""
