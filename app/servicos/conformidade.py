"""Conformidade regra por regra (docs/PROMPT-AGENTES.md, seção 2).

Diferente de roteirista.conferir (que CONSERTA o roteiro e devolve avisos),
aqui nada é alterado: cada regra recebe um parecer, com o trecho e a
correção, para o agente (ou o Julio) corrigir e reenviar.

status: ok | aviso | erro | manual | nao_se_aplica. Só "erro" reprova.
"manual" = precisa de olho humano ou do Diretor de arte.

Fases:
  roteiro  confere 2–9, 11 (heurística), 12 e o limite de 14 palavras;
  pacote   confere 1, 2, 3, 10, 13–16 (laudo do Desenhista), 18, 19 e a
           duração do Short (ver conferir_pacote, PR 5).
"""
from __future__ import annotations

import json
import re
from typing import Any

from .. import banco, config
from . import marcas

NOMES = {
    1: "Nunca 'feito para crianças'", 2: "Sem marca registrada", 3: "Nunca incentivar compra",
    4: "60% de falas de personagem", 5: "Sem vinheta", 6: "Sem 'inscreva-se' no meio",
    7: "Pergunta de uma palavra + gancho", 8: "Bolinha aparece", 9: "Callback de episódio anterior",
    10: "Fila mínima de 7 dias", 11: "Desenho obedece o enredo (campo arte)",
    12: "Sem nome do elenco no prompt", 13: "Pés no chão", 14: "Cenário simples sem branco",
    15: "Letreiro em português", 16: "Traço do canal", 17: "Legenda não cobre rosto",
    18: "Uma imagem por personagem por cena", 19: "Licença comercial",
    "14p": "Fala de até 14 palavras", "duracao": "Short entre 35 e 60 s",
}
MAX_PALAVRAS = 14

DINHEIRO = [
    (r"\bme d[áa] (dinheiro|grana|pix|robux|moeda)", "pede dinheiro"),
    (r"\b(compre|comprem|compra j[áa]|compra agora)\b", "incentiva compra"),
    (r"\bmanda (um )?pix\b", "pede pix"),
    (r"\b(link na descri[cç][aã]o|cupom|desconto)\b", "propaganda/venda"),
]
TRANSFORMACAO = [
    r"\b(dois|duas|tr[eê]s|quatro|cinco|\d+)\s+(bra[cç]os|pernas|cabe[cç]as|olhos|bocas)\b",
    r"\b(asas?|cauda|rabo|chifres?|tent[aá]culos?|antenas?|garras?)\b",
    r"\bvir(ou|a|ar)\s+(um|uma)\b", r"\btransform", r"\bgigante\b", r"\bmin[uú]scul",
    r"\bcresce(u|ram)?\b", r"\bderret", r"\binvis[ií]vel\b",
]


def _item(regra: Any, status: str, trecho: str = "", correcao: str = "",
          fase: str = "roteiro") -> dict[str, Any]:
    d: dict[str, Any] = {"regra": regra, "nome": NOMES.get(regra, str(regra)), "status": status,
                         "fase": fase}
    if trecho:
        d["trecho"] = trecho[:300]
    if correcao:
        d["correcao"] = correcao[:300]
    return d


def _resultado(fase: str, regras: list[dict[str, Any]]) -> dict[str, Any]:
    return {"ok": not any(r["status"] == "erro" for r in regras), "fase": fase,
            "reprovadas": [r["regra"] for r in regras if r["status"] == "erro"],
            "manuais": [r["regra"] for r in regras if r["status"] == "manual"],
            "avisos": [r["regra"] for r in regras if r["status"] == "aviso"],
            "regras": regras}


def _elenco() -> set[str]:
    try:
        with banco.conectar() as con:
            return {r["nome"] for r in con.execute("SELECT nome FROM personagem").fetchall()}
    except Exception:
        return set()


