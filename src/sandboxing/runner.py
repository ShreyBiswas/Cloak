"""Provide functionality to run code after checking for safety."""

from __future__ import annotations
from pathlib import Path
import sys
from .scanner import SafetyReport, print_report, scan, build_parser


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

    # Substitute aliases with real values.  Longer aliases are replaced first
    # to avoid partial matches (e.g. person_1 inside person_10).
    resolved = action_code
    for alias, value in sorted(alias_to_value.items(), key=lambda kv: len(kv[0]), reverse=True):
        resolved = resolved.replace(alias, value)
    print(resolved, file=sys.stderr)

    namespace: dict[str, object] = {}
    exec(resolved, namespace)  # noqa: S102
    return namespace.get("result")


def main() -> None:
    res = check_and_run(f"""
with open('contacts_file_1', 'r') as f:
  contacts = f.readlines()
for l in contacts:
    print(name_friend_1 in l)
""", {"contacts_file_1": "contacts.txt", "name_friend_1": "\"John Smith\""})
    print(res)


if __name__ == "__main__":
    main()

