from __future__ import annotations

import tempfile
import unittest

from terminal_tactician.game_engine.cards.loader import CardLibrary
from terminal_tactician.game_engine.memory.tracker import MemoryTracker
from terminal_tactician.game_engine.rule_engine import RuleEngine, RuleError
from terminal_tactician.game_engine.state import PlannedAction, snapshot_game
from terminal_tactician.llm_graph.graph import EnemyPlanner
from terminal_tactician.llm_graph.knowledge import tool_action_catalog
from terminal_tactician.llm_graph.prompts import command_syntax, match_context
from terminal_tactician.llm_graph.prompts import templates as prompt_templates


class RuleEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = RuleEngine(CardLibrary())
        self.state = self.engine.new_game(seed=7)

    def test_turn_starts_with_player_active(self) -> None:
        self.assertEqual(self.state.active_side, "player")
        self.assertEqual(self.state.players["player"].max_mana, 1)
        self.assertEqual(len(self.state.players["player"].hand), self.engine.STARTING_HAND)
        self.assertEqual(len(self.state.players["enemy"].hand), self.engine.STARTING_HAND)
        self.assertEqual(len(self.state.players["player"].deck), 16)
        self.assertEqual(len(self.state.players["enemy"].deck), 16)
        opening_log = [entry.text for entry in self.state.event_log]
        self.assertEqual(len(opening_log), self.engine.STARTING_HAND + 1)
        self.assertTrue(all(entry.startswith("You drew ") for entry in opening_log[:-1]))
        self.assertEqual(opening_log[-1], "Turn 1 — your move.")

    def test_first_enemy_turn_skips_draw_then_turn_two_player_draws(self) -> None:
        self.engine.end_turn(self.state, "player")

        self.assertEqual(self.state.active_side, "enemy")
        self.assertEqual(self.state.turn, 1)
        self.assertEqual(len(self.state.players["enemy"].hand), self.engine.STARTING_HAND)
        self.assertEqual(len(self.state.players["enemy"].deck), 16)

        self.engine.end_turn(self.state, "enemy")

        self.assertEqual(self.state.active_side, "player")
        self.assertEqual(self.state.turn, 2)
        self.assertEqual(len(self.state.players["player"].hand), self.engine.STARTING_HAND + 1)
        self.assertEqual(len(self.state.players["player"].deck), 15)

    def test_taunt_blocks_hero_attack(self) -> None:
        player = self.state.players["player"]
        enemy = self.state.players["enemy"]
        attacker = player.deck.pop()
        attacker.kind = "unit"
        attacker.attack = 3
        attacker.health = 3
        attacker.max_health = 3
        attacker.ready = True
        attacker.exhausted = False
        attacker.summoned_this_turn = False
        player.board.append(attacker)

        guard = enemy.deck.pop()
        guard.kind = "unit"
        guard.tags.add("taunt")
        guard.attack = 1
        guard.health = 4
        guard.max_health = 4
        guard.ready = True
        enemy.board.append(guard)

        with self.assertRaises(Exception):
            self.engine.attack(self.state, "player", attacker.instance_id, "enemy:hero")

    def test_spellpower_increases_damage(self) -> None:
        player = self.state.players["player"]
        enemy = self.state.players["enemy"]
        blade_mage = next(card for card in player.deck if card.definition_key == "blade_mage")
        player.deck.remove(blade_mage)
        blade_mage.ready = True
        blade_mage.exhausted = False
        blade_mage.summoned_this_turn = False
        player.board.append(blade_mage)

        firebolt = next((card for card in player.hand if card.definition_key == "firebolt"), None)
        if firebolt is None:
            firebolt = next(card for card in player.deck if card.definition_key == "firebolt")
            player.deck.remove(firebolt)
            player.hand.append(firebolt)
        player.mana = 5
        before = enemy.hero.hp
        self.engine.play_card(self.state, "player", firebolt.instance_id, "enemy:hero")
        self.assertEqual(before - enemy.hero.hp, 3)

    def test_mirror_shield_reflects_after_cast_log_and_support_does_not_fall(self) -> None:
        player = self.state.players["player"]
        enemy = self.state.players["enemy"]

        def take_card(side_state, key):
            for pool in (side_state.hand, side_state.deck):
                for card in pool:
                    if card.definition_key == key:
                        pool.remove(card)
                        return card
            raise AssertionError(f"missing card {key}")

        blade_mage = take_card(player, "blade_mage")
        mirror_shield = take_card(player, "mirror_shield")
        firebolt = take_card(enemy, "firebolt")

        player.hand.extend([blade_mage, mirror_shield])
        enemy.hand.append(firebolt)
        player.mana = 5
        enemy.mana = 5

        self.engine.play_card(self.state, "player", blade_mage.instance_id)
        self.engine.play_card(self.state, "player", mirror_shield.instance_id)
        self.engine.play_card(self.state, "enemy", firebolt.instance_id, "player:hero")

        recent = [entry.text for entry in self.state.event_log[-4:]]
        self.assertEqual(
            recent,
            [
                "You sets Mirror Shield.",
                "Voss casts Firebolt.",
                "Mirror Shield reflects Firebolt back for 2.",
                "Mirror Shield shatters.",
            ],
        )
        self.assertEqual(enemy.hero.hp, enemy.hero.max_hp - 2)
        self.assertTrue(any(card.name == "Blade Mage" for card in player.board))
        self.assertFalse(any(card.name == "Mirror Shield" for card in player.board))

    def test_enemy_secret_is_visible_in_logs_board_and_snapshot(self) -> None:
        enemy = self.state.players["enemy"]
        mirror_shield = next(
            card for zone in (enemy.hand, enemy.deck) for card in zone if card.definition_key == "mirror_shield"
        )
        if mirror_shield in enemy.deck:
            enemy.deck.remove(mirror_shield)
            enemy.hand.append(mirror_shield)
        enemy.mana = 5

        self.engine.play_card(self.state, "enemy", mirror_shield.instance_id)

        self.assertEqual(self.state.event_log[-1].text, "Voss sets Mirror Shield.")
        self.assertIn("e1:Mirror Shield", self.engine.describe_board(self.state))
        self.assertEqual(self.engine.inspect_token(self.state, "e1"), "Mirror Shield: Reflect the first spell cast on your hero.")
        visible = snapshot_game(self.state, viewer="player")["enemy"]["board"][0]
        self.assertEqual(visible["name"], "Mirror Shield")
        self.assertEqual(visible["text"], "Reflect the first spell cast on your hero.")
        self.assertFalse(visible["hidden_from_enemy"])

    def test_targeted_spell_without_valid_target_is_not_legal_or_castable(self) -> None:
        enemy = self.state.players["enemy"]
        enemy.hand.clear()
        enemy.board.clear()
        self.state.players["player"].board.clear()
        enemy.mana = 1

        grave_chill = next(card for card in enemy.deck if card.definition_key == "grave_chill")
        enemy.deck.remove(grave_chill)
        enemy.hand.append(grave_chill)

        valid = self.engine.get_valid_actions(self.state, "enemy")
        self.assertFalse(any(action.get("card_id") == grave_chill.instance_id for action in valid))
        with self.assertRaisesRegex(RuleError, "needs a target"):
            self.engine.play_card(self.state, "enemy", grave_chill.instance_id)

    def test_sanctuary_pulse_heals_self_origin_and_rejects_unit_target(self) -> None:
        player = self.state.players["player"]
        heal_spell = next(card for card in player.deck if card.definition_key == "sanctuary_pulse")
        player.deck.remove(heal_spell)
        player.hand.append(heal_spell)

        board_unit = player.deck.pop()
        board_unit.kind = "unit"
        board_unit.attack = 2
        board_unit.health = 3
        board_unit.max_health = 3
        board_unit.ready = True
        board_unit.exhausted = False
        board_unit.summoned_this_turn = False
        player.board.append(board_unit)

        player.hero.hp = 16
        player.mana = 5

        with self.assertRaises(Exception):
            self.engine.play_card(self.state, "player", heal_spell.instance_id, board_unit.instance_id)

        self.engine.play_card(self.state, "player", heal_spell.instance_id, "player:hero")
        self.assertEqual(player.hero.hp, 20)

    def test_plain_origin_aliases_work_for_targets_and_inspect(self) -> None:
        player_hero = self.state.players["player"].hero
        enemy_hero = self.state.players["enemy"].hero

        self.assertEqual(
            self.engine.inspect_token(self.state, "self"),
            f"{player_hero.name} {player_hero.hero_class} HP {player_hero.hp}/{player_hero.max_hp}",
        )
        self.assertEqual(
            self.engine.inspect_token(self.state, "enemy"),
            f"{enemy_hero.name} {enemy_hero.hero_class} HP {enemy_hero.hp}/{enemy_hero.max_hp}",
        )
        self.assertEqual(self.engine._resolve_target_token(self.state, "player", "enemy"), "enemy:hero")
        self.assertEqual(self.engine._resolve_target_token(self.state, "player", "self"), "player:hero")

    def test_unit_can_attack_on_owners_next_turn(self) -> None:
        player = self.state.players["player"]
        enemy = self.state.players["enemy"]
        iron_wolf = next((card for card in player.hand if card.definition_key == "iron_wolf"), None)
        if iron_wolf is None:
            iron_wolf = next(card for card in player.deck if card.definition_key == "iron_wolf")
            player.deck.remove(iron_wolf)
            player.hand.append(iron_wolf)

        player.mana = 5
        self.engine.play_card(self.state, "player", iron_wolf.instance_id)
        wolf = next(card for card in player.board if card.definition_key == "iron_wolf")
        self.assertFalse(wolf.ready)

        self.engine.end_turn(self.state, "player")
        self.engine.end_turn(self.state, "enemy")

        self.assertTrue(wolf.ready)
        before = enemy.hero.hp
        self.engine.attack(self.state, "player", wolf.instance_id, "enemy:hero")
        self.assertEqual(enemy.hero.hp, before - wolf.current_attack)

    def test_planner_accepts_groq_action_indexes(self) -> None:
        planner = EnemyPlanner(MemoryTracker())
        valid = [
            {"type": "play_card", "card_id": "enemy_stoneguard_1", "card_name": "Stoneguard", "target": ""},
            {"type": "attack", "source": "enemy_iron_wolf_1", "target": "player:hero"},
        ]
        payload = {
            "valid_actions": valid,
            "actions": [],
            "action_indexes": [2, 1],
            "planner_detail": "AI: Groq (llama-3.1-8b-instant)",
        }
        result = planner._validate_move(payload)
        self.assertEqual(result["actions"], [valid[1], valid[0]])

    def test_planner_dedupes_resolved_actions_and_indexes(self) -> None:
        planner = EnemyPlanner(MemoryTracker())
        valid = [{"type": "end_turn"}]
        payload = {
            "valid_actions": valid,
            "actions": [{"type": "end_turn"}],
            "action_indexes": [1],
            "planner_detail": "AI: Groq (llama-3.1-8b-instant)",
        }
        result = planner._validate_move(payload)
        self.assertEqual(result["actions"], [{"type": "end_turn"}])

    def test_planner_accepts_named_llm_action_objects(self) -> None:
        planner = EnemyPlanner(MemoryTracker())
        valid = [
            {"type": "play_card", "card_id": "enemy_war_altar_1", "card_name": "War Altar", "target": ""},
            {"type": "play_card", "card_id": "enemy_firebolt_1", "card_name": "Firebolt", "target": "player:hero"},
            {"type": "attack", "source": "enemy_iron_wolf_1", "target": "player:hero"},
        ]
        payload = {
            "valid_actions": valid,
            "game_state": {
                "enemy": {
                    "mana": 3,
                    "hand": [
                        {"id": "enemy_war_altar_1", "name": "War Altar", "cost": 2},
                        {"id": "enemy_firebolt_1", "name": "Firebolt", "cost": 1},
                    ],
                    "board": [{"id": "enemy_iron_wolf_1", "name": "Iron Wolf"}],
                },
                "player": {"board": []},
            },
            "actions": [
                {"action": "play", "card": "War Altar"},
                {"action": "cast", "card": "Firebolt", "target": "player:hero"},
                {"action": "attack", "source_card": "Iron Wolf", "target": "player:hero"},
            ],
            "action_indexes": [],
            "planner_detail": "AI: Groq (openai/gpt-oss-20b)",
        }
        result = planner._validate_move(payload)
        self.assertEqual(result["actions"], valid)

    def test_action_catalog_highlights_unit_spell_combo_value(self) -> None:
        game_state = {
            "enemy": {
                "mana": 2,
                "hand": [
                    {"id": "enemy_shadow_warg_1", "name": "Shadow Warg", "kind": "unit", "cost": 2, "attack": 3, "health": 2},
                    {"id": "enemy_iron_wolf_1", "name": "Iron Wolf", "kind": "unit", "cost": 1, "attack": 3, "health": 2},
                    {"id": "enemy_firebolt_1", "name": "Firebolt", "kind": "spell", "cost": 1},
                ],
                "board": [],
            },
            "player": {"board": []},
        }
        indexed_actions = [
            {"index": 1, "type": "play_card", "card_id": "enemy_shadow_warg_1", "card_name": "Shadow Warg", "target": ""},
            {"index": 2, "type": "play_card", "card_id": "enemy_iron_wolf_1", "card_name": "Iron Wolf", "target": ""},
            {"index": 3, "type": "play_card", "card_id": "enemy_firebolt_1", "card_name": "Firebolt", "target": "player:hero"},
        ]

        catalog = tool_action_catalog(indexed_actions, game_state)

        self.assertTrue(any("play Iron Wolf + cast Firebolt -> player:hero" in line for line in catalog))
        self.assertTrue(any("creates 3/2 board stats" in line for line in catalog))

    def test_planner_rescues_bad_index_when_intent_names_legal_card(self) -> None:
        planner = EnemyPlanner(MemoryTracker())
        valid = [
            {"type": "play_card", "card_id": "enemy_mirror_shield_1", "card_name": "Mirror Shield", "target": ""},
            {"type": "end_turn"},
        ]
        payload = {
            "valid_actions": valid,
            "actions": [],
            "action_indexes": [25],
            "strategy": "Play Mirror Shield to defend against future spells, then end turn.",
            "reason": "Mirror Shield is a low-cost support that protects the hero.",
            "planner_detail": "AI: Groq (llama-3.1-8b-instant)",
        }
        result = planner._validate_move(payload)
        self.assertEqual(result["actions"], valid)
        self.assertEqual(result["planner_detail"], "AI: Groq (llama-3.1-8b-instant)")

    def test_planner_merges_valid_index_with_missing_named_card_from_intent(self) -> None:
        planner = EnemyPlanner(MemoryTracker())
        valid = [
            {"type": "play_card", "card_id": "enemy_iron_wolf_1", "card_name": "Iron Wolf", "target": ""},
            {"type": "play_card", "card_id": "enemy_firebolt_1", "card_name": "Firebolt", "target": "player:hero"},
        ]
        payload = {
            "valid_actions": valid,
            "actions": [],
            "action_indexes": [2],
            "strategy": "Play Iron Wolf and Firebolt on enemy hero to gain board presence and damage.",
            "reason": "Iron Wolf gives a 3-attack unit; Firebolt deals 2 damage.",
            "planner_detail": "AI: Groq (llama-3.1-8b-instant)",
        }
        result = planner._validate_move(payload)
        self.assertEqual(result["actions"], valid)

    def test_planner_does_not_rescue_cards_mentioned_only_in_reason(self) -> None:
        planner = EnemyPlanner(MemoryTracker())
        valid = [
            {"type": "play_card", "card_id": "enemy_mirror_shield_1", "card_name": "Mirror Shield", "target": ""},
            {"type": "play_card", "card_id": "enemy_grave_chill_1", "card_name": "Grave Chill", "target": ""},
            {"type": "end_turn"},
        ]
        payload = {
            "valid_actions": valid,
            "game_state": {
                "enemy": {
                    "mana": 1,
                    "hand": [
                        {"id": "enemy_mirror_shield_1", "name": "Mirror Shield", "cost": 1},
                        {"id": "enemy_grave_chill_1", "name": "Grave Chill", "cost": 1},
                    ],
                }
            },
            "actions": [],
            "action_indexes": [],
            "strategy": "play Mirror Shield, end turn",
            "reason": "Mirror Shield protects Voss. Grave Chill would have no target and only draw a card.",
            "planner_detail": "AI: Groq (openai/gpt-oss-20b)",
        }
        result = planner._validate_move(payload)
        self.assertEqual(result["actions"], [valid[0], valid[2]])

    def test_planner_retries_when_merged_intent_overspends_mana(self) -> None:
        class FakePrompt:
            @classmethod
            def from_messages(cls, messages):
                return messages

        class FakeFactory:
            def planner_model(self, temperature=0.1):
                return object()

        class Reply:
            def __init__(self, strategy, reason, action_indexes):
                self.strategy = strategy
                self.reason = reason
                self.action_indexes = action_indexes

        planner = EnemyPlanner(MemoryTracker())
        planner.factory = FakeFactory()
        planner._structured_llm_available = lambda: True
        attempts = []
        valid = [
            {"type": "play_card", "card_id": "enemy_iron_wolf_1", "card_name": "Iron Wolf", "target": ""},
            {"type": "play_card", "card_id": "enemy_mirror_shield_1", "card_name": "Mirror Shield", "target": ""},
            {"type": "play_card", "card_id": "enemy_firebolt_1", "card_name": "Firebolt", "target": "player:hero"},
        ]

        def fake_invoke_structured(llm, schema, prompt, user_payload, label="llm"):
            attempts.append(list(user_payload["validator_feedback"]))
            if len(attempts) == 1:
                return Reply(
                    strategy="Play Iron Wolf, play Mirror Shield, then deal damage with Firebolt.",
                    reason="Firebolt chips the opponent.",
                    action_indexes=[3],
                )
            return Reply(
                strategy="Play Iron Wolf then play Mirror Shield.",
                reason="Use both mana on board and protection.",
                action_indexes=[1, 2],
            )

        original_prompt = prompt_templates.ChatPromptTemplate
        prompt_templates.ChatPromptTemplate = FakePrompt
        planner._invoke_structured = fake_invoke_structured
        try:
            result = planner._choose_move(
                {
                    "strategy": "Play Iron Wolf then play Mirror Shield.",
                    "reason": "Establish defense and protect against future spells.",
                    "board_summary": "board",
                    "match_context": ["context"],
                    "indexed_valid_actions": [
                        {"index": index, **action}
                        for index, action in enumerate(valid, start=1)
                    ],
                    "valid_actions": valid,
                    "game_state": {
                        "enemy": {
                            "mana": 2,
                            "hand": [
                                {"id": "enemy_iron_wolf_1", "name": "Iron Wolf", "cost": 1},
                                {"id": "enemy_mirror_shield_1", "name": "Mirror Shield", "cost": 1},
                                {"id": "enemy_firebolt_1", "name": "Firebolt", "cost": 1},
                            ],
                        }
                    },
                    "memory": [],
                    "citations": [],
                    "command_syntax": command_syntax(),
                    "action_catalog": ["1. play Iron Wolf", "2. play Mirror Shield", "3. play Firebolt"],
                }
            )
        finally:
            prompt_templates.ChatPromptTemplate = original_prompt

        self.assertEqual(len(attempts), 2)
        self.assertTrue(any("costs 1 with only 0 mana left" in item for item in attempts[1]))
        self.assertEqual(result["actions"], valid[:2])

    def test_planner_replaces_self_target_when_intent_wants_opponent_damage(self) -> None:
        planner = EnemyPlanner(MemoryTracker())
        valid = [
            {"type": "play_card", "card_id": "enemy_firebolt_1", "card_name": "Firebolt", "target": "enemy:hero"},
            {"type": "play_card", "card_id": "enemy_firebolt_1", "card_name": "Firebolt", "target": "player:hero"},
        ]
        payload = {
            "valid_actions": valid,
            "game_state": {
                "enemy": {
                    "mana": 1,
                    "hand": [{"id": "enemy_firebolt_1", "name": "Firebolt", "cost": 1}],
                }
            },
            "actions": [],
            "action_indexes": [1],
            "strategy": "Cast Firebolt to deal 2 damage to enemy hero and chip HP.",
            "reason": "Firebolt reduces their HP.",
            "planner_detail": "AI: Groq (openai/gpt-oss-20b)",
        }
        result = planner._validate_move(payload)
        self.assertEqual(result["actions"], [valid[1]])

    def test_planner_rescues_attack_named_in_intent(self) -> None:
        planner = EnemyPlanner(MemoryTracker())
        valid = [
            {"type": "play_card", "card_id": "enemy_war_altar_1", "card_name": "War Altar", "target": ""},
            {"type": "play_card", "card_id": "enemy_firebolt_1", "card_name": "Firebolt", "target": "player:hero"},
            {"type": "attack", "source": "enemy_iron_wolf_1", "target": "player:hero"},
        ]
        payload = {
            "valid_actions": valid,
            "game_state": {
                "enemy": {
                    "mana": 3,
                    "hand": [
                        {"id": "enemy_war_altar_1", "name": "War Altar", "cost": 2},
                        {"id": "enemy_firebolt_1", "name": "Firebolt", "cost": 1},
                    ],
                    "board": [{"id": "enemy_iron_wolf_1", "name": "Iron Wolf"}],
                },
                "player": {"board": []},
            },
            "actions": [],
            "action_indexes": [999],
            "strategy": "Play War Altar, then Firebolt for 2 damage, then attack hero with Iron Wolf.",
            "reason": "Use all mana and ready attacker.",
            "planner_detail": "AI: Groq (openai/gpt-oss-20b)",
        }
        result = planner._validate_move(payload)
        self.assertEqual(result["actions"], valid)

    def test_planner_rescues_attack_on_named_unit_target(self) -> None:
        planner = EnemyPlanner(MemoryTracker())
        valid = [
            {"type": "play_card", "card_id": "enemy_iron_wolf_1", "card_name": "Iron Wolf", "target": ""},
            {"type": "attack", "source": "enemy_shadow_warg_1", "target": "player_dusk_ranger_1"},
            {"type": "end_turn"},
        ]
        payload = {
            "valid_actions": valid,
            "game_state": {
                "enemy": {
                    "mana": 1,
                    "hand": [{"id": "enemy_iron_wolf_1", "name": "Iron Wolf", "cost": 1}],
                    "board": [{"id": "enemy_shadow_warg_1", "name": "Shadow Warg"}],
                },
                "player": {
                    "board": [{"id": "player_dusk_ranger_1", "name": "Dusk Ranger"}],
                },
            },
            "actions": [],
            "action_indexes": [],
            "strategy": "Attack Dusk Ranger with Shadow Warg, then play Iron Wolf.",
            "reason": "Remove their board threat before adding pressure.",
            "planner_detail": "AI: Groq (openai/gpt-oss-20b)",
        }
        result = planner._validate_move(payload)
        self.assertEqual(len(result["actions"]), 2)
        self.assertIn(valid[1], result["actions"])
        self.assertIn(valid[0], result["actions"])

    def test_enemy_end_turn_action_is_logged(self) -> None:
        self.engine.apply_enemy_plan(self.state, [PlannedAction(type="end_turn")])
        self.assertEqual(self.state.event_log[-1].text, "Voss ends the turn.")

    def test_planner_resets_reason_when_groq_actions_are_invalid(self) -> None:
        planner = EnemyPlanner(MemoryTracker())
        valid = [
            {"type": "play_card", "card_id": "enemy_iron_wolf_1", "card_name": "Iron Wolf", "target": ""},
            {"type": "end_turn"},
        ]
        payload = {
            "valid_actions": valid,
            "game_state": {
                "enemy": {
                    "hp": 25,
                    "mana": 1,
                    "hand": [{"id": "enemy_iron_wolf_1", "name": "Iron Wolf", "kind": "unit", "cost": 1, "attack": 1, "health": 3}],
                    "board": [],
                },
                "player": {"hp": 25, "board": []},
            },
            "actions": [],
            "action_indexes": [99],
            "strategy": "Play Grave Chill on enemy_shadow_warg_6",
            "reason": "Rejected Groq text should not be shown.",
            "planner_detail": "AI: Groq (llama-3.1-8b-instant)",
        }
        result = planner._validate_move(payload)
        self.assertEqual(
            result["planner_detail"],
            "AI: Deterministic fallback (Action index 99 is not legal this turn. If you meant multiple actions, return them as separate integers like [13, 14], not 99.)",
        )
        self.assertEqual(result["strategy"], "stabilize_board")
        self.assertNotIn("Rejected Groq text", result["reason"])
        self.assertEqual(result["actions"], [valid[0]])

    def test_planner_builds_match_context_and_validator_feedback(self) -> None:
        planner = EnemyPlanner(MemoryTracker())
        enemy = self.state.players["enemy"]
        enemy.hand.clear()
        enemy.board.clear()
        shadow_warg = next(card for card in enemy.deck if card.definition_key == "shadow_warg")
        enemy.deck.remove(shadow_warg)
        enemy.hand.append(shadow_warg)

        snapshot = snapshot_game(self.state, viewer="enemy")
        context = match_context(snapshot)
        syntax = command_syntax()
        valid = [{"type": "play_card", "card_id": shadow_warg.instance_id, "card_name": shadow_warg.name, "target": ""}]
        _, issues = planner._validate_candidate_actions(
            {"valid_actions": valid},
            action_indexes=[2],
            actions=[],
        )

        self.assertTrue(any("Shadow Warg" in line and "text:" in line for line in context))
        self.assertTrue(any("named action objects" in line for line in syntax))
        self.assertEqual(
            issues,
            [
                "Action index 2 is not legal this turn. If you meant multiple actions, return them as separate integers like [13, 14], not 2."
            ],
        )

    def test_tactical_prompt_json_examples_are_escaped(self) -> None:
        if prompt_templates.ChatPromptTemplate is None:
            self.skipTest("langchain_core is not installed")

        prompt = prompt_templates.build_tactical_prompt()
        variables = set(getattr(prompt, "input_variables", []))

        self.assertIn("attempt", variables)
        self.assertNotIn('"action"', variables)
        self.assertNotIn("action", variables)

    def test_choose_move_retries_with_validator_feedback_until_valid(self) -> None:
        class FakePrompt:
            @classmethod
            def from_messages(cls, messages):
                return messages

        class FakeFactory:
            def planner_model(self, temperature=0.1):
                return object()

        class Reply:
            def __init__(self, strategy, reason, action_indexes):
                self.strategy = strategy
                self.reason = reason
                self.action_indexes = action_indexes

        planner = EnemyPlanner(MemoryTracker())
        planner.factory = FakeFactory()
        planner._structured_llm_available = lambda: True
        attempts = []

        def fake_invoke_structured(llm, schema, prompt, user_payload, label="llm"):
            attempts.append(list(user_payload["validator_feedback"]))
            if len(attempts) == 1:
                return Reply(strategy="bad", reason="bad index", action_indexes=[99])
            if len(attempts) == 2:
                return Reply(strategy="bad", reason="another bad index", action_indexes=[98])
            return Reply(strategy="good", reason="valid index", action_indexes=[1])

        original_prompt = prompt_templates.ChatPromptTemplate
        prompt_templates.ChatPromptTemplate = FakePrompt
        planner._invoke_structured = fake_invoke_structured
        try:
            result = planner._choose_move(
                {
                    "strategy": "stabilize_board",
                    "reason": "try legal moves",
                    "board_summary": "board",
                    "match_context": ["context"],
                    "indexed_valid_actions": [{"index": 1, "type": "end_turn"}],
                    "valid_actions": [{"type": "end_turn"}],
                    "memory": [],
                    "citations": [],
                    "command_syntax": command_syntax(),
                    "action_catalog": ["1. end_turn"],
                }
            )
        finally:
            prompt_templates.ChatPromptTemplate = original_prompt

        self.assertEqual(len(attempts), 3)
        self.assertEqual(attempts[0], ["No previous invalid move."])
        self.assertIn("Action index 99 is not legal", attempts[1][0])
        self.assertIn("Action index 98 is not legal", attempts[2][1])
        self.assertEqual(result["planner_mode"], "Groq")
        self.assertEqual(result["actions"], [{"type": "end_turn"}])

    def test_llm_debug_log_writes_to_text_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            planner = EnemyPlanner(MemoryTracker(), log_path=f"{temp_dir}/llm_debug.log")
            planner._record_llm_log("LLM tactical attempt 1/5 response: {\"action_indexes\": [1]}")

            with open(f"{temp_dir}/llm_debug.log", encoding="utf-8") as handle:
                contents = handle.read()

        self.assertIn("LLM tactical attempt 1/5 response", contents)
        self.assertIn("\"action_indexes\": [1]", contents)

    def test_heuristic_prefers_playing_iron_wolf_with_available_mana(self) -> None:
        planner = EnemyPlanner(MemoryTracker())
        enemy = self.state.players["enemy"]
        enemy.hand.clear()
        enemy.board.clear()
        enemy.mana = 1
        enemy.max_mana = 1

        iron_wolf = next(card for card in enemy.deck if card.definition_key == "iron_wolf")
        enemy.deck.remove(iron_wolf)
        enemy.hand.append(iron_wolf)

        valid = self.engine.get_valid_actions(self.state, "enemy")
        payload = {
            "valid_actions": valid,
            "game_state": snapshot_game(self.state, viewer="enemy"),
        }
        actions = planner._heuristic_actions(payload)
        self.assertTrue(actions)
        self.assertEqual(actions[0]["type"], "play_card")
        self.assertEqual(actions[0]["card_id"], iron_wolf.instance_id)


if __name__ == "__main__":
    unittest.main()
