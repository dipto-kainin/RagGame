from __future__ import annotations

from typing import Any


def target_matches_request(legal_target: Any, requested_target: str) -> bool:
    if not requested_target:
        return True
    legal = str(legal_target)
    requested = requested_target.lower().strip()
    aliases = {
        "player": "player:hero",
        "player hero": "player:hero",
        "opponent": "player:hero",
        "opponent hero": "player:hero",
        "human": "player:hero",
        "human hero": "player:hero",
        "face": "player:hero",
        "enemy": "enemy:hero",
        "enemy hero": "enemy:hero",
        "voss": "enemy:hero",
        "self": "enemy:hero",
    }
    return legal == aliases.get(requested, requested_target)
