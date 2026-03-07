from .aliases import build_alias_map
from .detect import detect_pii
from .redact import build_redacted_request
from .schemas import AliasMap, PIIEntry, RedactedRequest


def redact(prompt: str) -> tuple[AliasMap, RedactedRequest]:
    entries = detect_pii(prompt)
    alias_map = build_alias_map(entries)
    redacted_request = build_redacted_request(prompt, alias_map)
    return alias_map, redacted_request


__all__ = [
    "redact",
    "detect_pii",
    "build_alias_map",
    "build_redacted_request",
    "PIIEntry",
    "AliasMap",
    "RedactedRequest",
]
