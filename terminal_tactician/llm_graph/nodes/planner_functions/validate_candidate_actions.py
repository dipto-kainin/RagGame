from __future__ import annotations

from typing import Any


def validate_candidate_actions(
    planner,
    payload: dict[str, Any],
    action_indexes: list[Any],
    actions: list[dict[str, Any]],
    intent_text: str = "",
) -> tuple[list[dict[str, Any]], list[str]]:
    valid = payload["valid_actions"]
    valid_signatures = {planner._signature(action) for action in valid}
    indexed_map = {index: action for index, action in enumerate(valid, start=1)}
    filtered: list[dict[str, Any]] = []
    seen_signatures: set[tuple[str, str, str, str]] = set()
    issues: list[str] = []

    for index in action_indexes:
        try:
            resolved_index = int(index)
        except (ValueError, TypeError):
            issues.append(f"Action index {index!r} is not an integer. Use JSON like [13, 14], not a string or packed number.")
            continue
        action = indexed_map.get(resolved_index)
        if not action:
            issues.append(
                f"Action index {resolved_index} is not legal this turn. If you meant multiple actions, return them as separate integers like [13, 14], not {resolved_index}."
            )
            continue
        if planner._action_target_conflicts_with_intent(action, intent_text):
            issues.append(
                f"Action index {resolved_index} target conflicts with stated intent: {planner._describe_action(action)}."
            )
            continue
        planner._append_unique_action(filtered, seen_signatures, action)

    for action in actions:
        normalized_action = planner._normalize_llm_action(action)
        if planner._signature(normalized_action) in valid_signatures:
            planner._append_unique_action(filtered, seen_signatures, normalized_action)
            continue
        matched = planner._rescue_action(normalized_action, valid, payload)
        if matched:
            planner._append_unique_action(filtered, seen_signatures, matched)
            continue
        issues.append(f"Action {action} is not legal in the current state.")

    if intent_text:
        rescued = planner._rescue_actions_from_intent(intent_text, valid, payload)
        for action in rescued:
            planner._append_unique_action(filtered, seen_signatures, action)
        if rescued and (issues or len(filtered) > len(action_indexes) + len(actions)):
            issues.append(f"Rescued legal intent from text: {planner._describe_actions(rescued)}")
        filtered = planner._sort_actions_by_intent(filtered, intent_text)

    filtered, resource_issues = planner._filter_action_sequence_resources(filtered, payload)
    if resource_issues:
        issues.extend(resource_issues)
        return [], issues
    if not filtered and not issues:
        issues.append("No actions were selected.")
    return filtered, issues
