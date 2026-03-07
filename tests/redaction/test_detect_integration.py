"""
Integration tests for the full redaction pipeline via the HF API.
These tests call the live model — run with: uv run pytest tests/redaction/test_detect_integration.py -v -m slow
"""

import pytest

from src.redaction.aliases import build_alias_map
from src.redaction.detect import detect_pii
from src.redaction.redact import build_redacted_request

pytestmark = pytest.mark.slow


def redact(prompt: str) -> str:
    """Run the full pipeline and return redacted text."""
    entries = detect_pii(prompt)
    alias_map = build_alias_map(entries)
    return build_redacted_request(prompt, alias_map).redacted_text


# ---------------------------------------------------------------------------
# Basic PII types
# ---------------------------------------------------------------------------


def test_detects_person_name() -> None:
    entries = detect_pii("My name is Sarah Johnson.")
    values = [e.true_value for e in entries]
    assert "Sarah Johnson" in values


def test_detects_email() -> None:
    entries = detect_pii("Reach me at alice@example.com anytime.")
    values = [e.true_value for e in entries]
    assert "alice@example.com" in values


def test_detects_phone_number() -> None:
    entries = detect_pii("Call me at (555) 867-5309.")
    values = [e.true_value for e in entries]
    assert any("867-5309" in v or "555" in v for v in values)


def test_detects_physical_address() -> None:
    entries = detect_pii("I live at 42 Elm Street, Springfield, IL 62701.")
    values = [e.true_value for e in entries]
    assert any("Elm" in v or "Springfield" in v or "62701" in v for v in values)


def test_detects_ssn() -> None:
    entries = detect_pii("My SSN is 123-45-6789.")
    values = [e.true_value for e in entries]
    assert any("123-45-6789" in v for v in values)


def test_detects_ip_address() -> None:
    entries = detect_pii("The request came from IP 192.168.1.101.")
    values = [e.true_value for e in entries]
    assert any("192.168" in v for v in values)


def test_detects_credit_card() -> None:
    entries = detect_pii("Charge card 4111 1111 1111 1111 for the purchase.")
    values = [e.true_value for e in entries]
    assert any("4111" in v for v in values)


def test_detects_date_of_birth() -> None:
    entries = detect_pii("Date of birth: March 14, 1990.")
    values = [e.true_value for e in entries]
    assert any("1990" in v or "March" in v for v in values)


# ---------------------------------------------------------------------------
# Full pipeline redaction
# ---------------------------------------------------------------------------


def test_name_redacted_in_output() -> None:
    result = redact("Please contact Dr. Emily Carter about the results.")
    assert "Emily Carter" not in result
    assert "Emily" not in result


def test_email_redacted_in_output() -> None:
    result = redact("Forward this to bob.smith@company.org.")
    assert "bob.smith@company.org" not in result


def test_multiple_pii_all_redacted() -> None:
    prompt = "John Smith (john@smith.com, 555-234-5678) lives at 10 Oak Ave, Boston, MA."
    result = redact(prompt)
    assert "John Smith" not in result
    assert "john@smith.com" not in result
    assert "10 Oak Ave" not in result


def test_no_pii_passthrough() -> None:
    prompt = "What is the capital of France?"
    result = redact(prompt)
    assert result == prompt


def test_pii_free_technical_text() -> None:
    prompt = "Set the timeout to 30 seconds and retry 3 times."
    result = redact(prompt)
    assert result == prompt


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------


def test_pii_in_quoted_speech() -> None:
    result = redact('He said "my name is Tom Brady and I live in Tampa."')
    assert "Tom Brady" not in result


def test_same_person_deduplicated() -> None:
    """Same person mentioned twice: both occurrences replaced, collapsed to one alias."""
    prompt = "Notify Michael Brown that Michael Brown's case has been reviewed."
    entries = detect_pii(prompt)
    alias_map = build_alias_map(entries)
    result = build_redacted_request(prompt, alias_map).redacted_text
    assert "Michael Brown" not in result
    # build_alias_map deduplicates — only one alias entry for the same value
    assert list(alias_map.alias_to_value.values()).count("Michael Brown") == 1


def test_name_and_role_together() -> None:
    result = redact("My attorney, Michael Scott, will handle the contract.")
    assert "Michael Scott" not in result


def test_international_phone_number() -> None:
    entries = detect_pii("Call me at +44 20 7946 0958.")
    values = [e.true_value for e in entries]
    assert any("7946" in v or "+44" in v for v in values)


def test_non_us_address() -> None:
    entries = detect_pii("Send mail to 221B Baker Street, London, NW1 6XE.")
    values = [e.true_value for e in entries]
    assert any("Baker Street" in v or "London" in v for v in values)


def test_pii_at_start_of_prompt() -> None:
    result = redact("Jane Doe needs the report by Friday.")
    assert result.startswith("Jane Doe") is False
    assert "Jane Doe" not in result


def test_pii_at_end_of_prompt() -> None:
    result = redact("Please send the invoice to robert@acme.com")
    assert result.endswith("robert@acme.com") is False
    assert "robert@acme.com" not in result


def test_dense_pii_prompt() -> None:
    prompt = (
        "Patient: Maria Lopez, DOB 07/04/1985, SSN 987-65-4321. "
        "Address: 9 Pine Rd, Austin TX 78701. Phone: 512-555-0192. "
        "Insurance ID: INS-00293847."
    )
    result = redact(prompt)
    assert "Maria Lopez" not in result
    assert "987-65-4321" not in result
    assert "512-555-0192" not in result


def test_pii_entries_have_context() -> None:
    entries = detect_pii("Email my doctor at drhouse@hospital.com.")
    for entry in entries:
        assert "object" in entry.context
        assert len(entry.context["object"]) > 0


def test_alias_map_bidirectional() -> None:
    entries = detect_pii("Book a table for Lisa Ray at 7pm.")
    alias_map = build_alias_map(entries)
    for alias, value in alias_map.alias_to_value.items():
        assert alias_map.value_to_alias[value] == alias
