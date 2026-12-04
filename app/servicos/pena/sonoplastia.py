"""Sonoplastia: sons de voz feitos pela própria voz da personagem, e efeitos sintéticos."""
from __future__ import annotations

# som -> (texto que a personagem fala, emoção da entonação)
SONS: dict[str, tuple[str, str]] = {
    "risada": ("Ha ha ha ha!", "alegria"), "resmungo": ("Argh!", "raiva"), "grito": ("Aaah!", "medo"),
    "suspiro": ("Aaai...", "tristeza"), "hmpf": ("Hmpf!", "raiva"), "ufa": ("Ufa!", "alegria"), "ai": ("Ai!", "choque"),
}
