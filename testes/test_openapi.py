"""PR 8: o OpenAPI do agente está em dia e completo."""
from __future__ import annotations

import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def test_arquivo_commitado_igual_ao_gerado():
    import exportar_openapi
    atual = (RAIZ / "docs" / "openapi-agente.json").read_text("utf-8")
    assert atual == exportar_openapi.gerar(), "rode python exportar_openapi.py"


def test_toda_rota_do_agente_tem_modelo_id_e_tag():
    from app.main import app
    app.openapi_schema = None
    esquema = app.openapi()
    ids = set()
    rotas = {c: ops for c, ops in esquema["paths"].items() if c.startswith("/api/agente")}
    assert len(rotas) >= 30
    for caminho, ops in rotas.items():
        for metodo, op in ops.items():
            onde = f"{metodo.upper()} {caminho}"
            assert op.get("operationId", "").startswith("agente_"), onde
            assert op["operationId"] not in ids, f"operationId repetido em {onde}"
            ids.add(op["operationId"])
            assert op.get("tags") == ["agente"], onde
            sucesso = next(v for k, v in op["responses"].items() if k.startswith("2"))
            assert "$ref" in json.dumps(sucesso), f"{onde} sem response_model"
            assert "401" in op["responses"] and "403" in op["responses"], onde
            assert op.get("security"), onde


def test_headers_do_estudio_declarados():
    from app.main import app
    app.openapi_schema = None
    esquemas = app.openapi()["components"]["securitySchemes"]
    assert esquemas["EstudioToken"]["name"] == "X-Estudio-Token"
    assert esquemas["EstudioAprovacao"]["name"] == "X-Estudio-Aprovacao"
    texto = json.dumps(app.openapi()["paths"])
    assert "Idempotency-Key" in texto or "idempotency-key" in texto.lower()
