from __future__ import annotations

from typing import Any


def fallback_reason(actions: list[dict[str, Any]]) -> str:
    action_types = {action.get("type", "") for action in actions}
    if action_types == {"end_turn"}:
        return "No profitable legal move was available, so Voss ends the turn."
    if "attack" in action_types and "play_card" in action_types:
        return "Uses deterministic legal moves to contest the board, spend mana, and preserve survival."
    if "play_card" in action_types:
        return "Uses available mana on deterministic legal plays to build board control."
    if "attack" in action_types:
        return "Uses ready units for deterministic legal attacks that preserve board control."
    return "Uses deterministic legal moves after the Groq plan could not be applied."
