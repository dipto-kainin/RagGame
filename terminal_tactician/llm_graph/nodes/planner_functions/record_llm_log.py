from __future__ import annotations


def record_llm_log(planner, text: str) -> None:
    planner._llm_debug_logs.append(planner._truncate_log(text, 320))
    planner._append_llm_log_file(text)
