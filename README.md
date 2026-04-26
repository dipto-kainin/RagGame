# Terminal Tactician

Terminal Tactician is a terminal-first card battler built from the supplied PRD and gothic TUI mockup. The rules stay deterministic in Python, while the enemy turn planner uses a LangGraph-style pipeline and can call Groq with a `GROQ_API_KEY` for structured move selection.

## What is in this MVP

- 20-card fixed decks with units, spells, and support/secrets
- Deterministic rule engine with mana, draw, combat, taunt, spellpower, secrets, fatigue, and win detection
- Session-scoped retrieval memory that summarizes player tendencies and feeds them back into the enemy planner
- Textual TUI with four persistent panels that mirror the PRD layout
- Rich console fallback so the game still runs if `textual` is not installed yet

## Run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export GROQ_API_KEY=your_key_here
export GROQ_MODEL=openai/gpt-oss-120b
python3 main.py
```

If you want to run without Textual:

```bash
python3 main.py --console
```

## Command Cheatsheet

- `h` or `hand`
- `b` or `board`
- `i 1` or `inspect 1`
- `p 1` or `play 1`
- `p 1 e1` or `play 1 e1`
- `p 1 enemy` or `play 1 enemy`
- `p 1 self` or `play 1 self`
- `a 1 e1` or `attack 1 e1`
- `a 1 enemy` or `attack 1 enemy`
- `i enemy` or `i self`
- `e` or `end`
- `q` or `quit`
- `?` or `help`
- `? p`, `? a`, `? i`, etc. for command-specific help

Board labels:

- `u1` to `u4` are your board units/supports
- `e1` to `e4` are enemy board units/supports
- `self` is your origin
- `enemy` is the enemy origin
- `sO` and `eO` still work as legacy aliases

## Architecture

- [terminal_tactician/game_engine/rule_engine.py](/home/kainin/Desktop/Projects/RagGame/terminal_tactician/game_engine/rule_engine.py)
  Deterministic rules and validation
- [terminal_tactician/llm_graph/graph.py](/home/kainin/Desktop/Projects/RagGame/terminal_tactician/llm_graph/graph.py)
  LangGraph-compatible enemy planner plus Groq structured output
- [terminal_tactician/game_engine/memory/tracker.py](/home/kainin/Desktop/Projects/RagGame/terminal_tactician/game_engine/memory/tracker.py)
  Retrieval-style player-pattern memory
- [terminal_tactician/tui/app.py](/home/kainin/Desktop/Projects/RagGame/terminal_tactician/tui/app.py)
  Textual app shell

## Notes

- If `langgraph` is not installed, the planner runs the same nodes sequentially.
- If `GROQ_API_KEY` is missing or Groq is unavailable, the enemy falls back to a deterministic tactical heuristic instead of crashing.
- The command panel shows a live `AI:` indicator so you can see whether the current enemy planner is using Groq or deterministic fallback mode.

## Call Stack Guide

- See `CALL_STACK_README.md` for full file-to-file and function-to-function flow starting from `main.py`.
