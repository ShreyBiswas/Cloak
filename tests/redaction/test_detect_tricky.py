"""
Tricky generalisation tests for PII detection.
These probe edge cases where naive models fail: uncommon names, implicit PII,
names that double as common words, possessives, handles, and mixed contexts.

Run with: uv run pytest tests/redaction/test_detect_tricky.py -v -m slow
"""

import pytest

from src.redaction.aliases import build_alias_map

pytestmark = pytest.mark.slow
from src.redaction.detect import detect_pii
from src.redaction.redact import build_redacted_request


def redact(prompt: str) -> str:
    entries = detect_pii(prompt)
    alias_map = build_alias_map(entries)
    return build_redacted_request(prompt, alias_map).redacted_text


# ---------------------------------------------------------------------------
# Uncommon / non-Western names
# ---------------------------------------------------------------------------


def test_south_asian_name_with_context() -> None:
    """Model must not skip names just because they're unfamiliar."""
    result = redact("Please forward this to my friend Arjun.")
    assert "Arjun" not in result


def test_arabic_name_with_context() -> None:
    result = redact("Ask Fatima to review the contract before Friday.")
    assert "Fatima" not in result


def test_east_asian_name_with_context() -> None:
    result = redact("CC Mei on the email thread.")
    assert "Mei" not in result


def test_african_name_with_context() -> None:
    result = redact("My colleague Amara will handle the onboarding.")
    assert "Amara" not in result


def test_scandinavian_name() -> None:
    result = redact("Send the invoice to Björn at bjorn@nordic.com.")
    assert "Björn" not in result


# ---------------------------------------------------------------------------
# Names that double as common words
# ---------------------------------------------------------------------------


def test_name_that_is_also_a_flower() -> None:
    """'Rose' is a common word but is a person's name here."""
    result = redact("Text Rose to let her know the meeting moved.")
    assert "Rose" not in result


def test_name_that_is_also_a_colour() -> None:
    result = redact("Ask Violet to send me the slides.")
    assert "Violet" not in result


def test_name_that_is_also_a_verb() -> None:
    result = redact("Tell Mark to call me back this afternoon.")
    assert "Mark" not in result


# ---------------------------------------------------------------------------
# Possessives and indirect references
# ---------------------------------------------------------------------------


def test_name_in_possessive() -> None:
    result = redact("Priya's home address is 5 Church Lane, Oxford.")
    assert "Priya" not in result
    assert "5 Church Lane" not in result


def test_name_possessive_email() -> None:
    result = redact("You can reach him at David's email: david.k@corp.net.")
    assert "david.k@corp.net" not in result


# ---------------------------------------------------------------------------
# Handles, usernames, and digital identifiers
# ---------------------------------------------------------------------------


def test_discord_handle() -> None:
    entries = detect_pii("My Discord is cooluser#4821, add me there.")
    values = [e.true_value for e in entries]
    assert any("cooluser" in v or "4821" in v for v in values)


def test_twitter_handle() -> None:
    entries = detect_pii("DM me on Twitter at @jane_private.")
    values = [e.true_value for e in entries]
    assert any("jane_private" in v for v in values)


def test_api_key_detected() -> None:
    entries = detect_pii("My API key is sk-abc123XYZsecret987.")
    values = [e.true_value for e in entries]
    assert any("sk-abc123XYZsecret987" in v for v in values)


def test_api_key_redacted() -> None:
    result = redact("The token is Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.")
    assert "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" not in result


# ---------------------------------------------------------------------------
# Implicit / non-obvious PII
# ---------------------------------------------------------------------------


def test_vehicle_registration() -> None:
    entries = detect_pii("My car registration is LK21 ABC.")
    values = [e.true_value for e in entries]
    assert any("LK21" in v or "ABC" in v for v in values)


def test_passport_number() -> None:
    entries = detect_pii("My passport number is 123456789.")
    values = [e.true_value for e in entries]
    assert any("123456789" in v for v in values)


def test_nhs_number() -> None:
    entries = detect_pii("Patient NHS number: 943 476 5919.")
    values = [e.true_value for e in entries]
    assert any("943" in v or "5919" in v for v in values)


# ---------------------------------------------------------------------------
# Multiple people in one prompt
# ---------------------------------------------------------------------------


def test_two_uncommon_names() -> None:
    result = redact("Both Rohan and Yuki need to sign the NDA.")
    assert "Rohan" not in result
    assert "Yuki" not in result


def test_name_and_email_different_people() -> None:
    result = redact("CC Lakshmi and forward a copy to greg@law.com.")
    assert "Lakshmi" not in result
    assert "greg@law.com" not in result


# ---------------------------------------------------------------------------
# PII inside questions and instructions
# ---------------------------------------------------------------------------


def test_pii_in_a_question() -> None:
    result = redact("Can you check if SSN 987-65-4320 is on file?")
    assert "987-65-4320" not in result


def test_name_only_at_end_of_sentence() -> None:
    result = redact("Please assign this ticket to Ngozi.")
    assert "Ngozi" not in result


def test_pii_in_conditional_sentence() -> None:
    result = redact("If you can't reach me, call Sarah on 07700 900123.")
    assert "Sarah" not in result
    assert "07700 900123" not in result
