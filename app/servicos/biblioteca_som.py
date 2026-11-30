"""Biblioteca de efeitos sonoros, ambientes e trilhas.

Cada arquivo guarda de onde veio e sob qual licença, porque canal monetizado
precisa provar isso se levar reclamação de direitos autorais.

Pastas:
  dados/trilhas/efeitos/<nome>.wav
  dados/trilhas/ambientes/<nome>.wav
  dados/trilhas/musicas/<nome>.mp3
  dados/trilhas/catalogo.json
"""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

from .. import config

CATALOGO = config.TRILHAS / "catalogo.json"
SUBPASTAS = ("efeitos", "ambientes", "musicas")

# Licenças aceitas num canal monetizado. Qualquer outra entra bloqueada.
LICENCAS_OK = {"CC0", "dominio-publico", "pixabay", "youtube-audio-library", "comprada", "propria"}

# Catálogo que o estúdio espera ter. O que falta aparece como pendência na tela
# de Ajustes, com o termo de busca sugerido.
ESPERADO: dict[str, list[tuple[str, str]]] = {
    "efeitos": [
        ("passos-rapidos", "running footsteps cartoon"),
        ("tombo", "cartoon fall thud"),
        ("pancada", "cartoon punch impact"),
        ("boing", "cartoon boing jump"),
        ("clique", "button click ui"),
        ("susto", "cartoon scream gasp"),
        ("latido", "small dog bark"),
        ("miado", "cat meow"),
        ("sinal-escola", "school bell ring"),
        ("porta", "door open close"),
        ("folha", "paper flip page"),
        ("notificacao", "phone notification pop"),
        ("explosao-cartoon", "cartoon explosion"),
        ("puf", "cartoon poof disappear"),
        ("plim", "magic sparkle plim"),
        ("riso-plateia", "kids laugh short"),
        ("tambor-piada", "rimshot drum joke"),
        ("relogio-tic", "clock ticking tension"),
    ],
    "ambientes": [
        ("corredor-escola", "school hallway ambience"),
        ("sala-de-aula", "classroom ambience quiet"),
        ("patio", "school playground children ambience"),
        ("rua-bairro", "quiet street neighborhood ambience"),
        ("sala-de-casa", "living room ambience"),
        ("praca", "park ambience birds"),
        ("quarto", "bedroom room tone"),
        ("noite", "night crickets ambience"),
    ],
    "musicas": [
        ("bagunca-feliz", "upbeat quirky cartoon music loop"),
        ("correria", "fast comedy chase music"),
        ("conta-regressiva", "tense countdown music"),
        ("triunfo", "triumphant short fanfare"),
        ("coracao", "warm gentle ending music"),
    ],
}

# Onde procurar, todas com uso comercial permitido.
FONTES = [
    ("Pixabay Sound Effects", "https://pixabay.com/sound-effects/search/{termo}/", "pixabay"),
    ("Freesound (filtrar CC0)", "https://freesound.org/search/?q={termo}&f=license:%22Creative+Commons+0%22", "CC0"),
    ("YouTube Audio Library", "https://studio.youtube.com/channel/UC/music", "youtube-audio-library"),
]


@dataclass
class Som:
    nome: str
    tipo: str            # efeitos | ambientes | musicas
    arquivo: str
    licenca: str
    fonte: str = ""
    autor: str = ""
    observacao: str = ""

    @property
    def comercial(self) -> bool:
        return self.licenca in LICENCAS_OK


def _garantir() -> None:
    config.garantir_pastas()
    for sub in SUBPASTAS:
        (config.TRILHAS / sub).mkdir(parents=True, exist_ok=True)
    if not CATALOGO.exists():
        CATALOGO.write_text("{}", "utf-8")


def carregar() -> dict[str, dict[str, Any]]:
    _garantir()
    try:
        return json.loads(CATALOGO.read_text("utf-8"))
    except json.JSONDecodeError:
        return {}


def registrar(som: Som) -> dict[str, Any]:
    dados = carregar()
    dados[f"{som.tipo}/{som.nome}"] = asdict(som)
    CATALOGO.write_text(json.dumps(dados, ensure_ascii=False, indent=2), "utf-8")
    return asdict(som)


def caminho(tipo: str, nome: str) -> Path | None:
    """Arquivo do som, se existir em disco."""
    pasta = config.TRILHAS / tipo
    for ext in (".wav", ".mp3", ".ogg", ".flac"):
        alvo = pasta / f"{nome}{ext}"
        if alvo.exists():
            return alvo
    return None


def situacao() -> dict[str, Any]:
    """O que já existe, o que falta e o que está com licença proibida."""
    dados = carregar()
    prontos: list[dict[str, Any]] = []
    faltando: list[dict[str, Any]] = []
    bloqueados: list[dict[str, Any]] = []

    for tipo, itens in ESPERADO.items():
        for nome, termo in itens:
            arquivo = caminho(tipo, nome)
            registro = dados.get(f"{tipo}/{nome}")
            if arquivo is None:
                faltando.append({
                    "tipo": tipo, "nome": nome, "busca": termo,
                    "onde": [{"site": s, "url": u.format(termo=termo.replace(" ", "+")), "licenca": lic}
                             for s, u, lic in FONTES],
                })
            elif registro and registro.get("licenca") not in LICENCAS_OK:
                bloqueados.append({"tipo": tipo, "nome": nome, "licenca": registro.get("licenca"),
                                   "arquivo": str(arquivo)})
            else:
                prontos.append({"tipo": tipo, "nome": nome, "arquivo": str(arquivo),
                                "licenca": (registro or {}).get("licenca", "não informada")})

    total = sum(len(v) for v in ESPERADO.values())
    return {
        "total": total,
        "prontos": prontos,
        "faltando": faltando,
        "bloqueados": bloqueados,
        "completo": not faltando and not bloqueados,
        "percentual": round(100 * len(prontos) / total) if total else 0,
    }


def plano_de_som(mapa_audio: dict[str, Any]) -> dict[str, Any]:
    """Confere se o episódio tem todos os sons que a direção de áudio pediu."""
    pedidos: set[tuple[str, str]] = set()
    for cena in mapa_audio.get("cenas", []):
        pedidos.add(("ambientes", cena["ambiente"]["camada"]))
        pedidos.add(("musicas", cena["trilha"]["faixa"]))
        for efeito in cena.get("efeitos", []):
            pedidos.add(("efeitos", efeito))

    presentes, ausentes = [], []
    for tipo, nome in sorted(pedidos):
        (presentes if caminho(tipo, nome) else ausentes).append({"tipo": tipo, "nome": nome})
    return {"usa": len(pedidos), "presentes": presentes, "ausentes": ausentes,
            "pode_renderizar": not ausentes}