def _textos(roteiro: dict[str, Any]) -> list[tuple[int, str, str]]:
    """(cena, origem, texto) de tudo que vai ao ar ou ao desenho."""
    saida = []
    for c in roteiro.get("cenas") or []:
        cid = int(c.get("id", 0) or 0)
        saida.append((cid, "descricao_visual", str(c.get("descricao_visual") or "")))
        for f in c.get("falas") or []:
            saida.append((cid, f"fala de {f.get('personagem')}", str(f.get("texto") or "")))
    for campo in ("titulo", "titulo_feed", "pergunta", "comentario", "gancho"):
        if roteiro.get(campo):
            saida.append((0, campo, str(roteiro[campo])))
    return saida


# --------------------------------------------------------------------------- #
# Roteiro
# --------------------------------------------------------------------------- #

def conferir_roteiro(roteiro: dict[str, Any], elenco: set[str] | None = None) -> dict[str, Any]:
    roteiro = roteiro or {}
    elenco = set(elenco) if elenco is not None else _elenco()
    cenas = roteiro.get("cenas") or []
    regras: list[dict[str, Any]] = [_item(1, "nao_se_aplica", fase="pacote")]
    textos = _textos(roteiro)
    tudo = " ".join(t for _, _, t in textos)

    # 2 — marca registrada
    achadas = marcas.achar(tudo)
    if achadas and config.carregar()["roteiro"].get("permitir_marcas"):
        regras.append(_item(2, "aviso", ", ".join(achadas),
                            "Marca liberada em Ajustes: o YouTube pode derrubar mesmo sendo sátira."))
    elif achadas:
        regras.append(_item(2, "erro", ", ".join(achadas),
                            f"Troque pelo clichê (ex.: {marcas.MARCAS[achadas[0]]})."))
    else:
        regras.append(_item(2, "ok"))

    # 3 — compra / dinheiro
    venda = [(c, o, m) for c, o, t in textos for p, m in DINHEIRO if re.search(p, t, re.IGNORECASE)]
    regras.append(_item(3, "erro", f"cena {venda[0][0]} ({venda[0][1]}): {venda[0][2]}",
                        "Tire o pedido de dinheiro/compra: regra de qualidade do YouTube.")
                  if venda else _item(3, "ok"))

    # 4 — 60% de falas de personagem
    falas = [f for c in cenas for f in (c.get("falas") or [])]
    narrador = sum(1 for f in falas if str(f.get("personagem", "")).lower() == "narrador")
    total = len(falas)
    minimo = float(config.carregar()["roteiro"].get("min_falas_personagem", 0.6))
    if not total:
        regras.append(_item(4, "erro", "o roteiro não tem falas", "Escreva as falas das cenas."))
    elif (total - narrador) / total < minimo:
        precisa = 0
        while (total - narrador + precisa) / total < minimo and precisa < narrador:
            precisa += 1
        regras.append(_item(4, "erro", f"narrador fala {narrador} de {total}",
                            f"Troque {precisa} fala(s) do Narrador por falas de personagem."))
    else:
        regras.append(_item(4, "ok"))

    # 5 — sem vinheta
    q0 = roteiro.get("quadro0") or {}
    cena1 = cenas[0] if cenas else {}
    if re.search(r"\bvinheta\b", tudo, re.IGNORECASE):
        regras.append(_item(5, "erro", "o roteiro pede vinheta", "Comece a história no segundo zero."))
    elif cena1 and not cena1.get("falas"):
        regras.append(_item(5, "aviso", "a cena 1 não tem fala", "A primeira fala entra logo."))
    elif float(q0.get("duracao") or 0) > 1.0:
        regras.append(_item(5, "aviso", f"quadro 0 dura {q0.get('duracao')} s",
                            "Gancho de até 1 s: a primeira fala entra em seguida."))
    else:
        regras.append(_item(5, "ok"))

    # 6 — inscreva-se no meio
    ultima = int(cenas[-1].get("id", 0)) if cenas else 0
    pede = [(c, o) for c, o, t in textos if re.search(r"inscrev", t, re.IGNORECASE)]
    no_meio = [p for p in pede if p[0] != ultima]
    if no_meio:
        regras.append(_item(6, "erro", f"cena {no_meio[0][0]} ({no_meio[0][1]})",
                            "Tire o 'inscreva-se' do meio: derruba a retenção."))
    elif pede:
        regras.append(_item(6, "aviso", "pede inscrição no fim", "Prefira pedir comentário."))
    else:
        regras.append(_item(6, "ok"))

    # 7 — pergunta + gancho
    falta = [c for c in ("pergunta", "gancho") if not str(roteiro.get(c) or "").strip()]
    regras.append(_item(7, "aviso", "sem " + " e sem ".join(falta),
                        "Termine com pergunta de uma palavra e o gancho do próximo.")
                  if falta else _item(7, "ok"))

    # 8 — Bolinha aparece
    mascote = str(roteiro.get("mascote") or "Bolinha")
    aparece = any(
        mascote in [(p.get("nome") if isinstance(p, dict) else p) for p in (c.get("personagens") or [])]
        or any(f.get("personagem") == mascote for f in (c.get("falas") or []))
        for c in cenas)
    regras.append(_item(8, "ok") if aparece else
                  _item(8, "erro", f"{mascote} não aparece em nenhuma cena",
                        f"Ponha {mascote} em pelo menos uma cena (ela só late: 'Au au!')."))

    # 9 — callback (precisa saber o que já saiu: olho humano)
    regras.append(_item(9, "manual", correcao="Confira se o roteiro cita um episódio anterior."))

    # 11 — transformação sem campo arte (heurística)
    sem_arte = []
    for c in cenas:
        texto_cena = " ".join([str(c.get("descricao_visual") or "")] +
                              [str(f.get("texto") or "") for f in (c.get("falas") or [])])
        if any(re.search(p, texto_cena, re.IGNORECASE) for p in TRANSFORMACAO) and not c.get("arte"):
            sem_arte.append(int(c.get("id", 0) or 0))
    if sem_arte:
        regras.append(_item(11, "manual", f"cena(s) {sem_arte} falam de transformação e não têm arte",
                            "Inclua em 'arte' como o personagem está (ex.: 'with three arms')."))
    else:
        regras.append(_item(11, "ok"))

    # 12 — nome do elenco no prompt de desenho
    citados = []
    for c in cenas:
        prompts = [str(f.get("acao_visual") or "") for f in (c.get("falas") or [])]
        arte = c.get("arte")
        if isinstance(arte, list):
            prompts += [str((a or {}).get("desenho") or "") for a in arte]
        elif isinstance(arte, dict):
            prompts += [str(v) for v in (arte.get("personagens") or {}).values()]
        for nome in elenco:
            if nome and any(re.search(rf"(?<![\wÀ-ÿ]){re.escape(nome)}(?![\wÀ-ÿ])", p, re.IGNORECASE)
                            for p in prompts):
                citados.append(f"cena {c.get('id')}: {nome}")
    regras.append(_item(12, "erro", "; ".join(citados[:5]),
                        "Descreva pela aparência ('the boy with the blue cap'), nunca pelo nome.")
                  if citados else _item(12, "ok"))

    # 13–19: imagem e técnica são do pacote
    for r in (13, 14, 16, 17, 18, 19):
        regras.append(_item(r, "nao_se_aplica", fase="pacote"))
    regras.append(_item(15, "manual", correcao="Placas e letreiros em português (PADARIA, ESCOLA).",
                        fase="pacote"))

    # limite de 14 palavras
    longas = [(int(c.get("id", 0) or 0), f.get("personagem"), len(str(f.get("texto") or "").split()))
              for c in cenas for f in (c.get("falas") or [])
              if len(str(f.get("texto") or "").split()) > MAX_PALAVRAS]
    regras.append(_item("14p", "erro",
                        "; ".join(f"cena {c}, {p}: {n} palavras" for c, p, n in longas[:5]),
                        f"Encurte para até {MAX_PALAVRAS} palavras: é legenda na tela.")
                  if longas else _item("14p", "ok"))

    from . import encenacao

    falhas_de_cena = []
    for c in cenas:
        if "acoes" not in c and "objetos_cena" not in c:
            continue
        try:
            encenacao.preparar(c)
        except ValueError as erro:
            falhas_de_cena.append(f"cena {c.get('id')}: {erro}")
    if falhas_de_cena:
        regras.append(_item("encenacao", "erro", "; ".join(falhas_de_cena),
                            "Revise os personagens, movimentos e intervalos da cena."))
    return _resultado("roteiro", regras)


