from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field


class AliasMap(BaseModel):
    alias_to_value: dict[str, str] = Field(default_factory=dict)
    value_to_alias: dict[str, str] = Field(default_factory=dict)

    def add_mapping(self, alias: str, value: str) -> None:
        self.alias_to_value[alias] = value
        self.value_to_alias[value] = alias

    def redact(self, text: str) -> str:
        """Replace real values with aliases (case-insensitive, longest-first)."""
        for value in sorted(self.value_to_alias, key=len, reverse=True):
            # Case-insensitive replacement to catch user retyping with different casing
            pattern = re.compile(re.escape(value), re.IGNORECASE)
            text = pattern.sub(self.value_to_alias[value], text)
        return text

    def unredact(self, text: str) -> str:
        """Replace aliases with real values (longest-first to avoid partial matches)."""
        for alias in sorted(self.alias_to_value, key=len, reverse=True):
            text = text.replace(alias, self.alias_to_value[alias])
        return text


class RedactedRequest(BaseModel):
    redacted_text: str
    system_instructions: str
    alias_names: list[str]


class ExecutionPayload(BaseModel):
    response_text: str
    action_script: str | None = None
    alias_map: AliasMap
    request_id: str
    negotiation_log: list[dict] = Field(default_factory=list)


# --- Negotiation-internal schemas ---


class LLMRespondResult(BaseModel):
    response_text: str
    action_script: str | None = None


class LLMInfoRequest(BaseModel):
    question: str
    reasoning: str
    aliases_referenced: list[str] = Field(default_factory=list)


class NegotiationDecision(BaseModel):
    request_id: str
    llm_question: str
    decision: Literal["accept", "refuse", "defer_to_user"]
    reasoning: str = ""
    new_aliases: dict[str, str] = Field(default_factory=dict)
    direct_answer: str | None = None


class GatekeeperContext(BaseModel):
    alias_map: AliasMap
    original_request: str
    llm_question: str
    conversation_summary: str
