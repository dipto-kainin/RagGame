from __future__ import annotations


def format_llm_error(exc: Exception) -> str:
    message = str(exc).strip()
    lower = message.lower()
    if "api key" in lower or "authentication" in lower or "unauthorized" in lower:
        return "Groq auth failed"
    if "tool choice" in lower:
        return "Groq tool-calling failed"
    if "must contain the word json" in lower:
        return "Groq JSON mode rejected the prompt"
    if "parsing failed" in lower or "generated output" in lower:
        return "Groq schema parse failed"
    if "403" in lower:
        return f"Groq 403: {message[:80]}"
    if "404" in lower:
        return f"Groq model unavailable: {message[:80]}"
    if "429" in lower:
        return "Groq rate limited"
    if message:
        return f"Groq error: {message[:80]}"
    return "Groq unavailable"
