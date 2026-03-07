import anthropic

from .schemas import LLMInfoRequest, LLMRespondResult

TOOLS = [
    {
        "name": "respond",
        "description": (
            "Use this when you have enough information to provide a final response. "
            "Put ALL prose, instructions, and explanations in response_text. "
            "Only use action_script if you are providing runnable code (Python, bash, etc.)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "response_text": {
                    "type": "string",
                    "description": (
                        "Your full response to the user, using aliases. Include all prose, "
                        "explanations, step-by-step instructions, email drafts, and any "
                        "non-code content here."
                    ),
                },
                "action_script": {
                    "type": ["string", "null"],
                    "description": (
                        "Runnable code ONLY (Python, bash, etc.). Do NOT put prose, "
                        "comments-only text, email drafts, or pseudo-steps here. "
                        "Leave null if no executable code is needed."
                    ),
                },
            },
            "required": ["response_text"],
        },
    },
    {
        "name": "ask_for_info",
        "description": (
            "Use this when you need additional information to fulfill the request. "
            "Explain what you need and why."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": "The information you need.",
                },
                "reasoning": {
                    "type": "string",
                    "description": "Why you need this information.",
                },
                "aliases_referenced": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Aliases relevant to this question.",
                },
            },
            "required": ["question", "reasoning"],
        },
    },
]


class RemoteLLMClient:
    def __init__(self, api_key: str, model: str) -> None:
        self.client = anthropic.Anthropic(api_key=api_key)
        self.model = model

    def send(
        self,
        system_prompt: str,
        messages: list[dict],
    ) -> tuple[LLMRespondResult | LLMInfoRequest, anthropic.types.Message]:
        response = self.client.messages.create(
            model=self.model,
            max_tokens=4096,
            system=system_prompt,
            messages=messages,
            tools=TOOLS,
            tool_choice={"type": "any"},
        )

        # Find the tool_use block
        for block in response.content:
            if block.type == "tool_use":
                if block.name == "respond":
                    result = LLMRespondResult(
                        response_text=block.input["response_text"],
                        action_script=block.input.get("action_script"),
                    )
                    return result, response
                elif block.name == "ask_for_info":
                    result = LLMInfoRequest(
                        question=block.input["question"],
                        reasoning=block.input["reasoning"],
                        aliases_referenced=block.input.get("aliases_referenced", []),
                    )
                    return result, response

        raise ValueError(f"No tool_use block found in response: {response.content}")
