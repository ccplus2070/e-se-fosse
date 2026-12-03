"""Sala de roteiristas: as IAs fazem brainstorm de ideias ENGRAÇADAS, votam umas nas outras e
sugerem títulos melhores. Sai uma lista ranqueada de ideias prontas para virar episódio.

Rodadas:
1. Brainstorm: cada IA (as que têm chave: Gemini, DeepSeek, Claude) propõe ideias completas:
   título engraçado ("E se…?", até 50 letras), premissa, gancho dos 2 primeiros segundos, a virada
   absurda, o final/piada, quem do elenco e por que é engraçado.
2. Júri: cada IA dá nota às ideias das OUTRAS (humor, gancho, originalidade, cabe em 45 s) e pode
   sugerir um título mais engraçado.
3. Ranking: média ponderada (o humor pesa mais). Marca registrada vira clichê; pedido de dinheiro sai.

A conversa é gravada a cada fala (dados/sala-roteiristas/atual.json) para o painel mostrar ao vivo.
A ideia escolhida vira episódio com o "briefing" guardado: o roteirista escreve a partir dele.
"""
from __future__ import annotations

import asyncio
import json
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .. import config

PESOS = {"humor": 0.4, "gancho": 0.25, "originalidade": 0.25, "cabe": 0.1}
HUMOR = (
    "O QUE FAZ RIR NESTE CANAL (desenho para 10 a 16 anos):\n"
    "- Humor de 5ª série: besteira assumida que faz rir alto (tombo, vergonha na frente da turma, "
    "pum na hora do silêncio, arroto, chulé, exagero absurdo, plano burro que dá muito errado). "
    "Ideia só 'inteligente', que não faz rir, perde.\n"
    "- Uma situação comum da escola/casa levada ao absurdo, que piora em degraus.\n"
    "- Imagens concretas e visuais (dá para desenhar a piada), nada de humor só de diálogo.\n"
    "- Personagem com um defeito claro que vira o motor da confusão.\n"
    "- Final com virada que ninguém espera, e que dá vontade de comentar.\n"
    "- Título curto que já dá vontade de clicar: verbo de ação, número, exagero ou trocadilho.\n"
    "- Sátira leve e esperta, nunca ofensa; sem marca registrada; nunca pedir dinheiro ou compra.\n")


def pasta() -> Path:
    return config.DADOS / "sala-roteiristas"


def ler_atual() -> dict[str, Any] | None:
    try:
        return json.loads((pasta() / "atual.json").read_text("utf-8"))
    except (OSError, ValueError):
        return None


def historico(n: int = 8) -> list[dict[str, Any]]:
    arqs = sorted(pasta().glob("sala-*.json"), reverse=True)[:n]
    saida = []
    for a in arqs:
        try:
            saida.append(json.loads(a.read_text("utf-8")))
        except (OSError, ValueError):
            pass
    return saida


def _gravar(sala: dict[str, Any]) -> None:
    pasta().mkdir(parents=True, exist_ok=True)
    config.gravar_json((pasta() / "atual.json"), sala, ensure_ascii=False, indent=1)


TEMPO_IA = 150          # segundos por IA em cada rodada; quem passar disso sai da sala e as outras seguem


async def _pedir_com_prazo(prompt: str, prov: str, modelo: str | None) -> dict[str, Any]:
    from .roteirista import _pedir
    try:
        return await asyncio.wait_for(_pedir(prompt, prov, modelo), TEMPO_IA)
    except asyncio.TimeoutError as erro:
        raise RuntimeError(f"não respondeu em {TEMPO_IA} s") from erro


def _vez(sala: dict[str, Any], quem: str | None, fase: str = "", faltam: int = 0) -> None:
    """Marca quem está respondendo agora (e até quando), e até quando a sala fecha no máximo."""
    agora = datetime.now().astimezone()
    if quem is None:
        sala["vez"] = None
    else:
        sala["vez"] = {"quem": quem, "fase": fase,
                       "ate": (agora + timedelta(seconds=TEMPO_IA)).isoformat(timespec="seconds")}
        sala["fecha_ate"] = (agora + timedelta(seconds=TEMPO_IA * faltam)).isoformat(timespec="seconds")
    sala["tempo_ia"] = TEMPO_IA
    _gravar(sala)


