# CLAUDE.md

Cloak is a PII-shielding proxy for LLM agents. User requests are redacted locally (PII replaced with context-aware aliases), sent to a remote LLM using only aliases, then real values are substituted back locally before execution. Hackathon prototype.

## Architecture

`User → Redaction → Negotiation ↔ Remote LLM → Sandboxing → Demo UI`

- **`src/redaction/`** — Local SLM detects PII, produces alias mappings. Never contacts the remote LLM.
- **`src/negotiation/`** — Only component that crosses the network. Sends redacted prompts; mediates info requests.
- **`src/sandboxing/`** — Substitutes real values back in, executes/displays result.
- **`demo/`** — TypeScript UI. Reads output files, never touches PII.

Components communicate via files. Schemas in README.md.

## Tech Stack

Python (`src/`), TypeScript (`demo/`), Claude Code SDK (remote LLM), Fireworks (local SLM), Pydantic for all schemas.

## Tooling

- `uv` for packages (never pip directly), `ruff` for lint/format, `ty` for type checking
- Always `export PATH="$HOME/.local/bin:$PATH"` before using `uv`

## Key Rules

- PII stripping MUST happen before any prompt reaches the remote LLM
- Redaction must not import networking/LLM code; negotiation must not import redaction internals
- Type hints on all signatures, Pydantic models for all schemas
- Aliases must be safe against naive string replacement (use prefixed aliases like `person_lawyer_1`, not common words)

## Git Workflow

- Branch structure: `main` → `shrey` → `shrey/feature-name`
- Use `/new-task` and `/finish-task` skills for worktree lifecycle
- Merge feature branches back to `shrey` autonomously; **always confirm before merging into `main`**
