"""Fila de produção com linha do tempo.

Cada trabalho tem etapas. O painel pergunta "como está?" e recebe o passo atual,
o que já terminou, quanto falta e o registro do que aconteceu.
"""
from __future__ import annotations

import asyncio
import json
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from .. import banco
from . import eventos, registro

ETAPAS_EPISODIO = [
    ("tema", "Tema"),
    ("roteiro", "Roteiro"),
    ("personagens", "Personagens novos"),
    ("arte", "Desenhos do elenco"),
    ("momentos", "Desenhos de cada cena"),
    ("vozes", "Vozes"),
    ("som", "Som e trilha"),
    ("cenas", "Cenas"),
    ("montagem", "Montagem"),
    ("capas", "Capas"),
    ("agenda", "Agendamento"),
]


def agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Trabalho:
    id: int
    titulo: str
    episodio_id: int | None = None
    etapas: list[dict[str, Any]] = field(default_factory=list)
    estado: str = "na_fila"      # na_fila | rodando | pronto | falhou | cancelado
    criado_em: str = field(default_factory=agora)
    terminou_em: str | None = None
    erro: str = ""
    resultado: dict[str, Any] = field(default_factory=dict)

    @property
    def progresso(self) -> float:
        if not self.etapas:
            return 0.0
        feitas = sum(1 for e in self.etapas if e["estado"] == "pronto")
        andando = sum(e.get("fracao", 0.0) for e in self.etapas if e["estado"] == "rodando")
        return round(min(1.0, (feitas + andando) / len(self.etapas)), 3)

    @property
    def etapa_atual(self) -> str:
        for e in self.etapas:
            if e["estado"] == "rodando":
                return e["nome"]
        for e in self.etapas:
            if e["estado"] == "na_fila":
                return e["nome"]
        return "—"

    def como_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "titulo": self.titulo, "episodio_id": self.episodio_id,
            "estado": self.estado, "progresso": self.progresso,
            "etapa_atual": self.etapa_atual, "etapas": self.etapas,
            "criado_em": self.criado_em, "terminou_em": self.terminou_em,
            "erro": self.erro, "resultado": self.resultado,
        }


