from collections.abc import Callable
from uuid import uuid4

from .config import NegotiationConfig
from .gatekeeper import GatekeeperClient
from .remote_llm import RemoteLLMClient
from .schemas import (
    AliasMap,
    ExecutionPayload,
    GatekeeperContext,
    LLMInfoRequest,
    LLMRespondResult,
    RedactedRequest,
)

SYSTEM_PROMPT_TEMPLATE = """\
You are a helpful assistant. The user's request contains aliases replacing private info.
Use these aliases exactly as given -- never guess real values.

Aliases present: {alias_names}

Rules:
- Use aliases verbatim in responses and scripts.
- If you need more info, use ask_for_info.
- When ready, use respond.
- You are advisory only -- suggest actions, don't execute.

{system_instructions}"""


def _build_system_prompt(request: RedactedRequest) -> str:
    return SYSTEM_PROMPT_TEMPLATE.format(
        alias_names=", ".join(request.alias_names),
        system_instructions=request.system_instructions,
    )


def _next_alias_index(alias_map: AliasMap) -> int:
    max_n = 0
    for alias in alias_map.alias_to_value:
        parts = alias.rsplit("_", 1)
        if len(parts) == 2 and parts[1].isdigit():
            max_n = max(max_n, int(parts[1]))
    return max_n + 1


def _generate_alias(alias_map: AliasMap) -> str:
    n = _next_alias_index(alias_map)
    alias = f"info_{n}"
    while alias in alias_map.alias_to_value:
        n += 1
        alias = f"info_{n}"
    return alias


def _summarize_messages(messages: list[dict]) -> str:
    parts = []
    for msg in messages:
        role = msg["role"]
        if isinstance(msg["content"], str):
            parts.append(f"{role}: {msg['content'][:200]}")
        elif isinstance(msg["content"], list):
            for block in msg["content"]:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    parts.append(f"{role}: [tool_result] {block.get('content', '')[:200]}")
    return "\n".join(parts[-6:])  # last few exchanges


def run_negotiation(
    redacted_request: RedactedRequest,
    alias_map: AliasMap,
    original_request: str,
    *,
    config: NegotiationConfig | None = None,
    user_input_fn: Callable[[str], str] | None = None,
    max_rounds: int | None = None,
) -> ExecutionPayload:
    if config is None:
        config = NegotiationConfig()

    if max_rounds is None:
        max_rounds = config.max_rounds

    remote = RemoteLLMClient(api_key=config.anthropic_api_key, model=config.remote_model)
    gatekeeper = GatekeeperClient(
        api_key=config.fireworks_api_key,
        base_url=config.fireworks_base_url,
        model=config.gatekeeper_model,
    )

    system_prompt = _build_system_prompt(redacted_request)
    messages: list[dict] = [{"role": "user", "content": redacted_request.redacted_text}]
    request_id = str(uuid4())

    for _round in range(max_rounds):
        result, raw_response = remote.send(system_prompt, messages)

        # Append the raw assistant response to message history
        messages.append({"role": "assistant", "content": raw_response.content})

        if isinstance(result, LLMRespondResult):
            return ExecutionPayload(
                response_text=result.response_text,
                action_script=result.action_script,
                alias_map=alias_map,
                request_id=request_id,
            )

        assert isinstance(result, LLMInfoRequest)

        # Find the tool_use_id from the raw response
        tool_use_id = None
        for block in raw_response.content:
            if block.type == "tool_use":
                tool_use_id = block.id
                break

        # Ask the gatekeeper
        context = GatekeeperContext(
            alias_map=alias_map,
            original_request=original_request,
            llm_question=result.question,
            conversation_summary=_summarize_messages(messages),
        )
        decision = gatekeeper.evaluate(context, request_id)

        if decision.decision == "accept":
            # Update alias map with new aliases, but only send alias names to LLM
            for alias, real_value in decision.new_aliases.items():
                alias_map.add_mapping(alias, real_value)
            alias_names = ", ".join(decision.new_aliases.keys())
            tool_result_text = f"The information you requested is available as: {alias_names}"

        elif decision.decision == "refuse":
            tool_result_text = (
                "This information cannot be provided. Proceed with what you have."
            )

        else:  # defer_to_user
            if user_input_fn is None:
                tool_result_text = (
                    "This information cannot be provided. Proceed with what you have."
                )
            else:
                user_response = user_input_fn(result.question)
                if not user_response or user_response.lower() == "refuse":
                    tool_result_text = (
                        "This information cannot be provided. Proceed with what you have."
                    )
                else:
                    alias = _generate_alias(alias_map)
                    alias_map.add_mapping(alias, user_response)
                    tool_result_text = (
                        f"The information you requested is available as: {alias}"
                    )

        # Append tool_result to messages
        messages.append(
            {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": tool_use_id,
                        "content": tool_result_text,
                    }
                ],
            }
        )

    # Past max rounds: send a final nudge
    result, raw_response = remote.send(
        system_prompt,
        messages
        + [
            {
                "role": "user",
                "content": "You must provide a final response now using the respond tool. Do not ask for more information.",
            },
        ],
    )

    if isinstance(result, LLMRespondResult):
        return ExecutionPayload(
            response_text=result.response_text,
            action_script=result.action_script,
            alias_map=alias_map,
            request_id=request_id,
        )

    # LLM still refused to respond — return failure
    return ExecutionPayload(
        response_text="[CLOAK] Negotiation failed: LLM did not produce a final response.",
        action_script=None,
        alias_map=alias_map,
        request_id=request_id,
    )
