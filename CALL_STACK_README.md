# Terminal Tactician Call Stack (Function to Function)

This guide traces the runtime flow starting from `main.py`, then follows every major function hop across files.

## 1) Startup Entrypoint

1. File: `main.py`
2. Function: `main()` imported from `terminal_tactician.main`
3. Next file: `terminal_tactician/main.py`
4. Function: `main()`
5. Branches:
   - `--console` passed -> `play_console()` in `terminal_tactician/tui/console.py`
   - default -> `run_textual_app()` in `terminal_tactician/tui/app.py`

## 2) Textual UI Path (Default)

1. File: `terminal_tactician/tui/app.py`
2. Function: `run_textual_app()`
3. Creates `TerminalTacticianApp()` and runs it.
4. `TerminalTacticianApp.__init__()`:
   - creates `RuleEngine` (`terminal_tactician/game_engine/rule_engine.py`)
   - creates `EnemyPlanner` (`terminal_tactician/llm_graph/graph.py`)
   - creates `GameState` via `RuleEngine.new_game()`
5. `on_input_submitted()` handles player command:
   - calls `MemoryTracker.note_player_command()` (`terminal_tactician/game_engine/memory/tracker.py`)
   - calls `RuleEngine.process_player_command()`
   - if player ends turn, calls `_run_enemy_turn()`

## 3) Console Path (`--console`)

1. File: `terminal_tactician/tui/console.py`
2. Function: `play_console()`
3. Loop:
   - reads command input
   - `MemoryTracker.note_player_command()`
   - `RuleEngine.process_player_command()`
   - on end-turn, runs enemy planning + execution flow (same planner/engine core as Textual)

## 4) Rule Engine Core Flow

File: `terminal_tactician/game_engine/rule_engine.py`

### Game initialization

1. `new_game()`
2. `draw_card()` for opening hands
3. `start_turn(state, "player", first_turn=True)`

### Per-turn control

1. Player commands enter `process_player_command()`
2. Command dispatch:
   - play -> `play_card()`
   - attack -> `attack()`
   - end -> caller handles turn swap
3. End turn transition:
   - `end_turn(state, "player")` -> starts enemy turn
   - `end_turn(state, "enemy")` -> starts player turn

### Enemy action application

1. `apply_enemy_plan(state, actions)`
2. For each planned action:
   - `play_card(...)` or `attack(...)`
   - stop on `end_turn`

## 5) Enemy Planner High-Level Flow

File: `terminal_tactician/llm_graph/graph.py`

1. `EnemyPlanner.plan_turn(state, valid_actions)`
2. Builds payload:
   - `snapshot_game(...)`
   - `retrieve_planner_citations(...)` (`terminal_tactician/llm_graph/knowledge.py`)
   - `tool_action_catalog(...)` (`terminal_tactician/llm_graph/knowledge.py`)
   - `MemoryTracker.retrieve(...)`
3. Executes planner pipeline:
   - langgraph compiled graph path from `_build_graph()`
   - or sequential fallback from `_run_pipeline()`
4. Returns `EnemyPlan` with `PlannedAction[]`

## 6) Planner Node Pipeline (File-to-File)

Node file: `terminal_tactician/llm_graph/nodes/pipeline.py`

Execution order:

1. `observe_board_node(payload)`
2. `evaluate_state_node(payload)`
3. `choose_strategy_node(planner, StrategyDecision, payload)`
4. `choose_move_node(planner, TacticalDecision, payload)`
5. `validate_move_node(planner, payload)`
6. `summarize_memory_node(payload)`

## 7) Strategy + Tactical Choice Internals

### Strategy node

`choose_strategy_node(...)`:

1. Checks `planner._structured_llm_available()`
2. If available:
   - builds strategy input
   - calls `planner._invoke_structured(...)`
3. If unavailable:
   - sets deterministic fallback strategy/reason

### Tactical node

`choose_move_node(...)`:

1. Checks structured availability
2. If unavailable -> `planner._heuristic_actions(payload)`
3. If available:
   - up to `MAX_LLM_MOVE_ATTEMPTS`
   - each attempt calls `planner._invoke_structured(...)`
   - validates using `planner._validate_candidate_actions(...)`
   - accepts first legal filtered sequence
   - otherwise records feedback and retries

### Validate node

`validate_move_node(...)`:

1. Calls `planner._validate_candidate_actions(...)`
2. If empty/invalid -> deterministic fallback via `planner._heuristic_actions(...)`

## 8) Planner Helper Wrappers and Leaf Functions

`graph.py` now keeps thin wrapper methods (for compatibility and tests), while implementations are split one-function-per-file in:

Directory: `terminal_tactician/llm_graph/nodes/planner_functions/`

Important mappings:

- `_validate_candidate_actions` -> `validate_candidate_actions.py`
- `_normalize_llm_action` -> `normalize_llm_action.py`
- `_rescue_actions_from_intent` -> `rescue_actions_from_intent.py`
- `_filter_action_sequence_resources` -> `filter_action_sequence_resources.py`
- `_invoke_structured` -> `invoke_structured.py`
- `_heuristic_actions` -> `heuristic_actions.py`
- `_rescue_action` -> `rescue_action.py`
- `_format_llm_error` -> `format_llm_error.py`
- parsing/log helpers are each isolated in their own file

This means you can read one behavior at a time by opening each file directly.

## 9) End-to-End Enemy Turn Sequence (Practical Trace)

1. UI: `_run_enemy_turn()` (Textual) or console enemy block
2. Engine: `end_turn(state, "player")`
3. Engine: `get_valid_actions(state, "enemy")`
4. Planner: `plan_turn(state, valid_actions)`
5. Nodes: `observe -> evaluate -> choose_strategy -> choose_move -> validate -> summarize`
6. Engine: `apply_enemy_plan(state, plan.actions)`
7. Engine: `end_turn(state, "enemy")` if no winner
8. Memory: `summarize_if_due(state)`

## 10) Quick "What Should I Read First?"

1. `main.py`
2. `terminal_tactician/main.py`
3. `terminal_tactician/tui/app.py` (or `terminal_tactician/tui/console.py`)
4. `terminal_tactician/game_engine/rule_engine.py`
5. `terminal_tactician/llm_graph/graph.py`
6. `terminal_tactician/llm_graph/nodes/pipeline.py`
7. `terminal_tactician/llm_graph/nodes/planner_functions/*`
8. `terminal_tactician/game_engine/memory/tracker.py`
