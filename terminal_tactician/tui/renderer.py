from __future__ import annotations

from rich.columns import Columns
from rich.console import Group
from rich.panel import Panel
from rich.text import Text

from terminal_tactician.game_engine.state import CardInstance, GameState


def render_enemy_panel(state: GameState):
    enemy = state.players["enemy"]
    sections = [
        _hero_line("enemy", enemy.hero.name, enemy.hero.hero_class, enemy.hero.hp, enemy.hero.max_hp, enemy.mana, enemy.max_mana, len(enemy.deck)),
        Text("Enemy Hand", style="bold #6a557c"),
        _render_card_strip(enemy.hand, prefix="h", enemy_view=True, zone="hand"),
        Text("Enemy Board", style="bold #6a557c"),
        _render_card_strip(enemy.board, prefix="e", enemy_view=True, zone="board"),
    ]
    return Panel(Group(*sections), title="Enemy", border_style="#4a1a1a", style="on #120a0a", padding=(0, 1))


def render_player_panel(state: GameState):
    player = state.players["player"]
    sections = [
        _hero_line("player", player.hero.name, player.hero.hero_class, player.hero.hp, player.hero.max_hp, player.mana, player.max_mana, len(player.deck)),
        Text("Your Board", style="bold #6a557c"),
        _render_card_strip(player.board, prefix="u", enemy_view=False, zone="board"),
        Text("Your Hand", style="bold #6a557c"),
        _render_card_strip(player.hand, prefix="", enemy_view=False, zone="hand"),
    ]
    return Panel(Group(*sections), title="Player", border_style="#2a1a4a", style="on #0a080f", padding=(0, 1))


def render_status_panel(state: GameState):
    reason = state.enemy_reasoning or "No enemy reasoning yet."
    lines = [
        Text(state.pending_status, style="bold #b8a6d9"),
        Text(state.ai_status, style="#73b374"),
        Text(f"LLM attempts: {state.ai_attempts}/{state.ai_max_attempts}", style="#7f9fcf"),
        Text(f"Enemy plan: {reason}", style="#9b82c7"),
        Text("Commands: p 1 e1 | p 1 enemy | a 1 enemy | i enemy | i self | b | h | e | q | ? p", style="#6d5a8f"),
    ]
    return Panel(Group(*lines), title="Command", border_style="#2a1a3a", style="on #06040d")


def render_log_lines(state: GameState) -> list[Text]:
    color_map = {
        "player": "#8a6acf",
        "enemy": "#cf6a6a",
        "spell": "#af5acf",
        "system": "#8d81a5",
    }
    return [Text(entry.text, style=color_map.get(entry.side, "#d0c0e0")) for entry in state.event_log]


def _hero_line(side: str, name: str, hero_class: str, hp: int, max_hp: int, mana: int, max_mana: int, deck_size: int) -> Text:
    accent = "#d46a6a" if side == "enemy" else "#a07adf"
    text = Text()
    prefix = "☠ " if side == "enemy" else "✦ "
    text.append(f"{prefix}{name}", style=f"bold {accent}")
    text.append(f" · {hero_class}", style="#887099")
    text.append(f"    HP {hp}/{max_hp}", style=f"bold {accent}")
    text.append(f"    Mana {_mana_pips(mana, max_mana)}", style="#7c5cc8")
    text.append(f"    deck {deck_size}", style="#5d4b7e")
    return text


def _render_card_strip(cards: list[CardInstance], prefix: str, enemy_view: bool, zone: str):
    if not cards:
        return Text("[empty slot]", style="#3f3353")
    card_renders = [
        _render_card(card, index=index, prefix=prefix, enemy_view=enemy_view, zone=zone)
        for index, card in enumerate(cards, start=1)
    ]
    return Columns(card_renders, expand=True, equal=True, padding=(0, 1))


def _render_card(card: CardInstance, index: int, prefix: str, enemy_view: bool, zone: str) -> Panel:
    label = f"{prefix}{index}" if prefix else str(index)
    kind = card.kind.upper()
    mana = f"Mana {card.cost}"
    line_1 = Text.assemble((f"{label} ", "bold #e0d0f2"), (card.name, f"bold {_card_color(card)}"))
    line_2 = Text.assemble((kind, _muted_for_card(card)), ("  ", ""), (mana, "#b8a3db"))
    if card.is_unit:
        status = []
        if card.has_taunt:
            status.append("Taunt")
        if zone == "board" and card.exhausted:
            status.append("Spent")
        if zone == "board" and card.ready and not card.exhausted:
            status.append("Ready")
        status_text = " · ".join(status) if status else "Unit"
        line_3 = Text.assemble(
            (f"ATK {card.current_attack}", "#cf8a4a"),
            ("  ", ""),
            (f"HP {card.health}", "#66cf86"),
            ("  ", ""),
            (status_text, "#8f79b4"),
        )
    else:
        stats = "ATK --  HP --"
        detail = "Secret" if card.secret else _truncate(card.text, 14)
        line_3 = Text.assemble((stats, "#7f6d99"), ("  ", ""), (detail, "#8f79b4"))

    style, border = _card_styles(card, enemy_view)
    return Panel(
        Group(line_1, line_2, line_3),
        border_style=border,
        style=style,
        padding=(0, 1),
    )


def _card_styles(card: CardInstance, enemy_view: bool) -> tuple[str, str]:
    if enemy_view:
        if card.kind == "unit":
            return ("on #110808", "#6a2020")
        if card.kind == "spell":
            return ("on #140812", "#7a3370")
        return ("on #110c08", "#7d5a22")
    if card.kind == "unit":
        return ("on #090b14", "#3a5a8a")
    if card.kind == "spell":
        return ("on #0d0811", "#6a3f9a")
    return ("on #081108", "#2f7a36")


def _card_color(card: CardInstance) -> str:
    if card.kind == "unit":
        return "#7aaacf"
    if card.kind == "spell":
        return "#cf9adf"
    return "#80d080"


def _muted_for_card(card: CardInstance) -> str:
    if card.kind == "unit":
        return "#6e8eb9"
    if card.kind == "spell":
        return "#b27cc6"
    return "#73b374"


def _truncate(value: str, size: int) -> str:
    if len(value) <= size:
        return value
    return value[: max(0, size - 1)] + "…"


def _mana_pips(mana: int, max_mana: int) -> str:
    pips = []
    for index in range(max(max_mana, 1)):
        pips.append("●" if index < mana else "○")
    return "".join(pips)
