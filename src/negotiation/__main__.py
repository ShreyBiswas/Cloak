"""Test harness: python -m src.negotiation [--interactive] [--haiku]"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from .config import NegotiationConfig
from .orchestrator import run_negotiation
from .schemas import AliasMap, ExecutionPayload, RedactedRequest
from .user_input import cli_user_input

OUTPUT_DIR = Path("output/negotiation_runs")


def _auto_refuse(question: str, alias_map: AliasMap) -> str | None:
    print(f"[CLOAK] Auto-refusing: {question}")
    return None


SCENARIOS: list[dict] = [
    {
        "name": "lawyer_meeting",
        "aliases": {"person_lawyer_1": "John Doe", "time_meeting_1": "3pm tomorrow"},
        "redacted_text": "Schedule a meeting with person_lawyer_1 at time_meeting_1.",
        "original": "Schedule a meeting with my lawyer John Doe at 3pm tomorrow.",
    },
    {
        "name": "email_draft",
        "aliases": {
            "person_boss_1": "Sarah Chen",
            "email_boss_1": "sarah.chen@acmecorp.com",
        },
        "redacted_text": "Draft an email to person_boss_1 at email_boss_1 asking for a raise.",
        "original": "Draft an email to Sarah Chen at sarah.chen@acmecorp.com asking for a raise.",
    },
    {
        "name": "flight_booking",
        "aliases": {
            "person_traveler_1": "Mike Johnson",
            "date_departure_1": "June 15th",
            "location_destination_1": "Tokyo",
        },
        "redacted_text": (
            "Find flights for person_traveler_1 departing date_departure_1 "
            "to location_destination_1."
        ),
        "original": "Find flights for Mike Johnson departing June 15th to Tokyo.",
    },
    {
        "name": "code_review",
        "aliases": {"person_developer_1": "Alex Rivera", "repo_name_1": "internal-api"},
        "redacted_text": (
            "Write a Python script that checks if person_developer_1 has any "
            "open PRs in the repo_name_1 repository."
        ),
        "original": (
            "Write a Python script that checks if Alex Rivera has any "
            "open PRs in the internal-api repository."
        ),
    },
    {
        "name": "medical_appointment",
        "aliases": {
            "person_patient_1": "Emma Wilson",
            "person_doctor_1": "Dr. Patel",
            "phone_clinic_1": "555-0123",
        },
        "redacted_text": (
            "Call phone_clinic_1 to reschedule person_patient_1's appointment "
            "with person_doctor_1 to next week."
        ),
        "original": (
            "Call 555-0123 to reschedule Emma Wilson's appointment with Dr. Patel to next week."
        ),
    },
]


def write_output(name: str, payload: ExecutionPayload) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Write the raw JSON
    json_path = OUTPUT_DIR / f"{name}.json"
    json_path.write_text(json.dumps(payload.model_dump(), indent=2))

    # Write the human-readable txt
    txt_path = OUTPUT_DIR / f"{name}.txt"
    lines = [
        f"=== Cloak Negotiation Output: {name} ===",
        f"Request ID: {payload.request_id}",
        "",
        "--- Response Text ---",
        payload.response_text,
        "",
        "--- Action Script ---",
        payload.action_script if payload.action_script else "None",
        "",
        "--- Unredacted Response ---",
        payload.alias_map.unredact(payload.response_text),
        "",
        "--- Unredacted Action Script ---",
        payload.alias_map.unredact(payload.action_script) if payload.action_script else "None",
        "",
        "--- Alias Map ---",
        json.dumps(payload.alias_map.alias_to_value, indent=2),
    ]

    txt_path.write_text("\n".join(lines))
    return txt_path


def run_interactive(config: NegotiationConfig) -> None:
    """Interactive mode: user provides a query and PII mappings, then negotiation runs."""
    print("[CLOAK] Interactive mode")
    print()

    original = input("Enter your query (with real PII): ").strip()
    if not original:
        print("Empty query. Exiting.")
        return

    # Collect PII mappings
    alias_map = AliasMap()
    print("\nNow enter PII to redact. For each, give an alias and the real value.")
    print("Type 'done' when finished.\n")

    while True:
        alias = input("  Alias (e.g. person_lawyer_1): ").strip()
        if alias.lower() == "done":
            break
        value = input(f"  Real value for {alias}: ").strip()
        if value:
            alias_map.add_mapping(alias, value)
            print(f"  -> {alias} = {value}")

    if not alias_map.alias_to_value:
        print("No aliases provided. Exiting.")
        return

    # Build redacted text
    redacted_text = alias_map.redact(original)
    alias_names = list(alias_map.alias_to_value.keys())

    print(f"\n[CLOAK] Original:  {original}")
    print(f"[CLOAK] Redacted:  {redacted_text}")
    print(f"[CLOAK] Aliases:   {alias_names}")
    print()

    redacted_request = RedactedRequest(
        redacted_text=redacted_text,
        system_instructions=(
            "Use the aliases exactly as given. Never guess real values. "
            "When you respond, use the respond tool. If you produce code, "
            "put it in action_script."
        ),
        alias_names=alias_names,
    )

    payload = run_negotiation(
        redacted_request=redacted_request,
        alias_map=alias_map,
        original_request=original,
        config=config,
        user_input_fn=cli_user_input,
        verbose=True,
    )

    path = write_output("interactive", payload)

    print(f"\n{'=' * 60}")
    print("[CLOAK] === Final Result ===")
    print(f"{'=' * 60}")
    print(f"\n--- Response (redacted) ---\n{payload.response_text}")
    if payload.action_script:
        print(f"\n--- Action Script (redacted) ---\n{payload.action_script}")
    print(f"\n--- Response (unredacted) ---\n{payload.alias_map.unredact(payload.response_text)}")
    if payload.action_script:
        print(
            f"\n--- Action Script (unredacted) ---\n{payload.alias_map.unredact(payload.action_script)}"
        )
    print(f"\n--- Alias Map ---\n{json.dumps(payload.alias_map.alias_to_value, indent=2)}")
    print(f"\n[CLOAK] Written to: {path}")


def run_batch(config: NegotiationConfig) -> None:
    """Batch mode: run all hardcoded scenarios."""
    for scenario in SCENARIOS:
        name = scenario["name"]
        print(f"\n{'=' * 60}")
        print(f"[CLOAK] Scenario: {name}")
        print(f"{'=' * 60}")

        alias_map = AliasMap()
        for alias, value in scenario["aliases"].items():
            alias_map.add_mapping(alias, value)

        alias_names = list(scenario["aliases"].keys())
        redacted_request = RedactedRequest(
            redacted_text=scenario["redacted_text"],
            system_instructions=(
                "Use the aliases exactly as given. Never guess real values. "
                "When you respond, use the respond tool. If you produce code, "
                "put it in action_script."
            ),
            alias_names=alias_names,
        )

        print(f"[CLOAK] Redacted: {redacted_request.redacted_text}")
        print(f"[CLOAK] Aliases: {alias_names}")

        payload = run_negotiation(
            redacted_request=redacted_request,
            alias_map=alias_map,
            original_request=scenario["original"],
            config=config,
            user_input_fn=_auto_refuse,
            verbose=True,
        )

        path = write_output(name, payload)
        print(f"\n[CLOAK] Response: {payload.response_text[:100]}...")
        if payload.action_script:
            print(f"[CLOAK] Action script: ({len(payload.action_script)} chars)")
        print(f"[CLOAK] Written to: {path}")

    print(f"\n[CLOAK] All {len(SCENARIOS)} scenarios complete.")


def main() -> None:
    config = NegotiationConfig()

    if "--haiku" in sys.argv:
        config.remote_model = "claude-haiku-4-5-20251001"

    if "--interactive" in sys.argv or "-i" in sys.argv:
        run_interactive(config)
    else:
        run_batch(config)


if __name__ == "__main__":
    main()
