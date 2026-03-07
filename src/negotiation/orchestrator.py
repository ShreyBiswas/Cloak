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
You are a helpful assistant operating in a privacy-preserving system. The user's \
request contains ALIASES that replace private information. You will NEVER see the \
real values -- but that's fine, because your output will be post-processed: every \
alias in your response and code will be substituted with the real value before \
the user sees or runs it.

Aliases present: {alias_names}

IMPORTANT: Alias names are INFORMATIVE. They follow the pattern category_descriptor_N \
and tell you the type and role of the data. For example, person_lawyer_1 is a \
person who is a lawyer, home_address_1 is a home address, destination_city_1 is \
a destination city. Use this semantic information to reason about aliases without \
needing their real values.

Rules:
- Write action scripts in REPL style: top-level statements that run directly, \
print results as they go, and assign the final answer to a variable called \
`result`. Do NOT wrap everything in a `main()` function or use \
`if __name__ == "__main__":` guards — the sandbox evaluates the code directly \
as a module body, not as a script entry point.
- Treat aliases as opaque variables. Write code and responses using them directly.
- Your code WILL be executed with real values substituted as STRINGS. Every alias \
becomes a quoted string at runtime (e.g. `milestone_fee_1` becomes `"GBP 32,000.00"`). \
So `name_1[0]` works correctly at runtime — you do NOT need to know the actual value.
- In code, use aliases as VARIABLE NAMES or STRING LITERALS — real values will \
be substituted before execution. NEVER hardcode or guess real values in your code.
- For string arguments (e.g. function calls, print statements), pass the alias \
inside a string literal: `func("alias_1")` → becomes `func("John Smith")` at \
runtime. This is safe even when real values contain spaces or special characters.
- For variable-style use (e.g. dict keys, assignments, calling methods on the \
value), use the alias bare: `alias_1.upper()`, `d[alias_1]`.
- If you need to do arithmetic, parse the string first: \
`float(milestone_fee_1.replace(",", "").split()[-1])` to extract the number.
- NEVER ask for the real/actual values behind aliases. You don't need them.
- **Proactively use ask_for_info** to ask about PROPERTIES of aliases rather than \
computing things yourself. Examples: "Do person_name_1 and person_name_2 have \
rhyming last names?", "What city is address_1 in?", "What currency is \
fee_1 denominated in?", "Is person_name_1 male or female (for honorifics)?", \
"What industry is company_name_1 in?". This is always preferred over code — \
the gatekeeper can answer with a simple fact, revealing nothing about the raw \
values themselves.
- Do NOT guess or infer properties from alias names — always ask.
- Only fall back to code when ask_for_info is refused or the property is \
genuinely unavailable. For example: if the gatekeeper refuses a rhyme question, \
compute `person_name_1.split()[-1][-3:]` as a last resort.
- Ask for ONE piece of information per ask_for_info call. Do not bundle multiple \
questions together — a bundled request is more likely to be refused entirely. \
Ask the most important thing first, then ask follow-ups if needed.
- You may also ask about genuinely missing information not covered by any alias \
(e.g. a departure city when only the destination is given).
- A privacy gatekeeper will evaluate each ask_for_info request and either answer, \
provide a more descriptive alias, or refuse. This is expected and normal.
- When you have enough information to give a high-quality answer, use respond.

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
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype == "text":
                    parts.append(f"{role}: {block['text'][:200]}")
                elif btype == "tool_use":
                    parts.append(f"{role}: [tool_use:{block['name']}] {str(block['input'])[:200]}")
                elif btype == "tool_result":
                    parts.append(f"{role}: [tool_result] {block.get('content', '')[:200]}")
    return "\n".join(parts[-6:])  # last few exchanges


def _log(verbose: bool, msg: str) -> None:
    if verbose:
        print(msg)


def _emit(on_event: Callable[[str, dict], None] | None, event_type: str, data: dict) -> None:
    if on_event is not None:
        on_event(event_type, data)


