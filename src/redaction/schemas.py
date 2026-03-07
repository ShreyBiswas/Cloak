from pydantic import BaseModel


class PIIEntry(BaseModel):
    true_value: str
    context: dict[str, str]


class AliasMap(BaseModel):
    alias_to_value: dict[str, str]
    value_to_alias: dict[str, str]


class RedactedRequest(BaseModel):
    redacted_text: str
    system_instructions: str
    alias_names: list[str]
