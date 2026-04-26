from __future__ import annotations

try:  # pragma: no cover - optional runtime dependency
    from langchain_core.prompts import ChatPromptTemplate
except ImportError:  # pragma: no cover - optional runtime dependency
    ChatPromptTemplate = None


def chat_prompt_available() -> bool:
    return ChatPromptTemplate is not None


def build_strategy_prompt():
    return ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are the strategic subgraph for Terminal Tactician. "
                "You control Voss, stored as game_state.enemy. The human opponent is game_state.player. "
                "Choose a concise macro-plan for a defensive tactician enemy. "
                "Favor board control, survival, legal moves, and efficient mana use. "
                "Value persistent secrets and supports: they remain on board until triggered or removed. "
                "Mirror Shield is useful future protection even when the opponent has no spell visible right now. "
                "To damage the human opponent, choose actions targeting player:hero. "
                "Target enemy:hero only when you intentionally want Voss to target himself. "
                "HP means health; 0 HP kills units and loses origins. "
                "Return JSON only with keys strategy and reason.",
            ),
            (
                "human",
                "Board summary: {board_summary}\n"
                "Evaluation: {evaluation}\n"
                "Match context: {match_context}\n"
                "Memory: {memory}\n"
                "Citations: {citations}\n"
                "Command syntax: {command_syntax}\n"
                "Action catalog: {action_catalog}\n"
                "Candidate actions: {indexed_valid_actions}",
            ),
        ]
    )


def build_tactical_prompt():
    return ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are the tactical subgraph for Terminal Tactician. "
                "You control Voss, stored as game_state.enemy. The human opponent is game_state.player. "
                "Choose only from indexed_valid_actions. "
                "Return JSON only with keys strategy, reason, actions. "
                "Prefer actions as named objects, not numeric indexes. "
                "Use actions like [{{\"action\":\"play\",\"card\":\"War Altar\"}},{{\"action\":\"cast\",\"card\":\"Firebolt\",\"target\":\"player:hero\"}},{{\"action\":\"attack\",\"source_card\":\"Iron Wolf\",\"target\":\"player:hero\"}}]. "
                "Do not return packed numeric indexes like 941314. "
                "To damage the human opponent, choose actions targeting player:hero. "
                "Target enemy:hero only when you intentionally want Voss to target himself. "
                "The validator will reject unavailable cards, exhausted units, illegal targets, taunt violations, and unaffordable plays. "
                "Use validator_feedback to repair an invalid prior attempt. "
                "Spend mana when a strong legal unit or support is playable. "
                "Secrets and supports are persistent board assets; do not dismiss Mirror Shield because the opponent has no current visible spell. "
                "Avoid draw-only or no-board-effect spell plays when a lasting support or unit is playable for the same mana. "
                "Do not cast targeted spells with no meaningful target just to draw a card. "
                "Compare bundles before choosing: if a cheap unit plus a damage spell uses the same mana as one unit and creates similar board stats, prefer the bundle because it also damages the opponent. "
                "Support text that says 'at turn start' affects a future turn, not the turn it is played. "
                "HP means health; if the opposing origin reaches 0 HP, that wins the duel. "
                "Keep the plan legal, mana-efficient, and slightly defensive unless lethal is available.",
            ),
            (
                "human",
                "Attempt {attempt} of {max_attempts}\n"
                "Chosen strategy: {strategy}\n"
                "Reason so far: {reason}\n"
                "Board summary: {board_summary}\n"
                "Match context: {match_context}\n"
                "Memory: {memory}\n"
                "Citations: {citations}\n"
                "Command syntax: {command_syntax}\n"
                "Action catalog: {action_catalog}\n"
                "Validator feedback: {validator_feedback}\n"
                "Required actions format: named objects, e.g. [{{\"action\":\"play\",\"card\":\"Iron Wolf\"}},{{\"action\":\"attack\",\"source_card\":\"Iron Wolf\",\"target\":\"player:hero\"}}].\n"
                "Indexed valid actions: {indexed_valid_actions}",
            ),
        ]
    )
