from __future__ import annotations

from typing import Any


def describe_action(action: dict[str, Any]) -> str:
    action_type = action.get("type", "")
    if action_type == "play_card":
        name = action.get("card_name") or action.get("card_id", "card")
        target = action.get("target", "")
        if target:
            return f"play {name} -> {target}"
        return f"play {name}"
    if action_type == "attack":
        return f"attack {action.get('source', 'unit')} -> {action.get('target', 'target')}"
    if action_type == "end_turn":
        return "end turn"
    return str(action)
