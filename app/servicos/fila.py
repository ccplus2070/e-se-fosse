"""Fila de produção com linha do tempo.

Cada trabalho tem etapas. O painel pergunta "como está?" e recebe o passo atual,
o que já terminou, quanto falta e o registro do que aconteceu.

Persistente: cada trabalho vive também na tabela `trabalho` (estado, etapas,
parâmetros, erro). Ao ligar, o que estava rodando ou na fila vira
"interrompido" e pode ser repetido com os mesmos parâmetros (trabalhos.py).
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
    ("cenarios", "Cenários, objetos e expressões"),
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
    # na_fila | rodando | pronto | falhou | cancelado | interrompido
    estado: str = "na_fila"
    criado_em: str = field(default_factory=agora)
    terminou_em: str | None = None
    erro: str = ""
    resultado: dict[str, Any] = field(default_factory=dict)
    tipo: str = "producao"
    parametros: dict[str, Any] = field(default_factory=dict)
    posicao: int | None = None   # lugar na fila (1 = o próximo)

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
            "tipo": self.tipo, "parametros": self.parametros, "posicao": self.posicao,
        }


def _do_banco(linha: dict[str, Any]) -> Trabalho:
    def ler(texto: str | None, padrao: Any) -> Any:
        try:
            return json.loads(texto) if texto else padrao
        except json.JSONDecodeError:
            return padrao
    return Trabalho(id=linha["id"], titulo=linha.get("titulo") or "",
                    episodio_id=linha.get("episodio_id"), etapas=ler(linha.get("etapas_json"), []),
                    estado=linha.get("estado") or "interrompido", criado_em=linha.get("criado_em") or "",
                    terminou_em=linha.get("terminou_em"), erro=linha.get("erro") or "",
                    resultado=ler(linha.get("resultado_json"), {}), tipo=linha.get("tipo") or "producao",
                    parametros=ler(linha.get("parametros_json"), {}))


# Trabalhos que seguram a trava de trabalho pesado (a placa de vídeo). Só eles
# esperam a sobra de um trabalho cancelado; os outros seguem direto.
TIPOS_PESADOS = {"producao", "desenhista", "laboratorio"}


class Fila:
    """Guarda os trabalhos em memória e no banco, e roda um de cada vez."""

    def __init__(self) -> None:
        self._trabalhos: dict[int, Trabalho] = {}
        self._proximo = 1                       # só se o banco falhar
        self._rodando: asyncio.Task | None = None
        self._espera: list[tuple[Trabalho, Callable]] = []
        self._salvo_em: dict[int, float] = {}

    # ---------------------------------------------------------------- banco
    def _gravar(self, sql: str, valores: tuple) -> Any:
        try:
            with banco.conectar() as con:
                return con.execute(sql, valores)
        except Exception as erro:
            if "no such" in str(erro):          # banco novo, sem as tabelas ainda
                banco.iniciar()
                with banco.conectar() as con:
                    return con.execute(sql, valores)
            raise

    def _salvar(self, t: Trabalho) -> None:
        """Grava o estado do trabalho. Falha de banco nunca derruba a produção."""
        import time
        self._salvo_em[t.id] = time.time()
        try:
            self._gravar(
                "UPDATE trabalho SET estado=?, progresso=?, detalhe=?, titulo=?, etapas_json=?, "
                "parametros_json=?, erro=?, resultado_json=?, terminou_em=?, alterado_em=? "
                "WHERE id=?",
                (t.estado, t.progresso, t.etapa_atual, t.titulo,
                 json.dumps(t.etapas, ensure_ascii=False, default=str),
                 json.dumps(t.parametros, ensure_ascii=False, default=str), t.erro,
                 json.dumps(t.resultado, ensure_ascii=False, default=str), t.terminou_em,
                 agora(), t.id))
        except Exception:
            traceback.print_exc()

    def recuperar(self, historico: int = 50) -> list[int]:
        """Ao ligar: o que estava rodando ou na fila virou "interrompido" (o
        processo morreu no meio). Traz os últimos trabalhos para a lista.

        A trava de trabalho pesado de um boot anterior também sai aqui (no
        Docker o PID é 1 dos dois lados do reinício e ela parecia nossa).
        Trava de outro processo vivo (produzir.py no terminal) fica."""
        from . import trava
        try:
            trava.limpar_obsoleta()
        except Exception:
            traceback.print_exc()
        try:
            with banco.conectar() as con:
                presos = banco.dics(con.execute(
                    "SELECT * FROM trabalho WHERE estado IN ('rodando','na_fila')").fetchall())
                con.execute("UPDATE trabalho SET estado='interrompido', terminou_em=?, "
                            "erro=CASE WHEN erro='' THEN 'o servidor reiniciou no meio' ELSE erro END "
                            "WHERE estado IN ('rodando','na_fila')", (agora(),))
                ultimos = banco.dics(con.execute(
                    "SELECT * FROM trabalho ORDER BY id DESC LIMIT ?", (historico,)).fetchall())
        except Exception:
            return []
        for linha in ultimos:
            if linha["id"] not in self._trabalhos:
                self._trabalhos[linha["id"]] = _do_banco(linha)
        for linha in presos:
            t = self._trabalhos.get(linha["id"]) or _do_banco(linha)
            t.estado = "interrompido"
            self._evento(t, "trabalho.interrompido",
                         f"“{t.titulo}” foi interrompido: o servidor reiniciou no meio.", "aviso",
                         dados={"pode_repetir": True})
        return [l["id"] for l in presos]

    # ---------------------------------------------------------------- criar
    def novo(self, titulo: str, etapas=ETAPAS_EPISODIO, episodio_id: int | None = None,
             tipo: str = "producao", parametros: dict[str, Any] | None = None) -> Trabalho:
        etapas_l = [{"chave": c, "nome": n, "estado": "na_fila", "fracao": 0.0,
                     "detalhe": "", "inicio": None, "fim": None, "segundos": None}
                    for c, n in etapas]
        ts = agora()
        try:
            cur = self._gravar(
                "INSERT INTO trabalho (episodio_id, tipo, estado, progresso, detalhe, criado_em, "
                "alterado_em, titulo, etapas_json, parametros_json) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (episodio_id, tipo, "na_fila", 0, "", ts, ts, titulo,
                 json.dumps(etapas_l, ensure_ascii=False),
                 json.dumps(parametros or {}, ensure_ascii=False, default=str)))
            tid = int(cur.lastrowid)
        except Exception:
            traceback.print_exc()
            tid = max([self._proximo, *self._trabalhos.keys()]) + 1
        self._proximo = tid + 1
        t = Trabalho(id=tid, titulo=titulo, episodio_id=episodio_id, etapas=etapas_l,
                     criado_em=ts, tipo=tipo, parametros=dict(parametros or {}))
        self._trabalhos[t.id] = t
        return t

    # ------------------------------------------------------------- consulta
    def _posicoes(self) -> None:
        esperando = [t for t, _ in self._espera]
        for t in self._trabalhos.values():
            t.posicao = (esperando.index(t) + 1) if t in esperando else None

    def ver(self, tid: int) -> Trabalho | None:
        self._posicoes()
        return self._trabalhos.get(tid)

    def listar(self, limite: int = 20) -> list[dict[str, Any]]:
        self._posicoes()
        itens = sorted(self._trabalhos.values(), key=lambda t: t.id, reverse=True)
        return [t.como_dict() for t in itens[:limite]]

    def ativos(self) -> list[dict[str, Any]]:
        self._posicoes()
        return [t.como_dict() for t in self._trabalhos.values()
                if t.estado in ("na_fila", "rodando")]

    # --------------------------------------------------------------- eventos
    def _evento(self, t: Trabalho, tipo: str, texto: str, nivel: str = "info",
                dados: dict[str, Any] | None = None) -> None:
        """Toda mudança de estado passa aqui: grava no banco e vira evento."""
        self._salvar(t)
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
        import time
        for e in t.etapas:
            if e["chave"] == chave:
                e["fracao"] = max(0.0, min(1.0, fracao))
                if detalhe:
                    e["detalhe"] = detalhe
        if time.time() - self._salvo_em.get(t.id, 0) > 2:
            self._salvar(t)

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
        from . import trava
        try:
            if t.tipo in TIPOS_PESADOS and trava.sobra_neste_processo():
                # a thread de um trabalho cancelado ainda segura a trava:
                # espera ela terminar de verdade, sem travar o painel
                registro.anotar(f"“{t.titulo}” espera o trabalho cancelado terminar a parte "
                                "em segundo plano.", "info", f"#{t.id}")
                await trava.esperar_sobra()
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
        from . import pc_noturno
        pronto = next((i for i, (tr, _) in enumerate(self._espera)
                       if not pc_noturno.precisa_esperar(tr.tipo)), None)
        if pronto is None:
            # Tudo o que sobrou precisa do PC (desenho/vídeo): espera ele ligar.
            # O laço do pc_noturno chama _puxar de novo quando o ComfyUI responder.
            for tr, _ in self._espera:
                if not getattr(tr, "_avisou_pc", False):
                    tr._avisou_pc = True
                    registro.anotar(f"“{tr.titulo}” espera o PC da noite ligar.", "info", f"#{tr.id}")
                    self._evento(tr, "trabalho.esperando_pc", f"“{tr.titulo}” espera o PC da noite ligar.")
            return
        t, tarefa = self._espera.pop(pronto)

        async def _envolver():
            try:
                await self.rodar(t, tarefa)
            finally:
                # também depois de cancelar: o próximo da fila começa sozinho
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
