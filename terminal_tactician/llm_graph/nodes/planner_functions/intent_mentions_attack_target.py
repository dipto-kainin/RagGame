from __future__ import annotations


def intent_mentions_attack_target(
    lowered_intent: str,
    target: str,
    board_names: dict[str, str] | None = None,
) -> bool:
    if "attack" not in lowered_intent and "hit" not in lowered_intent:
        return False
    if target == "player:hero":
        return any(
            phrase in lowered_intent
            for phrase in (
                "attack hero",
                "attack the hero",
                "attack player",
                "attack opponent",
                "attack face",
                "hit hero",
                "hit face",
            )
        )
    if target == "enemy:hero":
        return any(phrase in lowered_intent for phrase in ("attack our hero", "attack voss", "hit voss"))
    if board_names:
        target_name = board_names.get(target, "").lower()
        if target_name and target_name in lowered_intent:
            return True
    return target.lower() in lowered_intent
