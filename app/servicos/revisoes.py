"""Revisão do vídeo: as considerações do Julio viram instruções que os vídeos novos seguem.

Decisão do Julio (03/12/2026): ele assiste o vídeo pronto e escreve, livre e sem prender a um
segundo do vídeo, o que poderia ser melhor. A IA do estúdio tira dali melhorias GERAIS (sem
detalhe do episódio) e cada uma vai só para quem precisa dela:
  ideias (sala de roteiristas) · roteirista · mesa (nota e reescrita) · desenhista.
O que instrução não resolve (animação nova, voz de referência…) fica "programacao": vai para a
lista do Claude, nunca para prompt.

Arquivos em dados/revisoes/:
  consideracoes/<eid>.json  texto, salvo_em, transformado_em, versoes anteriores
  regras.json               as instruções e o estado de cada uma
  historico.jsonl           uma linha por acontecimento; nunca apaga
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from .. import config

AGENTES = ("ideias", "roteirista", "mesa", "desenhista")
AREAS = ("roteiro", "desenho", "cenario", "animacao", "voz", "som", "outro")
ESTADOS = ("ativa", "desligada", "excluida", "programacao", "programada")
MAX_NO_PROMPT = 12
MAX_VERSOES = 20


class ErroRevisao(RuntimeError):
    pass


def _pasta() -> Path:
    return config.DADOS / "revisoes"


def _agora() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _ler_json(caminho: Path, padrao: Any) -> Any:
    try:
        return json.loads(caminho.read_text("utf-8"))
    except (OSError, ValueError):
        return padrao


# ----------------------------------------------------------------- considerações
def _arq_consideracoes(eid: int) -> Path:
    return _pasta() / "consideracoes" / f"{int(eid)}.json"


def ler_consideracoes(eid: int) -> dict[str, Any]:
    base = {"texto": "", "salvo_em": None, "transformado_em": None, "versoes": []}
    dados = _ler_json(_arq_consideracoes(eid), {})
    return {**base, **(dados if isinstance(dados, dict) else {})}


def salvar_consideracoes(eid: int, texto: str) -> dict[str, Any]:
    atual = ler_consideracoes(eid)
    texto = str(texto or "")[:8000]
    if texto == atual["texto"]:
        return atual
    versoes = atual["versoes"]
    if atual["texto"].strip():
        versoes = (versoes + [{"texto": atual["texto"], "salvo_em": atual["salvo_em"]}])[-MAX_VERSOES:]
    novo = {**atual, "texto": texto, "salvo_em": _agora(), "versoes": versoes}
    config.gravar_json(_arq_consideracoes(eid), novo, indent=2)
    return novo


# ----------------------------------------------------------------- regras e histórico
def _arq_regras() -> Path:
    return _pasta() / "regras.json"


def regras() -> list[dict[str, Any]]:
    dados = _ler_json(_arq_regras(), [])
    return dados if isinstance(dados, list) else []


def _gravar(lista: list[dict[str, Any]]) -> None:
    config.gravar_json(_arq_regras(), lista, indent=2)


def _anotar(tipo: str, regra: dict[str, Any], **extra: Any) -> None:
    linha = {"em": _agora(), "tipo": tipo, "regra_id": regra["id"], "regra": regra["regra"],
             "area": regra.get("area"), "episodio_id": extra.pop("episodio_id", regra.get("episodio_origem")),
             **extra}
    arq = _pasta() / "historico.jsonl"
    arq.parent.mkdir(parents=True, exist_ok=True)
    with arq.open("a", encoding="utf-8") as f:
        f.write(json.dumps(linha, ensure_ascii=False) + "\n")


def historico(limite: int = 300) -> list[dict[str, Any]]:
    """Mais recente primeiro."""
    arq = _pasta() / "historico.jsonl"
    try:
        linhas = arq.read_text("utf-8").splitlines()
    except OSError:
        return []
    saida = []
    for linha in reversed(linhas):
        try:
            saida.append(json.loads(linha))
        except ValueError:
            continue
        if len(saida) >= limite:
            break
    return saida


def _limpar_item(bruto: Any) -> dict[str, Any] | None:
    if not isinstance(bruto, dict):
        return None
    texto = " ".join(str(bruto.get("regra") or "").split())[:400]
    if not texto:
        return None
    area = str(bruto.get("area") or "outro").lower()
    para = [p for p in (bruto.get("para") or []) if p in AGENTES]
    return {"area": area if area in AREAS else "outro", "regra": texto, "para": list(dict.fromkeys(para)),
            "programacao": bool(bruto.get("programacao")), "reforca": bruto.get("reforca")}


def _modelo_de(regra: dict[str, Any]) -> str:
    """Regra gravada antes dos modelos de vídeo é do E se fosse?."""
    return regra.get("modelo") or "e-se-fosse"


def _modelo_do_episodio(eid: int) -> str:
    try:
        from .. import banco
        with banco.conectar() as con:
            linha = con.execute("SELECT modelo FROM episodio WHERE id = ?", (int(eid),)).fetchone()
        return (linha["modelo"] if linha else "") or "e-se-fosse"
    except Exception:   # sem banco (testes antigos) ou sem a coluna: o padrão
        return "e-se-fosse"


def aplicar(eid: int, itens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Grava as melhorias tiradas das considerações do episódio `eid`.

    Refaz só as automáticas DESTE episódio que ainda estão como a IA deixou (ativa ou
    programação, sem edição à mão). Editadas, desligadas e excluídas ficam. Item que diz
    `reforca: <id>` de uma regra existente reforça a antiga em vez de criar outra."""
    eid = int(eid)
    modelo = _modelo_do_episodio(eid)
    lista = regras()
    por_id = {r["id"]: r for r in lista}
    sai = [r for r in lista if r.get("episodio_origem") == eid and not r.get("editada_a_mao")
           and r.get("estado") in ("ativa", "programacao")]
    for r in sai:
        _anotar("refeita", r, episodio_id=eid)
    ids_sai = {r["id"] for r in sai}
    lista = [r for r in lista if r["id"] not in ids_sai]
    novas = []
    for bruto in itens:
        item = _limpar_item(bruto)
        if not item:
            continue
        velha = por_id.get(str(item["reforca"] or "")) if item["reforca"] else None
        if velha and velha["id"] not in ids_sai:
            if eid not in velha.setdefault("reforcos", []) and velha.get("episodio_origem") != eid:
                velha["reforcos"].append(eid)
                _anotar("reforcada", velha, episodio_id=eid)
            continue
        if not item["para"] and not item["programacao"]:
            item["para"] = ["roteirista", "mesa"]
        regra = {"id": uuid.uuid4().hex[:10], "episodio_origem": eid, "modelo": modelo, "area": item["area"],
                 "regra": item["regra"], "para": item["para"], "programacao": item["programacao"],
                 "estado": "programacao" if item["programacao"] else "ativa",
                 "editada_a_mao": False, "criada_em": _agora(), "reforcos": [], "pr": None}
        lista.append(regra)
        novas.append(regra)
        _anotar("criada", regra, episodio_id=eid)
    _gravar(lista)
    return novas


