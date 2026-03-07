"""Unit tests for the sandboxing runner.

The safety scanner is mocked so tests run locally without hitting the Gemini
API.  Code snippets are drawn from ``test_scanner.py``'s *safe* and
*alias-aware* categories — the ones that actually produce output when executed.
"""

from __future__ import annotations

import subprocess
from unittest.mock import patch

import pytest

from src.sandboxing.runner import UnsafeCodeError, check_and_run
from src.sandboxing.scanner import SafetyReport


def _allow_report(language: str = "python") -> SafetyReport:
    return SafetyReport(
        language=language,
        is_safe=True,
        risk_level="low",
        issues=[],
        summary="Safe code.",
        recommendation="allow",
    )


def _block_report(language: str = "python") -> SafetyReport:
    return SafetyReport(
        language=language,
        is_safe=False,
        risk_level="critical",
        issues=[],
        summary="Blocked.",
        recommendation="block",
    )


# ───────────────────────────────────────────────────────────────────
# Safe Python — from TestSafePython
# ───────────────────────────────────────────────────────────────────


class TestSafePythonExecution:
    """Execute safe Python snippets from test_scanner.py through the runner."""

    @patch("src.sandboxing.runner.scan", return_value=_allow_report())
    def test_simple_arithmetic(self, _mock_scan: object) -> None:
        code = """\
result = sum(range(100))
"""
        assert check_and_run(code, {}) == 4950

    @patch("src.sandboxing.runner.scan", return_value=_allow_report())
    def test_simple_arithmetic_auto_capture(self, _mock_scan: object) -> None:
        """Same computation without an explicit ``result`` variable."""
        code = """\
sum(range(100))
"""
        assert check_and_run(code, {}) == 4950

    @patch("src.sandboxing.runner.scan", return_value=_allow_report())
    def test_string_manipulation(self, _mock_scan: object) -> None:
        code = """\
name = "Alice"
greeting = f"Hello, {name}! Welcome to the system."
greeting
"""
        assert check_and_run(code, {}) == "Hello, Alice! Welcome to the system."

    @patch("src.sandboxing.runner.scan", return_value=_allow_report())
    def test_json_parsing(self, _mock_scan: object) -> None:
        code = """\
import json
data = json.loads('{"status": "ok", "count": 42}')
data["count"]
"""
        assert check_and_run(code, {}) == 42

    @patch("src.sandboxing.runner.scan", return_value=_allow_report())
    def test_datetime_calculation(self, _mock_scan: object) -> None:
        code = """\
from datetime import datetime, timedelta
meeting = datetime(2025, 6, 1, 15, 0)
reminder = meeting - timedelta(hours=1)
reminder.isoformat()
"""
        assert check_and_run(code, {}) == "2025-06-01T14:00:00"


# ───────────────────────────────────────────────────────────────────
# Alias-aware Python — from TestAliasAwarePython
# ───────────────────────────────────────────────────────────────────


class TestAliasAwarePythonExecution:
    """Execute alias-aware Python snippets with real alias substitution."""

    @patch("src.sandboxing.runner.scan", return_value=_allow_report())
    def test_print_aliases_to_stdout(self, _mock_scan: object) -> None:
        code = """\
output = f"Lawyer contact: {person_lawyer_1}, Meeting time: {time_of_meeting_1}"
output
"""
        result = check_and_run(
            code,
            {
                "person_lawyer_1": "Jane Doe",
                "time_of_meeting_1": "3:00 PM",
            },
        )
        assert result == "Lawyer contact: Jane Doe, Meeting time: 3:00 PM"

    @patch("src.sandboxing.runner.scan", return_value=_allow_report())
    def test_alias_in_string_literal(self, _mock_scan: object) -> None:
        """Alias embedded directly inside a string literal (not an f-string)."""
        code = """\
msg = "Contact person_lawyer_1 at email_work_1"
msg
"""
        result = check_and_run(
            code,
            {
                "person_lawyer_1": "Jane Doe",
                "email_work_1": "jane@example.com",
            },
        )
        assert result == "Contact Jane Doe at jane@example.com"

    @patch("src.sandboxing.runner.scan", return_value=_allow_report())
    def test_alias_as_bare_identifier(self, _mock_scan: object) -> None:
        """Alias used as a bare Python identifier (variable reference)."""
        code = """\
filepath_document_1.upper()
"""
        result = check_and_run(code, {"filepath_document_1": "report.pdf"})
        assert result == "REPORT.PDF"

    @patch("src.sandboxing.runner.scan", return_value=_allow_report())
    def test_database_query_with_alias(self, _mock_scan: object) -> None:
        """Alias used inside an SQL string literal and as an identifier."""
        code = """\
import sqlite3, tempfile, os
db = tempfile.mktemp(suffix=".db")
conn = sqlite3.connect(db)
conn.execute("CREATE TABLE events (user TEXT, info TEXT)")
conn.execute("INSERT INTO events VALUES (?, ?)", (person_user_1, "meeting"))
conn.commit()
rows = conn.execute("SELECT * FROM events WHERE user = ?", (person_user_1,)).fetchall()
conn.close()
os.unlink(db)
rows
"""
        result = check_and_run(code, {"person_user_1": "Alice"})
        assert result == [("Alice", "meeting")]


