"""Duas IAs discutem o roteiro: uma escreve, a outra revisa e dá as dicas.

O roteirista é o provedor escolhido em Ajustes › Roteiro. O revisor é outra IA,
tentada em ordem até uma responder: Gemini (chave grátis primeiro), DeepSeek e
Claude, sem repetir quem escreveu e só com chave guardada. O revisor dá nota de 0 a 10 em gancho, sátira, ritmo, final e
personagens, e até 3 dicas. Nota abaixo de NOTA_MINIMA (8): o roteirista reescreve
até MAX_REESCRITAS (2) vezes seguindo as dicas; se ainda ficar abaixo, a ideia é descartada.

A conversa fica em dados/episodios/<id>/debate-roteiro.json e aparece na aba
Roteiro da gaveta do episódio. Revisor fora do ar nunca trava o roteiro: a
conversa só registra que ele não respondeu.

Ajustes › Roteiro › "revisor": "auto" (padrão: liga se houver a outra chave) ou "nao".
As regras do canal são as mesmas do roteirista (REGRAS); o revisor só as confere.
"""
from __future__ import annotations

import contextvars
import difflib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .. import config

# Episódio da conversa em andamento: cada fala é gravada na hora (o painel mostra ao vivo).
EPISODIO: contextvars.ContextVar[int | None] = contextvars.ContextVar("mesa_episodio", default=None)
NOTA_MINIMA = 8.0
MAX_REESCRITAS = 2           # 3 tentativas: a primeira e duas reescritas (a nota de graça pede mais uma volta)
CRITERIOS = {
    "gancho": "os 2 primeiros segundos fazem parar de rolar o feed?",
    "satira": "é sátira bem-humorada (crítica leve e esperta) e não ofensa? serve para 10 a 16 anos?",
    "ritmo": "cada cena sobe o problema? tem trecho parado?",
    "final": "o desfecho surpreende e dá vontade de comentar ou rever?",
    "personagens": "cada um age como a ficha diz?",
    "dialogo": "as falas respondem umas às outras, dá para entender a história só ouvindo, e é engraçado?",
    "originalidade": "a escada, o fecho, a palavra do comentário e as piadas fogem dos últimos episódios?",
    "graca": "faz rir ALTO, humor de 5ª série (besteira, tombo, vergonha, pum, exagero)? quantas risadas de verdade?",
}
DECISAO_FRACA = "abaixo de 8: você decide"   # nada é descartado: a mesa opina, o Julio decide
NOTA_GRACA_MINIMA = 7.0      # abaixo disso a graça vira a nota geral: roteiro certinho e sem graça não passa
NOME = {"gemini": "Gemini", "api": "Claude", "cli": "Claude", "deepseek": "DeepSeek", "grok": "Grok"}
MODELO_REVISOR = {"gemini": "gemini-3.8-flash", "api": "claude-sonnet-5-5", "deepseek": "deepseek-chat", "grok": "grok-4.3"}
# o Grok primeiro; o Gemini (sem crédito com frequência) depois; quem cai é trocado pelo próximo
ORDEM_REVISORES = ["grok", "deepseek", "gemini", "api"]
MAX_REVISORES = 3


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
    config.gravar_json(alvo, debate, ensure_ascii=False, indent=2)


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
    return bool(config.segredo({"api": "anthropic", "grok": "xai"}.get(prov, prov)))


def revisores_para(provedor: str) -> list[str]:
    """Os revisores, em ordem: outra IA (não quem escreveu), só com chave guardada."""
    cfg = config.carregar().get("roteiro", {})
    if str(cfg.get("revisor", "auto")).lower() in ("nao", "não", "off", "false", "0"):
        return []
    autor = "api" if provedor == "cli" else provedor
    # todos com chave, sem quem escreveu: a rodada usa até MAX_REVISORES e, se um cair,
    # o próximo da lista entra no lugar (a mesa fica com pelo menos 3 IAs quando há chaves)
    return [p for p in ORDEM_REVISORES if p != autor and _tem_chave(p)]


