from __future__ import annotations

from typing import Any


def sort_actions_by_intent(actions: list[dict[str, Any]], intent_text: str) -> list[dict[str, Any]]:
    lowered = intent_text.lower()

    def sort_key(item: tuple[int, dict[str, Any]]) -> tuple[int, int]:
        original_index, action = item
        if action.get("type") == "end_turn":
            return (10_000, original_index)
        card_name = str(action.get("card_name", "")).lower()
        position = lowered.find(card_name) if card_name else -1
        if position == -1:
            return (5_000 + original_index, original_index)
        return (position, original_index)

    return [action for _, action in sorted(enumerate(actions), key=sort_key)]
