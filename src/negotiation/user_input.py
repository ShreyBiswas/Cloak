from __future__ import annotations

import json

from .schemas import AliasMap


def cli_user_input(question: str, alias_map: AliasMap) -> str | None:
    """Prompt the user for info the LLM requested. Returns None if refused."""
    print(f"\n[CLOAK] The LLM is asking: {question}")
    print(f"[CLOAK] Current aliases: {json.dumps(alias_map.alias_to_value, indent=2)}")
    print("[CLOAK] Provide the info, or type 'refuse' to deny:")
    response = input("> ").strip()

    if not response or response.lower() == "refuse":
        return None

    return response