def _achar(lista: list[dict[str, Any]], rid: str) -> dict[str, Any]:
    for r in lista:
        if r["id"] == rid:
            return r
    raise ValueError(f"Instrução {rid} não existe.")


def editar(rid: str, texto: str) -> dict[str, Any]:
    texto = " ".join(str(texto or "").split())[:400]
    if not texto:
        raise ValueError("O texto da instrução não pode ficar vazio.")
    lista = regras()
    r = _achar(lista, rid)
    antes = r["regra"]
    if texto != antes:
        r.update(regra=texto, editada_a_mao=True)
        _gravar(lista)
        _anotar("editada", r, antes=antes, depois=texto)
    return r


def mudar_estado(rid: str, estado: str, pr: str | None = None) -> dict[str, Any]:
    lista = regras()
    r = _achar(lista, rid)
    if estado not in ESTADOS:
        raise ValueError(f"Estado inválido: {estado}.")
    if r["estado"] != estado:
        r["estado"] = estado
        if estado in ("desligada", "excluida"):
            r["editada_a_mao"] = True              # o Julio mexeu: transformar de novo não desfaz
        if pr:
            r["pr"] = pr
        _gravar(lista)
        _anotar(estado, r, **({"pr": pr} if pr else {}))
    return r


def valendo(modelo: str | None = None) -> list[dict[str, Any]]:
    """Tudo o que não foi excluído (ativas, desligadas e as de programação); com `modelo`, só as dele."""
    return [r for r in regras() if r.get("estado") != "excluida" and (modelo is None or _modelo_de(r) == modelo)]


def _ativas_para(para: str, modelo: str = "e-se-fosse") -> list[dict[str, Any]]:
    ativas = [r for r in regras() if r.get("estado") == "ativa" and para in (r.get("para") or [])
              and _modelo_de(r) == modelo]
    ativas.sort(key=lambda r: (len(r.get("reforcos") or []), r.get("criada_em") or ""), reverse=True)
    return ativas[:MAX_NO_PROMPT]


def ids_ativos(para: str, modelo: str = "e-se-fosse") -> list[str]:
    return [r["id"] for r in _ativas_para(para, modelo)]


def bloco_prompt(para: str, modelo: str = "e-se-fosse") -> str:
    """O bloco "REVISÕES DO JULIO" para o prompt de um agente do `modelo` (vazio quando não há nada)."""
    ativas = _ativas_para(para, modelo)
    if not ativas:
        return ""
    linhas = "\n".join(f"- {r['regra']}" for r in ativas)
    return ("\n\nREVISÕES DO JULIO (o dono do canal assistiu vídeos prontos e pediu isto; siga SEMPRE, "
            f"vale mais que as outras regras de estilo):\n{linhas}\n")


