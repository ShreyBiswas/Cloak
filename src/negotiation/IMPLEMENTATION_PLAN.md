# Negotiation Component -- Implementation Plan

## Context

Cloak is a PII-shielding proxy for LLM agents. The **Negotiation** component is the only piece that crosses the network boundary. It receives redacted prompts from Redaction, mediates a back-and-forth with a remote LLM (Claude Sonnet) while a local SLM gatekeeper (Qwen 2.5 72B on HuggingFace) decides what info is safe to reveal, and produces an ExecutionPayload for Sandboxing.

## File Structure

```
src/negotiation/
    IMPLEMENTATION_PLAN.md  -- This plan
    __init__.py             -- Public API exports
    schemas.py              -- All Pydantic models
    remote_llm.py           -- Anthropic SDK client + tool definitions
    gatekeeper.py           -- SLM gatekeeper (HuggingFace OpenAI-compat)
    orchestrator.py         -- Main negotiation loop
    user_input.py           -- CLI user-defer handler (injectable)
    config.py               -- NegotiationConfig (pydantic-settings, loads .env)
    __main__.py             -- Test harness: python -m src.negotiation
```

## Schemas (schemas.py)

### Shared (used across components via files)

- **AliasMap** -- `alias_to_value: dict[str, str]`, `value_to_alias: dict[str, str]`. Methods: `add_mapping(alias, value)`, `redact(text)`, `unredact(text)`.
- **RedactedRequest** -- `redacted_text`, `system_instructions`, `alias_names`. INPUT from redaction.
- **ExecutionPayload** -- `response_text`, `action_script | None`, `alias_map`, `request_id`. OUTPUT to sandboxing.

### Negotiation-internal

- **LLMRespondResult** -- `response_text`, `action_script | None`. From `respond` tool call.
- **LLMInfoRequest** -- `question`, `reasoning`, `aliases_referenced`. From `ask_for_info` tool call.
- **NegotiationDecision** -- `request_id`, `llm_question`, `decision: accept|refuse|defer_to_user`, `new_aliases`.
- **GatekeeperContext** -- `alias_map`, `original_request`, `llm_question`, `conversation_summary`.

## Remote LLM Client (remote_llm.py)

- SDK: `anthropic` Python SDK, sync client.
- Model: `claude-sonnet-4-6-20250514` (configurable).
- Two tools: `respond` and `ask_for_info`, forced via `tool_choice={"type": "any"}`.
- `RemoteLLMClient.send()` returns parsed result + raw response (needed for message history).

## SLM Gatekeeper (gatekeeper.py)

- SDK: `openai` client pointed at HuggingFace Inference API endpoint.
- Model: `Qwen/Qwen2.5-72B-Instruct` (configurable).
- Structured output via `response_format={"type": "json_object"}`.
- `GatekeeperClient.evaluate()` returns `NegotiationDecision`.
- Malformed JSON defaults to `defer_to_user` (safest).

## Main Negotiation Loop (orchestrator.py)

1. Build system prompt from RedactedRequest.
2. Send redacted text as first user message.
3. For each round (up to max_rounds):
   - Call remote LLM.
   - If `respond`: return ExecutionPayload.
   - If `ask_for_info`: run gatekeeper, handle decision (accept/refuse/defer), send tool_result back.
4. Past max rounds: send nudge forcing a response. If still no response, return failure payload.

Key constraint: real values from `new_aliases` NEVER cross the network. Only alias names are sent to Claude.

## Edge Cases

| Case | Handling |
|---|---|
| LLM asks past max rounds | Final nudge, then failure ExecutionPayload |
| SLM refuses everything | Each refusal fed back to Claude; round counter ticks |
| SLM returns malformed JSON | Default to defer_to_user |
| User provides empty input | Treat as refuse |
| Alias collision | Increment suffix counter |

## Verification

1. `python -m src.negotiation` with the hardcoded lawyer example
2. Verify the LLM uses aliases correctly (never leaks real values)
3. Trigger an info_request by using a scenario where the LLM needs a location
4. Verify gatekeeper makes a decision and new alias appears in the map
5. Verify defer_to_user works via CLI prompt
6. Verify max_rounds termination by refusing all info requests
