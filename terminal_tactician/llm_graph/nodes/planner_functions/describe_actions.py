from __future__ import annotations

from typing import Any


def describe_actions(planner, actions: list[dict[str, Any]]) -> str:
    return " | ".join(planner._describe_action(action) for action in actions) or "none"
