"""Duas IAs discutem o roteiro: uma escreve, a outra revisa e dá as dicas.

O roteirista é o provedor escolhido em Ajustes › Roteiro. O revisor é outra IA,
tentada em ordem até uma responder: Gemini (chave grátis primeiro), DeepSeek e
Claude, sem repetir quem escreveu e só com chave guardada. O revisor dá nota de 0 a 10 em gancho, sátira, ritmo, final e
personagens, e até 3 dicas. Nota abaixo de NOTA_MINIMA: o roteirista reescreve
UMA vez seguindo as dicas, e o revisor dá a nota final.

A conversa fica em dados/episodios/<id>/debate-roteiro.json e aparece na aba
Roteiro da gaveta do episódio. Revisor fora do ar nunca trava o roteiro: a
conversa só registra que ele não respondeu.

Ajustes › Roteiro › "revisor": "auto" (padrão: liga se houver a outra chave) ou "nao".
As regras do canal são as mesmas do roteirista (REGRAS); o revisor só as confere.
"""
from __future__ import annotations

import difflib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .. import config

NOTA_MINIMA = 7.0
CRITERIOS = {
    "gancho": "os 2 primeiros segundos fazem parar de rolar o feed?",
    "satira": "é sátira bem-humorada (crítica leve e esperta) e não ofensa? serve para 10 a 16 anos?",
    "ritmo": "cada cena sobe o problema? tem trecho parado?",
    "final": "o desfecho surpreende e dá vontade de comentar ou rever?",
    "personagens": "cada um age como a ficha diz?",
}
NOME = {"gemini": "Gemini", "api": "Claude", "cli": "Claude", "deepseek": "DeepSeek"}
MODELO_REVISOR = {"gemini": "gemini-3.8-flash", "api": "claude-sonnet-5-5", "deepseek": "deepseek-chat"}
ORDEM_REVISORES = ["gemini", "deepseek", "api"]


def arquivo(eid: int) -> Path:
    return config.EPISODIOS / str(eid) / "debate-roteiro.json"


def ler(eid: int) -> dict[str, Any] | None:
    try:
        return json.loads(arquivo(eid).read_text("utf-8"))
    except (OSError, ValueError):
        return None


def salvar(eid: int, debate: dict[str, Any] | None) -> None:
    if not debate:
        return
    alvo = arquivo(eid)
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_text(json.dumps(debate, ensure_ascii=False, indent=2), "utf-8")


def revisor_para(provedor: str) -> str | None:
    """O provedor do revisor: a outra IA, se a chave dela existir e o debate estiver ligado."""
    cfg = config.carregar().get("roteiro", {})
    if str(cfg.get("revisor", "auto")).lower() in ("nao", "não", "off", "false", "0"):
        return None
    r = revisores_para(provedor)
    return r[0] if r else None


def _tem_chave(prov: str) -> bool:
    if prov == "gemini":
        return bool(config.segredo("gemini_gratis") or config.segredo("gemini"))
    return bool(config.segredo({"api": "anthropic"}.get(prov, prov)))


def revisores_para(provedor: str) -> list[str]:
    """Os revisores, em ordem: outra IA (não quem escreveu), só com chave guardada."""
    cfg = config.carregar().get("roteiro", {})
    if str(cfg.get("revisor", "auto")).lower() in ("nao", "não", "off", "false", "0"):
        return []
    autor = "api" if provedor == "cli" else provedor
    return [p for p in ORDEM_REVISORES if p != autor and _tem_chave(p)]


def montar_prompt(roteiro: dict[str, Any], tema: str, pilar: str, personagens: list[dict[str, Any]],
                  regras: str, autor: str) -> str:
    ficha = "\n".join(f"- {p.get('nome')}: {p.get('papel', '')}. {p.get('descricao', '')}"
                      f" Nunca: {p.get('nunca_faz', '')}" for p in personagens)
    criterios = "\n".join(f"- {k}: {v}" for k, v in CRITERIOS.items())
    limpo = {k: v for k, v in roteiro.items() if not k.startswith("_")}
    return (
        f"Você é o REVISOR de roteiro do canal de desenho \"E Se Fosse?\" (Shorts de humor, 10 a 16 anos). "
        f"Quem escreveu foi o {autor}. Seu trabalho: dizer com franqueza se o roteiro PRENDE o público "
        f"e se a sátira acerta, e dar dicas concretas para melhorar. Não reescreva o roteiro inteiro.\n\n"
        f"{regras}\n\nELENCO:\n{ficha}\n\nPILAR: {pilar}\nTEMA: {tema}\n\n"
        f"ROTEIRO (JSON):\n{json.dumps(limpo, ensure_ascii=False)[:14000]}\n\n"
        f"Dê nota de 0 a 10 para cada critério:\n{criterios}\n\n"
        "Se a sátira ofender alguém de verdade ou quebrar uma regra do canal, a nota de sátira é no máximo 3.\n"
        "Responda SOMENTE com JSON válido:\n"
        '{"notas": {"gancho": 0, "satira": 0, "ritmo": 0, "final": 0, "personagens": 0},\n'
        ' "comentario": "2 a 3 frases, falando direto com o roteirista, sobre o que funciona e o que não",\n'
        ' "dicas": ["até 3 dicas concretas, citando cena/fala"]}')


def _limpar_parecer(bruto: dict[str, Any]) -> dict[str, Any]:
    notas = {}
    for k in CRITERIOS:
        try:
            notas[k] = max(0.0, min(10.0, float((bruto.get("notas") or {}).get(k, 0))))
        except (TypeError, ValueError):
            notas[k] = 0.0
    media = round(sum(notas.values()) / len(notas), 1)
    if notas["satira"] <= 3:                     # sátira que ofende derruba a nota geral
        media = min(media, notas["satira"])
    return {"notas": notas, "nota": media,
            "comentario": str(bruto.get("comentario") or "").strip()[:800],
            "dicas": [str(d).strip()[:300] for d in (bruto.get("dicas") or []) if str(d).strip()][:3]}


def agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def novo(autor: str, revisor: str) -> dict[str, Any]:
    return {"autor": NOME.get(autor, autor), "revisor": NOME.get(revisor, revisor),
            "nota_minima": NOTA_MINIMA, "mensagens": [], "decisao": "", "nota_final": None,
            "criado_em": agora()}


def falar(debate: dict[str, Any], quem: str, papel: str, texto: str, **extra: Any) -> None:
    debate["mensagens"].append({"quem": quem, "papel": papel, "texto": texto, "em": agora(), **extra})


def resumo_roteiro(roteiro: dict[str, Any]) -> str:
    cenas = roteiro.get("cenas") or []
    primeira = next((f.get("texto") for c in cenas for f in (c.get("falas") or []) if f.get("texto")), "")
    return (f"Escrevi “{roteiro.get('titulo', '?')}”: {len(cenas)} cenas. "
            f"Abre com “{primeira}”." + (f" Final: {roteiro.get('pergunta')}" if roteiro.get("pergunta") else ""))


def texto_falas(roteiro: dict[str, Any]) -> str:
    return " ".join(str(f.get("texto", "")) for c in (roteiro.get("cenas") or []) for f in (c.get("falas") or []))


def alteracao_pct(original: dict[str, Any], reescrito: dict[str, Any]) -> int:
    """Quanto das falas mudou entre a primeira versão e a reescrita (0 = igual, 100 = tudo novo)."""
    a, b = texto_falas(original).split(), texto_falas(reescrito).split()
    if not a and not b:
        return 0
    return round((1 - difflib.SequenceMatcher(None, a, b).ratio()) * 100)
