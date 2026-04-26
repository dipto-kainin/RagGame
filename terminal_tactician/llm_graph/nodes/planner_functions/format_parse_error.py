from __future__ import annotations


def format_parse_error(exc: Exception) -> str:
    message = str(exc).strip()
    if "json" in message.lower():
        return f"Groq JSON parse failed: {message[:80]}"
    return f"Groq response parse failed: {message[:80]}"
