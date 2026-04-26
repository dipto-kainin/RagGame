from __future__ import annotations


def intent_mentions_target(lowered_intent: str, target: str) -> bool:
    if target == "player:hero":
        return any(
            phrase in lowered_intent
            for phrase in (
                "player hero",
                "enemy hero",
                "opponent",
                "opposing hero",
                "opposing origin",
                "their hero",
                "their hp",
                "damage",
                "face",
            )
        ) and not any(phrase in lowered_intent for phrase in ("our hero", "own hero", "voss", "self"))
    if target == "enemy:hero":
        return any(phrase in lowered_intent for phrase in ("our hero", "own hero", "voss", "self", "friendly hero"))
    return target.lower() in lowered_intent
