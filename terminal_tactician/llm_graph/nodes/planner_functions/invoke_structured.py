from __future__ import annotations

import json
from typing import Any


def invoke_structured(planner, llm, schema, prompt, user_payload: dict[str, Any], label: str = "llm"):
    planner.last_error = ""
    encoded_payload = {
        key: value if isinstance(value, str) else json.dumps(value)
        for key, value in user_payload.items()
    }
    try:
        json_llm = llm.bind(response_format={"type": "json_object"})
        chain = prompt | json_llm
        response = chain.invoke(encoded_payload)
    except Exception as exc:  # pragma: no cover - network/runtime dependent
        planner.last_error = planner._format_llm_error(exc)
        planner._record_llm_log(f"LLM {label} error: {planner.last_error}")
        return None
    try:
        raw_text = planner._extract_text(response)
        planner._record_llm_log(f"LLM {label} response: {raw_text}")
        parsed = json.loads(planner._extract_json_blob(raw_text))
        return planner._coerce_schema(schema, parsed)
    except Exception as exc:
        planner.last_error = planner._format_parse_error(exc)
        planner._record_llm_log(f"LLM {label} parse error: {planner.last_error}")
        return None
