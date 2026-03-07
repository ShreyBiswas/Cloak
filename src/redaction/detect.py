import json
import os
import re
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from .schemas import PIIEntry

load_dotenv()

_SYSTEM_PROMPT_PATH = Path(__file__).parent / "system_prompt.txt"

_DEFAULT_MODEL = "claude-haiku-4-5"


def detect_pii(prompt: str) -> list[PIIEntry]:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError("ANTHROPIC_API_KEY environment variable not set")

    model = os.environ.get("REDACTION_MODEL", _DEFAULT_MODEL)

    client = anthropic.Anthropic(api_key=api_key)

    response = client.messages.create(
        model=model,
        max_tokens=8192,
        system=_SYSTEM_PROMPT_PATH.read_text(),
        messages=[{"role": "user", "content": prompt}],
        temperature=0.0,
    )

    content = response.content[0].text or "[]"

    # Strip markdown code fences if present
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
    if content.startswith("```"):
        content = content.split("```")[1]
        if content.startswith("json"):
            content = content[4:]
        content = content.strip()

    raw = json.loads(content)
    return [PIIEntry.model_validate(entry) for entry in raw]
