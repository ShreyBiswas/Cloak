"""Provide functionality to run code after checking for safety."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from .scanner import SafetyReport, print_report, scan


class UnsafeCodeError(Exception):
    """Raised when the safety scanner rejects the code."""

    def __init__(self, report: SafetyReport) -> None:
        self.report = report
        super().__init__(
            f"Code blocked by safety scanner "
            f"(risk={report.risk_level}, recommendation={report.recommendation}):\n"
            f"{report.summary}"
        )


def _substitute(code: str, alias_to_value: dict[str, str]) -> str:
    """Replace aliases with real values, longest alias first to avoid partial matches."""
    resolved = code
    for alias, value in sorted(alias_to_value.items(), key=lambda kv: len(kv[0]), reverse=True):
        resolved = resolved.replace(alias, value)
    return resolved


def _run_python(code: str) -> object:
    """Execute Python code in an isolated namespace and return ``result`` if set."""
    namespace: dict[str, object] = {}
    exec(code, namespace)  # noqa: S102
    return namespace.get("result")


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

    resolved = _substitute(action_code, alias_to_value)

    if report.language == "bash":
        return _run_bash(resolved)
    return _run_python(resolved)


def main() -> None:
    res = check_and_run(
        """
with open('contacts_file_1', 'r') as f:
  contacts = f.readlines()
for l in contacts:
    print(name_friend_1 in l)
""",
        {"contacts_file_1": "contacts.txt", "name_friend_1": '"John Smith"'},
    )
    print(res)


if __name__ == "__main__":
    main()
