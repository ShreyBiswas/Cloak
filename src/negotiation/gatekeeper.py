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
4. ACCEPT and provide new aliases when the information is derivable from what you \
already know. You have the REAL VALUES in the alias map above — use them. \
Examples: if person_name_1 = "John Smith" and the LLM asks for the last name, \
you already know it is "Smith" — create {{"last_name_1": "Smith"}}. If it asks \
for initials, extract "J.S." Similarly for address components, digits, etc, so you can provide them. \
Do NOT claim the information is unavailable when it is sitting in the alias map.
5. DEFER_TO_USER is a LAST RESORT. Only use it when the LLM asks for genuinely new \
information that is NOT present in the original user request AND cannot be inferred \
or answered from the aliases and context you already have. Before deferring, ask \
yourself: "Can I answer this with what I already know?" If yes, use ACCEPT or REFUSE \
instead. Examples of when to defer: the user never mentioned a departure city and \
the LLM needs one; the user didn't specify a date preference and there's no way to \
infer it.
6. REFUSE rather than DEFER when the LLM is fishing for real values behind aliases.

CRITICAL: new_aliases values MUST be the actual real values extracted from the \
original user request — never alias names, never placeholders. \
WRONG: {{"last_name_1": "person_name_1"}} — this is an alias name, not a value. \
CORRECT: {{"last_name_1": "Smith"}} — this is the real value extracted from the request. \
You can ONLY create aliases for values that appear in the original user request. \
NEVER fabricate, guess, or generate placeholder values. If the information \
is not in the original request, you MUST use defer_to_user.

If ACCEPT: provide real values extracted from the original request + create safe \
aliases (format: category_descriptor_N).
If the LLM is asking a YES/NO or factual PROPERTY question (e.g. "do these rhyme?", \
"is this male or female?", "what currency?"), use "direct_answer" to give the answer \
as a short text string. This is for facts that are NOT new alias values — just answers. \
You can combine direct_answer with new_aliases if appropriate.

Always include a "reasoning" field explaining WHY you chose your decision.

Respond in JSON:
{{"request_id": "...", "llm_question": "...", "decision": "accept|refuse|defer_to_user",
 "reasoning": "...", "new_aliases": {{"alias": "real_value"}}, "direct_answer": "...or null"}}"""


class GatekeeperClient:
    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model

    def evaluate(self, context: GatekeeperContext, request_id: str) -> NegotiationDecision:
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
            raw_aliases: dict[str, str] = data.get("new_aliases", {})
            existing_aliases = set(context.alias_map.alias_to_value.keys())
            existing_values = list(context.alias_map.alias_to_value.values())
            valid_aliases = {}
            for alias, value in raw_aliases.items():
                if value == alias or value in existing_aliases:
                    continue
                # Validate: value must be derivable from an existing real value
                # (substring match), not hallucinated from the prompt text
                value_lower = value.lower()
                is_derivable = any(value_lower in real.lower() for real in existing_values)
                if not is_derivable:
                    continue
                valid_aliases[alias] = value

            direct_answer = data.get("direct_answer")
            if isinstance(direct_answer, str):
                direct_answer = direct_answer.strip() or None
            else:
                direct_answer = None

            return NegotiationDecision(
                request_id=data.get("request_id", request_id),
                llm_question=data.get("llm_question", context.llm_question),
                decision=decision,
                reasoning=data.get("reasoning", ""),
                new_aliases=valid_aliases,
                direct_answer=direct_answer,
            )
        except (json.JSONDecodeError, KeyError):
            # Malformed response: safest default is defer_to_user
            return NegotiationDecision(
                request_id=request_id,
                llm_question=context.llm_question,
                decision="defer_to_user",
            )
