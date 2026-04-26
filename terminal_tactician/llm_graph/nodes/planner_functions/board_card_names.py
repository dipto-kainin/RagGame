from __future__ import annotations

from typing import Any


def board_card_names(payload: dict[str, Any]) -> dict[str, str]:
    game = payload.get("game_state", {})
    names: dict[str, str] = {}
    for side in ("enemy", "player"):
        for card in game.get(side, {}).get("board", []):
            names[str(card.get("id", ""))] = str(card.get("name", ""))
    return names
