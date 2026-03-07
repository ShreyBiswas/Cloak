"""Test harness: python -m src.negotiation"""

import json

from .config import NegotiationConfig
from .orchestrator import run_negotiation
from .schemas import AliasMap, RedactedRequest
from .user_input import cli_user_input


def main() -> None:
    config = NegotiationConfig()

    # Hardcoded test data: the lawyer/meeting example from README
    alias_map = AliasMap()
    alias_map.add_mapping("person_lawyer_1", "John Doe")
    alias_map.add_mapping("time_of_meeting_1", "3pm tomorrow")

    redacted_request = RedactedRequest(
        redacted_text="Schedule a meeting with person_lawyer_1 at time_of_meeting_1.",
        system_instructions=(
            "Use the aliases and context to understand the true values and act on them. "
            "Do not infer anything for which you don't have context."
        ),
        alias_names=["person_lawyer_1", "time_of_meeting_1"],
    )

    original_request = "Schedule a meeting with my lawyer John Doe at 3pm tomorrow."

    print("[CLOAK] Starting negotiation...")
    print(f"[CLOAK] Redacted prompt: {redacted_request.redacted_text}")
    print(f"[CLOAK] Aliases: {list(alias_map.alias_to_value.keys())}")
    print()

    payload = run_negotiation(
        redacted_request=redacted_request,
        alias_map=alias_map,
        original_request=original_request,
        config=config,
        user_input_fn=cli_user_input,
    )

    print("\n[CLOAK] === ExecutionPayload ===")
    print(json.dumps(payload.model_dump(), indent=2))


if __name__ == "__main__":
    main()
