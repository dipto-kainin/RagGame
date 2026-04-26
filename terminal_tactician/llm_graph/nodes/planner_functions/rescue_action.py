from __future__ import annotations

from typing import Any


def rescue_action(
    planner,
    action: dict[str, Any],
    valid_actions: list[dict[str, Any]],
    payload: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    action_type = str(action.get("type", ""))
    if action_type == "play_card":
        requested_card_id = str(action.get("card_id", ""))
        requested_card_name = str(action.get("card_name", "")).lower()
        requested_target = str(action.get("target", ""))
        candidates = [candidate for candidate in valid_actions if candidate.get("type") == "play_card"]
        for candidate in candidates:
            if requested_card_id and candidate.get("card_id") == requested_card_id and candidate.get("target", "") == requested_target:
                return candidate
        for candidate in candidates:
            if requested_card_name and str(candidate.get("card_name", "")).lower() == requested_card_name:
                if not requested_target or planner._target_matches_request(candidate.get("target", ""), requested_target):
                    return candidate
    if action_type == "attack":
        requested_source = str(action.get("source", ""))
        requested_source_name = str(action.get("source_name", "") or action.get("card_name", "")).lower()
        requested_target = str(action.get("target", ""))
        candidates = [candidate for candidate in valid_actions if candidate.get("type") == "attack"]
        if requested_source_name and payload:
            board_names = planner._board_card_names(payload)
            for candidate in candidates:
                source_name = board_names.get(str(candidate.get("source", "")), "").lower()
                if source_name == requested_source_name and planner._target_matches_request(candidate.get("target", ""), requested_target):
                    return candidate
        for candidate in valid_actions:
            if (
                candidate.get("type") == "attack"
                and candidate.get("source") == requested_source
                and planner._target_matches_request(candidate.get("target", ""), requested_target)
            ):
                return candidate
    return None
