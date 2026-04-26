from __future__ import annotations

from typing import Any


def signature(action: dict[str, Any]) -> tuple[str, str, str, str]:
    return (
        str(action.get("type", "")),
        str(action.get("card_id", "")),
        str(action.get("source", "")),
        str(action.get("target", "")),
    )
