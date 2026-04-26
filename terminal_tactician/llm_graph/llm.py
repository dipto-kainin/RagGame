from __future__ import annotations

from terminal_tactician.llm_graph.config import Settings

try:  # pragma: no cover - optional runtime dependency
    from langchain_groq import ChatGroq
except ImportError:  # pragma: no cover - handled at runtime
    ChatGroq = None


class GroqLLMFactory:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def available(self) -> bool:
        return bool(ChatGroq and self.settings.groq_api_key)

    def missing_reason(self) -> str:
        if not ChatGroq:
            return "langchain_groq not installed"
        if not self.settings.groq_api_key:
            return "no GROQ_API_KEY"
        return ""

    def _build(self, temperature: float):
        if not ChatGroq:
            raise RuntimeError("langchain_groq is required to run the Groq planner.")
        if not self.settings.groq_api_key:
            raise RuntimeError("GROQ_API_KEY is required to run the agent pipeline.")
        return ChatGroq(
            api_key=self.settings.groq_api_key,
            model_name=self.settings.groq_model,
            temperature=temperature,
        )

    def planner_model(self, temperature: float = 0.3):
        return self._build(temperature)
