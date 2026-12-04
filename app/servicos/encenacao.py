"""Marcações de cena independentes das falas."""
from __future__ import annotations

import math

from . import mola
from .vetor import movimentos, objetos


def _numero(item: dict, chave: str, padrao: float, minimo: float, maximo: float) -> float:
    valor = item.get(chave, padrao)
    if type(valor) not in (int, float) or not math.isfinite(valor) or not minimo <= valor <= maximo:
        raise ValueError(f"{chave} deve estar entre {minimo} e {maximo}")
    return float(valor)


def preparar(cena: dict) -> tuple[list[dict], list[dict]]:
    atores = {p.get("nome") if isinstance(p, dict) else p for p in cena.get("personagens", [])}
    acoes = []
    objetos_cena = []
    for campo in ("acoes", "objetos_cena"):
        itens = cena.get(campo, [])
        if not isinstance(itens, list):
            raise ValueError(f"{campo} deve ser uma lista")
        for item in itens:
            if not isinstance(item, dict):
                raise ValueError(f"cada item de {campo} deve ser um objeto")
            inicio = _numero(item, "inicio", 0, 0, 1)
            fim = _numero(item, "fim", 1, 0, 1)
            if inicio >= fim:
                raise ValueError(f"{campo}: fim precisa ser maior que início")
            dado = {"inicio": inicio, "fim": fim}
            if campo == "acoes":
                nome = item.get("personagem")
                chave = str(item.get("movimento", "")).lower()
                chave = movimentos.APELIDOS.get(chave, chave)
                if not isinstance(nome, str) or nome not in atores:
                    raise ValueError("ação cita um personagem que não está na cena")
                if chave not in movimentos.MOVIMENTOS:
                    raise ValueError(f"movimento desconhecido: {chave}")
                if any(a["personagem"] == nome and a["inicio"] < fim and inicio < a["fim"] for a in acoes):
                    raise ValueError(f"ações sobrepostas para {nome}")
                manter = item.get("manter_pose", chave in {"cair", "tropecar_e_cair", "sentar", "soltar"})
                if not isinstance(manter, bool):
                    raise ValueError("manter_pose deve ser verdadeiro ou falso")
                id_ = str(item.get("objeto") or "").strip()
                dado.update(personagem=nome, movimento=chave, objeto=objetos.normalizar_id(id_) if id_ else "",
                            manter_pose=manter,
                            dx=_numero(item, "dx", 0, -1, 1),
                            dy=_numero(item, "dy", 0, -1, 1))
                acoes.append(dado)
            else:
                id_ = str(item.get("objeto") or "").strip()
                if not id_:
                    raise ValueError("objeto de cena precisa de um id da biblioteca")
                id_ = objetos.normalizar_id(id_)
                x = _numero(item, "x", 0.5, -0.5, 1.5)
                y = _numero(item, "y", 0.9, -0.5, 1.5)
                dado.update(objeto=id_, x=x, y=y,
                            x_final=_numero(item, "x_final", x, -0.5, 1.5),
                            y_final=_numero(item, "y_final", y, -0.5, 1.5),
                            giro=_numero(item, "giro", 0, -360, 360),
                            giro_final=_numero(item, "giro_final", item.get("giro", 0), -360, 360),
                            altura=_numero(item, "altura", 0.18, 0.02, 1),
                            acao=mola.normalizar(item.get("acao")))
                objetos_cena.append(dado)
    return sorted(acoes, key=lambda a: a["inicio"]), objetos_cena


def acao_do_ator(acoes: list[dict], nome: str, p: float) -> tuple[dict | None, float]:
    """Escolhe a ação mais recente do ator, inclusive uma pose final sustentada."""
    for acao in reversed(acoes):
        if acao["personagem"] == nome and acao["inicio"] <= p:
            ativa = p < acao["fim"]
            if ativa or acao["manter_pose"]:
                fracao = min(1.0, (p - acao["inicio"]) / (acao["fim"] - acao["inicio"]))
                return acao, fracao
            break
    return None, 0.0


def deslocamento(acoes: list[dict], nome: str, p: float) -> tuple[float, float]:
    x = y = 0.0
    for acao in acoes:
        if acao["personagem"] != nome or p <= acao["inicio"]:
            continue
        progresso = movimentos.suavizar("inOut", (p - acao["inicio"]) / (acao["fim"] - acao["inicio"]))
        x += acao["dx"] * progresso
        y += acao["dy"] * progresso
    return x, y
