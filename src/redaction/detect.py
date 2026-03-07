import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from huggingface_hub import InferenceClient

from .schemas import PIIEntry

load_dotenv()

_SYSTEM_PROMPT = (Path(__file__).parent / "system_prompt.txt").read_text()

_DEFAULT_MODEL = "Qwen/Qwen2.5-7B-Instruct"


def detect_pii(prompt: str) -> list[PIIEntry]:
    api_key = os.environ.get("HF_TOKEN")
    if not api_key:
        raise ValueError("HF_TOKEN environment variable not set")

    model = os.environ.get("HF_MODEL", _DEFAULT_MODEL)

    client = InferenceClient(api_key=api_key)

    response = client.chat_completion(
        model=model,
        messages=[
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        temperature=0.01,
    )

    content = response.choices[0].message.content or "[]"

    # Strip markdown code fences if present
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
    if content.startswith("```"):
        content = content.split("```")[1]
        if content.startswith("json"):
            content = content[4:]
        content = content.strip()

    raw = json.loads(content)
    return [PIIEntry.model_validate(entry) for entry in raw]
