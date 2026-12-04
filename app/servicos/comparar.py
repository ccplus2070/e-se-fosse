"""Comparar: a mesma cena do E se fosse? feita do jeito de hoje e com as melhorias do motor.

Sai um vídeo só, lado a lado: à esquerda como é hoje, à direita com as melhorias (o som é o da
direita, que tem os sons pela voz). Nada é publicado e o roteiro do episódio não muda.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from . import montagem


def juntar(esquerda: Path, direita: Path, destino: Path) -> Path:
    subprocess.run([montagem.ffmpeg(), "-v", "error", "-y", "-i", str(esquerda), "-i", str(direita),
                    "-filter_complex", "[0:v][1:v]hstack=inputs=2[v]", "-map", "[v]", "-map", "1:a?",
                    "-c:v", "libx264", "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                    str(destino)], check=True, timeout=montagem.TEMPO_FFMPEG)
    return destino


async def rodar(trecho: dict, atores: dict, eid: int, estilo: str, alvo: Path) -> Path:
    from . import produtor
    alvo.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=alvo) as tmp:
        lados = []
        for ligada in (False, True):
            pasta = Path(tmp) / ("novo" if ligada else "hoje")
            if ligada and (Path(tmp) / "hoje" / "audio").exists():
                # as mesmas falas dos dois lados: sem gastar voz de novo e sem tempos diferentes
                shutil.copytree(Path(tmp) / "hoje" / "audio", pasta / "audio", dirs_exist_ok=True)
            r = await produtor.produzir({**trecho, "melhorias_motor": ligada}, pasta, atores, rascunho=True,
                                        formatos=("short",), momentos=False, desenhar=False,
                                        episodio_id=eid, estilo=estilo, apenas_video=True)
            lados.append(Path(r["short"]))
        return juntar(lados[0], lados[1], alvo / f"comparar-{estilo}.mp4")