class Fila:
    """Guarda os trabalhos em memória e no banco, e roda um de cada vez."""

    def __init__(self) -> None:
        self._trabalhos: dict[int, Trabalho] = {}
        self._proximo = 1
        self._rodando: asyncio.Task | None = None
        self._espera: list[tuple[Trabalho, Callable]] = []

    # ---------------------------------------------------------------- criar
    def novo(self, titulo: str, etapas=ETAPAS_EPISODIO,
             episodio_id: int | None = None) -> Trabalho:
        t = Trabalho(
            id=self._proximo, titulo=titulo, episodio_id=episodio_id,
            etapas=[{"chave": c, "nome": n, "estado": "na_fila", "fracao": 0.0,
                     "detalhe": "", "inicio": None, "fim": None, "segundos": None}
                    for c, n in etapas])
        self._trabalhos[t.id] = t
        self._proximo += 1
        return t

    # ------------------------------------------------------------- consulta
    def ver(self, tid: int) -> Trabalho | None:
        return self._trabalhos.get(tid)

    def listar(self, limite: int = 20) -> list[dict[str, Any]]:
        itens = sorted(self._trabalhos.values(), key=lambda t: t.id, reverse=True)
        return [t.como_dict() for t in itens[:limite]]

    def ativos(self) -> list[dict[str, Any]]:
        return [t.como_dict() for t in self._trabalhos.values()
                if t.estado in ("na_fila", "rodando")]

    # --------------------------------------------------------------- eventos
    @staticmethod
    def _evento(t: Trabalho, tipo: str, texto: str, nivel: str = "info",
                dados: dict[str, Any] | None = None) -> None:
        eventos.publicar(tipo, texto, nivel, trabalho_id=t.id, episodio_id=t.episodio_id,
                         dados=dados)

    # --------------------------------------------------------------- etapas
    def comecar(self, t: Trabalho, chave: str, detalhe: str = "") -> None:
        primeira = all(e["estado"] == "na_fila" for e in t.etapas)
        t.estado = "rodando"
        for e in t.etapas:
            if e["chave"] == chave:
                e["estado"] = "rodando"
                e["inicio"] = agora()
                e["detalhe"] = detalhe
                e["fracao"] = 0.0
                registro.anotar(f"{e['nome']}: começou{' · ' + detalhe if detalhe else ''}",
                                "info", f"#{t.id}")
                self._evento(t, "trabalho.comecou" if primeira else "trabalho.etapa",
                             f"{e['nome']}: começou", dados={"etapa": chave, "estado": "rodando"})

    def andar(self, t: Trabalho, chave: str, fracao: float, detalhe: str = "") -> None:
        for e in t.etapas:
            if e["chave"] == chave:
                e["fracao"] = max(0.0, min(1.0, fracao))
                if detalhe:
                    e["detalhe"] = detalhe

    def terminar(self, t: Trabalho, chave: str, detalhe: str = "") -> None:
        for e in t.etapas:
            if e["chave"] == chave:
                e["estado"] = "pronto"
                e["fim"] = agora()
                e["fracao"] = 1.0
                if detalhe:
                    e["detalhe"] = detalhe
                if e["inicio"]:
                    ini = datetime.fromisoformat(e["inicio"])
                    e["segundos"] = round((datetime.now(timezone.utc) - ini).total_seconds())
                tempo = f" em {e['segundos']}s" if e["segundos"] is not None else ""
                registro.anotar(f"{e['nome']}: pronto{tempo}"
                                f"{' · ' + e['detalhe'] if e['detalhe'] else ''}",
                                "bom", f"#{t.id}")
                self._evento(t, "trabalho.etapa", f"{e['nome']}: pronto{tempo}",
                             dados={"etapa": chave, "estado": "pronto", "segundos": e["segundos"]})

    def pular(self, t: Trabalho, chave: str, motivo: str) -> None:
        for e in t.etapas:
            if e["chave"] == chave:
                e["estado"] = "pronto"
                e["fracao"] = 1.0
                e["detalhe"] = motivo
                e["fim"] = agora()
                registro.anotar(f"{e['nome']}: pulado · {motivo}", "aviso", f"#{t.id}")
                self._evento(t, "trabalho.etapa", f"{e['nome']}: pulado · {motivo}",
                             dados={"etapa": chave, "estado": "pulado"})

    def falhar(self, t: Trabalho, erro: str) -> None:
        t.estado = "falhou"
        t.erro = erro[:500]
        t.terminou_em = agora()
        registro.anotar(f"“{t.titulo}” falhou: {erro[:300]}", "erro", f"#{t.id}")
        self._evento(t, "trabalho.falhou", f"“{t.titulo}” falhou: {erro[:200]}", "erro",
                     dados={"erro": erro[:500]})
        for e in t.etapas:
            if e["estado"] == "rodando":
                e["estado"] = "falhou"
                e["detalhe"] = erro[:200]
                e["fim"] = agora()

    def concluir(self, t: Trabalho, resultado: dict[str, Any]) -> None:
        t.estado = "pronto"
        t.resultado = resultado
        t.terminou_em = agora()
        registro.anotar(f"“{t.titulo}” ficou pronto.", "bom", f"#{t.id}")
        self._evento(t, "trabalho.pronto", f"“{t.titulo}” ficou pronto.", "bom",
                     dados={k: v for k, v in (resultado or {}).items()
                            if k in ("pasta", "duracao", "publicar_em")})

    # --------------------------------------------------------------- rodar
    async def rodar(self, t: Trabalho, tarefa: Callable) -> None:
        """Executa a tarefa, guardando o erro se houver."""
        try:
            resultado = await tarefa(t)
            self.concluir(t, resultado or {})
        except asyncio.CancelledError:
            t.estado = "cancelado"
            t.terminou_em = agora()
            registro.anotar(f"“{t.titulo}” foi cancelado.", "aviso", f"#{t.id}")
            self._evento(t, "trabalho.cancelado", f"“{t.titulo}” foi cancelado.", "aviso")
            raise
        except Exception as erro:
            self.falhar(t, f"{type(erro).__name__}: {erro}")
            traceback.print_exc()

    def enfileirar(self, t: Trabalho, tarefa: Callable) -> None:
        """Um trabalho pesado por vez: eles disputam a mesma placa de vídeo."""
        self._espera.append((t, tarefa))
        registro.anotar(f"“{t.titulo}” entrou na fila.", "info", f"#{t.id}")
        self._evento(t, "trabalho.na_fila", f"“{t.titulo}” entrou na fila.")
        self._puxar()

    def _puxar(self) -> None:
        if self._rodando and not self._rodando.done():
            return
        if not self._espera:
            return
        t, tarefa = self._espera.pop(0)

        async def _envolver():
            await self.rodar(t, tarefa)
            self._rodando = None
            self._puxar()

        self._rodando = asyncio.create_task(_envolver())

    def cancelar(self, tid: int) -> bool:
        t = self._trabalhos.get(tid)
        if not t:
            return False
        self._espera = [(x, f) for x, f in self._espera if x.id != tid]
        if t.estado == "rodando" and self._rodando:
            self._rodando.cancel()
            return True
        if t.estado == "na_fila":
            t.estado = "cancelado"
            t.terminou_em = agora()
            self._evento(t, "trabalho.cancelado", f"“{t.titulo}” saiu da fila.", "aviso")
            return True
        return False


fila = Fila()
