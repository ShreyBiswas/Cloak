# Sandboxing

Adversarial safety scanner for aliased LLM-generated code.

## How it works

1. Reads a `code.txt` file containing code produced by the remote LLM, with PII replaced by aliases (e.g. `url_portfolio_1`, `person_lawyer_1`).
2. Sends the code to **Gemini** (an independent LLM provider with no interest in helping the original LLM's potential malicious intent) with a security-auditor system prompt.
3. Gemini returns a structured safety verdict.
4. The verdict is written to `safety_report.json`.

## Input

`code.txt` — aliased code from the negotiation layer. Aliases follow the pattern `<category>_<description>_<index>` and are not valid Python identifiers; the scanner accounts for this.

## Output schema — `SafetyReport`

```json
{
  "is_safe": true,
  "risk_level": "low",
  "issues": [
    {
      "severity": "low | medium | high | critical",
      "description": "Human-readable description of the issue"
    }
  ],
  "summary": "One or two sentence plain-English summary.",
  "recommendation": "allow | block | review"
}
```

| Field | Type | Description |
|---|---|---|
| `is_safe` | bool | `true` if no significant risks were found |
| `risk_level` | enum | Overall risk: `low`, `medium`, `high`, `critical` |
| `issues` | list | Individual issues with per-issue severity |
| `summary` | str | Plain-English summary of findings |
| `recommendation` | enum | `allow` — safe to proceed; `block` — do not execute; `review` — needs human review |

## Usage

```bash
# Default paths: reads code.txt, writes safety_report.json
uv run python -m src.sandboxing.scanner

# Custom paths
uv run python -m src.sandboxing.scanner --code path/to/code.txt --output path/to/report.json
```

Requires `GEMINI_API_KEY` to be set in `.env` or the environment.
