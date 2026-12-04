"""Cena do motor pena: o JSON da história, a validação (todos os erros de uma vez) e a linha do tempo.

`quando` de um ato/objeto/soco aceita: fração 0..1 do plano, "@palavra", "@palavra#2" (2ª vez que aparece na
fala do plano) e "@palavra+0.2" (deslocamento em segundos). Palavras comparadas sem acento e sem pontuação.
"""
from __future__ import annotations

import copy
import re
import unicodedata
from typing import Any

from . import cabeca, camera, cenario, esqueleto, objetos, paleta, tempos
from .sonoplastia import SONS

NARRADOR_PADRAO = {"id": "narrador", "nome": "Narrador", "sexo": "m",
                   "voz": {"edge": "pt-BR-AntonioNeural", "altura": 0.0, "velocidade": 1.15}}
ENTRADA_FALA_S = 0.12       # a voz entra um pouco depois do corte
_QUANDO = re.compile(r"^@([^#+\-\s]+)(?:#(\d+))?(?:([+-]\d+(?:\.\d+)?))?$")


class ErroCena(ValueError):
    def __init__(self, erros: list[str]):
        self.erros = erros
        super().__init__("; ".join(erros))


def normalizar(palavra: str) -> str:
    s = unicodedata.normalize("NFD", palavra.lower())
    return "".join(c for c in s if c.isalnum() and not unicodedata.combining(c))


def _ler_quando(q: Any) -> tuple[str, Any]:
    if isinstance(q, bool):
        raise ValueError
    if isinstance(q, (int, float)):
        if not 0 <= q <= 1:
            raise ValueError
        return "fracao", float(q)
    m = _QUANDO.match(str(q).strip())
    if not m:
        raise ValueError
    return "palavra", (normalizar(m.group(1)), int(m.group(2) or 1), float(m.group(3) or 0))


def _onde_cai(q: Any, palavras_norm: list[str]) -> str | None:
    """Erro (texto) se o quando aponta para palavra que não está na fala, senão None."""
    tipo, v = _ler_quando(q)
    if tipo == "palavra":
        w, n, _ = v
        if palavras_norm.count(w) < n:
            return f"{q} não está na fala" + (f" ({n}ª vez)" if n > 1 else "")
    return None


def validar(cena: dict) -> dict:
    """Cena completa (padrões preenchidos, fichas validadas) ou ErroCena com todos os erros."""
    erros: list[str] = []
    if not isinstance(cena, dict):
        raise ErroCena(["A cena precisa ser um objeto JSON."])
    c = copy.deepcopy(cena)
    c.setdefault("titulo", "Sem título")
    c.setdefault("semente", 1)
    try:
        c["paleta"] = paleta.validar(c.get("paleta"))
    except ValueError as e:
        erros.append(f"paleta: {e}")
    fichas: dict[str, dict] = {}
    for i, f in enumerate(c.get("elenco") or []):
        try:
            fv = cabeca.validar_ficha(f)
            if fv["id"] in fichas or fv["id"] == "narrador":
                erros.append(f"elenco {i + 1}: id '{fv['id']}' repetido ou reservado.")
            fichas[fv["id"]] = fv
        except ValueError as e:
            erros.append(f"elenco {i + 1}: {e}")
    c["elenco"] = list(fichas.values())
    c["narrador"] = {**NARRADOR_PADRAO, **(c.get("narrador") or {})}
    planos = c.get("planos")
    if not isinstance(planos, list) or not planos:
        erros.append("A cena precisa de pelo menos um plano.")
        planos = []
    for i, p in enumerate(planos, start=1):
        pre = f"plano {i}:"
        fala = p.get("fala") or {}
        texto = str(fala.get("texto") or "").strip()
        if not texto:
            erros.append(f"{pre} a fala está vazia.")
        quem = fala.get("quem", "narrador")
        if quem != "narrador" and quem not in fichas:
            erros.append(f"{pre} quem fala ('{quem}') não está no elenco.")
        norm = [normalizar(w) for w in tempos.palavras(texto)]
        if p.get("cenario") not in cenario.CENARIOS:
            erros.append(f"{pre} cenário '{p.get('cenario')}' não existe ({', '.join(cenario.CENARIOS)}).")
        else:
            p.setdefault("luz", "interior" if cenario.CENARIOS[p["cenario"]]["tipo"] == "interior" else "dia")
        if p.get("luz") not in cenario.LUZES:
            erros.append(f"{pre} luz '{p.get('luz')}' não existe ({', '.join(cenario.LUZES)}).")
        p.setdefault("enquadramento", "medio")
        if p["enquadramento"] not in camera.ENQUADRAMENTOS:
            erros.append(f"{pre} enquadramento '{p['enquadramento']}' não existe ({', '.join(camera.ENQUADRAMENTOS)}).")
        ids_atores = []
        for a in p.setdefault("atores", []):
            aid = a.get("id")
            ids_atores.append(aid)
            if aid not in fichas:
                erros.append(f"{pre} o ator '{aid}' não está no elenco.")
            a.setdefault("x", 0.5)
            a.setdefault("escala", 1.0)
            a.setdefault("virado", "dir")
            if not (isinstance(a["x"], (int, float)) and -0.3 <= a["x"] <= 1.3):
                erros.append(f"{pre} x do ator '{aid}' vai de 0 a 1.")
            if a["virado"] not in ("dir", "esq"):
                erros.append(f"{pre} virado do ator '{aid}' é 'dir' ou 'esq'.")
            for ato in a.setdefault("atos", []):
                if ato.get("pose") is not None and ato["pose"] not in esqueleto.POSES:
                    erros.append(f"{pre} pose '{ato['pose']}' não existe ({', '.join(esqueleto.POSES)}).")
                if ato.get("expressao") is not None and ato["expressao"] not in cabeca.EXPRESSOES:
                    erros.append(f"{pre} expressão '{ato['expressao']}' não existe ({', '.join(cabeca.EXPRESSOES)}).")
                if ato.get("som") is not None and ato["som"] not in SONS:
                    erros.append(f"{pre} som '{ato['som']}' não existe ({', '.join(SONS)}).")
                erros += _erro_quando(pre, ato.get("quando", 0), norm)
        if p.get("foco") is not None and p["foco"] not in ids_atores:
            erros.append(f"{pre} foco '{p['foco']}' não é um ator do plano.")
        for o in p.setdefault("objetos", []):
            if o.get("tipo") not in objetos.CATALOGO:
                erros.append(f"{pre} objeto '{o.get('tipo')}' não existe ({', '.join(objetos.CATALOGO)}).")
            if o.get("na_mao") is not None and o["na_mao"] not in ids_atores:
                erros.append(f"{pre} o objeto está na mão de '{o['na_mao']}', que não está no plano.")
            o.setdefault("lado", "d")
            erros += _erro_quando(pre, o.get("entra", 0), norm)
        cam = p.setdefault("camera", {})
        if cam.get("soco") is not None:
            erros += _erro_quando(pre, cam["soco"], norm)
    if erros:
        raise ErroCena(erros)
    return c


