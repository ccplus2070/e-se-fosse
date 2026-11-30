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