def gravar_parecer(pasta, parecer: dict[str, Any]) -> None:
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / "parecer-conformidade.json").write_text(
            json.dumps(parecer, ensure_ascii=False, indent=2), "utf-8")
    except OSError:
        pass


# --------------------------------------------------------------------------- #
# Pacote: o vídeo pronto, os desenhos, as vozes e o texto do YouTube
# --------------------------------------------------------------------------- #

# problema da autoconferência do Desenhista → regra
_REGRA_DO_PROBLEMA = {"pes": 13, "branco": 14, "estilo": 16, "pele": 16, "fundo": 16,
                      "tamanho": 16, "visual": 15}
DURACAO_SHORT = (35, 60)


def conferir_pacote(eid: int) -> dict[str, Any]:
    from ..painel_api import _arquivos_saida, _pasta_do_episodio
    from . import agenda, checkpoints, comfyui

    regras: list[dict[str, Any]] = []
    cfg = config.carregar()
    pasta = _pasta_do_episodio(eid)
    arquivos = _arquivos_saida(pasta)

    # 1 — feito para crianças
    regras.append(_item(1, "erro", "Ajustes › canal › feito_para_criancas = true",
                        "Desligue: o canal é 10–16 anos e isso corta comentários e anúncios.",
                        "pacote") if cfg["canal"].get("feito_para_criancas") else _item(1, "ok", fase="pacote"))

    # 2 e 3 — texto do YouTube
    pub = {}
    if pasta and (pasta / "saida" / "publicacao.json").exists():
        try:
            pub = json.loads((pasta / "saida" / "publicacao.json").read_text("utf-8"))
        except (OSError, json.JSONDecodeError):
            pub = {}
    texto = " ".join([str(pub.get("titulo", "")), str(pub.get("descricao", "")),
                      " ".join(pub.get("hashtags") or [])])
    if not pub:
        regras.append(_item(2, "erro", "falta saida/publicacao.json",
                            "Produza de novo: a montagem gera título, descrição e hashtags.", "pacote"))
    else:
        achadas = marcas.achar(texto)
        regras.append(_item(2, "erro", ", ".join(achadas), "Tire a marca do título/descrição.", "pacote")
                      if achadas else _item(2, "ok", fase="pacote"))
        if len(str(pub.get("titulo", ""))) > 100:
            regras.append(_item(2, "erro", "título com mais de 100 caracteres",
                                "O YouTube corta em 100.", "pacote"))
    venda = [m for p, m in DINHEIRO if re.search(p, texto, re.IGNORECASE)]
    regras.append(_item(3, "erro", venda[0], "Tire o pedido de compra/dinheiro.", "pacote")
                  if venda else _item(3, "ok", fase="pacote"))

    # 10 — fila de 7 dias (não reprova o episódio: é do canal)
    f7 = agenda.fila_7_dias(7)
    regras.append(_item(10, "aviso" if f7["regra10"] == "violada" else "ok",
                        f"{f7['dias_cobertos']} de 7 dias cobertos" if f7["regra10"] == "violada" else "",
                        "Produza mais Shorts antes de publicar este.", "pacote"))

    # 13–16 — laudo do Desenhista
    laudo = checkpoints.laudo_desenhista(eid)
    por_regra: dict[int, list[str]] = {}
    pendentes: list[str] = []
    if laudo:
        for it in laudo.get("itens", []):
            nome = str(it.get("destino", "")).replace("\\", "/").rsplit("/", 1)[-1]
            if it.get("aprovada") is False:
                for prob in it.get("problemas") or [{"chave": "estilo", "texto": it.get("erro", "")}]:
                    por_regra.setdefault(_REGRA_DO_PROBLEMA.get(prob.get("chave"), 16), []).append(
                        f"{nome}: {prob.get('texto', '')}")
            pendentes += [f"{nome}: {p}" for p in it.get("pendentes") or []]
    for r in (13, 14, 16):
        if not laudo:
            regras.append(_item(r, "manual", "o Desenhista não rodou neste episódio",
                                "Chame o Desenhista (…/desenhar) ou confira as imagens.", "pacote"))
        elif por_regra.get(r):
            regras.append(_item(r, "erro", "; ".join(por_regra[r][:3]),
                                "Redesenhe as cenas com …/desenhar {\"cenas\": [...]}.", "pacote"))
        else:
            regras.append(_item(r, "ok", fase="pacote"))
    regras.append(_item(15, "erro" if por_regra.get(15) else "manual",
                        "; ".join((por_regra.get(15) or pendentes)[:3]),
                        "Placas e letreiros em português: confira as imagens.", "pacote"))

    # 17 — a montagem não expõe as caixas da legenda: olho humano na prévia
    regras.append(_item(17, "manual", correcao="Confira na prévia se a legenda não cobre rosto.",
                        fase="pacote"))

    # 18 — uma imagem por personagem por cena (desenhos do Desenhista)
    try:
        from . import trabalhos
        roteiro, pasta_r = trabalhos.roteiro_e_pasta(eid)
        from .produtor import apelido
        from .vetor import escolha
        tipos = escolha.tipos()   # vetor = mesmo personagem sempre: cumpre a regra 18 por construção
        faltam = [f"cena {c.get('id')}: {p.get('nome')}" for c in roteiro.get("cenas", [])
                  for p in c.get("personagens", [])
                  if str(p.get("nome", "")).lower() != "narrador"
                  and tipos.get(p.get("nome")) != "vetor"
                  and not (pasta_r / "desenhos" / f"cena-{int(c.get('id', 0)):02d}-{apelido(p.get('nome', ''))}.png").exists()]
        modo_antigo = cfg["imagem"].get("voltar_desenho_por_fala")
        if modo_antigo:
            regras.append(_item(18, "erro", "imagem.voltar_desenho_por_fala = true",
                                "Desligue o modo antigo: ele troca o desenho a cada fala.", "pacote"))
        elif faltam:
            regras.append(_item(18, "aviso", "; ".join(faltam[:4]),
                                "Sem desenho do Desenhista, a cena usa a pose do elenco.", "pacote"))
        else:
            regras.append(_item(18, "ok", fase="pacote"))
    except Exception:
        regras.append(_item(18, "manual", "sem roteiro para conferir", fase="pacote"))

    # 19 — licença das vozes e dos desenhos
    problemas19 = []
    if pasta and (pasta / "audio").exists():
        for origem in (pasta / "audio").glob("*.origem.json"):
            try:
                o = json.loads(origem.read_text("utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not o.get("comercial"):
                problemas19.append(f"voz {origem.stem}: motor {o.get('motor') or o.get('provedor')} não comercial")
    if laudo:
        for it in laudo.get("itens", []):
            modelo = (it.get("origem") or {}).get("modelo", "")
            if modelo and comfyui.licenca_do_modelo(modelo)["comercial"] is False:
                problemas19.append(f"desenho com {modelo} (licença não comercial)")
    regras.append(_item(19, "erro", "; ".join(problemas19[:4]),
                        "Refaça com motor/modelo comercial (Edge TTS, FLUX.2 klein 4B).", "pacote")
                  if problemas19 else _item(19, "ok", fase="pacote"))

    # duração do Short
    short = next((a for a in arquivos if a["nome"] == "short.mp4"), None)
    if not short:
        regras.append(_item("duracao", "erro", "falta o short.mp4", "Produza o episódio.", "pacote"))
    elif short.get("duracao") is not None and not (DURACAO_SHORT[0] <= short["duracao"] <= DURACAO_SHORT[1]):
        regras.append(_item("duracao", "erro", f"Short com {short['duracao']} s",
                            f"O Short do canal tem entre {DURACAO_SHORT[0]} e {DURACAO_SHORT[1]} s.", "pacote"))
    else:
        regras.append(_item("duracao", "ok", fase="pacote"))
    return _resultado("pacote", regras)
