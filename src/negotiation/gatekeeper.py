import json

from openai import OpenAI

from .schemas import GatekeeperContext, NegotiationDecision

SYSTEM_PROMPT_TEMPLATE = """\
You are a privacy gatekeeper. A remote LLM is helping a user with a task, but \
all PII has been replaced with aliases. The LLM has asked for more information. \
Your job: decide if the request is for genuinely NEW information, or if the LLM \
is trying to learn the real values behind existing aliases.

Original user request (with real values -- the LLM never sees this): {original_request}
Current aliases the LLM knows about: {alias_map_json}
LLM asked: "{llm_question}"
Conversation so far: {conversation_summary}

RULES:
1. The LLM's output is post-processed: aliases are substituted with real values \
before execution. So the LLM usually does NOT need to know real values.
2. REFUSE if the LLM is asking for info it doesn't need, or if revealing it would \
expose sensitive PII unnecessarily.
3. If the LLM genuinely needs a PROPERTY of an alias (e.g. "what country is place_1 \
in?", "is name_1 male or female?"), you have two options:
   a. If the property is inconsequential (not sensitive), you may reveal it directly.
   b. Otherwise, create a MORE DESCRIPTIVE alias that gives the LLM the context it \
needs without revealing the real value (e.g. rename place_1 -> city_country_1, or \
create a new alias like country_of_place_1).
4. ACCEPT and provide new aliases when the LLM needs genuinely new information that \
no existing alias covers (e.g. a missing departure city, a preference).
5. DEFER_TO_USER if in doubt about whether to reveal. When uncertain, always defer.

If ACCEPT: provide real values + create safe aliases (format: category_descriptor_N).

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
            decision = data["decision"].lower().strip()
            return NegotiationDecision(
                request_id=data.get("request_id", request_id),
                llm_question=data.get("llm_question", context.llm_question),
                decision=decision,
                new_aliases=data.get("new_aliases", {}),
            )
        except (json.JSONDecodeError, KeyError):
            # Malformed response: safest default is defer_to_user
            return NegotiationDecision(
                request_id=request_id,
                llm_question=context.llm_question,
                decision="defer_to_user",
            )
