"""Regras de distribuição do canal, inclusive para renders já existentes."""
import json

from .. import config
from ..erros import ErroEstudio


def seriado(dados):
    return (str(dados.get("formato", "")).casefold() in {"novelinha", "novela", "serie", "série"}
            or bool(dados.get("serie") or dados.get("serie_id")))


def conferir(rede, formato, pasta, episodio=None):
    serie = formato == "completo" or seriado(episodio or {})
    arquivo = pasta / "roteiro.json"
    if arquivo.exists():
        try:
            roteiro = json.loads(arquivo.read_text("utf-8-sig"))
            if not isinstance(roteiro, dict):
                raise ValueError
        except (ValueError, OSError):
            raise ErroEstudio(422, "ROTEIRO_ILEGIVEL", "Confira o roteiro do vídeo antes do envio.",
                              "Restaure o roteiro.json.") from None
        serie = serie or seriado(roteiro)
    grupo = "serie" if serie else "avulso"
    permitido = config.carregar()["canal"]["destinos"][grupo].get(rede) is True
    if not permitido or (serie and rede == "youtube"):
        raise ErroEstudio(422, "DESTINO_BLOQUEADO", f"Destino bloqueado para este vídeo ({rede}).",
                          "Confira Ajustes › Canal › Destinos de publicação.")
