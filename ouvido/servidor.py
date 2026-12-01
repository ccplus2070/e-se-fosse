"""Ouvido: transcreve uma fala curta (WAV/MP3) com o Whisper na placa de vídeo.

POST /transcrever   corpo = bytes do áudio  ->  {"texto": "...", "segundos": 0.4}
GET  /saude         ->  {"ok": true, "modelo": "...", "placa": true}

Só na rede do Tailscale (porta presa ao IP do PC no override), como o ComfyUI.
O modelo é o mesmo tamanho que o painel usava no processador (ESTUDIO_WHISPER, padrão small).
"""
import json
import os
import io
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import torch
import av
import numpy as np
from transformers import pipeline

TAMANHO = os.environ.get("ESTUDIO_WHISPER", "small")
PLACA = torch.cuda.is_available()
_trava = threading.Lock()
_asr = pipeline("automatic-speech-recognition", model=f"openai/whisper-{TAMANHO}",
                device=0 if PLACA else -1, dtype=torch.float16 if PLACA else torch.float32)
MAX_BYTES = 20 * 1024 * 1024


def _ler_audio(dados: bytes) -> "np.ndarray":
    """Qualquer áudio (wav, mp3...) -> mono float32 16 kHz, pelo PyAV que já vem no ComfyUI."""
    with av.open(io.BytesIO(dados)) as arq:
        conv = av.AudioResampler(format="flt", layout="mono", rate=16000)
        partes = []
        for quadro in arq.decode(audio=0):
            for q in conv.resample(quadro):
                partes.append(q.to_ndarray().reshape(-1))
        for q in conv.resample(None):
            partes.append(q.to_ndarray().reshape(-1))
    return np.concatenate(partes).astype(np.float32) if partes else np.zeros(1600, np.float32)


class Pedido(BaseHTTPRequestHandler):
    def _json(self, codigo, dados):
        corpo = json.dumps(dados, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        if self.path == "/saude":
            return self._json(200, {"ok": True, "modelo": TAMANHO, "placa": PLACA})
        self._json(404, {"ok": False})

    def do_POST(self):
        if self.path != "/transcrever":
            return self._json(404, {"ok": False})
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 < n <= MAX_BYTES:
            return self._json(413, {"ok": False, "erro": "áudio vazio ou grande demais"})
        audio = self.rfile.read(n)
        ini = time.time()
        try:
            # abre o áudio sem ffmpeg (a imagem do ComfyUI não tem): mono, 16 kHz
            with _trava:
                r = _asr({"raw": _ler_audio(audio), "sampling_rate": 16000},
                         generate_kwargs={"language": "portuguese", "task": "transcribe"})
        except Exception as erro:
            return self._json(500, {"ok": False, "erro": str(erro)[:200]})
        self._json(200, {"ok": True, "texto": str(r.get("text", "")).strip(),
                         "segundos": round(time.time() - ini, 2)})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8190), Pedido).serve_forever()
