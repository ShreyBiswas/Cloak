import pytest

from src.redaction.aliases import build_alias_map
from src.redaction.redact import build_redacted_request
from src.redaction.schemas import AliasMap, PIIEntry


def make_alias_map(entries: list[tuple[str, str, str]]) -> AliasMap:
    """Helper: list of (alias, true_value, _) pairs → AliasMap."""
    alias_to_value = {alias: value for alias, value, _ in entries}
    value_to_alias = {value: alias for alias, value, _ in entries}
    return AliasMap(alias_to_value=alias_to_value, value_to_alias=value_to_alias)


def test_basic_replacement() -> None:
    alias_map = make_alias_map([("my_lawyer_1", "John Doe", "")])
    result = build_redacted_request("Meet with John Doe today.", alias_map)
    assert "John Doe" not in result.redacted_text
    assert "my_lawyer_1" in result.redacted_text


def test_multiple_replacements() -> None:
    alias_map = make_alias_map([
        ("my_lawyer_1", "John Doe", ""),
        ("time_of_meeting_1", "3pm tomorrow", ""),
    ])
    result = build_redacted_request(
        "Schedule a meeting with John Doe at 3pm tomorrow.", alias_map
    )
    assert "John Doe" not in result.redacted_text
    assert "3pm tomorrow" not in result.redacted_text
    assert "my_lawyer_1" in result.redacted_text
    assert "time_of_meeting_1" in result.redacted_text


def test_longest_first_replacement() -> None:
    """Shorter value must not partially replace longer one."""
    alias_map = AliasMap(
        alias_to_value={
            "name_1": "John",
            "full_name_1": "John Doe",
        },
        value_to_alias={
            "John": "name_1",
            "John Doe": "full_name_1",
        },
    )
    result = build_redacted_request("Contact John Doe and then John.", alias_map)
    assert "John Doe" not in result.redacted_text
    assert "full_name_1" in result.redacted_text


def test_alias_names_populated() -> None:
    alias_map = make_alias_map([
        ("my_lawyer_1", "John Doe", ""),
        ("time_of_meeting_1", "3pm tomorrow", ""),
    ])
    result = build_redacted_request("John Doe at 3pm tomorrow", alias_map)
    assert set(result.alias_names) == {"my_lawyer_1", "time_of_meeting_1"}


def test_system_instructions_present() -> None:
    alias_map = make_alias_map([("person_name_1", "Alice", "")])
    result = build_redacted_request("Hello Alice", alias_map)
    assert len(result.system_instructions) > 0


def test_no_pii_passthrough() -> None:
    alias_map = AliasMap(alias_to_value={}, value_to_alias={})
    prompt = "What is the weather today?"
    result = build_redacted_request(prompt, alias_map)
    assert result.redacted_text == prompt
    assert result.alias_names == []


def test_full_pipeline() -> None:
    entries = [
        PIIEntry(true_value="John Doe", context={"object": "my lawyer"}),
        PIIEntry(true_value="3pm tomorrow", context={"object": "time of meeting"}),
    ]
    alias_map = build_alias_map(entries)
    result = build_redacted_request(
        "Schedule a meeting with my lawyer John Doe at 3pm tomorrow.", alias_map
    )
    assert "John Doe" not in result.redacted_text
    assert "3pm tomorrow" not in result.redacted_text
    assert len(result.alias_names) == 2


def test_substring_collision() -> None:
    """Value 'Jo' must not eat into 'John' when both are in the map."""
    alias_map = AliasMap(
        alias_to_value={"short_name_1": "Jo", "full_name_1": "John"},
        value_to_alias={"Jo": "short_name_1", "John": "full_name_1"},
    )
    result = build_redacted_request("John is here.", alias_map)
    # "John" should be replaced as a unit, "Jo" should not match inside it
    assert "John" not in result.redacted_text
    assert "full_name_1" in result.redacted_text


def test_case_sensitivity() -> None:
    """Replacement is case-sensitive; mismatched case is not replaced."""
    alias_map = AliasMap(
        alias_to_value={"client_1": "john doe"},
        value_to_alias={"john doe": "client_1"},
    )
    result = build_redacted_request("Contact John Doe today.", alias_map)
    # "John Doe" (capital) is not in the map — should remain unreplaced
    assert "John Doe" in result.redacted_text
    assert "client_1" not in result.redacted_text


def test_value_appears_multiple_times() -> None:
    alias_map = make_alias_map([("my_lawyer_1", "John Doe", "")])
    result = build_redacted_request(
        "John Doe said hello. Later, John Doe called.", alias_map
    )
    assert "John Doe" not in result.redacted_text
    assert result.redacted_text.count("my_lawyer_1") == 2


def test_alias_not_double_replaced() -> None:
    """Alias string in already-redacted text must not be replaced again."""
    alias_map = make_alias_map([("my_lawyer_1", "John Doe", "")])
    # Input already contains the alias — it should not be touched
    result = build_redacted_request("Talk to my_lawyer_1 about this.", alias_map)
    assert "my_lawyer_1" in result.redacted_text
    assert "John Doe" not in result.redacted_text


def test_special_chars_in_value() -> None:
    alias_map = make_alias_map([("contact_email_1", "john.doe@firm.com", "")])
    result = build_redacted_request(
        "Send email to john.doe@firm.com for details.", alias_map
    )
    assert "john.doe@firm.com" not in result.redacted_text
    assert "contact_email_1" in result.redacted_text


def test_value_at_prompt_start() -> None:
    alias_map = make_alias_map([("my_lawyer_1", "John Doe", "")])
    result = build_redacted_request("John Doe is the contact.", alias_map)
    assert result.redacted_text.startswith("my_lawyer_1")


def test_value_at_prompt_end() -> None:
    alias_map = make_alias_map([("my_lawyer_1", "John Doe", "")])
    result = build_redacted_request("Contact John Doe", alias_map)
    assert result.redacted_text.endswith("my_lawyer_1")
