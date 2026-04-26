from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from terminal_tactician.game_engine.cards.loader import CardLibrary


@dataclass(frozen=True, slots=True)
class Citation:
    ref: str
    text: str

    def render(self) -> str:
        return f"[{self.ref}] {self.text}"


RULE_CITATIONS: tuple[Citation, ...] = (
    Citation("rules.hp", "HP means health. A unit dies at 0 HP. An origin loses the duel at 0 HP."),
    Citation("rules.mana", "Mana is spent to play cards during the turn. Unspent mana does not carry over."),
    Citation("rules.attack", "Only ready allied units can attack during their controller's turn."),
    Citation("rules.taunt", "If a taunt unit is on board, attacks must hit a taunt unit before the origin."),
    Citation("rules.origin", "The origin is the hero or nexus target represented by player:hero or enemy:hero."),
    Citation("rules.tempo", "Cheap units like Iron Wolf are strong tempo plays when mana is available."),
    Citation("rules.spells", "Damage lowers HP and healing restores HP of both the units and the origin up to max HP."),
    Citation("rules.turn_start", "Effects that say at turn start trigger on future turn starts, not immediately when played."),
    Citation("rules.combo_value", "When two legal lines spend the same mana and make equal board stats, prefer the line that also deals damage or removes a threat."),
    Citation("rules.secret_value", "Secret supports stay on the board until triggered. Mirror Shield protects against a future spell even if the opponent has no spell visible right now."),
    Citation("rules.target_value", "Do not spend mana on a targeted spell unless it has a meaningful target or creates immediate damage, healing, removal, or board advantage."),
)


@lru_cache(maxsize=1)
def _library() -> CardLibrary:
    return CardLibrary()


def tool_rule_lookup() -> list[str]:
    return [citation.render() for citation in RULE_CITATIONS]


def tool_card_lookup(card_names: set[str]) -> list[str]:
    library = _library()
    by_name = {definition.name.lower(): definition for definition in library.card_defs.values()}
    citations: list[str] = []
    for name in sorted(card_names):
        definition = by_name.get(name.lower())
        if not definition:
            continue
        stats = f"cost {definition.cost}"
        if definition.kind == "unit":
            stats += f", atk {definition.attack}, hp {definition.health}"
        citations.append(
            Citation(
                ref=f"card.{definition.key}",
                text=f"{definition.name} is a {definition.kind} with {stats}. {definition.text}",
            ).render()
        )
    return citations


def tool_action_catalog(indexed_valid_actions: list[dict[str, Any]], game_state: dict[str, Any]) -> list[str]:
    enemy_hand = {card["id"]: card for card in game_state["enemy"]["hand"]}
    board_cards = {
        card["id"]: card
        for side in ("enemy", "player")
        for card in game_state[side]["board"]
    }
    catalog: list[str] = []
    for action in indexed_valid_actions[:18]:
        if action["type"] == "play_card":
            card = enemy_hand.get(action.get("card_id", ""), {})
            line = (
                f"{action['index']}. play {card.get('name', action.get('card_name', 'card'))} "
                f"(kind {card.get('kind', action.get('card_kind', '?'))}, cost {card.get('cost', '?')}"
            )
            if card.get("kind") == "unit":
                line += f", atk {card.get('attack', '?')}, hp {card.get('health', '?')}"
            line += ")"
            if card.get("text"):
                line += f": {card['text']}"
            if card.get("secret"):
                line += " This secret persists until it triggers."
            if action.get("target"):
                line += f" -> {action['target']}"
            catalog.append(line)
            continue
        if action["type"] == "attack":
            attacker = board_cards.get(action.get("source", ""), {})
            target = board_cards.get(action.get("target", ""), {})
            target_label = target.get("name", action.get("target", ""))
            catalog.append(
                f"{action['index']}. attack {attacker.get('name', action.get('source', 'unit'))} -> {target_label or action.get('target', '')}"
            )
            continue
        catalog.append(f"{action['index']}. end_turn")
    catalog.extend(_combo_catalog(indexed_valid_actions, game_state))
    return catalog


def _combo_catalog(indexed_valid_actions: list[dict[str, Any]], game_state: dict[str, Any]) -> list[str]:
    enemy_mana = int(game_state["enemy"]["mana"])
    enemy_hand = {card["id"]: card for card in game_state["enemy"]["hand"]}
    play_actions = [action for action in indexed_valid_actions if action["type"] == "play_card"]
    units = [
        action
        for action in play_actions
        if enemy_hand.get(action.get("card_id", ""), {}).get("kind") == "unit"
    ]
    damage_spells = [
        action
        for action in play_actions
        if enemy_hand.get(action.get("card_id", ""), {}).get("kind") == "spell" and action.get("target") == "player:hero"
    ]
    combos: list[str] = []
    for unit_action in units:
        unit_card = enemy_hand.get(unit_action.get("card_id", ""), {})
        for spell_action in damage_spells:
            spell_card = enemy_hand.get(spell_action.get("card_id", ""), {})
            if unit_action.get("card_id") == spell_action.get("card_id"):
                continue
            total_cost = int(unit_card.get("cost", 0)) + int(spell_card.get("cost", 0))
            if total_cost > enemy_mana:
                continue
            combos.append(
                "Combo option: "
                f"play {unit_card.get('name', unit_action.get('card_name', 'unit'))} "
                f"+ cast {spell_card.get('name', spell_action.get('card_name', 'spell'))} -> player:hero "
                f"uses {total_cost}/{enemy_mana} mana, creates "
                f"{unit_card.get('attack', '?')}/{unit_card.get('health', '?')} board stats, and deals face damage."
            )
            if len(combos) >= 3:
                return combos
    return combos


def retrieve_planner_citations(game_state: dict[str, Any], indexed_valid_actions: list[dict[str, Any]], limit: int = 10) -> list[str]:
    selected: list[str] = []
    selected.extend(tool_rule_lookup()[:3])

    if game_state["enemy"]["hp"] <= 12 or game_state["player"]["hp"] <= 12:
        selected.append(RULE_CITATIONS[0].render())
    if any(action.get("target") == "player:hero" for action in indexed_valid_actions if action["type"] == "attack"):
        selected.append(RULE_CITATIONS[4].render())
    if any("taunt" in card.get("tags", []) for card in game_state["player"]["board"]):
        selected.append(RULE_CITATIONS[3].render())
    if any(action["type"] == "play_card" for action in indexed_valid_actions):
        selected.append(RULE_CITATIONS[1].render())
        selected.append(RULE_CITATIONS[5].render())
        selected.append(RULE_CITATIONS[8].render())
        selected.append(RULE_CITATIONS[9].render())
        selected.append(RULE_CITATIONS[10].render())

    mentioned_names = {card["name"] for card in game_state["enemy"]["hand"]}
    mentioned_names.update(card["name"] for card in game_state["player"]["board"])
    mentioned_names.update(card["name"] for card in game_state["enemy"]["board"])
    selected.extend(tool_card_lookup(mentioned_names))

    deduped: list[str] = []
    seen: set[str] = set()
    for item in selected:
        if item in seen:
            continue
        seen.add(item)
        deduped.append(item)
        if len(deduped) >= limit:
            break
    return deduped
