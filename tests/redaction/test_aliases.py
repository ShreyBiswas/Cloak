import pytest

from src.redaction.aliases import build_alias_map
from src.redaction.schemas import PIIEntry


def make_entry(true_value: str, object_ctx: str) -> PIIEntry:
    return PIIEntry(true_value=true_value, context={"object": object_ctx})


def test_basic_alias_format() -> None:
    entries = [make_entry("John Doe", "my lawyer")]
    alias_map = build_alias_map(entries)
    assert "John Doe" in alias_map.value_to_alias
    alias = alias_map.value_to_alias["John Doe"]
    assert alias == "my_lawyer_1"
    assert alias_map.alias_to_value[alias] == "John Doe"


def test_time_alias_format() -> None:
    entries = [make_entry("3pm tomorrow", "time of meeting")]
    alias_map = build_alias_map(entries)
    alias = alias_map.value_to_alias["3pm tomorrow"]
    assert alias == "time_of_meeting_1"


def test_bidirectional_consistency() -> None:
    entries = [
        make_entry("John Doe", "my lawyer"),
        make_entry("3pm tomorrow", "time of meeting"),
    ]
    alias_map = build_alias_map(entries)
    for alias, value in alias_map.alias_to_value.items():
        assert alias_map.value_to_alias[value] == alias


def test_no_alias_collisions() -> None:
    entries = [
        make_entry("John Doe", "my lawyer"),
        make_entry("Jane Smith", "opposing lawyer"),
    ]
    alias_map = build_alias_map(entries)
    aliases = list(alias_map.alias_to_value.keys())
    assert len(aliases) == len(set(aliases)), "Aliases must be unique"


def test_same_value_deduplication() -> None:
    entries = [
        make_entry("John Doe", "my lawyer"),
        make_entry("John Doe", "the defendant"),
    ]
    alias_map = build_alias_map(entries)
    assert len(alias_map.alias_to_value) == 1
    assert alias_map.value_to_alias["John Doe"] in alias_map.alias_to_value


def test_counter_increments_per_slug() -> None:
    entries = [
        make_entry("Alice", "my lawyer"),
        make_entry("Bob", "my lawyer"),
    ]
    alias_map = build_alias_map(entries)
    aliases = list(alias_map.alias_to_value.keys())
    suffixes = [int(a.rsplit("_", 1)[1]) for a in aliases]
    assert sorted(suffixes) == [1, 2]
    assert all(a.startswith("my_lawyer_") for a in aliases)


def test_different_slugs_each_start_at_1() -> None:
    entries = [
        make_entry("Alice", "first person"),
        make_entry("Bob", "second person"),
    ]
    alias_map = build_alias_map(entries)
    assert alias_map.value_to_alias["Alice"] == "first_person_1"
    assert alias_map.value_to_alias["Bob"] == "second_person_1"


def test_slug_max_length() -> None:
    entries = [make_entry("someone@example.com", "a very long object description here")]
    alias_map = build_alias_map(entries)
    alias = alias_map.value_to_alias["someone@example.com"]
    # alias = slug_n; slug is everything except the trailing _n
    slug = alias.rsplit("_", 1)[0]
    assert len(slug) <= 20, f"Slug too long: {slug!r}"


def test_empty_entries() -> None:
    alias_map = build_alias_map([])
    assert alias_map.alias_to_value == {}
    assert alias_map.value_to_alias == {}


def test_slug_sanitization_special_chars() -> None:
    entries = [make_entry("val", "my-contact's email!")]
    alias_map = build_alias_map(entries)
    alias = alias_map.value_to_alias["val"]
    # Special chars (hyphens, apostrophes, exclamation) stripped; spaces → underscores
    assert alias == "mycontacts_email_1"


def test_slug_sanitization_spaces_to_underscores() -> None:
    entries = [make_entry("val", "home address")]
    alias_map = build_alias_map(entries)
    alias = alias_map.value_to_alias["val"]
    assert alias == "home_address_1"