def encerrar_se_parada(sala: dict[str, Any] | None, rodando: bool) -> dict[str, Any] | None:
    """Sala marcada "ao vivo" sem tarefa rodando (o servidor reiniciou ou a tarefa caiu): encerra,
    para o botão "Chamar a sala" não ficar travado para sempre."""
    if sala and sala.get("ao_vivo") and not rodando:
        sala["ao_vivo"] = False
        sala["vez"] = None
        _falar(sala, "Estúdio", "fim", "A sala foi interrompida antes do fim. Chame de novo.")
    return sala


def _falar(sala: dict[str, Any], quem: str, papel: str, texto: str, **extra: Any) -> None:
    sala["mensagens"].append({"quem": quem, "papel": papel, "texto": texto,
                              "em": datetime.now().astimezone().isoformat(timespec="seconds"), **extra})
    _gravar(sala)


def _limpar_ideia(bruta: dict[str, Any], autor: str, elenco: set[str]) -> dict[str, Any] | None:
    from . import marcas
    titulo = " ".join(str(bruta.get("titulo") or "").split())[:80]
    if not titulo:
        return None
    if not titulo.lower().startswith("e se"):
        titulo = "E se " + titulo[0].lower() + titulo[1:]
    if not titulo.endswith("?"):
        titulo = titulo.rstrip(".!") + "?"
    if marcas.achar(titulo):
        titulo = marcas.trocar(titulo)
    if re.search(r"\b(pix|me d[áa] dinheiro|compre)\b", titulo, re.IGNORECASE):
        return None
    campos = {k: " ".join(str(bruta.get(k) or "").split())[:300]
              for k in ("premissa", "gancho", "virada", "final", "porque_engracado")}
    gente = [n for n in (bruta.get("elenco") or []) if isinstance(n, str) and n in elenco][:4]
    return {"id": uuid.uuid4().hex[:8], "autor": autor, "titulo": titulo, **campos, "elenco": gente,
            "votos": [], "titulos_alternativos": []}


def _prompt_brainstorm(pilar: str, elenco: list[dict[str, Any]], anteriores: list[str], quantas: int) -> str:
    from . import pilares
    ficha = "\n".join(f"- {p['nome']}: {p.get('papel', '')}. {p.get('descricao', '')}" for p in elenco
                      if p["nome"] != "Narrador")
    ja = ("\nJÁ EXISTEM (não repita a ideia nem o conflito): " + "; ".join(anteriores[:20])) if anteriores else ""
    return (f"Você está numa SALA DE ROTEIRISTAS de um canal de desenho de humor (Shorts de 30 a 50 s).\n"
            f"PILAR: {pilar}. {pilares.orientacao(pilar)}\n\n{HUMOR}\nELENCO:\n{ficha}{ja}\n\n"
            + _revisoes()
            + f"Proponha {quantas} ideias BEM diferentes entre si, cada uma com um conflito próprio.\n"
            "Responda SOMENTE com JSON válido:\n"
            '{"ideias": [{"titulo": "E se ...? (até 50 letras, engraçado)", "premissa": "1 frase", '
            '"gancho": "a primeira fala/imagem dos 2 primeiros segundos", "virada": "o absurdo que piora tudo", '
            '"final": "a piada final / virada", "elenco": ["nomes do elenco"], "porque_engracado": "1 frase"}]}')


def _revisoes() -> str:
    from . import revisoes
    bloco = revisoes.bloco_prompt("ideias").strip()
    return bloco + "\n\n" if bloco else ""


def comparar_catalogo(ideia, anteriores):
    from .marcas import sem_acento

    def termos(texto):
        return set(re.findall(r"[a-z]{4,}", sem_acento(texto).lower())) - {
            "fosse", "gancho", "ultima", "cena", "final", "dialogo", "para", "quando", "como", "pelo"}

    busca = termos(" ".join(str(ideia.get(k) or "") for k in ("titulo", "premissa", "virada", "final")))
    pares = []
    for resumo in anteriores:
        palavras = termos(resumo)
        comuns = busca & palavras
        if comuns:
            pares.append((len(comuns) / len(busca | palavras), resumo, sorted(comuns)))
    return [{"resumo": resumo, "termos": comuns[:8]} for _, resumo, comuns in sorted(pares, reverse=True)[:2]]


