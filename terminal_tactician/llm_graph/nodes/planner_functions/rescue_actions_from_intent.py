from __future__ import annotations

from typing import Any


def rescue_actions_from_intent(
    planner,
    intent_text: str,
    valid_actions: list[dict[str, Any]],
    payload: dict[str, Any],
) -> list[dict[str, Any]]:
    lowered = intent_text.lower()
    rescued_by_position: list[tuple[int, dict[str, Any]]] = []
    board_names = planner._board_card_names(payload)

    for action in valid_actions:
        if action.get("type") != "play_card":
            continue
        card_name = str(action.get("card_name", ""))
        if not card_name:
            continue
        position = lowered.find(card_name.lower())
        if position == -1:
            continue
        target = str(action.get("target", ""))
        if target and not planner._intent_mentions_target(lowered, target):
            continue
        rescued_by_position.append((position, action))

    for action in valid_actions:
        if action.get("type") != "attack":
            continue
        target = str(action.get("target", ""))
        if not planner._intent_mentions_attack_target(lowered, target, board_names):
            continue
        source_name = board_names.get(str(action.get("source", "")), "")
        source_position = lowered.find(source_name.lower()) if source_name else -1
        if source_name and source_position == -1:
            continue
        attack_position = lowered.find("attack")
        position = source_position if source_position != -1 else attack_position
        if position == -1:
            continue
        rescued_by_position.append((position, action))

    rescued = [action for _, action in sorted(rescued_by_position, key=lambda item: item[0])]
    if "end turn" in lowered:
        end_turn = next((action for action in valid_actions if action.get("type") == "end_turn"), None)
        if end_turn:
            rescued.append(end_turn)
    return rescued
