from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import Any

try:  # pragma: no cover - optional runtime dependency
    from pydantic import BaseModel, Field
    PYDANTIC_AVAILABLE = True
except ImportError:  # pragma: no cover - optional runtime dependency
    PYDANTIC_AVAILABLE = False

    class BaseModel:  # type: ignore[override]
        pass

    def Field(*, default=None, default_factory=None):  # type: ignore[override]
        if default_factory is not None:
            return default_factory()
        return default
from terminal_tactician.game_engine.memory.tracker import MemoryTracker
from terminal_tactician.game_engine.state import EnemyPlan, GameState, PlannedAction, snapshot_game
from terminal_tactician.llm_graph.config import Settings
from terminal_tactician.llm_graph.knowledge import retrieve_planner_citations, tool_action_catalog
from terminal_tactician.llm_graph.llm import GroqLLMFactory
from terminal_tactician.llm_graph.nodes import (
    choose_move_node,
    choose_strategy_node,
    evaluate_state_node,
    observe_board_node,
    summarize_memory_node,
    validate_move_node,
)
from terminal_tactician.llm_graph.nodes.planner_functions import (
    action_target_conflicts_with_intent,
    append_llm_log_file,
    append_unique_action,
    board_card_names,
    coerce_schema,
    describe_action,
    describe_actions,
    extract_json_blob,
    extract_text,
    fallback_reason,
    filter_action_sequence_resources,
    format_llm_error,
    format_parse_error,
    heuristic_actions,
    intent_mentions_attack_target,
    intent_mentions_target,
    invoke_structured,
    normalize_llm_action,
    record_llm_log,
    rescue_action,
    rescue_actions_from_intent,
    signature,
    sort_actions_by_intent,
    target_matches_request,
    truncate_log,
    validate_candidate_actions,
)
from terminal_tactician.llm_graph.prompts import (
    build_strategy_prompt,
    build_tactical_prompt,
    chat_prompt_available,
    command_syntax,
)

try:
    from langgraph.graph import END, START, StateGraph
except ImportError:  # pragma: no cover - optional runtime dependency
    END = START = None
    StateGraph = None


class StrategyDecision(BaseModel):
    strategy: str = Field(default="stabilize_board")
    reason: str = Field(default="Protect the board first.")


class TacticalDecision(BaseModel):
    strategy: str = Field(default="stabilize_board")
    reason: str = Field(default="Protect the board first.")
    actions: list[dict[str, Any]] = Field(default_factory=list)
    action_indexes: list[int] = Field(default_factory=list)