def _prompt_juri(ideias: list[dict[str, Any]], quem: str) -> str:
    lista = "\n".join(f"[{i['id']}] {i['titulo']} — {i['premissa']} | gancho: {i['gancho']} | virada: {i['virada']}"
                      f" | final: {i['final']} | Catálogo para comparar conflito e desfecho: {i.get('comparacoes', [])}" for i in ideias)
    return (f"Você é {quem}, jurado na SALA DE ROTEIRISTAS de um canal de desenho de humor para 10 a 16 anos.\n"
            f"{HUMOR}\nIDEIAS DOS COLEGAS:\n{lista}\n\n"
            + _revisoes()
            + "Dê nota de 0 a 10 para cada uma: humor (faz rir de verdade?), gancho (prende nos 2 primeiros "
            "segundos?), originalidade (nunca vi isso?), cabe (cabe em 45 s?). Seja exigente: 9 e 10 só para o que é "
            "muito bom. Se souber um título MAIS engraçado, sugira (até 50 letras, começando com \"E se\").\n"
            "Responda SOMENTE com JSON válido:\n"
            '{"notas": [{"id": "...", "humor": 0, "gancho": 0, "originalidade": 0, "cabe": 0, '
            '"titulo_melhor": "", "comentario": "1 frase, direto"}]}')


def _nota(v: dict[str, Any]) -> float:
    def n(k):
        try:
            return max(0.0, min(10.0, float(v.get(k, 0))))
        except (TypeError, ValueError):
            return 0.0
    return round(sum(n(k) * p for k, p in PESOS.items()), 2)


