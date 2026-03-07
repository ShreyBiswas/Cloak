"""Provide functionality to run code after checking for safety."""

from __future__ import annotations

import re

from .scanner import SafetyReport, print_report, scan

# Regex matching Python string literals (triple-quoted first, then single-line).
_STRING_RE = re.compile(
    r"'''[\s\S]*?'''|\"\"\"[\s\S]*?\"\"\"|'[^'\\]*(?:\\.[^'\\]*)*'|\"[^\"\\]*(?:\\.[^\"\\]*)*\""
)


class UnsafeCodeError(Exception):
    """Raised when the safety scanner rejects the code."""

    def __init__(self, report: SafetyReport) -> None:
        self.report = report
        super().__init__(
            f"Code blocked by safety scanner "
            f"(risk={report.risk_level}, recommendation={report.recommendation}):\n"
            f"{report.summary}"
        )


def check_and_run(action_code: str, alias_to_value: dict[str, str]) -> object:
    """Scan action_code for safety, substitute aliases, then exec it.

    Args:
        action_code: Code string containing aliases in place of PII literals.
        alias_to_value: Mapping of alias → real value used for substitution.

    Returns:
        The value bound to the name ``result`` inside the executed code, or
        ``None`` if the code does not define ``result``.

    Raises:
        UnsafeCodeError: If the scanner recommends blocking the code.
    """
    report = scan(action_code)
    print_report(report)

    if report.recommendation == "block":
        raise UnsafeCodeError(report)

    # Two-pronged alias substitution (handles all usage patterns):
    # 1. Inject aliases as Python variables — bare identifiers & f-string refs
    #    e.g. `print(person_1)`, `open(file_1, 'r')`, `f"Dear {person_1}"`
    # 2. Replace aliases inside string literals only (via regex) — embedded in strings
    #    e.g. `'Contact email_1 for details'`, `'path/to/file_1'`
    namespace: dict[str, object] = {}
    raw_values: dict[str, str] = {}
    for alias, value in alias_to_value.items():
        # Strip outer quotes if pre-quoted (legacy callers)
        if (value.startswith('"') and value.endswith('"')) or (
            value.startswith("'") and value.endswith("'")
        ):
            value = value[1:-1]
        namespace[alias] = value
        raw_values[alias] = value

    # Sort longest-first to avoid partial matches (e.g. person_1 inside person_10)
    sorted_aliases = sorted(raw_values.keys(), key=len, reverse=True)

    def _replace_in_string_literal(match: re.Match[str]) -> str:
        s = match.group(0)
        for alias in sorted_aliases:
            s = s.replace(alias, raw_values[alias])
        return s

    resolved = _STRING_RE.sub(_replace_in_string_literal, action_code)

    exec(resolved, namespace)  # noqa: S102
    return namespace.get("result")


def main() -> None:
    res = check_and_run(
        """
with open(contacts_file_1, 'r') as f:
  contacts = f.readlines()
for l in contacts:
    print(name_friend_1 in l)
""",
        {"contacts_file_1": "contacts.txt", "name_friend_1": "John Smith"},
    )
    print(res)


if __name__ == "__main__":
    main()
