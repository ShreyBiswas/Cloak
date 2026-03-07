"""Provide functionality to run code after checking for safety."""

from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path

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


def _normalize_values(alias_to_value: dict[str, str]) -> dict[str, str]:
    """Strip outer quotes from pre-quoted values (legacy callers)."""
    raw: dict[str, str] = {}
    for alias, value in alias_to_value.items():
        if (value.startswith('"') and value.endswith('"')) or (
            value.startswith("'") and value.endswith("'")
        ):
            value = value[1:-1]
        raw[alias] = value
    return raw


def _substitute_in_strings(code: str, raw_values: dict[str, str]) -> str:
    """Replace aliases only inside string literals (regex-based)."""
    sorted_aliases = sorted(raw_values.keys(), key=len, reverse=True)

    def _replace(match: re.Match[str]) -> str:
        s = match.group(0)
        for alias in sorted_aliases:
            s = s.replace(alias, raw_values[alias])
        return s

    return _STRING_RE.sub(_replace, code)


def _run_python(code: str, raw_values: dict[str, str]) -> object:
    """Execute Python code with two-pronged alias substitution.

    1. Inject aliases as Python variables (handles bare identifiers & f-strings)
    2. Replace aliases inside string literals only (handles embedded aliases)
    """
    namespace: dict[str, object] = dict(raw_values)
    resolved = _substitute_in_strings(code, raw_values)
    exec(resolved, namespace)  # noqa: S102
    return namespace.get("result")


def _substitute_bash(code: str, raw_values: dict[str, str]) -> str:
    """Replace aliases in bash code with raw values (longest-first)."""
    resolved = code
    for alias in sorted(raw_values.keys(), key=len, reverse=True):
        resolved = resolved.replace(alias, raw_values[alias])
    return resolved


def _run_bash(code: str) -> subprocess.CompletedProcess[str]:
    """Write bash code to a temp file and run it, returning the CompletedProcess."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".sh", delete=False) as f:
        f.write(code)
        script_path = Path(f.name)

    try:
        return subprocess.run(  # noqa: S603
            ["bash", str(script_path)],
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        script_path.unlink(missing_ok=True)


def check_and_run(action_code: str, alias_to_value: dict[str, str]) -> object:
    """Scan action_code for safety, substitute aliases, then execute it.

    The scanner detects whether the code is Python or Bash; execution is
    dispatched accordingly.

    Args:
        action_code: Code string containing aliases in place of PII literals.
        alias_to_value: Mapping of alias → real value used for substitution.

    Returns:
        - Python: the value bound to ``result`` in the executed namespace, or ``None``.
        - Bash: a ``subprocess.CompletedProcess`` with stdout/stderr/returncode.

    Raises:
        UnsafeCodeError: If the scanner recommends blocking the code.
    """
    report = scan(action_code)
    print_report(report)

    if report.recommendation == "block":
        raise UnsafeCodeError(report)

    raw_values = _normalize_values(alias_to_value)

    if report.language == "bash":
        return _run_bash(_substitute_bash(action_code, raw_values))
    return _run_python(action_code, raw_values)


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