class EnemyPlanner:
    MAX_LLM_MOVE_ATTEMPTS = 5

    def __init__(self, memory: MemoryTracker, model: str = "openai/gpt-oss-120b", log_path: str | Path | None = None) -> None:
        self.memory = memory
        self.model = model
        self.last_error = ""
        self._llm_debug_logs: list[str] = []
        self.llm_log_path = Path(log_path) if log_path else Path(__file__).resolve().parents[2] / "logs" / "llm_debug.log"
        self.settings = Settings.from_env()
        if not self.settings.groq_model:
            self.settings.groq_model = model
        self.factory = GroqLLMFactory(self.settings)
        self._compiled_graph = self._build_graph()

    def initial_ai_status(self) -> str:
        if self._structured_llm_available():
            return f"AI: Groq ready ({self.settings.groq_model})"
        if not self.factory.available():
            reason = self.factory.missing_reason() or "Groq unavailable"
        elif not PYDANTIC_AVAILABLE:
            reason = "pydantic not installed"
        else:
            reason = "langchain_core not installed"
        return f"AI: Deterministic fallback ({reason})"

    def _structured_llm_available(self) -> bool:
        return self.factory.available() and chat_prompt_available() and PYDANTIC_AVAILABLE

    def plan_turn(self, state: GameState, valid_actions: list[dict[str, Any]]) -> EnemyPlan:
        self._llm_debug_logs = []
        indexed_actions = [
            {
                "index": index,
                **action,
            }
            for index, action in enumerate(valid_actions, start=1)
        ]
        payload = {
            "game_state": snapshot_game(state, viewer="enemy"),
            "valid_actions": valid_actions,
            "indexed_valid_actions": indexed_actions,
            "memory": self.memory.retrieve(state),
            "planner_mode": "Deterministic fallback",
            "planner_detail": self.initial_ai_status(),
            "planner_error": "",
        }
        payload["citations"] = retrieve_planner_citations(payload["game_state"], indexed_actions)
        payload["action_catalog"] = tool_action_catalog(indexed_actions, payload["game_state"])
        payload["command_syntax"] = command_syntax()
        if self._compiled_graph is not None:
            result = self._compiled_graph.invoke(payload)
        else:
            result = self._run_pipeline(payload)
        actions = [
            PlannedAction(
                type=str(item["type"]),
                source=str(item.get("source", "")),
                target=str(item.get("target", "")),
                card_id=str(item.get("card_id", "")),
                reason=str(item.get("reason", "")),
            )
            for item in result.get("actions", [])
        ]
        return EnemyPlan(
            strategy=str(result.get("strategy", "stabilize_board")),
            reason=str(result.get("reason", "Fallback tactical plan.")),
            actions=actions,
            memory_summary=str(result.get("memory_summary", "")),
            ai_status=str(result.get("planner_detail", self.initial_ai_status())),
            llm_attempts=int(result.get("llm_attempts", 0)),
            llm_max_attempts=int(result.get("llm_max_attempts", self.MAX_LLM_MOVE_ATTEMPTS)),
            llm_logs=list(self._llm_debug_logs),
        )

    def _build_graph(self):
        if StateGraph is None:
            return None
        graph = StateGraph(dict)
        graph.add_node("observe_board", observe_board_node)
        graph.add_node("evaluate_state", evaluate_state_node)
        graph.add_node("choose_strategy_subgraph", partial(choose_strategy_node, self, StrategyDecision))
        graph.add_node("choose_move_subgraph", partial(choose_move_node, self, TacticalDecision))
        graph.add_node("validate_move", partial(validate_move_node, self))
        graph.add_node("summarize_memory", summarize_memory_node)
        graph.add_edge(START, "observe_board")
        graph.add_edge("observe_board", "evaluate_state")
        graph.add_edge("evaluate_state", "choose_strategy_subgraph")
        graph.add_edge("choose_strategy_subgraph", "choose_move_subgraph")
        graph.add_edge("choose_move_subgraph", "validate_move")
        graph.add_edge("validate_move", "summarize_memory")
        graph.add_edge("summarize_memory", END)
        return graph.compile()

    def _run_pipeline(self, payload: dict[str, Any]) -> dict[str, Any]:
        for step in (
            observe_board_node,
            evaluate_state_node,
            partial(choose_strategy_node, self, StrategyDecision),
            partial(choose_move_node, self, TacticalDecision),
            partial(validate_move_node, self),
            summarize_memory_node,
        ):
            payload = step(payload)
        return payload

    def _observe_board(self, payload: dict[str, Any]) -> dict[str, Any]:
        return observe_board_node(payload)

    def _evaluate_state(self, payload: dict[str, Any]) -> dict[str, Any]:
        return evaluate_state_node(payload)

    def _choose_strategy(self, payload: dict[str, Any]) -> dict[str, Any]:
        return choose_strategy_node(self, StrategyDecision, payload)

    def _choose_move(self, payload: dict[str, Any]) -> dict[str, Any]:
        return choose_move_node(self, TacticalDecision, payload)

    def _validate_move(self, payload: dict[str, Any]) -> dict[str, Any]:
        return validate_move_node(self, payload)

    def _validate_candidate_actions(
        self,
        payload: dict[str, Any],
        action_indexes: list[Any],
        actions: list[dict[str, Any]],
        intent_text: str = "",
    ) -> tuple[list[dict[str, Any]], list[str]]:
        return validate_candidate_actions(self, payload, action_indexes, actions, intent_text)

    def _append_unique_action(
        self,
        filtered: list[dict[str, Any]],
        seen_signatures: set[tuple[str, str, str, str]],
        action: dict[str, Any],
    ) -> None:
        append_unique_action(self, filtered, seen_signatures, action)

    def _normalize_llm_action(self, action: dict[str, Any]) -> dict[str, Any]:
        return normalize_llm_action(action)

    def _rescue_actions_from_intent(
        self,
        intent_text: str,
        valid_actions: list[dict[str, Any]],
        payload: dict[str, Any],
    ) -> list[dict[str, Any]]:
        return rescue_actions_from_intent(self, intent_text, valid_actions, payload)

    def _board_card_names(self, payload: dict[str, Any]) -> dict[str, str]:
        return board_card_names(payload)

    def _intent_mentions_target(self, lowered_intent: str, target: str) -> bool:
        return intent_mentions_target(lowered_intent, target)

    def _intent_mentions_attack_target(self, lowered_intent: str, target: str, board_names: dict[str, str] | None = None) -> bool:
        return intent_mentions_attack_target(lowered_intent, target, board_names)

    def _action_target_conflicts_with_intent(self, action: dict[str, Any], intent_text: str) -> bool:
        return action_target_conflicts_with_intent(action, intent_text)

    def _sort_actions_by_intent(self, actions: list[dict[str, Any]], intent_text: str) -> list[dict[str, Any]]:
        return sort_actions_by_intent(actions, intent_text)

    def _filter_action_sequence_resources(
        self,
        actions: list[dict[str, Any]],
        payload: dict[str, Any],
    ) -> tuple[list[dict[str, Any]], list[str]]:
        return filter_action_sequence_resources(self, actions, payload)

    def _summarize_memory(self, payload: dict[str, Any]) -> dict[str, Any]:
        return summarize_memory_node(payload)

    def _invoke_structured(self, llm, schema: type[BaseModel], prompt, user_payload: dict[str, Any], label: str = "llm"):
        return invoke_structured(self, llm, schema, prompt, user_payload, label)

    def _record_llm_log(self, text: str) -> None:
        record_llm_log(self, text)

    def _append_llm_log_file(self, text: str) -> None:
        append_llm_log_file(self, text)

    def _truncate_log(self, text: str, limit: int) -> str:
        return truncate_log(text, limit)

    def _describe_actions(self, actions: list[dict[str, Any]]) -> str:
        return describe_actions(self, actions)

    def _describe_action(self, action: dict[str, Any]) -> str:
        return describe_action(action)

    def _coerce_schema(self, schema: type[BaseModel], payload: dict[str, Any]):
        return coerce_schema(schema, TacticalDecision, payload)

    def _extract_text(self, response: Any) -> str:
        return extract_text(response)

    def _extract_json_blob(self, text: str) -> str:
        return extract_json_blob(text)

    def _format_parse_error(self, exc: Exception) -> str:
        return format_parse_error(exc)

    def _heuristic_actions(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        return heuristic_actions(payload)

    def _fallback_reason(self, actions: list[dict[str, Any]]) -> str:
        return fallback_reason(actions)

    def _signature(self, action: dict[str, Any]) -> tuple[str, str, str, str]:
        return signature(action)

    def _rescue_action(
        self,
        action: dict[str, Any],
        valid_actions: list[dict[str, Any]],
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        return rescue_action(self, action, valid_actions, payload)

    def _target_matches_request(self, legal_target: Any, requested_target: str) -> bool:
        return target_matches_request(legal_target, requested_target)

    def _format_llm_error(self, exc: Exception) -> str:
        return format_llm_error(exc)
