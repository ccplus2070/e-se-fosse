"""Voz: fala com entonação de desenho animado (Chatterbox Multilingual, MIT) na placa do PC.

POST /falar   JSON {texto, referencia (wav em base64), exagero, cfg, temperatura, idioma}
              -> WAV (24 kHz). A referência dá o timbre do personagem (voz sintética do próprio
                 estúdio, nunca de pessoa real); o exagero dá a emoção (0,3 contido .. 1,4 explosão).
GET  /saude   -> {"ok": true, "modelo": "chatterbox-multilingual", "placa": true}

Só na rede do Tailscale (porta presa ao IP do PC), como o ComfyUI e o ouvido. O porteiro liga e desliga.
"""
import base64
import hashlib
import io
import json
import os
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
import soundfile as sf
import torch
from chatterbox.mtl_tts import ChatterboxMultilingualTTS

PLACA = torch.cuda.is_available()
_modelo = ChatterboxMultilingualTTS.from_pretrained(device="cuda" if PLACA else "cpu")
_trava = threading.Lock()
_refs = tempfile.mkdtemp(prefix="refs-")
MAX_BYTES = 30 * 1024 * 1024


def _ref(b64: str) -> str:
    """Guarda a referência pelo conteúdo (a mesma voz não é regravada a cada fala)."""
    dados = base64.b64decode(b64)
    caminho = os.path.join(_refs, hashlib.sha1(dados).hexdigest() + ".wav")
    if not os.path.exists(caminho):
        with open(caminho, "wb") as f:
            f.write(dados)
    return caminho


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
            return self._json(200, {"ok": True, "modelo": "chatterbox-multilingual", "placa": PLACA})
        self._json(404, {"ok": False})

    def do_POST(self):
        if self.path != "/falar":
            return self._json(404, {"ok": False})
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 < n <= MAX_BYTES:
            return self._json(413, {"ok": False, "erro": "pedido grande demais"})
        try:
            p = json.loads(self.rfile.read(n))
            texto = str(p.get("texto") or "").strip()[:600]
            if not texto:
                return self._json(400, {"ok": False, "erro": "texto vazio"})
            ref = _ref(p["referencia"]) if p.get("referencia") else None
            t0 = time.time()
            with _trava:                                  # uma fala por vez na placa
                wav = _modelo.generate(texto, language_id=p.get("idioma", "pt"), audio_prompt_path=ref,
                                       exaggeration=float(p.get("exagero", 0.7)),
                                       cfg_weight=float(p.get("cfg", 0.5)),
                                       temperature=float(p.get("temperatura", 0.8)))
            onda = wav.squeeze().detach().cpu().numpy().astype(np.float32)
            buf = io.BytesIO()
            sf.write(buf, onda, _modelo.sr, format="WAV")
            corpo = buf.getvalue()
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("X-Segundos", f"{time.time() - t0:.2f}")
            self.end_headers()
            self.wfile.write(corpo)
        except Exception as erro:
            self._json(500, {"ok": False, "erro": str(erro)[:300]})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8192), Pedido).serve_forever()