async def rodar(pilar: str = "Escola", quantas: int = 6, elenco: list[dict[str, Any]] | None = None,
                anteriores: list[str] | None = None) -> dict[str, Any]:
    from . import debate_roteiro as dr
    provedores = [p for p in dr.ORDEM_REVISORES if dr._tem_chave(p)]
    if not provedores:
        raise RuntimeError("Nenhuma IA com chave. Guarde uma chave em Ajustes › Chaves.")
    elenco = elenco or []
    nomes = {p["nome"] for p in elenco}
    sala = {"id": datetime.now().strftime("%Y%m%d-%H%M%S"), "pilar": pilar, "quantas": quantas,
            "participantes": [dr.NOME.get(p, p) for p in provedores], "fora": [], "mensagens": [],
            "ideias": [], "ao_vivo": True, "criado_em": datetime.now().astimezone().isoformat(timespec="seconds")}
    _falar(sala, "Estúdio", "abertura", f"Sala aberta: {', '.join(sala['participantes'])}. Pilar {pilar}. "
           f"Cada um traz ideias, depois todo mundo vota nas dos outros.")
    por_ia = max(2, -(-quantas * 3 // (2 * len(provedores))))          # ~1,5x o pedido, dividido entre as IAs
    ideias: list[dict[str, Any]] = []
    for n, prov in enumerate(provedores):
        nome = dr.NOME.get(prov, prov)
        _vez(sala, nome, "ideias", (len(provedores) - n) + len(provedores))   # o resto das ideias + o júri
        try:
            bruto = await _pedir_com_prazo(_prompt_brainstorm(pilar, elenco, anteriores or [], por_ia), prov,
                                           dr.MODELO_REVISOR.get(prov))
        except Exception as erro:
            sala["fora"].append(nome)
            _falar(sala, nome, "saiu", f"{nome} saiu da sala ({str(erro)[:120]}).")
            continue
        novas = [i for i in (_limpar_ideia(b, nome, nomes) for b in (bruto.get("ideias") or []) if isinstance(b, dict)) if i]
        ideias += novas
        _falar(sala, nome, "brainstorm", f"Trouxe {len(novas)} ideias.", ideias=[i["titulo"] for i in novas])
    if not ideias:
        sala["ao_vivo"] = False
        sala["vez"] = None
        _falar(sala, "Estúdio", "fim", "Nenhuma ideia saiu desta vez. Tente de novo.")
        return sala
    for ideia in ideias:
        ideia["comparacoes"] = comparar_catalogo(ideia, anteriores or [])
    # júri: cada IA vota nas ideias das outras
    jurados = [p for p in provedores if dr.NOME.get(p, p) not in sala["fora"]]
    for n, prov in enumerate(jurados):
        nome = dr.NOME.get(prov, prov)
        _vez(sala, nome, "votos", len(jurados) - n)
        alheias = [i for i in ideias if i["autor"] != nome] or ideias
        try:
            bruto = await _pedir_com_prazo(_prompt_juri(alheias, nome), prov, dr.MODELO_REVISOR.get(prov))
        except Exception as erro:
            sala["fora"].append(nome)
            _falar(sala, nome, "saiu", f"{nome} saiu do júri ({str(erro)[:120]}).")
            continue
        por_id = {i["id"]: i for i in alheias}
        comentarios = []
        aceitos = set()
        notas = bruto.get("notas") if isinstance(bruto, dict) else None
        for v in notas if isinstance(notas, list) else []:
            if not isinstance(v, dict) or str(v.get("id")) in aceitos:
                continue
            i = por_id.get(str(v.get("id")))
            if not i:
                continue
            aceitos.add(i["id"])
            i["votos"].append({"de": nome, "nota": _nota(v), "comentario": str(v.get("comentario") or "")[:200],
                               **{k: v.get(k) for k in PESOS}})
            alt = _limpar_ideia({"titulo": v.get("titulo_melhor")}, nome, nomes) if v.get("titulo_melhor") else None
            if alt and alt["titulo"] != i["titulo"] and len(alt["titulo"]) <= 60:
                i["titulos_alternativos"].append({"titulo": alt["titulo"], "de": nome})
            if v.get("comentario"):
                comentarios.append(f"“{i['titulo']}”: {str(v['comentario'])[:120]}")
        _falar(sala, nome, "juri", f"Votei em {len(aceitos)} ideias.", dicas=comentarios[:6])
    for i in ideias:
        notas = [v["nota"] for v in i["votos"]]
        i["nota"] = round(sum(notas) / len(notas), 2) if notas else 0.0
    ideias.sort(key=lambda i: i["nota"], reverse=True)
    sala["ideias"] = ideias[:quantas]
    sala["ao_vivo"] = False
    sala["vez"] = None
    melhor = sala["ideias"][0]
    _falar(sala, "Estúdio", "fim", f"Ranking pronto. A mais votada: “{melhor['titulo']}” (nota {melhor['nota']:g}).")
    config.gravar_json((pasta() / f"sala-{sala['id']}.json"), sala, ensure_ascii=False, indent=1)
    return sala


def achar_ideia(iid: str) -> dict[str, Any] | None:
    for s in [ler_atual() or {}] + historico(20):
        for i in s.get("ideias") or []:
            if i["id"] == iid:
                return {**i, "pilar": s.get("pilar", "Escola")}
    return None


def briefing_texto(b: dict[str, Any]) -> str:
    partes = [("Premissa", b.get("premissa")), ("Gancho dos 2 primeiros segundos", b.get("gancho")),
              ("Virada absurda", b.get("virada")), ("Final", b.get("final"))]
    return "; ".join(f"{k}: {v}" for k, v in partes if v)


def guardar_briefing(eid: int, ideia: dict[str, Any]) -> None:
    alvo = config.EPISODIOS / str(eid) / "briefing.json"
    alvo.parent.mkdir(parents=True, exist_ok=True)
    config.gravar_json(alvo, ideia, ensure_ascii=False, indent=1)


def ler_briefing(eid: int) -> str:
    try:
        return briefing_texto(json.loads((config.EPISODIOS / str(eid) / "briefing.json").read_text("utf-8")))
    except (OSError, ValueError):
        return ""
