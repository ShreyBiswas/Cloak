import json

import anthropic  # noqa: F401 (used conditionally for Claude models)
from openai import OpenAI

from .schemas import GatekeeperContext, NegotiationDecision


def _is_claude_model(model: str) -> bool:
    return "claude" in model.lower()


SYSTEM_PROMPT_TEMPLATE = """\
You are a privacy gatekeeper. A remote LLM is helping a user with a task, but \
all PII has been replaced with aliases. The LLM has asked for more information. \
Your job: decide whether to answer, and if so, provide a direct answer WITHOUT \
revealing the real values behind aliases.

Original user request (with real values -- the LLM never sees this): {original_request}
Current aliases the LLM knows about: {alias_map_json}
LLM asked: "{llm_question}"
Conversation so far: {conversation_summary}

RULES:
1. The LLM's output is post-processed: aliases are substituted with real values \
before execution. So the LLM NEVER needs to know real PII values.
2. REFUSE if the LLM is asking for the real values behind aliases, or for info \
it doesn't need, or if revealing it would expose sensitive PII.
3. ACCEPT when you can answer the LLM's question using a non-PII fact derived \
from the real values you have. Put your answer in the "answer" field. \
Examples:
   - "Do person_name_1 and person_name_2 have rhyming last names?" → answer: \
"No, their last names do not rhyme." (you know the real names, so you can check)
   - "Is person_name_1 male or female?" → answer: "Male"
   - "What country is address_1 in?" → answer: "United Kingdom"
   - "How many words are in person_name_1?" → answer: "2"
   - "What file extension is in filename_1?" → answer: ".pdf"
4. Your answer MUST NOT contain real PII values (names, addresses, emails, etc.). \
Only provide non-identifying properties, counts, yes/no answers, categories, etc.
5. DEFER_TO_USER only when the LLM asks for genuinely new information that is NOT \
present in the original user request AND cannot be inferred from the aliases and \
context you already have. Before deferring, ask yourself: "Can I answer this with \
what I already know?" If yes, use ACCEPT or REFUSE instead.
6. REFUSE rather than DEFER when the LLM is fishing for real values behind aliases.

Always include a "reasoning" field explaining WHY you chose your decision.

Respond in JSON:
{{"request_id": "...", "llm_question": "...", "decision": "accept|refuse|defer_to_user",
 "reasoning": "...", "answer": "your direct answer here, or null if refusing/deferring"}}"""


class GatekeeperClient:
    def __init__(
        self, api_key: str, base_url: str, model: str, *, anthropic_api_key: str = ""
    ) -> None:
        self.model = model
        if _is_claude_model(model):
            self._anthropic = anthropic.Anthropic(api_key=anthropic_api_key or api_key)
            self._openai = None
        else:
            self._openai = OpenAI(api_key=api_key, base_url=base_url)
            self._anthropic = None

    def _call_llm(self, system_prompt: str, user_message: str) -> str:
        if self._anthropic is not None:
            response = self._anthropic.messages.create(
                model=self.model,
                max_tokens=1024,
                system=system_prompt,
                messages=[{"role": "user", "content": user_message}],
            )
            return response.content[0].text
        assert self._openai is not None
        response = self._openai.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            response_format={"type": "json_object"},
        )
        return response.choices[0].message.content

    def evaluate(self, context: GatekeeperContext, request_id: str) -> NegotiationDecision:
        system_prompt = SYSTEM_PROMPT_TEMPLATE.format(
            original_request=context.original_request,
            alias_map_json=json.dumps(context.alias_map.alias_to_value, indent=2),
            llm_question=context.llm_question,
            conversation_summary=context.conversation_summary,
        )

        raw = self._call_llm(system_prompt, f"Evaluate this info request. request_id: {request_id}")
        try:
            # Strip markdown code fences if present (Claude models don't support response_format)
            text = raw.strip()
            if text.startswith("```"):
                text = text.split("\n", 1)[1]  # remove ```json line
                text = text.rsplit("```", 1)[0]  # remove trailing ```
            data = json.loads(text)
            decision = data["decision"].lower().strip()

            answer = data.get("answer")
            if isinstance(answer, str):
                answer = answer.strip() or None
            else:
                answer = None

            return NegotiationDecision(
                request_id=data.get("request_id", request_id),
                llm_question=data.get("llm_question", context.llm_question),
                decision=decision,
                reasoning=data.get("reasoning", ""),
                answer=answer,
            )
        except (json.JSONDecodeError, KeyError):
            # Malformed response: safest default is defer_to_user
            return NegotiationDecision(
                request_id=request_id,
                llm_question=context.llm_question,
                decision="defer_to_user",
            )
