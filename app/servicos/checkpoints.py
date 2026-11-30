"""Checkpoints humanos de cada episódio: roteiro, arte, prévia e publicação.

Quem pode aprovar cada etapa vem de Ajustes › aprovacoes (DECISÃO DO JULIO,
padrão abaixo). Etapa "julio" exige o token humano (X-Estudio-Aprovacao).
Salvar outro roteiro reabre o checkpoint do roteiro; outro desenho, o da arte.
"""
from __future__ import annotations

from typing import Any

from .. import banco
from . import eventos

ETAPAS = ("roteiro", "arte", "previa", "publicacao")
PADRAO_APROVACOES = {"roteiro": "julio_ou_agente", "arte": "julio_ou_agente",
                     "previa": "julio", "publicacao": "julio"}


def _gravar(eid: int, etapa: str, estado: str, por: str = "", nota: str = "",
            video_sha256: str = "") -> None:
    with banco.conectar() as con:
        con.execute(
            "INSERT INTO checkpoint (episodio_id, etapa, estado, por, nota, video_sha256, em) "
            "VALUES (?,?,?,?,?,?,?) ON CONFLICT(episodio_id, etapa) DO UPDATE SET "
            "estado=excluded.estado, por=excluded.por, nota=excluded.nota, "
            "video_sha256=excluded.video_sha256, em=excluded.em",
            (eid, etapa, estado, por, nota[:500], video_sha256, eventos.agora_iso()))


def reabrir(eid: int, etapa: str, motivo: str = "") -> None:
    """Algo mudou (outro roteiro, outro desenho): a aprovação antiga não vale."""
    _gravar(eid, etapa, "pendente", nota=motivo)
    eventos.publicar("checkpoint.pendente", f"Episódio {eid}: {etapa} precisa de aprovação"
                     f"{' (' + motivo + ')' if motivo else ''}.", episodio_id=eid,
                     dados={"etapa": etapa})


def ler(eid: int) -> dict[str, dict[str, Any]]:
    with banco.conectar() as con:
        linhas = banco.dics(con.execute("SELECT * FROM checkpoint WHERE episodio_id = ?",
                                        (eid,)).fetchall())
    return {l["etapa"]: l for l in linhas}


def quem_pode(etapa: str) -> str:
    from .. import config
    regras = {**PADRAO_APROVACOES, **(config.carregar().get("aprovacoes") or {})}
    return regras.get(etapa, "julio")


def _pode(etapa: str, papel: str) -> bool:
    """Etapa "julio": só o humano (token humano) ou o painel sem tokens (uso local)."""
    return quem_pode(etapa) == "julio_ou_agente" or papel in ("humano", "painel")


def _bloqueio(eid: int, etapa: str) -> str:
    """Motivo para a etapa ainda não poder ser aprovada ("" = pode)."""
    from . import conformidade, trabalhos
    if etapa == "roteiro":
        try:
            roteiro, _ = trabalhos.roteiro_e_pasta(eid)
        except Exception:
            return "falta o roteiro"
        parecer = conformidade.conferir_roteiro(roteiro)
        return "" if parecer["ok"] else f"conformidade reprovada nas regras {parecer['reprovadas']}"
    if etapa == "arte":
        laudo = laudo_desenhista(eid)
        if not laudo:
            return "o Desenhista ainda não rodou"
        if laudo.get("reprovadas"):
            return f"{len(laudo['reprovadas'])} desenho(s) reprovado(s) no laudo"
        return ""
    if etapa in ("previa", "publicacao"):
        from ..painel_api import _arquivos_saida, _pasta_do_episodio
        if not any(a["tipo"] == "video" for a in _arquivos_saida(_pasta_do_episodio(eid))):
            return "falta o vídeo renderizado"
    return ""


def laudo_desenhista(eid: int) -> dict[str, Any] | None:
    import json
    try:
        from . import trabalhos
        _, pasta = trabalhos.roteiro_e_pasta(eid)
    except Exception:
        return None
    alvo = pasta / "desenhos" / "laudo-desenhista.json"
    if not alvo.exists():
        return None
    try:
        return json.loads(alvo.read_text("utf-8"))
    except (OSError, ValueError):
        return None


def listar(eid: int) -> list[dict[str, Any]]:
    gravados = ler(eid)
    saida = []
    for etapa in ETAPAS:
        g = gravados.get(etapa) or {}
        bloqueio = _bloqueio(eid, etapa) if g.get("estado") != "aprovado" else ""
        estado = g.get("estado") or ("bloqueado" if bloqueio else "pendente")
        item = {"etapa": etapa, "estado": estado, "quem_pode": quem_pode(etapa)}
        for k in ("por", "nota", "em", "video_sha256"):
            if g.get(k):
                item[k] = g[k]
        if bloqueio and estado != "aprovado":
            item["motivo"] = bloqueio
        saida.append(item)
    return saida


def decidir(eid: int, etapa: str, aprovar: bool, papel: str, nota: str = "") -> dict[str, Any]:
    from ..erros import ErroEstudio
    if etapa not in ETAPAS:
        raise ErroEstudio(400, "ETAPA_INVALIDA", f"Etapa '{etapa}' não existe.",
                          f"Etapas: {', '.join(ETAPAS)}.")
    if not _pode(etapa, papel):
        raise ErroEstudio(403, "APROVACAO_HUMANA",
                          f"A etapa '{etapa}' só o Julio decide.",
                          "Mande o laudo ao Julio e peça para ele aprovar no painel "
                          "(ou com o header X-Estudio-Aprovacao).")
    if aprovar:
        bloqueio = _bloqueio(eid, etapa)
        if bloqueio:
            raise ErroEstudio(409, "CHECKPOINT_BLOQUEADO",
                              f"Ainda não dá para aprovar '{etapa}': {bloqueio}.",
                              "Resolva o motivo e aprove de novo.")
    elif not nota.strip():
        raise ErroEstudio(400, "NOTA_OBRIGATORIA", "Reprovar exige uma nota dizendo o que refazer.",
                          "Mande {\"nota\": \"o que está errado\"}.")
    quem = {"humano": "julio", "painel": "julio", "agente": "grokbot"}.get(papel, papel)
    estado = "aprovado" if aprovar else "reprovado"
    _gravar(eid, etapa, estado, quem, nota)
    eventos.publicar(f"checkpoint.{estado}", f"Episódio {eid}: {etapa} {estado} por {quem}"
                     f"{' — ' + nota if nota else ''}.", "bom" if aprovar else "aviso",
                     episodio_id=eid, dados={"etapa": etapa, "por": quem, "nota": nota})
    return {"etapa": etapa, "estado": estado, "por": quem}


def aprovados_para_o_final(eid: int) -> list[str]:
    """Etapas que faltam aprovar antes do render final (vazio = pode)."""
    from .. import config
    if not (config.carregar().get("aprovacoes") or {}).get("exigir_antes_do_final", True):
        return []
    gravados = ler(eid)
    return [e for e in ("roteiro", "arte") if (gravados.get(e) or {}).get("estado") != "aprovado"]