def run_negotiation(
    redacted_request: RedactedRequest,
    alias_map: AliasMap,
    original_request: str,
    *,
    config: NegotiationConfig | None = None,
    user_input_fn: Callable[[str, AliasMap], str | None] | None = None,
    on_event: Callable[[str, dict], None] | None = None,
    max_rounds: int | None = None,
    verbose: bool = False,
    audit_rounds: list[dict] | None = None,
) -> ExecutionPayload:
    if config is None:
        config = NegotiationConfig()

    if max_rounds is None:
        max_rounds = config.max_rounds

    remote = RemoteLLMClient(api_key=config.anthropic_api_key, model=config.remote_model)
    gatekeeper = GatekeeperClient(
        api_key=config.huggingface_api_key,
        base_url=config.huggingface_base_url,
        model=config.gatekeeper_model,
    )

    system_prompt = _build_system_prompt(redacted_request)
    messages: list[dict] = [{"role": "user", "content": redacted_request.redacted_text}]
    request_id = str(uuid4())

    for round_num in range(max_rounds):
        _log(verbose, f"\n  [Round {round_num + 1}/{max_rounds}] Sending to remote LLM...")
        result, raw_response = remote.send(system_prompt, messages)

        # Append the assistant response to message history (serialize to dicts)
        messages.append(
            {
                "role": "assistant",
                "content": [block.model_dump() for block in raw_response.content],
            }
        )

        if isinstance(result, LLMRespondResult):
            _log(verbose, f"  [Round {round_num + 1}] LLM called respond.")
            _log(verbose, f"    response_text: {result.response_text[:120]}...")
            if result.action_script:
                _log(verbose, f"    action_script: ({len(result.action_script)} chars)")
            _emit(
                on_event,
                "negotiation",
                {
                    "title": "LLM: Final Response",
                    "data": {
                        "round": round_num + 1,
                        "type": "respond",
                        "response_text": result.response_text,
                    },
                },
            )
            return ExecutionPayload(
                response_text=result.response_text,
                action_script=result.action_script,
                alias_map=alias_map,
                request_id=request_id,
                negotiation_log=list(messages),
            )

        assert isinstance(result, LLMInfoRequest)
        _log(verbose, f"  [Round {round_num + 1}] LLM called ask_for_info:")
        _log(verbose, f"    question: {result.question}")
        _log(verbose, f"    reasoning: {result.reasoning}")
        _emit(
            on_event,
            "negotiation",
            {
                "title": "LLM: Info Request",
                "data": {
                    "round": round_num + 1,
                    "type": "ask_for_info",
                    "question": result.question,
                    "reasoning": result.reasoning,
                },
            },
        )

        # Find the tool_use_id from the raw response
        tool_use_id = None
        for block in raw_response.content:
            if block.type == "tool_use":
                tool_use_id = block.id
                break

        # Ask the gatekeeper
        _log(verbose, "  [Gatekeeper] Evaluating info request...")
        context = GatekeeperContext(
            alias_map=alias_map,
            original_request=original_request,
            llm_question=result.question,
            conversation_summary=_summarize_messages(messages),
        )
        decision = gatekeeper.evaluate(context, request_id)
        _log(verbose, f"  [Gatekeeper] Decision: {decision.decision}")
        _emit(
            on_event,
            "decision",
            {
                "title": f"Gatekeeper: {decision.decision.upper()}",
                "data": {
                    "round": round_num + 1,
                    "decision": decision.decision,
                    "llm_question": result.question,
                    "new_aliases": list(decision.new_aliases.keys()),
                },
            },
        )
        if decision.reasoning:
            _log(verbose, f"  [Gatekeeper] Reasoning: {decision.reasoning}")

        if decision.decision == "accept":
            # Update alias map with new aliases, but only send alias names to LLM
            for alias, real_value in decision.new_aliases.items():
                alias_map.add_mapping(alias, real_value)
                _log(verbose, f"    New alias: {alias} -> (real value stored locally)")

            parts = []
            if decision.new_aliases:
                alias_names = ", ".join(decision.new_aliases.keys())
                parts.append(f"The information you requested is available as: {alias_names}")
            if decision.direct_answer:
                parts.append(decision.direct_answer)
            tool_result_text = (
                "\n".join(parts)
                if parts
                else (
                    "Accepted, but no new information to provide. "
                    "Try a code-based approach using the alias variables."
                )
            )

        elif decision.decision == "refuse":
            _log(verbose, "    Info request refused.")
            tool_result_text = (
                "This information cannot be provided directly. "
                "Try a code-based approach instead — compute what you need "
                "from the alias variables at runtime (e.g. alias.split()[-1], "
                "alias[-2:], alias[0]) rather than asking for it."
            )

        else:  # defer_to_user
            _log(verbose, "    Deferring to user...")
            if user_input_fn is None:
                _log(verbose, "    No user_input_fn — treating as refuse.")
                tool_result_text = (
                    "This information cannot be provided. Proceed with what you have."
                )
            else:
                user_response = user_input_fn(result.question, alias_map)
                if user_response is None:
                    _log(verbose, "    User refused.")
                    tool_result_text = (
                        "This information cannot be provided. Proceed with what you have."
                    )
                else:
                    # Redact known PII from user response before sending to LLM
                    redacted_response = alias_map.redact(user_response)
                    _log(verbose, f"    User provided info (redacted: {redacted_response}).")
                    tool_result_text = redacted_response

        _log(verbose, f"  [Tool result] {tool_result_text}")

        if audit_rounds is not None:
            audit_rounds.append(
                {
                    "round_number": round_num + 1,
                    "llm_question": result.question,
                    "llm_reasoning": result.reasoning,
                    "gatekeeper_decision": decision.decision,
                    "gatekeeper_reasoning": decision.reasoning,
                    "new_aliases": list(decision.new_aliases.keys()),
                    "tool_result_text": tool_result_text,
                }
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

    _log(verbose, f"\n  [Nudge] Max rounds ({max_rounds}) exhausted. Forcing final response...")
    # Past max rounds: add nudge as a text block alongside the last tool_result
    # (can't add a separate user message — would create consecutive user messages)
    nudge_text = "You must provide a final response now using the respond tool. Do not ask for more information."
    nudge_messages = list(messages)
    last = nudge_messages[-1]
    if isinstance(last.get("content"), list):
        nudge_messages[-1] = {
            "role": "user",
            "content": [*last["content"], {"type": "text", "text": nudge_text}],
        }
    else:
        nudge_messages.append({"role": "user", "content": nudge_text})

    result, raw_response = remote.send(system_prompt, nudge_messages)

    if isinstance(result, LLMRespondResult):
        return ExecutionPayload(
            response_text=result.response_text,
            action_script=result.action_script,
            alias_map=alias_map,
            request_id=request_id,
            negotiation_log=list(nudge_messages),
        )

    # LLM still refused to respond — return failure
    return ExecutionPayload(
        response_text="[CLOAK] Negotiation failed: LLM did not produce a final response.",
        action_script=None,
        alias_map=alias_map,
        request_id=request_id,
        negotiation_log=list(nudge_messages),
    )