def _erro_quando(pre: str, q: Any, norm: list[str]) -> list[str]:
    try:
        e = _onde_cai(q, norm)
    except ValueError:
        return [f"{pre} quando '{q}' inválido (use 0..1, '@palavra', '@palavra#2' ou '@palavra+0.2')."]
    return [f"{pre} {e}."] if e else []


def _tempo(q: Any, p: dict, marcas_norm: list[tuple[float, float, str]], pre: str) -> float:
    tipo, v = _ler_quando(q)
    if tipo == "fracao":
        return p["inicio"] + v * (p["fim"] - p["inicio"])
    w, n, d = v
    achadas = [m for m in marcas_norm if m[2] == w]
    if len(achadas) < n:
        raise ErroCena([f"{pre} {q} não está na fala."])
    return achadas[n - 1][0] + d


def resolver(cena: dict, marcas_por_plano: list, duracoes: list[float], folga_s: float = 0.25) -> dict:
    """Cena com tempos absolutos: plano.inicio/fim/fala_inicio/palavras, ato.t, objeto.entra_t, camera.soco_t."""
    c = validar(cena)
    c["fichas"] = {f["id"]: f for f in c["elenco"]}
    t = 0.0
    for i, p in enumerate(c["planos"]):
        pre = f"plano {i + 1}:"
        texto = p["fala"]["texto"]
        dur = float(duracoes[i])
        marcas = marcas_por_plano[i] if i < len(marcas_por_plano) and marcas_por_plano[i] else tempos.estimar(texto, dur)
        p["inicio"] = t
        p["fala_inicio"] = t + ENTRADA_FALA_S
        p["fala_dur"] = dur
        p["fim"] = p["fala_inicio"] + dur + folga_s
        p["palavras"] = [(p["fala_inicio"] + a, p["fala_inicio"] + b, w) for a, b, w in marcas]
        norm = [(a, b, normalizar(w)) for a, b, w in p["palavras"]]
        for a in p["atores"]:
            for ato in a["atos"]:
                ato["t"] = _tempo(ato.get("quando", 0), p, norm, pre)
            a["atos"].sort(key=lambda x: x["t"])
        for o in p["objetos"]:
            o["entra_t"] = _tempo(o.get("entra", 0), p, norm, pre)
        if p["camera"].get("soco") is not None:
            p["camera"]["soco_t"] = _tempo(p["camera"]["soco"], p, norm, pre)
        t = p["fim"]
    return c


def duracao_total(cena_r: dict) -> float:
    return cena_r["planos"][-1]["fim"] if cena_r["planos"] else 0.0


def quem_fala(cena_r: dict, plano: dict) -> dict:
    q = plano["fala"].get("quem", "narrador")
    return cena_r["narrador"] if q == "narrador" else cena_r["fichas"][q]
