#!/usr/bin/env python3
"""Cloak — full pipeline entry point.

Runs the real redaction -> negotiation -> sandboxing pipeline end-to-end.
Requires API keys in .env (HF_TOKEN, ANTHROPIC_API_KEY, GEMINI_API_KEY).

Usage:
    uv run python run.py "Draft an email to Sarah Chen at sarah.chen@acme.com asking for a raise."
    uv run python run.py                  # interactive prompt
"""

from __future__ import annotations

import json
import sys

from src.negotiation.config import NegotiationConfig
from src.negotiation.orchestrator import run_negotiation
from src.negotiation.schemas import AliasMap, RedactedRequest
from src.negotiation.user_input import cli_user_input
from src.redaction import redact
from src.sandboxing.runner import UnsafeCodeError, check_and_run
from src.sandboxing.scanner import print_report

# ---------------------------------------------------------------------------
# Pretty printing
# ---------------------------------------------------------------------------

GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
DIM = "\033[2m"
BOLD = "\033[1m"
RESET = "\033[0m"


def header(text: str) -> None:
    print(f"\n{BOLD}{CYAN}{'=' * 60}")
    print(f"  {text}")
    print(f"{'=' * 60}{RESET}\n")


def stage(num: int, text: str) -> None:
    print(f"\n{BOLD}{YELLOW}  [{num}/3] {text}{RESET}")


def info(label: str, text: str) -> None:
    print(f"  {DIM}{label}:{RESET} {text}")


def ok(text: str) -> None:
    print(f"  {GREEN}✓{RESET} {text}")


def warn(text: str) -> None:
    print(f"  {YELLOW}!{RESET} {text}")


def err(text: str) -> None:
    print(f"  {RED}✗{RESET} {text}")


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------


def _redaction_to_negotiation_alias_map(redaction_map) -> AliasMap:
    m = AliasMap()
    for alias, value in redaction_map.alias_to_value.items():
        m.add_mapping(alias, value)
    return m


def run_pipeline(prompt: str) -> None:
    header("CLOAK PIPELINE")
    info("Input", prompt)

    # --- Stage 1: Redaction (HuggingFace) ---
    stage(1, "REDACTION — detecting PII via HuggingFace SLM")

    alias_map, redacted = redact(prompt)

    info("Redacted", redacted.redacted_text)
    info("Aliases", json.dumps(alias_map.alias_to_value, indent=2))

    if len(alias_map.alias_to_value) == 0:
        warn("No PII detected — prompt passes through as-is")
    else:
        ok(f"{len(alias_map.alias_to_value)} PII item(s) redacted")

    # Verify no PII in redacted text
    for real_value in alias_map.value_to_alias:
        if real_value in redacted.redacted_text:
            err(f"PII leak in redacted text: '{real_value}'")

    # --- Stage 2: Negotiation (Anthropic + HuggingFace gatekeeper) ---
    stage(2, "NEGOTIATION — sending redacted prompt to remote LLM")

    config = NegotiationConfig()
    neg_alias_map = _redaction_to_negotiation_alias_map(alias_map)

    neg_request = RedactedRequest(
        redacted_text=redacted.redacted_text,
        system_instructions=redacted.system_instructions,
        alias_names=redacted.alias_names,
    )

    payload = run_negotiation(
        redacted_request=neg_request,
        alias_map=neg_alias_map,
        original_request=prompt,
        config=config,
        user_input_fn=cli_user_input,
        verbose=True,
    )

    print()
    info("Response (aliased)", payload.response_text)
    if payload.action_script:
        info("Action script (aliased)", payload.action_script)

    # Check the LLM didn't get real values back
    for real_value in neg_alias_map.value_to_alias:
        if real_value in payload.response_text:
            # This is fine — the LLM shouldn't know them, but if gatekeeper
            # released info it might appear. Flag but don't block.
            warn(f"Real value '{real_value}' appears in LLM response")

    ok("Negotiation complete")

    # --- Stage 3: Sandboxing (Gemini) + Unredaction ---
    stage(3, "SANDBOXING + UNREDACTION")

    # Unredact the text response
    final_text = payload.alias_map.unredact(payload.response_text)

    print()
    info("Final response", final_text)

    if payload.action_script:
        print()
        info("Action script (aliased)", payload.action_script)

        try:
            result = check_and_run(
                payload.action_script,
                payload.alias_map.alias_to_value,
            )
            ok("Safety scan passed — code executed")
            if result is not None:
                info("Code result", str(result))
        except UnsafeCodeError as e:
            err(f"Safety scan BLOCKED the code: {e.report.summary}")
            print_report(e.report)
            final_script = payload.alias_map.unredact(payload.action_script)
            info("Unredacted script (not executed)", final_script)
    else:
        ok("No action script — text-only response")

    # --- Summary ---
    header("DONE")
    info("Aliases used", ", ".join(payload.alias_map.alias_to_value.keys()) or "(none)")
    if payload.alias_map.alias_to_value:
        info("Alias map", json.dumps(payload.alias_map.alias_to_value, indent=2))


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    if len(sys.argv) > 1:
        prompt = " ".join(sys.argv[1:])
    else:
        header("CLOAK — PII-shielding proxy for LLM agents")
        print("  Enter your prompt (with real PII). Cloak will redact it,")
        print("  send it to the LLM, and restore your values locally.\n")
        prompt = input(f"  {BOLD}Prompt:{RESET} ").strip()
        if not prompt:
            print("  Empty prompt. Exiting.")
            return

    run_pipeline(prompt)


if __name__ == "__main__":
    main()
