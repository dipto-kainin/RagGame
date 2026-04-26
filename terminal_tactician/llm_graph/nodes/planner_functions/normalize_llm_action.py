from __future__ import annotations


def normalize_llm_action(action: dict[str, object]) -> dict[str, object]:
    normalized = dict(action)
    raw_type = str(normalized.get("type") or normalized.get("action") or "").lower().strip()
    aliases = {
        "play": "play_card",
        "play card": "play_card",
        "play_card": "play_card",
        "cast": "play_card",
        "set": "play_card",
        "attack": "attack",
        "end": "end_turn",
        "end turn": "end_turn",
        "end_turn": "end_turn",
    }
    normalized["type"] = aliases.get(raw_type, raw_type)
    if "card" in normalized and "card_name" not in normalized:
        normalized["card_name"] = normalized["card"]
    if "source_card" in normalized and "source_name" not in normalized:
        normalized["source_name"] = normalized["source_card"]
    return normalized
