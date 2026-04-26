from __future__ import annotations

from typing import Any

from terminal_tactician.llm_graph.prompts import (
    board_summary,
    build_strategy_prompt,
    build_tactical_prompt,
    match_context,
)


def observe_board_node(payload: dict[str, Any]) -> dict[str, Any]:
    payload["board_summary"] = board_summary(payload["game_state"])
    payload["match_context"] = match_context(payload["game_state"])
    return payload


def evaluate_state_node(payload: dict[str, Any]) -> dict[str, Any]:
    game = payload["game_state"]
    enemy_board = game["enemy"]["board"]
    player_board = game["player"]["board"]
    board_delta = sum(card["attack"] + card["health"] for card in enemy_board) - sum(
        card["attack"] + card["health"] for card in player_board
    )
    hp_delta = game["enemy"]["hp"] - game["player"]["hp"]
    payload["evaluation"] = {
        "board_delta": board_delta,
        "hp_delta": hp_delta,
        "lethal_threat": game["player"]["hp"] <= max(sum(card["attack"] for card in enemy_board), 0),
    }
    return payload


def choose_strategy_node(planner, strategy_schema, payload: dict[str, Any]) -> dict[str, Any]:
    if not planner._structured_llm_available():
        payload["strategy"] = "stabilize_board"
        payload["reason"] = "Groq structured output is unavailable, using deterministic strategy."
        payload["planner_mode"] = "Deterministic fallback"
        payload["planner_detail"] = planner.initial_ai_status()
        return payload

    strategy_input = {
        "board_summary": payload["board_summary"],
        "evaluation": payload["evaluation"],
        "match_context": payload["match_context"],
        "memory": payload["memory"],
        "citations": payload["citations"],
        "action_catalog": payload["action_catalog"],
        "command_syntax": payload["command_syntax"],
        "indexed_valid_actions": payload["indexed_valid_actions"][:12],
    }
    reply = planner._invoke_structured(
        llm=planner.factory.planner_model(temperature=0.2),
        schema=strategy_schema,
        prompt=build_strategy_prompt(),
        user_payload=strategy_input,
        label="strategy",
    )
    if reply:
        payload["planner_detail"] = f"AI: Groq ({planner.settings.groq_model})"
    else:
        detail = planner.last_error or "Groq unavailable"
        payload["planner_error"] = detail
        payload["planner_detail"] = f"AI: Deterministic fallback ({detail})"
    payload["strategy"] = reply.strategy if reply else "stabilize_board"
    payload["reason"] = reply.reason if reply else "Protect the board first."
    return payload


def choose_move_node(planner, tactical_schema, payload: dict[str, Any]) -> dict[str, Any]:
    if not planner._structured_llm_available():
        payload["actions"] = planner._heuristic_actions(payload)
        payload["planner_mode"] = "Deterministic fallback"
        payload["planner_detail"] = planner.initial_ai_status()
        return payload

    feedback: list[str] = []
    last_reply = None
    prompt = build_tactical_prompt()
    payload["llm_attempts"] = 0
    payload["llm_max_attempts"] = planner.MAX_LLM_MOVE_ATTEMPTS
    for attempt in range(1, planner.MAX_LLM_MOVE_ATTEMPTS + 1):
        payload["llm_attempts"] = attempt
        reply = planner._invoke_structured(
            llm=planner.factory.planner_model(temperature=0.1),
            schema=tactical_schema,
            prompt=prompt,
            user_payload={
                "strategy": payload["strategy"],
                "reason": payload["reason"],
                "board_summary": payload["board_summary"],
                "match_context": payload["match_context"],
                "indexed_valid_actions": payload["indexed_valid_actions"][:18],
                "memory": payload["memory"],
                "citations": payload["citations"],
                "command_syntax": payload["command_syntax"],
                "action_catalog": payload["action_catalog"],
                "validator_feedback": feedback or ["No previous invalid move."],
                "attempt": attempt,
                "max_attempts": planner.MAX_LLM_MOVE_ATTEMPTS,
            },
            label=f"tactical attempt {attempt}/{planner.MAX_LLM_MOVE_ATTEMPTS}",
        )
        if not reply:
            feedback.append(planner.last_error or "Groq returned no structured tactical decision.")
            continue
        last_reply = reply
        filtered, issues = planner._validate_candidate_actions(
            payload,
            action_indexes=list(reply.action_indexes),
            actions=list(getattr(reply, "actions", [])),
            intent_text=f"{reply.strategy} {reply.reason}".strip(),
        )
        if filtered:
            payload["planner_mode"] = "Groq"
            payload["planner_detail"] = f"AI: Groq ({planner.settings.groq_model})"
            payload["strategy"] = reply.strategy
            payload["reason"] = reply.reason
            payload["actions"] = filtered
            payload["action_indexes"] = list(reply.action_indexes)
            payload["raw_llm_actions"] = list(getattr(reply, "actions", []))
            payload["validator_feedback"] = feedback
            planner._record_llm_log(
                f"LLM tactical attempt {attempt} accepted: {planner._describe_actions(filtered)}"
            )
            return payload
        feedback.extend(issues)
        planner._record_llm_log(f"LLM tactical attempt {attempt} rejected: {'; '.join(issues)}")

    payload["planner_mode"] = "Deterministic fallback"
    detail = planner.last_error or "invalid or empty Groq actions"
    payload["planner_error"] = detail
    payload["planner_detail"] = f"AI: Deterministic fallback ({detail})"
    if last_reply:
        payload["strategy"] = last_reply.strategy
        payload["reason"] = last_reply.reason
        payload["action_indexes"] = list(last_reply.action_indexes)
        payload["raw_llm_actions"] = list(getattr(last_reply, "actions", []))
    else:
        payload["action_indexes"] = []
    payload["actions"] = []
    payload["validator_feedback"] = feedback
    return payload


def validate_move_node(planner, payload: dict[str, Any]) -> dict[str, Any]:
    filtered, issues = planner._validate_candidate_actions(
        payload,
        action_indexes=payload.get("action_indexes", []),
        actions=payload.get("actions", []),
        intent_text=f"{payload.get('strategy', '')} {payload.get('reason', '')}".strip(),
    )
    if not filtered:
        filtered = planner._heuristic_actions(payload)
        payload["planner_mode"] = "Deterministic fallback"
        detail = payload.get("planner_error") or "; ".join(issues[:2]) or "invalid or empty Groq actions"
        payload["planner_detail"] = f"AI: Deterministic fallback ({detail})"
        payload["strategy"] = "stabilize_board"
        payload["reason"] = planner._fallback_reason(filtered)
    payload["actions"] = filtered
    return payload


def summarize_memory_node(payload: dict[str, Any]) -> dict[str, Any]:
    payload["memory_summary"] = payload["memory"][0] if payload["memory"] else ""
    return payload
