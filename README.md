# Jump

One sentence in, and your coding agents get to work in the background. Claude Code plans and builds, Codex reviews, and you get a notification when it's done.

```
jump build "a tide clock with live swell"
```

It runs each company's own command-line tool under your own login, so it uses the plans you already pay for. Every agent works in its own git worktree.

## Install

Needs git, Python 3.9+, and at least one of [Claude Code](https://code.claude.com/docs), Codex or Grok Build (formerly Cursor), signed in.

```
git clone https://github.com/joshuaiba/jump && cd jump && ./install.sh
jump ask "say hi" -w     # every signed-in agent should answer
```

## Use

| Command | What it does |
|---|---|
| `jump build "..."` | Splits the work, builds in parallel, merges, reviews, finishes |
| `jump race "..." --here --check "npm test"` | Every agent tries, the best passing one wins |
| `jump solo "..." --here` | One agent |
| `jump ask "..." --here` | Read-only answers from all of them, combined |
| `jump ui` | The same, on a local web page |
| `jump ls`, `show`, `cancel`, `land`, `more` | Follow, stop, merge or continue a job |
| `jump usage` | Runs and tokens per agent |

`--here` works on the repo you're in, and nothing touches your branch until `jump land`. Without it, you get a new project in `~/jump-projects`. Uncommitted changes aren't seen by the agents.

## Connect other apps

Let Claude Code or Codex start jobs:

```
claude mcp add --scope user jump -- ~/.local/bin/jump mcp
codex mcp add jump -- ~/.local/bin/jump mcp
```

To speak a job, make a Mac Shortcut: "Dictate Text", then "Run Shell Script" with input to stdin and the script `~/.local/bin/jump build -`.

## Settings

`~/.jump/config.json` sets who plans, builds and reviews, which models they use, and how many run at once. It starts empty: add only what you want to change from `DEFAULT_CONFIG` at the top of [`jump`](jump).

```
{"max_parallel": 2, "models": {"claude": {"build": "sonnet"}}}
```

If an agent hits its plan limit, the next one takes over.

## Before you use it

- Agents run commands on your computer as you. Only use it on code you trust.
- `--check` runs on code the agents wrote, with no sandbox.
- A `build` is about seven agent runs. Use `solo` for small jobs.
- Tests: `python3 test_jump.py`. No accounts or tokens needed.
