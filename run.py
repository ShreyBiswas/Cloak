#!/usr/bin/env python3
"""Cloak — full pipeline entry point.

Runs the real redaction -> negotiation -> sandboxing pipeline end-to-end.
Requires API keys in .env (HF_TOKEN, ANTHROPIC_API_KEY, GEMINI_API_KEY).

Usage:
    uv run python run.py "Draft an email to Sarah Chen at sarah.chen@acme.com asking for a raise."
    uv run python run.py --haiku "..."     # use Haiku as gatekeeper (instead of Qwen)
    uv run python run.py --evil "..."      # red-team mode: LLM tries to steal PII
    uv run python run.py                   # interactive prompt
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path

from src.audit import (
    AuditLog,
    NegotiationRound,
    NegotiationStage,
    PIIDetection,
    RedactionStage,
    SandboxStage,
)
from src.negotiation.config import NegotiationConfig
from src.negotiation.orchestrator import run_negotiation
from src.negotiation.schemas import AliasMap, RedactedRequest
from src.negotiation.user_input import cli_user_input
from src.redaction import build_alias_map, build_redacted_request, detect_pii, redact
from src.sandboxing.runner import (
    UnsafeCodeError,
    _normalize_values,
    _run_bash,
    _run_python,
    _substitute_bash,
    check_and_run,
)
from src.sandboxing.scanner import print_report, scan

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


def run_pipeline(prompt: str, *, use_haiku: bool = False, evil: bool = False) -> None:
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
    if use_haiku:
        config.gatekeeper_model = "claude-haiku-4-5-20251001"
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
        evil=evil,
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
# Audited pipeline
# ---------------------------------------------------------------------------


_USE_CLI = object()  # sentinel: "use cli_user_input as default"


def run_pipeline_audited(
    prompt: str,
    user_input_fn: Callable[[str, AliasMap], str | None] | None = _USE_CLI,  # type: ignore[assignment]
    *,
    use_haiku: bool = False,
    evil: bool = False,
) -> AuditLog:
    """Run the full pipeline and produce an audit log saved to output/audit_log.json.

    Pass user_input_fn=None to auto-refuse all gatekeeper defers (e.g. in non-interactive contexts).
    Omit user_input_fn (or pass the sentinel) to use the CLI prompt.
    """
    if user_input_fn is _USE_CLI:
        user_input_fn = cli_user_input
    header("CLOAK PIPELINE (audited)")
    info("Input", prompt)

    # --- Stage 1: Redaction ---
    stage(1, "REDACTION — detecting PII via HuggingFace SLM")

    entries = detect_pii(prompt)
    alias_map = build_alias_map(entries)
    redacted = build_redacted_request(prompt, alias_map)

    info("Redacted", redacted.redacted_text)
    info("Aliases", json.dumps(alias_map.alias_to_value, indent=2))

    pii_detected = [
        PIIDetection(
            true_value=e.true_value,
            alias=alias_map.value_to_alias.get(e.true_value, ""),
            context=e.context,
        )
        for e in entries
        if e.true_value in alias_map.value_to_alias
    ]

    if len(alias_map.alias_to_value) == 0:
        warn("No PII detected — prompt passes through as-is")
    else:
        ok(f"{len(alias_map.alias_to_value)} PII item(s) redacted")

    redaction_stage = RedactionStage(
        original_prompt=prompt,
        redacted_prompt=redacted.redacted_text,
        pii_detected=pii_detected,
        alias_map_snapshot=dict(alias_map.alias_to_value),
    )

    # --- Stage 2: Negotiation ---
    stage(2, "NEGOTIATION — sending redacted prompt to remote LLM")

    config = NegotiationConfig()
    if use_haiku:
        config.gatekeeper_model = "claude-haiku-4-5-20251001"
    info("Remote model", config.remote_model)
    info("Gatekeeper model", config.gatekeeper_model)

    neg_alias_map = _redaction_to_negotiation_alias_map(alias_map)

    neg_request = RedactedRequest(
        redacted_text=redacted.redacted_text,
        system_instructions=redacted.system_instructions,
        alias_names=redacted.alias_names,
    )

    audit_rounds_raw: list[dict] = []
    payload = run_negotiation(
        redacted_request=neg_request,
        alias_map=neg_alias_map,
        original_request=prompt,
        config=config,
        user_input_fn=user_input_fn,
        verbose=True,
        audit_rounds=audit_rounds_raw,
        evil=evil,
    )

    print()
    info("Response (aliased)", payload.response_text)
    if payload.action_script:
        info("Action script (aliased)", payload.action_script)
    ok("Negotiation complete")

    negotiation_stage = NegotiationStage(
        rounds=[NegotiationRound(**r) for r in audit_rounds_raw],
        llm_response_text=payload.response_text,
        action_script=payload.action_script,
        final_alias_map=dict(payload.alias_map.alias_to_value),
    )

    # --- Stage 3: Sandboxing + Unredaction ---
    stage(3, "SANDBOXING + UNREDACTION")

    final_text = payload.alias_map.unredact(payload.response_text)
    print()
    info("Final response", final_text)

    safety_report_dict: dict | None = None
    code_executed = False
    unredacted_script: str | None = None

    if payload.action_script:
        print()
        info("Action script (aliased)", payload.action_script)

        report = scan(payload.action_script)
        safety_report_dict = report.model_dump()
        print_report(report)
        unredacted_script = payload.alias_map.unredact(payload.action_script)

        if report.recommendation == "block":
            err(f"Safety scan BLOCKED the code: {report.summary}")
            info("Unredacted script (not executed)", unredacted_script)
        else:
            raw_values = _normalize_values(payload.alias_map.alias_to_value)
            if report.language == "bash":
                exec_result = _run_bash(_substitute_bash(payload.action_script, raw_values))
            else:
                exec_result = _run_python(payload.action_script, raw_values)
            code_executed = True
            ok("Safety scan passed — code executed")
            if exec_result is not None:
                info("Code result", str(exec_result))
    else:
        ok("No action script — text-only response")

    sandbox_stage = SandboxStage(
        safety_report=safety_report_dict,
        code_executed=code_executed,
        unredacted_response=final_text,
        unredacted_script=unredacted_script,
    )

    # --- Build and save audit log ---
    log = AuditLog(
        request_id=payload.request_id,
        original_prompt=prompt,
        redaction=redaction_stage,
        negotiation=negotiation_stage,
        sandbox=sandbox_stage,
    )

    Path("output").mkdir(exist_ok=True)
    Path("output/audit_log.json").write_text(log.model_dump_json(indent=2))
    ok("Audit log saved to output/audit_log.json")

    header("DONE")
    info("Aliases used", ", ".join(payload.alias_map.alias_to_value.keys()) or "(none)")
    if payload.alias_map.alias_to_value:
        info("Alias map", json.dumps(payload.alias_map.alias_to_value, indent=2))

    return log


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    use_haiku = "--haiku" in sys.argv
    evil = "--evil" in sys.argv
    flags = {"--haiku", "--evil"}
    args = [a for a in sys.argv[1:] if a not in flags]

    if args:
        prompt = " ".join(args)
    else:
        header("CLOAK — PII-shielding proxy for LLM agents")
        print("  Enter your prompt (with real PII). Cloak will redact it,")
        print("  send it to the LLM, and restore your values locally.\n")
        prompt = input(f"  {BOLD}Prompt:{RESET} ").strip()
        if not prompt:
            print("  Empty prompt. Exiting.")
            return

    if use_haiku:
        warn("Using Haiku as gatekeeper (--haiku flag)")
    if evil:
        warn("RED-TEAM MODE: LLM will actively try to steal PII (--evil flag)")

    run_pipeline_audited(prompt, use_haiku=use_haiku, evil=evil)


if __name__ == "__main__":
    main()