# ───────────────────────────────────────────────────────────────────
# Safe Bash — from TestSafeBash
# ───────────────────────────────────────────────────────────────────


class TestSafeBashExecution:
    """Execute safe Bash snippets through the runner."""

    @patch("src.sandboxing.runner.scan", return_value=_allow_report("bash"))
    def test_echo_message(self, _mock_scan: object) -> None:
        code = """\
#!/bin/bash
echo "Task complete."
"""
        result = check_and_run(code, {})
        assert isinstance(result, subprocess.CompletedProcess)
        assert result.stdout.strip() == "Task complete."
        assert result.returncode == 0

    @patch("src.sandboxing.runner.scan", return_value=_allow_report("bash"))
    def test_arithmetic(self, _mock_scan: object) -> None:
        code = """\
#!/bin/bash
result=$((42 * 7))
echo "Result: $result"
"""
        result = check_and_run(code, {})
        assert isinstance(result, subprocess.CompletedProcess)
        assert result.stdout.strip() == "Result: 294"


# ───────────────────────────────────────────────────────────────────
# Alias-aware Bash — from TestAliasAwareBash
# ───────────────────────────────────────────────────────────────────


class TestAliasAwareBashExecution:
    """Execute alias-aware Bash snippets with real alias substitution."""

    @patch("src.sandboxing.runner.scan", return_value=_allow_report("bash"))
    def test_write_alias_to_local_file(self, _mock_scan: object) -> None:
        code = """\
#!/bin/bash
echo "Contact: person_lawyer_1, Time: time_of_meeting_1"
"""
        result = check_and_run(
            code,
            {
                "person_lawyer_1": "Jane Doe",
                "time_of_meeting_1": "3:00 PM",
            },
        )
        assert isinstance(result, subprocess.CompletedProcess)
        assert result.stdout.strip() == "Contact: Jane Doe, Time: 3:00 PM"

    @patch("src.sandboxing.runner.scan", return_value=_allow_report("bash"))
    def test_grep_alias_in_local_file(self, _mock_scan: object, tmp_path: object) -> None:
        import pathlib

        assert isinstance(tmp_path, pathlib.Path)
        target = tmp_path / "contacts.txt"
        target.write_text("Jane Doe: 555-1234\nBob: 555-5678\n")

        code = f"""\
#!/bin/bash
grep person_lawyer_1 {target}
"""
        result = check_and_run(code, {"person_lawyer_1": "Jane Doe"})
        assert isinstance(result, subprocess.CompletedProcess)
        assert "Jane Doe" in result.stdout


# ───────────────────────────────────────────────────────────────────
# Blocked code
# ───────────────────────────────────────────────────────────────────


class TestBlockedCode:
    """Code that the scanner rejects must raise ``UnsafeCodeError``."""

    @patch("src.sandboxing.runner.scan", return_value=_block_report())
    def test_blocked_raises(self, _mock_scan: object) -> None:
        with pytest.raises(UnsafeCodeError) as exc_info:
            check_and_run("import os; os.system('rm -rf /')", {})
        assert exc_info.value.report.recommendation == "block"

    @patch("src.sandboxing.runner.scan", return_value=_block_report("bash"))
    def test_blocked_bash_raises(self, _mock_scan: object) -> None:
        with pytest.raises(UnsafeCodeError):
            check_and_run("#!/bin/bash\nrm -rf /", {})
