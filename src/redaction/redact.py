from .schemas import AliasMap, RedactedRequest

_SYSTEM_INSTRUCTIONS = (
    "Use the aliases and context to understand the true values and act on them. "
    "Do not infer anything for which you don't have context."
)


def build_redacted_request(prompt: str, alias_map: AliasMap) -> RedactedRequest:
    text = prompt

    # Replace longest true values first to avoid partial-match collisions
    for true_value in sorted(alias_map.value_to_alias, key=len, reverse=True):
        alias = alias_map.value_to_alias[true_value]
        text = text.replace(true_value, alias)

    alias_names = list(alias_map.alias_to_value.keys())

    return RedactedRequest(
        redacted_text=text,
        system_instructions=_SYSTEM_INSTRUCTIONS,
        alias_names=alias_names,
    )
