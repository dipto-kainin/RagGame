from __future__ import annotations

from typing import Any


def heuristic_actions(payload: dict[str, Any]) -> list[dict[str, Any]]:
    valid = payload["valid_actions"]
    game = payload["game_state"]
    enemy_hp = game["enemy"]["hp"]
    player_hp = game["player"]["hp"]
    enemy_mana = game["enemy"]["mana"]
    enemy_hand = {card["id"]: card for card in game["enemy"]["hand"]}
    player_board = {card["id"]: card for card in game["player"]["board"]}
    chosen: list[dict[str, Any]] = []

    face_attacks = [action for action in valid if action["type"] == "attack" and action.get("target") == "player:hero"]
    face_damage = sum(
        next(
            (card["attack"] for card in game["enemy"]["board"] if card["id"] == action.get("source")),
            0,
        )
        for action in face_attacks
    )
    if face_attacks and player_hp <= face_damage:
        return face_attacks

    trade_attacks = [action for action in valid if action["type"] == "attack" and action.get("target") in player_board]
    trade_attacks.sort(
        key=lambda action: (
            player_board[action["target"]]["attack"] + player_board[action["target"]]["health"],
            player_board[action["target"]]["attack"],
        ),
        reverse=True,
    )
    chosen.extend(trade_attacks[:2])

    remaining_mana = enemy_mana
    used_cards: set[str] = set()
    scored_plays: list[tuple[float, dict[str, Any]]] = []
    for action in (candidate for candidate in valid if candidate["type"] == "play_card"):
        card = enemy_hand.get(action.get("card_id", ""))
        if not card:
            continue
        score = float(card.get("cost", 0))
        if card.get("kind") == "unit":
            score += 6.0 + float(card.get("attack", 0)) + float(card.get("health", 0)) * 0.6
        elif card.get("kind") == "support":
            score += 4.5
        else:
            score += 1.0
            if action.get("target") == "enemy:hero" and enemy_hp <= 12:
                score += 6.0
            if action.get("target") in player_board:
                score += float(player_board[action["target"]]["attack"]) + 1.5
            if action.get("target") == "player:hero" and player_hp <= 6:
                score += 5.0
        if card.get("name") == "Iron Wolf":
            score += 2.0
        scored_plays.append((score, action))

    scored_plays.sort(key=lambda item: item[0], reverse=True)
    for _, action in scored_plays:
        card_id = action.get("card_id", "")
        card = enemy_hand.get(card_id)
        if not card or card_id in used_cards:
            continue
        cost = int(card.get("cost", 0))
        if cost > remaining_mana:
            continue
        chosen.append(action)
        used_cards.add(card_id)
        remaining_mana -= cost

    if not chosen and face_attacks:
        chosen.extend(face_attacks[:2])
    if not chosen:
        return [{"type": "end_turn"}]
    return chosen