def montar_prompt(roteiro: dict[str, Any], tema: str, pilar: str, personagens: list[dict[str, Any]],
                  regras: str, autor: str, conversa: str = "", recentes: str = "") -> str:
    ficha = "\n".join(f"- {p.get('nome')}: {p.get('papel', '')}. {p.get('descricao', '')}"
                      f" Nunca: {p.get('nunca_faz', '')}" for p in personagens)
    criterios = "\n".join(f"- {k}: {v}" for k, v in CRITERIOS.items())
    limpo = {k: v for k, v in roteiro.items() if not k.startswith("_")}
    return (
        f"Você é o REVISOR de roteiro do canal de desenho \"E Se Fosse?\" (Shorts de humor, 10 a 16 anos). "
        f"Quem escreveu foi o {autor}. Seu trabalho: dizer com franqueza se o roteiro PRENDE o público "
        f"e se a sátira acerta, e dar dicas concretas para melhorar. Não reescreva o roteiro inteiro.\n\n"
        f"{regras}\n\nELENCO:\n{ficha}\n\nPILAR: {pilar}\nTEMA: {tema}\n\n"
        + _revisoes_da_mesa()
        + f"ROTEIRO (JSON):\n{json.dumps(limpo, ensure_ascii=False)[:14000]}\n\n"
        + (f"O QUE OS OUTROS REVISORES JÁ DISSERAM (concorde ou discorde pelo nome, sem repetir):\n{conversa}\n\n"
           if conversa else "")
        + (f"OS ÚLTIMOS EPISÓDIOS DO CANAL (estrutura; cobre variação):\n{recentes}\n\n" if recentes else "")
        + f"Dê nota de 0 a 10 para cada critério:\n{criterios}\n\n"
        "Se a sátira ofender alguém de verdade ou quebrar uma regra do canal, a nota de sátira é no máximo 3.\n"
        "Frases soltas que não conversam entre si, ou que não dá para entender sem ver o desenho, "
        "levam diálogo no máximo 4. Nunca peça para encurtar falas para 1 a 4 palavras.\n"
        "Mesma escada, mesmo fecho ou mesma palavra de comentário dos últimos episódios: "
        "originalidade no máximo 5.\n"
        "GRAÇA é a nota mais importante: o canal é de humor de 5ª série, a criança tem de rir alto. "
        "Conte as risadas de verdade. Roteiro coerente e 'inteligente' que não faz rir leva graça no máximo 5, "
        "mesmo com o resto bom. Frase que só informa não é piada. Nas dicas, diga qual besteira (tombo, "
        "vergonha, pum, exagero, plano burro) faria a cena mais fraca virar risada.\n"
        "Responda SOMENTE com JSON válido:\n"
        '{"notas": {"gancho": 0, "satira": 0, "ritmo": 0, "final": 0, "personagens": 0, "dialogo": 0, "originalidade": 0, "graca": 0},\n'
        ' "comentario": "2 a 3 frases, falando direto com o roteirista, sobre o que funciona e o que não",\n'
        ' "dicas": ["até 3 dicas concretas, citando cena/fala"]}')


def _revisoes_da_mesa() -> str:
    from . import revisoes
    bloco = revisoes.bloco_prompt("mesa").strip()
    if not bloco:
        return ""
    return (bloco + "\nSe o roteiro descumpre uma dessas revisões, diga qual numa dica e tire nota do "
            "critério que ela toca (no máximo 6).\n\n")


def _limpar_parecer(bruto: dict[str, Any]) -> dict[str, Any]:
    notas = {}
    dadas = bruto.get("notas") or {}
    for k in CRITERIOS:
        if k == "graca" and k not in dadas:      # parecer antigo, de antes da nota de graça
            continue
        try:
            notas[k] = max(0.0, min(10.0, float((bruto.get("notas") or {}).get(k, 0))))
        except (TypeError, ValueError):
            notas[k] = 0.0
    media = round(sum(notas.values()) / len(notas), 1)
    if notas["satira"] <= 3:                     # sátira que ofende derruba a nota geral
        media = min(media, notas["satira"])
    if "graca" in notas and notas["graca"] < NOTA_GRACA_MINIMA:   # não faz rir: não passa
        media = min(media, notas["graca"])
    return {"notas": notas, "nota": media,
            "comentario": str(bruto.get("comentario") or "").strip()[:800],
            "dicas": [str(d).strip()[:300] for d in (bruto.get("dicas") or []) if str(d).strip()][:3]}


def agora() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")   # com fuso, como os eventos


def novo(autor: str, revisor: str) -> dict[str, Any]:
    return {"autor": NOME.get(autor, autor), "revisor": NOME.get(revisor, revisor),
            "nota_minima": NOTA_MINIMA, "mensagens": [], "decisao": "", "nota_final": None,
            "criado_em": agora(), "episodio": EPISODIO.get(), "ao_vivo": True,
            "participantes": [NOME.get(autor, autor)], "fora_da_mesa": []}


def falar(debate: dict[str, Any], quem: str, papel: str, texto: str, **extra: Any) -> None:
    debate["mensagens"].append({"quem": quem, "papel": papel, "texto": texto, "em": agora(), **extra})
    _ao_vivo(debate)


def _ao_vivo(debate: dict[str, Any]) -> None:
    """Grava a conversa a cada fala, para o painel acompanhar em tempo real. Nunca derruba quem chamou."""
    eid = debate.get("episodio")
    if eid is None:
        return
    try:
        salvar(int(eid), debate)
    except Exception:
        pass


