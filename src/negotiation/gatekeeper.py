import json

from openai import OpenAI

from .schemas import GatekeeperContext, NegotiationDecision

SYSTEM_PROMPT_TEMPLATE = """\
You are a privacy gatekeeper. A remote LLM is helping a user, but PII has been
replaced with aliases. The LLM asked for more information. Decide if revealing
it is SAFE and NECESSARY.

Original user request: {original_request}
Current alias mappings: {alias_map_json}
LLM asked: "{llm_question}"
Conversation so far: {conversation_summary}

Rules:
1. ACCEPT if info is genuinely needed AND not excessively sensitive.
2. REFUSE if info is unnecessary or would expose unneeded PII.
3. DEFER_TO_USER if uncertain -- let the human decide.

If ACCEPT: provide real value + create a safe alias (format: category_descriptor_N).

Respond in JSON:
{{"request_id": "...", "llm_question": "...", "decision": "accept|refuse|defer_to_user",
 "new_aliases": {{"alias": "real_value"}}}}"""


class GatekeeperClient:
    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model

    def evaluate(
        self, context: GatekeeperContext, request_id: str
    ) -> NegotiationDecision:
        system_prompt = SYSTEM_PROMPT_TEMPLATE.format(
            original_request=context.original_request,
            alias_map_json=json.dumps(context.alias_map.alias_to_value, indent=2),
            llm_question=context.llm_question,
            conversation_summary=context.conversation_summary,
        )

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": f"Evaluate this info request. request_id: {request_id}",
                },
            ],
            response_format={"type": "json_object"},
        )

        raw = response.choices[0].message.content
        try:
            data = json.loads(raw)
            return NegotiationDecision(
                request_id=data.get("request_id", request_id),
                llm_question=data.get("llm_question", context.llm_question),
                decision=data["decision"],
                new_aliases=data.get("new_aliases", {}),
            )
        except (json.JSONDecodeError, KeyError):
            # Malformed response: safest default is defer_to_user
            return NegotiationDecision(
                request_id=request_id,
                llm_question=context.llm_question,
                decision="defer_to_user",
            )
