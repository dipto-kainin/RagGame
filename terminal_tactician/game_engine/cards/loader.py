from __future__ import annotations

import random
from pathlib import Path

import yaml

from terminal_tactician.game_engine.state import CardDefinition, CardEffect, CardInstance, Hero, Side


class CardLibrary:
    def __init__(self, path: Path | None = None) -> None:
        default_path = Path(__file__).with_name("deck.yaml")
        raw = yaml.safe_load((path or default_path).read_text(encoding="utf-8"))
        self.heroes = raw["heroes"]
        self.card_defs = {
            key: self._parse_definition(key, value) for key, value in raw["cards"].items()
        }
        self.decks = raw["decks"]

    def _parse_definition(self, key: str, raw: dict[str, object]) -> CardDefinition:
        effects = tuple(
            CardEffect(
                type=str(effect["type"]),
                amount=int(effect.get("amount", 0)),
                target=str(effect.get("target", "none")),
                duration=str(effect.get("duration", "instant")),
                threshold=int(effect.get("threshold", 0)),
            )
            for effect in raw.get("effects", [])
        )
        return CardDefinition(
            key=key,
            name=str(raw["name"]),
            kind=str(raw["kind"]),
            cost=int(raw["cost"]),
            attack=int(raw.get("attack", 0)),
            health=int(raw.get("health", 0)),
            text=str(raw.get("text", "")),
            tags=tuple(raw.get("tags", [])),
            secret=bool(raw.get("secret", False)),
            effects=effects,
        )

    def create_hero(self, side: Side) -> Hero:
        raw = self.heroes[side]
        return Hero(name=str(raw["name"]), hero_class=str(raw["class"]), hp=int(raw["hp"]), max_hp=int(raw["hp"]))

    def build_deck(self, deck_name: str, owner: Side, seed: int | None = None) -> list[CardInstance]:
        rng = random.Random(seed)
        deck: list[CardInstance] = []
        for index, key in enumerate(self.decks[deck_name], start=1):
            definition = self.card_defs[key]
            deck.append(
                CardInstance(
                    instance_id=f"{owner}_{key}_{index}",
                    definition_key=definition.key,
                    owner=owner,
                    name=definition.name,
                    kind=definition.kind,
                    cost=definition.cost,
                    attack=definition.attack,
                    health=definition.health if definition.kind == "unit" else 1,
                    max_health=definition.health if definition.kind == "unit" else 1,
                    text=definition.text,
                    tags=set(definition.tags),
                    secret=definition.secret,
                    effects=list(definition.effects),
                    hidden_from_enemy=False,
                )
            )
        rng.shuffle(deck)
        return deck