def fechar(debate: dict[str, Any]) -> None:
    debate["ao_vivo"] = False
    debate["encerrado_em"] = agora()
    _ao_vivo(debate)


def saiu(debate: dict[str, Any], quem: str, erro: Any) -> None:
    """Uma IA caiu (sem crédito, limite, fora do ar): avisa na conversa e as outras seguem."""
    motivo = str(erro)[:140]
    if quem not in debate.setdefault("fora_da_mesa", []):
        debate["fora_da_mesa"].append(quem)
    falar(debate, quem, "saiu", f"{quem} saiu da mesa ({motivo}). As outras seguem a conversa.")


def juntar(pareceres: list[dict[str, Any]]) -> dict[str, Any]:
    """Um parecer só a partir de vários revisores: média das notas, dicas de todos (até 4)."""
    if len(pareceres) == 1:
        return pareceres[0]
    notas = {k: round(sum(p["notas"].get(k, 0) for p in pareceres) / len(pareceres), 1) for k in CRITERIOS}
    nota = round(sum(p["nota"] for p in pareceres) / len(pareceres), 1)
    dicas: list[str] = []
    for p in pareceres:
        for d in p["dicas"]:
            if d not in dicas:
                dicas.append(d)
    return {"notas": notas, "nota": nota, "dicas": dicas[:4],
            "comentario": " ".join(p["comentario"] for p in pareceres)[:800]}


def conversa_ate_aqui(debate: dict[str, Any], fase: str, limite: int = 2400) -> str:
    """O que os outros já disseram nesta fase, para quem fala agora concordar ou discordar."""
    linhas = [f"{m['quem']} ({m['papel']}): {m['texto']}" + (
        (" Dicas: " + "; ".join(m["dicas"])) if m.get("dicas") else "")
        for m in debate.get("mensagens", []) if m.get("fase", "roteiro") == fase and m["papel"] != "saiu"]
    return "\n".join(linhas)[-limite:]


# --------------------------------------------------------------- mesa de direção
CAMPOS_CENA = {"camera", "descricao_visual", "desenho"}
CAMPOS_FALA = {"emocao", "acao_visual", "efeito", "intensidade", "ritmo"}
CAMERAS = {"close", "medio", "aberto"}


def _cenas_para_direcao(roteiro: dict[str, Any]) -> str:
    linhas = []
    for c in roteiro.get("cenas") or []:
        linhas.append(f"CENA {c.get('id')} · {c.get('cenario')} · câmera {c.get('camera', 'medio')} · "
                      f"{c.get('descricao_visual', '')}")
        for a in c.get("arte") or []:
            linhas.append(f"  desenho de {a.get('personagem')}: {a.get('desenho', '')}")
        for i, f in enumerate(c.get("falas") or []):
            linhas.append(f"  fala {i} · {f.get('personagem')}: \"{f.get('texto', '')}\" · emoção {f.get('emocao', '')}"
                          f" · ação {f.get('acao_visual', '')}" + (f" · efeito {f['efeito']}" if f.get("efeito") else ""))
    return "\n".join(linhas)[:9000]


def prompt_direcao(roteiro: dict[str, Any], tema: str, quem: str, conversa: str,
                   emocoes: list[str], efeitos: list[str]) -> str:
    return (
        f"Você é {quem}, na MESA DE DIREÇÃO do canal de desenho \"E Se Fosse?\" (Shorts de humor, 10 a 16 anos). "
        "O roteiro já foi aprovado: o TEXTO das falas não muda. A mesa decide como cada cena vai ser vista: "
        "enquadramento, o que desenhar, a emoção e a ação de cada fala, e onde vale um efeito. "
        "Pense no que faz a piada aparecer na tela e prende quem rola o feed.\n\n"
        f"TEMA: {tema}\n\nROTEIRO:\n{_cenas_para_direcao(roteiro)}\n\n"
        + (f"O QUE A MESA JÁ DISSE (concorde ou discorde pelo nome):\n{conversa}\n\n" if conversa else "")
        + f"Câmeras: close|medio|aberto. Emoções: {'|'.join(emocoes)}. Efeitos: {'|'.join(efeitos)}.\n"
        "Desenho e ação em INGLÊS (o desenhista entende inglês). Nunca escreva nome de personagem no desenho.\n"
        "A entonação também é direção: \"intensidade\" (1 contido a 5 explosão) e \"ritmo\" (lento|normal|rapido) "
        "de cada fala; varie para ter contraste e guarde o 5 para o susto e o fecho da piada.\n"
        "Proponha no máximo 5 ajustes, só os que fazem diferença. Se quiser mudar o TEXTO de uma fala, "
        "ponha em sugestoes_texto: o dono do canal decide.\n"
        "Responda SOMENTE com JSON válido:\n"
        '{"comentario": "2 frases, falando com a mesa",\n'
        ' "ajustes": [{"cena": 1, "fala": 0, "campo": "camera|descricao_visual|desenho|emocao|acao_visual|efeito|intensidade|ritmo",'
        ' "personagem": "<só para desenho>", "valor": "...", "porque": "..."}],\n'
        ' "sugestoes_texto": [{"cena": 1, "fala": 0, "texto": "fala nova", "porque": "..."}]}')


