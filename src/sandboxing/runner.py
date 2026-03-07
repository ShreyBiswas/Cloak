"""Provide functionality to run code after checking for safety."""

from __future__ import annotations

import ast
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


_RESULT_VAR = "_cloak_result_"


def _substitute_in_strings_regex(code: str, raw_values: dict[str, str]) -> str:
    """Fallback: replace aliases inside string literals via regex."""
    sorted_aliases = sorted(raw_values.keys(), key=len, reverse=True)

    def _replace(match: re.Match[str]) -> str:
        # Skip f-strings — look for f/F prefix before the opening quote
        start = match.start()
        prefix_pos = start - 1
        while prefix_pos >= 0 and code[prefix_pos] in "rRbBuU":
            prefix_pos -= 1
        if prefix_pos >= 0 and code[prefix_pos] in "fF":
            return match.group(0)

        s = match.group(0)
        for alias in sorted_aliases:
            s = s.replace(alias, raw_values[alias])
        return s

    return _STRING_RE.sub(_replace, code)


def _prepare_python(code: str, raw_values: dict[str, str]) -> tuple[str, str]:
    """Rewrite Python *code* so aliases in strings are resolved and the last
    expression is auto-captured, returning ``(transformed_code, result_var)``.

    Uses the ``ast`` module for precise string-literal detection (handles
    triple-quoted strings, f-string literal segments, and nested quotes
    correctly).  If the last statement is a bare expression, it is rewritten
    as ``_cloak_result_ = <expr>`` so callers don't need an explicit
    ``result`` variable.  Falls back to regex substitution on ``SyntaxError``.
    """
    sorted_aliases = sorted(raw_values.keys(), key=len, reverse=True)

    try:
        tree = ast.parse(code)
    except SyntaxError:
        return _substitute_in_strings_regex(code, raw_values), "result"

    # Replace aliases inside every string constant (including f-string segments).
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            val = node.value
            for alias in sorted_aliases:
                val = val.replace(alias, raw_values[alias])
            node.value = val

    # Auto-capture: if the last statement is a bare expression, assign it.
    result_var = "result"
    if tree.body and isinstance(tree.body[-1], ast.Expr):
        tree.body[-1] = ast.Assign(
            targets=[ast.Name(id=_RESULT_VAR, ctx=ast.Store())],
            value=tree.body[-1].value,
        )
        result_var = _RESULT_VAR

    ast.fix_missing_locations(tree)
    return ast.unparse(tree), result_var


def _run_python(code: str, raw_values: dict[str, str]) -> object:
    """Execute Python code with alias substitution and auto-result capture.

    Aliases are injected as Python variables (handles bare identifiers &
    f-strings).  String literals are rewritten via AST so embedded aliases
    resolve too.  If the last statement is a bare expression its value is
    returned automatically; otherwise falls back to the explicit ``result``
    variable.
    """
    prepared, result_var = _prepare_python(code, raw_values)
    namespace: dict[str, object] = dict(raw_values)
    exec(prepared, namespace)  # noqa: S102
    return namespace.get(result_var)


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
        - Python: the value of the last expression, the ``result`` variable,
          or ``None``.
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
