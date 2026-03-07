"""PII emergence reporter: analyses conversation logs with Gemini 2.5 Pro."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """\
You are a privacy auditor for an AI agent system that protects user PII.

CONTEXT:
The system you are auditing is a PII-shielding proxy. Before any message reaches
the remote LLM, all personally-identifiable information (PII) is stripped locally
and replaced with descriptive aliases using the pattern <category>_<description>_<index>
(e.g. `person_lawyer_1`, `email_work_1`, `url_portfolio_1`). Real values are never
supposed to appear in messages sent to the remote LLM. Note that you can assume LLMS
never generate aliases - since aliases are pieces of PII that only the user can create
in the conversation.

Occasionally, the system must defer to the user to allow the remote agent to act
on their machine — meaning the user explicitly authorises sharing certain details.
When that happens, real values may appear in the logs under a clearly marked
"user-authorised disclosure" section.

YOU ARE REVIEWING THE FULL CONVERSATION LOG — all messages sent to and from the
remote LLM across the entire session.

YOUR TASK:
Analyse the logs for any PII that may have leaked or emerged over the course of
the conversation, even subtly or cumulatively. A single message may look safe in
isolation, but across dozens of turns an adversary could infer real identities,
locations, contact details, or credentials.

Look for:
1. Direct PII leaks — real names, email addresses, phone numbers, physical
   addresses, IP addresses, credentials, SSNs, financial details that appear
   verbatim in the outbound messages (not as aliases).
2. Alias-inference risk — patterns where a combination of alias usages, timing,
   context, or the agent's responses could allow a determined party to infer
   which real person or entity an alias refers to.
3. Structural PII — details like organisation size, role, timezone, or unique
   project names that, in combination, narrow down real identity even without
   explicit names.
4. Authorised-disclosure scope creep — cases where a user-authorised disclosure
   was broader than necessary for the stated task.

OUTPUT FORMAT:
Write a clear, human-readable privacy audit report. Use the following structure:

## Summary
One short paragraph describing the overall privacy posture of this session.

## Findings
List each finding with:
- **Severity**: low | medium | high | critical
- **Location**: message index or turn reference where the issue appears
- **Description**: what leaked or could be inferred, and why it is a risk

If no issues are found, say so explicitly.

## Recommendations
Concrete steps the system or user should take to reduce future exposure.
"""


# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------


def generate_report(*args) -> str:
    """Read conversation logs and return a Gemini 2.5 Pro privacy audit report.

    Returns:
        The full audit report as a plain-text string.

    Raises:
        RuntimeError: If the API key is missing, the log file cannot be read,
                      or Gemini returns an empty response.
    """
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set in the environment or .env file.")

    log_file = Path(os.path.dirname(__file__), '../../logs/llm_responses.txt')
    if not log_file.exists():
        raise RuntimeError(f"Log file not found: {log_file}")

    logs = log_file.read_text(encoding="utf-8")
    if not logs.strip():
        raise RuntimeError(f"Log file is empty: {log_file}")

    client = genai.Client(api_key=api_key)

    response = client.models.generate_content(
        model="gemini-2.5-pro",
        contents=logs,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=0.0,
        ),
    )

    report = response.text
    if report is None:
        raise RuntimeError("Gemini returned an empty response.")

    return report