def limpar_proposta(bruto: dict[str, Any], quem: str) -> dict[str, Any]:
    ajustes = []
    for a in (bruto.get("ajustes") or [])[:5]:
        if not isinstance(a, dict):
            continue
        campo = str(a.get("campo") or "").strip()
        valor = str(a.get("valor") or "").strip()[:300]
        if campo not in CAMPOS_CENA | CAMPOS_FALA or not valor:
            continue
        try:
            cena = int(a.get("cena"))
            fala = int(a["fala"]) if campo in CAMPOS_FALA else None
        except (TypeError, ValueError, KeyError):
            continue
        ajustes.append({"cena": cena, "fala": fala, "campo": campo, "valor": valor, "de": quem,
                        "personagem": str(a.get("personagem") or "").strip()[:40],
                        "porque": str(a.get("porque") or "").strip()[:200]})
    sugestoes = []
    for s in (bruto.get("sugestoes_texto") or [])[:3]:
        if isinstance(s, dict) and str(s.get("texto") or "").strip():
            sugestoes.append({"cena": s.get("cena"), "fala": s.get("fala"), "de": quem,
                              "texto": str(s["texto"]).strip()[:200], "porque": str(s.get("porque") or "").strip()[:200]})
    return {"comentario": str(bruto.get("comentario") or "").strip()[:500], "ajustes": ajustes,
            "sugestoes_texto": sugestoes}


def prompt_decisao(roteiro: dict[str, Any], quem: str, ajustes: list[dict[str, Any]], conversa: str) -> str:
    lista = "\n".join(f"{i}. [{a['de']}] cena {a['cena']}" + (f" fala {a['fala']}" if a["fala"] is not None else "")
                      + f" · {a['campo']}" + (f" ({a['personagem']})" if a["personagem"] else "")
                      + f" → {a['valor']} · porque {a['porque']}" for i, a in enumerate(ajustes))
    return (
        f"Você é {quem}, quem escreveu o roteiro e COORDENA a mesa de direção do canal \"E Se Fosse?\". "
        f"A mesa propôs estes ajustes de direção:\n{lista}\n\nA CONVERSA:\n{conversa}\n\n"
        f"ROTEIRO:\n{_cenas_para_direcao(roteiro)}\n\n"
        "Aceite os que deixam a piada mais clara e o vídeo mais preso; recuse os que brigam com a história. "
        "Quando dois ajustes disputam o mesmo campo, escolha um.\n"
        'Responda SOMENTE com JSON válido: {"aceitos": [0, 2], "comentario": "2 frases explicando a decisão para a mesa"}')


def aplicar_direcao(roteiro: dict[str, Any], ajustes: list[dict[str, Any]],
                    emocoes: list[str], efeitos: list[str]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Aplica só os campos de direção (nunca o texto das falas). Devolve (roteiro novo, aplicados)."""
    import copy
    novo = copy.deepcopy(roteiro)
    cenas = {c.get("id"): c for c in novo.get("cenas") or []}
    aplicados = []
    for a in ajustes:
        c = cenas.get(a["cena"])
        if c is None:
            continue
        v = a["valor"]
        if a["campo"] == "camera":
            if v not in CAMERAS:
                continue
            c["camera"] = v
        elif a["campo"] == "descricao_visual":
            c["descricao_visual"] = v
        elif a["campo"] == "desenho":
            alvo = next((x for x in c.get("arte") or [] if x.get("personagem") == a["personagem"]), None)
            if alvo is None:
                continue
            alvo["desenho"] = v
        else:
            falas = c.get("falas") or []
            if a["fala"] is None or not 0 <= a["fala"] < len(falas):
                continue
            if a["campo"] == "emocao" and v not in emocoes:
                continue
            if a["campo"] == "efeito" and v not in efeitos:
                continue
            if a["campo"] == "intensidade":                   # entonação: 1 contido .. 5 explosão
                if v not in ("1", "2", "3", "4", "5"):
                    continue
                v = int(v)
            if a["campo"] == "ritmo" and v not in ("lento", "normal", "rapido"):
                continue
            falas[a["fala"]][a["campo"]] = v
        aplicados.append(a)
    return novo, aplicados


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
