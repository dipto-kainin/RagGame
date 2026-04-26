from __future__ import annotations

from typing import Any


def board_summary(game: dict[str, Any]) -> str:
    return (
        f"Turn {game['turn']}. Voss/enemy HP {game['enemy']['hp']}/{game['enemy']['max_hp']} "
        f"mana {game['enemy']['mana']}/{game['enemy']['max_mana']}. "
        f"Human/player HP {game['player']['hp']}/{game['player']['max_hp']} "
        f"mana {game['player']['mana']}/{game['player']['max_mana']}. "
        f"Voss/enemy board {len(game['enemy']['board'])}, human/player board {len(game['player']['board'])}."
    )


def match_context(game: dict[str, Any]) -> list[str]:
    return [
        _player_context("Voss/enemy (you)", game["enemy"]),
        _player_context("human/player (opponent)", game["player"]),
        f"Recent turns: {' | '.join(game.get('recent_turns', [])[-5:]) or 'none'}",
    ]


def command_syntax() -> list[str]:
    return [
        "Use named action objects in the JSON response, not free-form commands.",
        "Example actions: [{\"action\":\"play\",\"card\":\"Iron Wolf\"},{\"action\":\"attack\",\"source_card\":\"Iron Wolf\",\"target\":\"player:hero\"}].",
        "Do not pack numeric indexes together. Prefer named actions over action_indexes.",
        "play_card actions are equivalent to: p <hand#> [target], for example p 1, p 1 e1, p 1 enemy, p 1 self.",
        "attack actions are equivalent to: a <unit#> <target>, for example a 1 e1 or a 1 enemy.",
        "AI target semantics: Voss is enemy. The human opponent is player. Damage the opponent with player:hero; target enemy:hero only for Voss himself.",
        "Only indexed_valid_actions are executable. If a desired move is not indexed, it is currently impossible.",
    ]


def _player_context(label: str, player: dict[str, Any]) -> str:
    board = "; ".join(_card_context(card) for card in player["board"]) or "empty board"
    hand = "; ".join(_card_context(card) for card in player.get("hand", [])) or "unavailable/empty hand"
    return (
        f"{label}: {player['hero_name']} {player['hero_class']} HP {player['hp']}/{player['max_hp']} "
        f"mana {player['mana']}/{player['max_mana']}; board: {board}; hand: {hand}"
    )


def _card_context(card: dict[str, Any]) -> str:
    name = card.get("name", "Unknown")
    kind = card.get("kind", "card")
    cost = card.get("cost", "?")
    text = card.get("text", "")
    tags = ",".join(card.get("tags", [])) or "none"
    if kind == "unit":
        ready = "ready" if card.get("ready") else "not ready"
        return (
            f"{name} [{card.get('id', '?')}] {kind} cost {cost}, "
            f"ATK {card.get('attack', '?')}, HP {card.get('health', '?')}, {ready}, tags {tags}, text: {text}"
        )
    return f"{name} [{card.get('id', '?')}] {kind} cost {cost}, tags {tags}, text: {text}"
