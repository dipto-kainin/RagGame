from __future__ import annotations

from collections import Counter

from terminal_tactician.game_engine.state import GameState


class MemoryTracker:
    """Tiny retrieval layer for session-scoped player-pattern memory."""

    def __init__(self) -> None:
        self.player_stats: Counter[str] = Counter()
        self.summaries: list[str] = []

    def note_player_command(self, command: str) -> None:
        lower = command.lower()
        if lower.startswith("attack") and "hero" in lower:
            self.player_stats["face_attacks"] += 1
        if lower.startswith("attack") and "hero" not in lower:
            self.player_stats["trades"] += 1
        if lower.startswith("play"):
            self.player_stats["cards_played"] += 1
        if any(word in lower for word in ("firebolt", "burst", "hex", "grave")):
            self.player_stats["damage_spells"] += 1
        if "shield" in lower or "mine" in lower or "snare" in lower:
            self.player_stats["secrets"] += 1

    def summarize_if_due(self, state: GameState) -> str:
        if state.turn < 3 or state.turn % 3 != 0:
            return ""
        summary = self._make_summary()
        if summary and (not self.summaries or self.summaries[-1] != summary):
            self.summaries.append(summary)
        return summary

    def _make_summary(self) -> str:
        if not self.player_stats:
            return ""
        if self.player_stats["face_attacks"] >= self.player_stats["trades"] + 2:
            return "player pressures hero whenever lanes open"
        if self.player_stats["trades"] >= self.player_stats["face_attacks"] + 2:
            return "player prefers board control over face damage"
        if self.player_stats["damage_spells"] >= 2:
            return "player values burn spells and quick removals"
        if self.player_stats["secrets"] >= 2:
            return "player likes setting traps before passing"
        return "player alternates between tempo plays and cautious trades"

    def retrieve(self, state: GameState, limit: int = 3) -> list[str]:
        if not self.summaries:
            return []
        keywords = self._keywords_for_state(state)
        ranked = sorted(
            self.summaries,
            key=lambda summary: self._score(summary, keywords),
            reverse=True,
        )
        return ranked[:limit]

    def _keywords_for_state(self, state: GameState) -> set[str]:
        result = {state.pending_status.lower()}
        if state.players["player"].hero.hp <= 10:
            result.add("hero")
        if len(state.players["player"].board) > len(state.players["enemy"].board):
            result.add("board")
        if state.players["player"].hand:
            result.add("cards")
        return result

    def _score(self, summary: str, keywords: set[str]) -> int:
        terms = set(summary.split())
        return len(terms & keywords)
