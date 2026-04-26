from __future__ import annotations

from typing import Any


def filter_action_sequence_resources(
    planner,
    actions: list[dict[str, Any]],
    payload: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[str]]:
    game = payload.get("game_state")
    if not game:
        return actions, []
    remaining_mana = int(game["enemy"]["mana"])
    enemy_hand = {card["id"]: card for card in game["enemy"].get("hand", [])}
    used_cards: set[str] = set()
    filtered: list[dict[str, Any]] = []
    issues: list[str] = []

    for action in actions:
        if action.get("type") != "play_card":
            filtered.append(action)
            continue
        card_id = str(action.get("card_id", ""))
        card = enemy_hand.get(card_id)
        if not card:
            issues.append(f"Bundle invalid: {planner._describe_action(action)} is no longer in hand.")
            continue
        if card_id in used_cards:
            issues.append(f"Bundle invalid: duplicate use of {card.get('name', card_id)}.")
            continue
        cost = int(card.get("cost", 0))
        if cost > remaining_mana:
            issues.append(
                f"Bundle invalid: {planner._describe_action(action)} costs {cost} with only {remaining_mana} mana left."
            )
            continue
        filtered.append(action)
        used_cards.add(card_id)
        remaining_mana -= cost

    return filtered, issues
