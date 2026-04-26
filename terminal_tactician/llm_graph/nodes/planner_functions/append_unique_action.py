from __future__ import annotations


def append_unique_action(
    planner,
    filtered: list[dict[str, object]],
    seen_signatures: set[tuple[str, str, str, str]],
    action: dict[str, object],
) -> None:
    signature = planner._signature(action)
    if signature in seen_signatures:
        return
    seen_signatures.add(signature)
    filtered.append(action)