# ----------------------------------------------------------------- considerações → melhorias
def _prompt_transformar(texto: str, roteiro: dict[str, Any] | None, existentes: list[dict[str, Any]]) -> str:
    resumo = ""
    if roteiro:
        cenas = roteiro.get("cenas") or []
        falas = " / ".join(f"{f.get('personagem')}: {f.get('texto')}" for c in cenas for f in (c.get("falas") or []))
        resumo = f"Título: {roteiro.get('titulo', '')}\nFalas: {falas[:2500]}"
    velhas = "\n".join(f"- [{r['id']}] ({r['area']}) {r['regra']}" for r in existentes[:60]) or "(nenhuma ainda)"
    return (
        "Você ajuda o dono do canal de desenho \"E Se Fosse?\" (Shorts de humor, 10 a 16 anos) a ensinar a "
        "equipe de IAs. Ele assistiu um vídeo pronto e escreveu o que poderia ser melhor. Transforme as "
        "considerações dele em MELHORIAS GERAIS para os PRÓXIMOS vídeos.\n\n"
        "Regras:\n"
        "- Cada melhoria é uma frase curta, geral, no imperativo ou como regra. SEM detalhes deste episódio "
        "(nada de citar a sineta, o recreio, o título). Personagem fixo do elenco pode ser citado quando a "
        "regra é dele (ex.: a voz da Dona Sônia).\n"
        "- Junte o que é a mesma ideia; separe ideias diferentes. Não invente o que ele não disse.\n"
        "- area: roteiro | desenho | cenario | animacao | voz | som | outro.\n"
        "- para: quem precisa seguir: ideias (inventa as ideias), roteirista (escreve), mesa (dá nota e "
        "manda reescrever), desenhista (desenha cenários e cenas-surpresa). Pode ser mais de um.\n"
        "- programacao: true quando instrução para IA NÃO resolve e precisa mudar o programa (animação nova, "
        "efeito de câmera, voz de referência, mixagem). Aí para fica [].\n"
        "- reforca: se a melhoria repete uma INSTRUÇÃO QUE JÁ EXISTE abaixo, ponha o id dela aqui (sem "
        "criar outra); senão null.\n\n"
        f"INSTRUÇÕES QUE JÁ EXISTEM:\n{velhas}\n\n"
        f"O VÍDEO QUE ELE ASSISTIU:\n{resumo or '(sem roteiro)'}\n\n"
        f"CONSIDERAÇÕES DELE:\n{texto}\n\n"
        "Responda SOMENTE com JSON válido:\n"
        '{"melhorias": [{"area": "cenario", "regra": "…", "para": ["desenhista"], "programacao": false, '
        '"reforca": null}]}')


async def transformar(eid: int) -> list[dict[str, Any]]:
    """Manda as considerações do episódio para a IA e grava as melhorias que saírem."""
    from . import direcao, roteirista
    texto = ler_consideracoes(eid)["texto"].strip()
    if not texto:
        raise ErroRevisao("Escreva as considerações antes de transformar.")
    try:
        roteiro = direcao.ler_roteiro(eid)
    except Exception:                       # banco sem o episódio: transforma só pelo texto
        roteiro = None
    existentes = [r for r in regras() if r.get("estado") != "excluida" and r.get("episodio_origem") != int(eid)]
    try:
        resposta, _quem = await roteirista._pedir_autor(_prompt_transformar(texto, roteiro, existentes))
    except roteirista.ErroRoteiro as erro:
        raise ErroRevisao(f"A IA não respondeu: {erro}") from erro
    itens = resposta.get("melhorias") if isinstance(resposta, dict) else None
    if not isinstance(itens, list) or not any(_limpar_item(i) for i in itens):
        raise ErroRevisao("A IA não devolveu nenhuma melhoria. Tente de novo.")
    novas = aplicar(eid, itens)
    atual = ler_consideracoes(eid)
    config.gravar_json(_arq_consideracoes(eid), {**atual, "transformado_em": _agora(),
                                                  "texto_transformado": atual["texto"]}, indent=2)
    return novas


def da_vez(eid: int) -> dict[str, Any]:
    """O que a aba Revisão do episódio mostra: considerações, instruções agrupadas e se pode refazer."""
    c = ler_consideracoes(eid)
    lista = valendo(_modelo_do_episodio(eid))
    pode_refazer = bool(c.get("transformado_em")) and c.get("texto_transformado") == c["texto"]
    return {"consideracoes": c, "instrucoes": lista, "pode_refazer": pode_refazer,
            "novas_deste": sum(1 for r in lista if r.get("episodio_origem") == int(eid)),
            "valendo": sum(1 for r in lista if r.get("estado") == "ativa")}
