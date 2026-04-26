from __future__ import annotations

from rich.console import Console

from terminal_tactician.game_engine.cards.loader import CardLibrary
from terminal_tactician.game_engine.memory.tracker import MemoryTracker
from terminal_tactician.game_engine.rule_engine import RuleEngine
from terminal_tactician.llm_graph.graph import EnemyPlanner
from terminal_tactician.tui.renderer import render_enemy_panel, render_log_lines, render_player_panel, render_status_panel


def play_console() -> None:
    console = Console()
    library = CardLibrary()
    memory = MemoryTracker()
    engine = RuleEngine(library)
    planner = EnemyPlanner(memory)
    state = engine.new_game()
    state.ai_status = planner.initial_ai_status()
    state.ai_max_attempts = planner.MAX_LLM_MOVE_ATTEMPTS

    while not state.winner:
        console.clear()
        console.print(render_enemy_panel(state))
        console.print(*render_log_lines(state), sep="\n")
        console.print(render_player_panel(state))
        console.print(render_status_panel(state))
        command = console.input("[bold #a07adf]> [/]")
        memory.note_player_command(command)
        should_end, message = engine.process_player_command(state, command)
        state.pending_status = message
        if should_end and not state.winner:
            engine.end_turn(state, "player")
            valid_actions = engine.get_valid_actions(state, "enemy")
            plan = planner.plan_turn(state, valid_actions)
            state.ai_status = plan.ai_status
            state.enemy_reasoning = plan.reason
            state.ai_attempts = plan.llm_attempts
            state.ai_max_attempts = plan.llm_max_attempts
            for entry in plan.llm_logs:
                engine.log(state, "system", entry)
            engine.log(state, "enemy", f"Voss chooses {plan.strategy}: {plan.reason}")
            engine.apply_enemy_plan(state, plan.actions)
            if not state.winner:
                engine.end_turn(state, "enemy")
                summary = memory.summarize_if_due(state)
                if summary:
                    engine.log(state, "system", f"Memory: {summary}")
    console.print(f"[bold]{state.pending_status}[/bold]")
