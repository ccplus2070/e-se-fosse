"""Põe um episódio parado na fila e acompanha a linha do tempo pelo terminal."""
from __future__ import annotations

import sys
import time

import httpx

# O estúdio unificado roda na 8810.
BASE = "http://127.0.0.1:8810"


def main() -> None:
    busca = " ".join(sys.argv[1:]).lower()
    eps = httpx.get(f"{BASE}/api/episodios", timeout=20).json()
    if busca:
        alvo = [e for e in eps if busca in (e["titulo"] or "").lower()]
    else:
        alvo = [e for e in eps if e["passo"] < 7]
    if not alvo:
        print("Nenhum episódio para produzir.")
        return

    ep = alvo[0]
    print(f'"{ep["titulo"]}" (id {ep["id"]}, passo {ep["passo"]})')
    r = httpx.post(f"{BASE}/api/episodios/{ep['id']}/produzir",
                   json={"rascunho": True}, timeout=30).json()
    tid = r["id"]
    print(f"trabalho {tid} na fila, {len(r['etapas'])} etapas\n")

    visto = set()
    while True:
        try:
            t = httpx.get(f"{BASE}/api/trabalhos/{tid}", timeout=30).json()
        except httpx.HTTPError:
            time.sleep(4)
            continue
        for e in t["etapas"]:
            chave = (e["chave"], e["estado"], e["detalhe"])
            if chave in visto or e["estado"] == "na_fila":
                continue
            visto.add(chave)
            marca = {"rodando": "…", "pronto": "ok", "falhou": "XX"}.get(e["estado"], "  ")
            tempo = f" ({e['segundos']}s)" if e.get("segundos") else ""
            print(f"  [{marca}] {e['nome']}{tempo}"
                  + (f" — {e['detalhe']}" if e["detalhe"] else ""))
        if t["estado"] in ("pronto", "falhou", "cancelado"):
            print(f"\n{t['estado'].upper()} · {int(t['progresso'] * 100)}%")
            if t["erro"]:
                print("erro:", t["erro"])
            if t.get("resultado"):
                for k, v in t["resultado"].items():
                    print(f"  {k}: {v}")
            return
        time.sleep(3)


if __name__ == "__main__":
    main()
