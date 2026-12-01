"""Ouvido: transcreve uma fala curta (WAV/MP3) com o Whisper na placa de vídeo.

POST /transcrever   corpo = bytes do áudio  ->  {"texto": "...", "segundos": 0.4}
GET  /saude         ->  {"ok": true, "modelo": "...", "placa": true}

Só na rede do Tailscale (porta presa ao IP do PC no override), como o ComfyUI.
O modelo é o mesmo tamanho que o painel usava no processador (ESTUDIO_WHISPER, padrão small).
"""
import json
import os
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import torch
from transformers import pipeline

TAMANHO = os.environ.get("ESTUDIO_WHISPER", "small")
PLACA = torch.cuda.is_available()
_trava = threading.Lock()
_asr = pipeline("automatic-speech-recognition", model=f"openai/whisper-{TAMANHO}",
                device=0 if PLACA else -1, torch_dtype=torch.float16 if PLACA else torch.float32)
MAX_BYTES = 20 * 1024 * 1024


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
        with tempfile.NamedTemporaryFile(suffix=".audio") as f:
            f.write(audio)
            f.flush()
            try:
                with _trava:
                    r = _asr(f.name, generate_kwargs={"language": "portuguese", "task": "transcribe"})
            except Exception as erro:
                return self._json(500, {"ok": False, "erro": str(erro)[:200]})
        self._json(200, {"ok": True, "texto": str(r.get("text", "")).strip(),
                         "segundos": round(time.time() - ini, 2)})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8190), Pedido).serve_forever()
