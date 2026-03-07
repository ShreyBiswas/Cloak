import re

from .schemas import AliasMap, PIIEntry


def _slugify(text: str, max_len: int = 20) -> str:
    slug = text.lower()
    slug = re.sub(r"[^a-z0-9\s]", "", slug)
    slug = re.sub(r"\s+", "_", slug.strip())
    return slug[:max_len].rstrip("_")


def build_alias_map(entries: list[PIIEntry]) -> AliasMap:
    alias_to_value: dict[str, str] = {}
    value_to_alias: dict[str, str] = {}
    counters: dict[str, int] = {}

    for entry in entries:
        if entry.true_value in value_to_alias:
            continue
        slug = _slugify(entry.context.get("object", "item"))
        counters[slug] = counters.get(slug, 0) + 1
        alias = f"{slug}_{counters[slug]}"
        alias_to_value[alias] = entry.true_value
        value_to_alias[entry.true_value] = alias

    return AliasMap(alias_to_value=alias_to_value, value_to_alias=value_to_alias)
