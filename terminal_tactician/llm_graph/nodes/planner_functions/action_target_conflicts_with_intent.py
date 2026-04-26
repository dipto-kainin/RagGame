from __future__ import annotations

from typing import Any


def action_target_conflicts_with_intent(action: dict[str, Any], intent_text: str) -> bool:
    if action.get("type") != "play_card" or not action.get("target") or not intent_text:
        return False
    lowered = intent_text.lower()
    target = str(action.get("target", ""))
    wants_opponent = any(
        phrase in lowered
        for phrase in (
            "enemy hero",
            "opponent",
            "opposing hero",
            "opposing origin",
            "their hero",
            "their hp",
            "reduce enemy hp",
            "reduce their hp",
        )
    )
    wants_self = any(phrase in lowered for phrase in ("our hero", "own hero", "voss", "self", "friendly hero"))
    if wants_opponent and target == "enemy:hero":
        return True
    if wants_self and target == "player:hero":
        return True
    return False
