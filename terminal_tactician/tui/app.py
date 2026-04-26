from __future__ import annotations

import asyncio

from terminal_tactician.game_engine.cards.loader import CardLibrary
from terminal_tactician.game_engine.memory.tracker import MemoryTracker
from terminal_tactician.game_engine.rule_engine import RuleEngine
from terminal_tactician.llm_graph.graph import EnemyPlanner
from terminal_tactician.tui.renderer import render_enemy_panel, render_log_lines, render_player_panel, render_status_panel

try:  # pragma: no cover - UI dependency
    from textual.app import App, ComposeResult
    from textual.containers import Vertical
    from textual.screen import ModalScreen
    from textual.widgets import Input, RichLog, Static
    TEXTUAL_AVAILABLE = True
except ImportError:  # pragma: no cover - optional runtime dependency
    App = object
    ComposeResult = object
    Vertical = object
    ModalScreen = object
    Input = RichLog = Static = object
    TEXTUAL_AVAILABLE = False


if TEXTUAL_AVAILABLE:

    class MatchOverModal(ModalScreen[None]):  # pragma: no cover - exercised manually
        def __init__(self, message: str) -> None:
            super().__init__()
            self.message = message

        def compose(self) -> ComposeResult:
            yield Vertical(
                Static("Match Finished", id="game-over-title"),
                Static(self.message, id="game-over-message"),
                Static("Press any key to close.", id="game-over-hint"),
                id="game-over-box",
            )

        def on_key(self) -> None:
            self.app.exit()

    class TerminalTacticianApp(App):  # pragma: no cover - exercised manually
        CSS = """
        Screen {
            background: #07050f;
            color: #d7c8ee;
        }

        #root {
            layout: vertical;
            height: 1fr;
            padding: 1 2;
        }

        #enemy, #player, #status {
            height: auto;
            margin-bottom: 1;
        }

        #log {
            height: 1fr;
            border: solid #1a1028;
            background: #06040d;
            margin-bottom: 1;
        }

        Input {
            border: solid #2a1a3a;
            background: #06040d;
            color: #d7c8ee;
        }

        MatchOverModal {
            align: center middle;
            background: rgba(4, 2, 8, 0.75);
        }

        #game-over-box {
            width: 60;
            height: auto;
            padding: 1 2;
            border: thick #c46a6a;
            background: #140912;
        }

        #game-over-title {
            content-align: center middle;
            text-style: bold;
            color: #f2c6c6;
            margin-bottom: 1;
        }

        #game-over-message {
            content-align: center middle;
            color: #d8c7ea;
            margin-bottom: 1;
        }

        #game-over-hint {
            content-align: center middle;
            color: #9c86bd;
        }
        """

        BINDINGS = [("ctrl+c", "quit", "Quit")]

        def __init__(self) -> None:
            super().__init__()
            library = CardLibrary()
            self.memory = MemoryTracker()
            self.engine = RuleEngine(library)
            self.planner = EnemyPlanner(self.memory)
            self.state = self.engine.new_game()
            self.state.ai_status = self.planner.initial_ai_status()
            self.state.ai_max_attempts = self.planner.MAX_LLM_MOVE_ATTEMPTS
            self._game_over_popup_shown = False

        def compose(self) -> ComposeResult:
            yield Vertical(
                Static(id="enemy"),
                RichLog(id="log", wrap=True, auto_scroll=True, highlight=False),
                Static(id="player"),
                Static(id="status"),
                Input(placeholder="p 1 e1 | p 1 enemy | a 1 enemy | ?", id="command"),
                id="root",
            )

        def on_mount(self) -> None:
            if self.size.width < 80 or self.size.height < 24:
                self.state.pending_status = "Terminal is below 80x24. Layout may degrade."
            self._refresh_panels()
            self.query_one(Input).focus()

        async def on_input_submitted(self, event: Input.Submitted) -> None:
            if self.state.winner:
                self._show_game_over_popup()
                return
            command = event.value.strip()
            event.input.value = ""
            self.memory.note_player_command(command)
            should_end, message = self.engine.process_player_command(self.state, command)
            self.state.pending_status = message
            self._refresh_panels()
            if should_end and not self.state.winner:
                await self._run_enemy_turn()
            if self.state.winner:
                self.state.pending_status = self.state.pending_status or ("Victory." if self.state.winner == "player" else "Defeat.")
                self._refresh_panels()
                self._show_game_over_popup()

        async def _run_enemy_turn(self) -> None:
            self.engine.end_turn(self.state, "player")
            self.state.pending_status = "Voss is thinking..."
            self._refresh_panels()
            valid_actions = self.engine.get_valid_actions(self.state, "enemy")
            plan = await asyncio.to_thread(self.planner.plan_turn, self.state, valid_actions)
            self.state.ai_status = plan.ai_status
            self.state.enemy_reasoning = plan.reason
            self.state.ai_attempts = plan.llm_attempts
            self.state.ai_max_attempts = plan.llm_max_attempts
            for entry in plan.llm_logs:
                self.engine.log(self.state, "system", entry)
            self.engine.log(self.state, "enemy", f"Voss chooses {plan.strategy}: {plan.reason}")
            self.engine.apply_enemy_plan(self.state, plan.actions)
            if not self.state.winner:
                self.engine.end_turn(self.state, "enemy")
                summary = self.memory.summarize_if_due(self.state)
                if summary:
                    self.engine.log(self.state, "system", f"Memory: {summary}")
            self._refresh_panels()
            self._show_game_over_popup()

        def _refresh_panels(self) -> None:
            self.query_one("#enemy", Static).update(render_enemy_panel(self.state))
            self.query_one("#player", Static).update(render_player_panel(self.state))
            self.query_one("#status", Static).update(render_status_panel(self.state))

            log_widget = self.query_one("#log", RichLog)
            log_widget.clear()
            for line in render_log_lines(self.state):
                log_widget.write(line)

        def _show_game_over_popup(self) -> None:
            if not self.state.winner or self._game_over_popup_shown:
                return
            result = "Victory" if self.state.winner == "player" else "Defeat"
            message = self.state.pending_status or f"{result}."
            self._game_over_popup_shown = True
            self.push_screen(MatchOverModal(message))


def run_textual_app() -> None:
    if not TEXTUAL_AVAILABLE:
        raise RuntimeError("Textual is not installed. Install requirements or use --console.")
    TerminalTacticianApp().run()
