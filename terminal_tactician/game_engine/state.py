from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Side = Literal["player", "enemy"]
CardKind = Literal["unit", "spell", "support"]
ActionType = Literal["play_card", "attack", "end_turn"]


@dataclass(slots=True)
class CardEffect:
    type: str
    amount: int = 0
    target: str = "none"
    duration: str = "instant"
    threshold: int = 0


@dataclass(slots=True)
class CardDefinition:
    key: str
    name: str
    kind: CardKind
    cost: int
    attack: int = 0
    health: int = 0
    text: str = ""
    tags: tuple[str, ...] = ()
    secret: bool = False
    effects: tuple[CardEffect, ...] = ()


@dataclass(slots=True)
class CardInstance:
    instance_id: str
    definition_key: str
    owner: Side
    name: str
    kind: CardKind
    cost: int
    attack: int
    health: int
    max_health: int
    text: str
    tags: set[str] = field(default_factory=set)
    secret: bool = False
    effects: list[CardEffect] = field(default_factory=list)
    ready: bool = False
    exhausted: bool = False
    hidden_from_enemy: bool = False
    temporary_attack: int = 0
    summoned_this_turn: bool = True

    @property
    def current_attack(self) -> int:
        return max(0, self.attack + self.temporary_attack)

    @property
    def is_unit(self) -> bool:
        return self.kind == "unit"

    @property
    def is_support(self) -> bool:
        return self.kind == "support"

    @property
    def has_taunt(self) -> bool:
        return "taunt" in self.tags

    @property
    def spellpower(self) -> int:
        return 1 if "spellpower" in self.tags else 0


@dataclass(slots=True)
class Hero:
    name: str
    hero_class: str
    hp: int = 25
    max_hp: int = 25


@dataclass(slots=True)
class PlayerState:
    side: Side
    hero: Hero
    deck: list[CardInstance] = field(default_factory=list)
    hand: list[CardInstance] = field(default_factory=list)
    board: list[CardInstance] = field(default_factory=list)
    graveyard: list[CardInstance] = field(default_factory=list)
    mana: int = 0
    max_mana: int = 0
    fatigue: int = 0


@dataclass(slots=True)
class LogEntry:
    side: Literal["player", "enemy", "system", "spell"]
    text: str


@dataclass(slots=True)
class GameState:
    players: dict[Side, PlayerState]
    active_side: Side = "player"
    turn: int = 1
    winner: Side | None = None
    event_log: list[LogEntry] = field(default_factory=list)
    recent_turns: list[str] = field(default_factory=list)
    enemy_reasoning: str = ""
    ai_status: str = "AI: Deterministic fallback"
    ai_attempts: int = 0
    ai_max_attempts: int = 0
    pending_status: str = "Your move."

    def current(self) -> PlayerState:
        return self.players[self.active_side]

    def opponent(self) -> PlayerState:
        return self.players["enemy" if self.active_side == "player" else "player"]


def snapshot_card(card: CardInstance) -> dict[str, Any]:
    return {
        "id": card.instance_id,
        "name": card.name,
        "kind": card.kind,
        "cost": card.cost,
        "attack": card.current_attack,
        "health": card.health,
        "ready": card.ready and not card.exhausted and card.is_unit,
        "tags": sorted(card.tags),
        "secret": card.secret,
        "hidden_from_enemy": card.hidden_from_enemy,
        "text": card.text,
    }


def snapshot_player(player: PlayerState, viewer: Side) -> dict[str, Any]:
    board: list[dict[str, Any]] = []
    for card in player.board:
        board.append(snapshot_card(card))
    return {
        "hero_name": player.hero.name,
        "hero_class": player.hero.hero_class,
        "hp": player.hero.hp,
        "max_hp": player.hero.max_hp,
        "mana": player.mana,
        "max_mana": player.max_mana,
        "deck_size": len(player.deck),
        "fatigue": player.fatigue,
        "hand_size": len(player.hand),
        "hand": [snapshot_card(card) for card in player.hand] if viewer == player.side else [],
        "board": board,
    }


def snapshot_game(state: GameState, viewer: Side = "player") -> dict[str, Any]:
    return {
        "turn": state.turn,
        "active_side": state.active_side,
        "player": snapshot_player(state.players["player"], viewer),
        "enemy": snapshot_player(state.players["enemy"], viewer),
        "recent_turns": list(state.recent_turns[-5:]),
        "enemy_reasoning": state.enemy_reasoning,
        "pending_status": state.pending_status,
    }


@dataclass(slots=True)
class PlannedAction:
    type: ActionType
    source: str = ""
    target: str = ""
    card_id: str = ""
    reason: str = ""


@dataclass(slots=True)
class EnemyPlan:
    strategy: str
    reason: str
    actions: list[PlannedAction]
    memory_summary: str = ""
    ai_status: str = "AI: Deterministic fallback"
    llm_attempts: int = 0
    llm_max_attempts: int = 0
    llm_logs: list[str] = field(default_factory=list)
