from __future__ import annotations

from typing import Any


def coerce_schema(schema, tactical_schema, payload: dict[str, Any]):
    normalized = dict(payload)
    if schema is tactical_schema:
        normalized["action_indexes"] = [int(value) for value in normalized.get("action_indexes", [])]
        normalized["actions"] = list(normalized.get("actions", []))
    if hasattr(schema, "model_validate"):
        return schema.model_validate(normalized)
    if hasattr(schema, "parse_obj"):
        return schema.parse_obj(normalized)
    return schema(**normalized)
