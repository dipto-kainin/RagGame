from __future__ import annotations

from datetime import datetime


def append_llm_log_file(planner, text: str) -> None:
    try:
        planner.llm_log_path.parent.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().isoformat(timespec="seconds")
        with planner.llm_log_path.open("a", encoding="utf-8") as handle:
            handle.write(f"[{timestamp}] {text}\\n\\n")
    except OSError:
        return
