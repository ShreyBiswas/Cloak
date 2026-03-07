"""Audit trail models for the Cloak pipeline.

Captures every pipeline stage as structured data, serializable to JSON
for the Streamlit dashboard to read.
"""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field


class PIIDetection(BaseModel):
    true_value: str
    alias: str
    context: dict[str, str] = Field(default_factory=dict)


class RedactionStage(BaseModel):
    original_prompt: str
    redacted_prompt: str
    pii_detected: list[PIIDetection] = Field(default_factory=list)
    alias_map_snapshot: dict[str, str] = Field(default_factory=dict)


class NegotiationRound(BaseModel):
    round_number: int
    llm_question: str
    llm_reasoning: str
    gatekeeper_decision: str
    new_aliases: list[str] = Field(default_factory=list)
    tool_result_text: str


class NegotiationStage(BaseModel):
    rounds: list[NegotiationRound] = Field(default_factory=list)
    llm_response_text: str = ""
    action_script: str | None = None
    final_alias_map: dict[str, str] = Field(default_factory=dict)


class SandboxStage(BaseModel):
    safety_report: dict | None = None
    code_executed: bool = False
    unredacted_response: str = ""
    unredacted_script: str | None = None


class AuditLog(BaseModel):
    request_id: str = ""
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    original_prompt: str = ""
    redaction: RedactionStage | None = None
    negotiation: NegotiationStage | None = None
    sandbox: SandboxStage | None = None
