from __future__ import annotations

from dataclasses import replace
from typing import Any

from terminal_tactician.game_engine.cards.loader import CardLibrary
from terminal_tactician.game_engine.state import GameState, LogEntry, PlannedAction, PlayerState, Side


class RuleError(ValueError):
    pass


class RuleEngine:
    BOARD_LIMIT = 4
    STARTING_HAND = 4
    MAX_MANA = 5
    TARGETED_EFFECTS = {"any", "any_unit", "enemy_unit", "ally_unit", "ally_any", "ally_origin"}

    def __init__(self, library: CardLibrary) -> None:
        self.library = library

    def new_game(self, seed: int | None = None) -> GameState:
        players = {
            "player": PlayerState(
                side="player",
                hero=self.library.create_hero("player"),
                deck=self.library.build_deck("player", "player", seed=seed),
            ),
            "enemy": PlayerState(
                side="enemy",
                hero=self.library.create_hero("enemy"),
                deck=self.library.build_deck("enemy", "enemy", seed=(seed or 0) + 1),
            ),
        }
        state = GameState(players=players)
        for side in ("player", "enemy"):
            for _ in range(self.STARTING_HAND):
                self.draw_card(state, side)
        self.start_turn(state, "player", first_turn=True)
        self.log(state, "system", "Turn 1 — your move.")
        return state

    def start_turn(self, state: GameState, side: Side, first_turn: bool = False) -> None:
        player = state.players[side]
        state.active_side = side
        if not first_turn and side == "player":
            state.turn += 1
        player.max_mana = min(self.MAX_MANA, player.max_mana + 1)
        player.mana = player.max_mana
        self._refresh_board(player)
        self._trigger_start_turn_supports(state, side)
        if state.turn > 1:
            self.draw_card(state, side)
        state.pending_status = "Your move." if side == "player" else "Enemy is planning..."

    def end_turn(self, state: GameState, side: Side) -> None:
        self._trigger_end_turn_supports(state, side)
        next_side: Side = "enemy" if side == "player" else "player"
        self.start_turn(state, next_side)

    def draw_card(self, state: GameState, side: Side, amount: int = 1) -> None:
        player = state.players[side]
        for _ in range(amount):
            if player.deck:
                card = player.deck.pop(0)
                player.hand.append(card)
                if side == "player":
                    self.log(state, "player", f"You drew {card.name}.")
            else:
                player.fatigue += 1
                player.hero.hp -= player.fatigue
                self.log(state, "system", f"{player.hero.name} takes {player.fatigue} fatigue damage.")
                self._check_winner(state)

    def log(self, state: GameState, side: str, text: str) -> None:
        entry = LogEntry(side=side, text=text)
        state.event_log.append(entry)
        state.recent_turns.append(text)
        del state.event_log[:-12]
        del state.recent_turns[:-8]

    def get_valid_actions(self, state: GameState, side: Side) -> list[dict[str, Any]]:
        player = state.players[side]
        opponent_side: Side = "enemy" if side == "player" else "player"
        opponent = state.players[opponent_side]
        actions: list[dict[str, Any]] = []
        taunts = [card for card in opponent.board if card.has_taunt]

        for card in player.hand:
            if card.cost > player.mana:
                continue
            if card.kind in {"unit", "support"} and len(player.board) >= self.BOARD_LIMIT:
                continue
            targets = self._valid_targets_for_card(state, side, card.instance_id)
            if not targets:
                if self._card_requires_target(card):
                    continue
                actions.append(
                    {
                        "type": "play_card",
                        "card_id": card.instance_id,
                        "card_name": card.name,
                        "card_kind": card.kind,
                    }
                )
            else:
                for target in targets:
                    actions.append(
                        {
                            "type": "play_card",
                            "card_id": card.instance_id,
                            "card_name": card.name,
                            "card_kind": card.kind,
                            "target": target,
                        }
                    )

        for attacker in player.board:
            if not attacker.is_unit or attacker.exhausted or not attacker.ready or attacker.health <= 0:
                continue
            if taunts:
                for target in taunts:
                    actions.append(
                        {
                            "type": "attack",
                            "source": attacker.instance_id,
                            "target": target.instance_id,
                            "reason": "Taunt in play",
                        }
                    )
                continue
            for target in opponent.board:
                actions.append(
                    {
                        "type": "attack",
                        "source": attacker.instance_id,
                        "target": target.instance_id,
                    }
                )
            actions.append({"type": "attack", "source": attacker.instance_id, "target": f"{opponent_side}:hero"})

        actions.append({"type": "end_turn"})
        return actions

    def play_card(self, state: GameState, side: Side, card_id: str, target: str = "") -> None:
        player = state.players[side]
        preview = self._find_hand_card(player, card_id)
        valid_targets = self._valid_targets_for_card(state, side, card_id)
        requires_target = self._card_requires_target(preview)
        if requires_target and not target:
            raise RuleError(f"{preview.name} needs a target.")
        if requires_target and not valid_targets:
            raise RuleError(f"{preview.name} has no valid target.")
        if requires_target and target not in valid_targets:
            raise RuleError("Invalid target for that card.")
        if not requires_target and target:
            raise RuleError(f"{preview.name} does not take a target.")
        card = self._take_from_hand(player, card_id)
        if card.cost > player.mana:
            player.hand.append(card)
            raise RuleError("Not enough mana.")
        player.mana -= card.cost
        if card.kind == "unit":
            if len(player.board) >= self.BOARD_LIMIT:
                player.hand.append(card)
                raise RuleError("Board is full.")
            card.ready = False
            card.exhausted = True
            card.summoned_this_turn = True
            player.board.append(card)
            self.log(state, side, f"{self._name_for_side(side)} plays {card.name}.")
        elif card.kind == "support":
            if len(player.board) >= self.BOARD_LIMIT:
                player.hand.append(card)
                raise RuleError("Board is full.")
            card.ready = False
            card.exhausted = False
            card.summoned_this_turn = False
            card.hidden_from_enemy = False
            player.board.append(card)
            self.log(state, side, f"{self._name_for_side(side)} sets {card.name}.")
        else:
            self.log(state, "spell", f"{self._name_for_side(side)} casts {card.name}.")
            self._resolve_spell(state, side, card, target)
            player.graveyard.append(card)
        self._check_winner(state)

    def attack(self, state: GameState, side: Side, source: str, target: str) -> None:
        attacker = self._find_board_card(state.players[side], source)
        if not attacker.is_unit or attacker.exhausted or not attacker.ready:
            raise RuleError("That unit cannot attack.")
        opponent_side: Side = "enemy" if side == "player" else "player"
        opponent = state.players[opponent_side]
        taunts = [card for card in opponent.board if card.has_taunt and card.health > 0]
        if taunts and target == f"{opponent_side}:hero":
            raise RuleError("A taunt unit is blocking the hero.")
        if taunts and target not in {card.instance_id for card in taunts}:
            raise RuleError("A taunt unit must be attacked first.")

        if target == f"{opponent_side}:hero":
            if self._trigger_secret_on_hero_attack(state, side, attacker):
                attacker.exhausted = True
                attacker.ready = False
                self._cleanup_dead(state)
                self._check_winner(state)
                return
            opponent.hero.hp -= attacker.current_attack
            self.log(state, side, f"{attacker.name} hits {opponent.hero.name} for {attacker.current_attack}.")
        else:
            defender = self._find_board_card(opponent, target)
            defender.health -= attacker.current_attack
            attacker.health -= defender.current_attack
            self.log(
                state,
                side,
                f"{attacker.name} attacks {defender.name} for {attacker.current_attack}.",
            )
        attacker.exhausted = True
        attacker.ready = False
        self._cleanup_dead(state)
        self._check_winner(state)

    def apply_enemy_plan(self, state: GameState, actions: list[PlannedAction]) -> None:
        for action in actions:
            if state.winner:
                return
            try:
                if action.type == "play_card":
                    self.play_card(state, "enemy", action.card_id, action.target)
                elif action.type == "attack":
                    self.attack(state, "enemy", action.source, action.target)
                elif action.type == "end_turn":
                    self.log(state, "enemy", "Voss ends the turn.")
                    break
            except RuleError:
                continue

    def process_player_command(self, state: GameState, command: str) -> tuple[bool, str]:
        parts = command.strip().split()
        if not parts:
            return False, "Enter a command."
        verb = parts[0].lower()
        aliases = {
            "?": "help",
            "h": "hand",
            "b": "board",
            "i": "inspect",
            "p": "play",
            "a": "attack",
            "e": "end",
            "q": "quit",
        }
        if verb == "?":
            topic = parts[1].lower() if len(parts) >= 2 else ""
            return False, self.help_text(topic)

        verb = aliases.get(verb, verb)
        try:
            if verb == "help":
                return False, self.help_text()
            if verb == "hand":
                return False, self.describe_hand(state)
            if verb == "board":
                return False, self.describe_board(state)
            if verb == "inspect" and len(parts) >= 2:
                return False, self.inspect_token(state, parts[1])
            if verb == "play" and len(parts) >= 2:
                card_id = self._resolve_hand_token(state.players["player"], parts[1])
                target = self._resolve_target_token(state, "player", parts[2]) if len(parts) >= 3 else ""
                self.play_card(state, "player", card_id, target)
                return False, "Card played."
            if verb == "attack" and len(parts) >= 3:
                source = self._resolve_board_token(state.players["player"], parts[1])
                target = self._resolve_target_token(state, "player", parts[2])
                self.attack(state, "player", source, target)
                return False, "Attack resolved."
            if verb == "end":
                return True, "Ending turn."
            if verb == "quit":
                state.winner = "enemy"
                return True, "You concede."
        except RuleError as exc:
            return False, str(exc)
        return False, "Unknown command. Type help."

    def describe_hand(self, state: GameState) -> str:
        hand = state.players["player"].hand
        if not hand:
            return "Your hand is empty."
        return " | ".join(
            f"{index + 1}:{card.name} [{card.kind}] {card.cost}m"
            for index, card in enumerate(hand)
        )

    def describe_board(self, state: GameState) -> str:
        return (
            f"Your board: {self._describe_board_cards(state.players['player'].board)} | self:{state.players['player'].hero.hp} HP || "
            f"Enemy board: {self._describe_board_cards(state.players['enemy'].board, enemy_view=True)} | enemy:{state.players['enemy'].hero.hp} HP"
        )

    def inspect_token(self, state: GameState, token: str) -> str:
        lowered = token.lower()
        if lowered in {"self", "you", "hero", "nexus", "selfnexus", "allynexus", "so", "selforigin"}:
            hero = state.players["player"].hero
            return f"{hero.name} {hero.hero_class} HP {hero.hp}/{hero.max_hp}"
        if lowered in {"enemy", "foe", "enemyhero", "foehero", "enemynexus", "foenexus", "eo", "enemyorigin"}:
            hero = state.players["enemy"].hero
            return f"{hero.name} {hero.hero_class} HP {hero.hp}/{hero.max_hp}"
        if lowered.startswith("e") and lowered[1:].isdigit():
            card = state.players["enemy"].board[int(lowered[1:]) - 1]
            return f"{card.name}: {card.text}"
        if lowered.isdigit():
            card = state.players["player"].hand[int(lowered) - 1]
            return f"{card.name}: {card.text}"
        if lowered.startswith("u") and lowered[1:].isdigit():
            card = state.players["player"].board[int(lowered[1:]) - 1]
            return f"{card.name}: {card.text}"
        raise RuleError("Unknown inspect token.")

    def help_text(self, topic: str = "") -> str:
        topics = {
            "": "Commands: ? p, ? a, ? i, ? b, ? h, ? e, ? q. Quick use: p 1 e1 | p 1 enemy | a 1 enemy | i enemy | i self | b | h | e | q",
            "help": "Help usage: ? p for play help, ? a for attack help, ? i for inspect help. Bare ? shows the index.",
            "p": "Play: p <hand#> [target]. Examples: p 1 | p 1 e1 | p 1 enemy | p 1 self. Use hand numbers from your hand cards.",
            "play": "Play: p <hand#> [target]. Examples: p 1 | p 1 e1 | p 1 enemy | p 1 self. Units/supports often need no target; spells usually do.",
            "a": "Attack: a <unit#> <target>. Examples: a 1 e1 | a 1 enemy. Unit numbers come from your board cards. Taunt enemies must be hit first.",
            "attack": "Attack: a <unit#> <target>. Examples: a 1 e1 | a 1 enemy. Unit numbers come from your board cards. Taunt enemies must be hit first.",
            "i": "Inspect: i <token>. Examples: i 1 for a hand card, i u1 for your board card, i e1 for an enemy board card, i enemy or i self.",
            "inspect": "Inspect: i <token>. Examples: i 1 for a hand card, i u1 for your board card, i e1 for an enemy board card, i enemy or i self.",
            "b": "Board: b. Shows both boards with target labels like u1 and e1, plus self and enemy for origins.",
            "board": "Board: b. Shows both boards with target labels like u1 and e1, plus self and enemy for origins.",
            "h": "Hand: h. Lists your current hand with number, type, and mana cost.",
            "hand": "Hand: h. Lists your current hand with number, type, and mana cost.",
            "e": "End turn: e. Ends your turn and lets Voss take his full turn.",
            "end": "End turn: e. Ends your turn and lets Voss take his full turn.",
            "q": "Quit: q. Concedes the current match immediately.",
            "quit": "Quit: q. Concedes the current match immediately.",
        }
        return topics.get(topic, f"No help for '{topic}'. Try: ? p, ? a, ? i, ? b, ? h, ? e, ? q")

    def _valid_targets_for_card(self, state: GameState, side: Side, card_id: str) -> list[str]:
        player = state.players[side]
        opponent_side: Side = "enemy" if side == "player" else "player"
        opponent = state.players[opponent_side]
        card = next(card for card in player.hand if card.instance_id == card_id)
        targets: list[str] = []
        for effect in card.effects:
            if effect.target == "any":
                targets.extend([f"{side}:hero", f"{opponent_side}:hero"])
                targets.extend(card.instance_id for card in player.board if card.is_unit)
                targets.extend(card.instance_id for card in opponent.board if card.is_unit)
                return targets
            if effect.target == "any_unit":
                targets.extend(card.instance_id for card in player.board if card.is_unit)
                targets.extend(card.instance_id for card in opponent.board if card.is_unit)
                return targets
            if effect.target == "enemy_unit":
                targets.extend(card.instance_id for card in opponent.board if card.is_unit)
                return targets
            if effect.target == "ally_unit":
                targets.extend(card.instance_id for card in player.board if card.is_unit)
                return targets
            if effect.target == "ally_any":
                targets.append(f"{side}:hero")
                targets.extend(card.instance_id for card in player.board if card.is_unit)
                return targets
            if effect.target == "ally_origin":
                targets.append(f"{side}:hero")
                return targets
        return []

    def _card_requires_target(self, card) -> bool:
        return any(effect.target in self.TARGETED_EFFECTS for effect in card.effects)

    def _resolve_spell(self, state: GameState, side: Side, spell, target: str) -> None:
        spellpower = sum(card.spellpower for card in state.players[side].board if card.health > 0)
        for effect in spell.effects:
            if effect.type == "damage":
                self._apply_damage_effect(state, side, target, effect.amount + spellpower, spell.name)
            elif effect.type == "damage_all_enemy_units":
                self._apply_damage_all_enemy_units(state, side, effect.amount + spellpower, spell.name)
            elif effect.type == "draw":
                self.draw_card(state, side, amount=effect.amount)
            elif effect.type == "heal":
                self._apply_heal_effect(state, side, target, effect.amount)
            elif effect.type == "buff_attack":
                self._apply_buff_attack(state, side, target, effect.amount)
            elif effect.type == "self_damage":
                player = state.players[side]
                player.hero.hp -= effect.amount
                self.log(state, "spell", f"{player.hero.name} pays {effect.amount} life.")
        self._cleanup_dead(state)

    def _apply_damage_effect(self, state: GameState, side: Side, target: str, amount: int, spell_name: str) -> None:
        opponent_side: Side = "enemy" if side == "player" else "player"
        if target == f"{side}:hero":
            player = state.players[side]
            player.hero.hp -= amount
            self.log(state, "spell", f"{spell_name} hits {player.hero.name} for {amount}.")
            return
        if target == f"{opponent_side}:hero":
            if self._trigger_secret_on_hero_spell(state, side, amount, spell_name):
                return
            target_player = state.players[opponent_side]
            target_player.hero.hp -= amount
            self.log(state, "spell", f"{spell_name} hits {target_player.hero.name} for {amount}.")
            return
        unit = self._find_board_card_any(state, target)
        unit.health -= amount
        self.log(state, "spell", f"{spell_name} hits {unit.name} for {amount}.")

    def _apply_damage_all_enemy_units(self, state: GameState, side: Side, amount: int, spell_name: str) -> None:
        opponent_side: Side = "enemy" if side == "player" else "player"
        for unit in state.players[opponent_side].board:
            if unit.is_unit:
                unit.health -= amount
        self.log(state, "spell", f"{spell_name} blasts the opposing board for {amount}.")

    def _apply_heal_effect(self, state: GameState, side: Side, target: str, amount: int) -> None:
        if target == f"{side}:hero":
            hero = state.players[side].hero
            hero.hp = min(hero.max_hp, hero.hp + amount)
            self.log(state, "spell", f"{hero.name} heals for {amount}.")
            return
        unit = self._find_board_card(state.players[side], target)
        unit.health = min(unit.max_health, unit.health + amount)
        self.log(state, "spell", f"{unit.name} heals for {amount}.")

    def _apply_buff_attack(self, state: GameState, side: Side, target: str, amount: int) -> None:
        unit = self._find_board_card(state.players[side], target)
        unit.temporary_attack += amount
        self.log(state, "spell", f"{unit.name} gains +{amount} attack this turn.")

    def _trigger_start_turn_supports(self, state: GameState, side: Side) -> None:
        player = state.players[side]
        for card in player.board:
            card.temporary_attack = 0
            if not card.is_support:
                continue
            for effect in card.effects:
                if effect.type == "turn_start_bonus_mana":
                    player.mana = min(self.MAX_MANA + 1, player.mana + effect.amount)
                    self.log(state, "spell", f"{card.name} grants {effect.amount} bonus mana.")
                elif effect.type == "turn_start_buff_strongest":
                    units = [unit for unit in player.board if unit.is_unit and unit.health > 0]
                    if units:
                        strongest = max(units, key=lambda unit: (unit.current_attack, unit.health))
                        strongest.temporary_attack += effect.amount
                        self.log(state, "spell", f"{card.name} empowers {strongest.name}.")

    def _trigger_end_turn_supports(self, state: GameState, side: Side) -> None:
        player = state.players[side]
        for card in player.board:
            if not card.is_support:
                continue
            for effect in card.effects:
                if effect.type == "end_turn_heal_hero":
                    player.hero.hp = min(player.hero.max_hp, player.hero.hp + effect.amount)
                    self.log(state, "spell", f"{card.name} heals {player.hero.name} for {effect.amount}.")

    def _trigger_secret_on_hero_spell(self, state: GameState, attacker_side: Side, amount: int, spell_name: str) -> bool:
        defender_side: Side = "enemy" if attacker_side == "player" else "player"
        defender = state.players[defender_side]
        attacker = state.players[attacker_side]
        for card in list(defender.board):
            if not card.secret:
                continue
            for effect in card.effects:
                if effect.type == "secret_reflect_spell_on_hero":
                    attacker.hero.hp -= amount
                    defender.board.remove(card)
                    defender.graveyard.append(card)
                    self.log(state, "spell", f"{card.name} reflects {spell_name} back for {amount}.")
                    self.log(state, "system", f"{card.name} shatters.")
                    return True
        return False

    def _trigger_secret_on_hero_attack(self, state: GameState, attacker_side: Side, attacker) -> bool:
        defender_side: Side = "enemy" if attacker_side == "player" else "player"
        defender = state.players[defender_side]
        for card in list(defender.board):
            if not card.secret:
                continue
            triggered = False
            for effect in card.effects:
                if effect.type == "secret_burn_attacker":
                    attacker.health -= effect.amount
                    self.log(state, "spell", f"{card.name} burns {attacker.name} for {effect.amount}.")
                    triggered = True
                elif effect.type == "secret_snare_small_attacker" and attacker.current_attack <= effect.threshold:
                    attacker.health = 0
                    self.log(state, "spell", f"{card.name} snares {attacker.name}.")
                    triggered = True
            if triggered:
                defender.board.remove(card)
                defender.graveyard.append(card)
                self.log(state, "system", f"{card.name} is spent.")
                return attacker.health <= 0
        return False

    def _cleanup_dead(self, state: GameState) -> None:
        for player in state.players.values():
            dead = [card for card in player.board if card.is_unit and card.health <= 0]
            for card in dead:
                player.board.remove(card)
                player.graveyard.append(card)
                self.log(state, "system", f"{card.name} falls.")
        self._check_winner(state)

    def _check_winner(self, state: GameState) -> None:
        if state.players["player"].hero.hp <= 0 and state.players["enemy"].hero.hp <= 0:
            state.winner = "enemy"
            state.pending_status = "Double knockout. Voss claims the duel."
        elif state.players["player"].hero.hp <= 0:
            state.winner = "enemy"
            state.pending_status = "Defeat."
        elif state.players["enemy"].hero.hp <= 0:
            state.winner = "player"
            state.pending_status = "Victory."

    def _refresh_board(self, player: PlayerState) -> None:
        for card in player.board:
            card.exhausted = False
            if card.is_unit:
                card.ready = True
                if card.summoned_this_turn:
                    card.summoned_this_turn = False

    def _take_from_hand(self, player: PlayerState, card_id: str):
        for index, card in enumerate(player.hand):
            if card.instance_id == card_id:
                return player.hand.pop(index)
        raise RuleError("Card not found in hand.")

    def _find_hand_card(self, player: PlayerState, card_id: str):
        for card in player.hand:
            if card.instance_id == card_id:
                return card
        raise RuleError("Card not found in hand.")

    def _find_board_card(self, player: PlayerState, card_id: str):
        for card in player.board:
            if card.instance_id == card_id:
                return card
        raise RuleError("Card not found on board.")

    def _find_board_card_any(self, state: GameState, card_id: str):
        for side in ("player", "enemy"):
            for card in state.players[side].board:
                if card.instance_id == card_id:
                    return card
        raise RuleError("Target not found.")

    def _resolve_hand_token(self, player: PlayerState, token: str) -> str:
        if token.isdigit():
            index = int(token) - 1
            if 0 <= index < len(player.hand):
                return player.hand[index].instance_id
        for card in player.hand:
            if card.instance_id == token:
                return token
        raise RuleError("Unknown hand card.")

    def _resolve_board_token(self, player: PlayerState, token: str) -> str:
        lowered = token.lower()
        if lowered.startswith("u") and lowered[1:].isdigit():
            index = int(lowered[1:]) - 1
            if 0 <= index < len(player.board):
                return player.board[index].instance_id
        if token.isdigit():
            index = int(token) - 1
            units = [card for card in player.board if card.is_unit]
            if 0 <= index < len(units):
                return units[index].instance_id
        for card in player.board:
            if card.instance_id == token:
                return token
        raise RuleError("Unknown board unit.")

    def _resolve_target_token(self, state: GameState, side: Side, token: str) -> str:
        lowered = token.lower()
        if lowered in {"enemy", "foe", "hero", "enemyhero", "foehero", "nexus", "enemynexus", "foenexus", "eo", "enemyorigin"}:
            return "enemy:hero" if side == "player" else "player:hero"
        if lowered in {"self", "you", "allyhero", "selfnexus", "allynexus", "so", "selforigin"}:
            return f"{side}:hero"
        if lowered.startswith("e") and lowered[1:].isdigit():
            index = int(lowered[1:]) - 1
            board = state.players["enemy" if side == "player" else "player"].board
            if 0 <= index < len(board):
                return board[index].instance_id
        if lowered.startswith("u") and lowered[1:].isdigit():
            index = int(lowered[1:]) - 1
            board = state.players[side].board
            if 0 <= index < len(board):
                return board[index].instance_id
        for which_side in ("player", "enemy"):
            for card in state.players[which_side].board:
                if card.instance_id == token:
                    return token
        raise RuleError("Unknown target.")

    def _describe_board_cards(self, cards, enemy_view: bool = False) -> str:
        if not cards:
            return "empty"
        items = []
        for index, card in enumerate(cards, start=1):
            if card.is_unit:
                tags = " T" if card.has_taunt else ""
                items.append(f"{'e' if enemy_view else 'u'}{index}:{card.name} {card.current_attack}/{card.health}{tags}")
            else:
                items.append(f"{'e' if enemy_view else 'u'}{index}:{card.name}")
        return ", ".join(items)

    def _name_for_side(self, side: Side) -> str:
        return "You" if side == "player" else "Voss"
