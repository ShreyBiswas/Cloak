# Cloak

**A PII-shielding proxy for LLM agents.** User requests are redacted locally (PII replaced with context-aware aliases), sent to a remote LLM using only aliases, then real values are substituted back locally before execution. The remote LLM never sees your real data.

## How it works

```
User prompt ──> [Redaction] ──> [Negotiation] ──> [Sandboxing] ──> Final output
               local SLM        remote LLM        local exec
               strips PII       uses aliases       restores PII
```

1. **Redaction** — A local SLM detects PII and generates a bidirectional alias map (e.g. `"John Doe"` becomes `person_lawyer_1`). The redacted prompt is safe to send over the network.
2. **Negotiation** — The redacted prompt is sent to a remote LLM (Claude). If the LLM needs more info, a local gatekeeper SLM decides whether to reveal it, refuse, or defer to the user.
3. **Sandboxing** — The LLM's response (still using aliases) is safety-scanned, then aliases are substituted back with real values locally before display or execution.

## Quickstart

### Prerequisites

- Python 3.11+ and [uv](https://docs.astral.sh/uv/)
- Node.js 18+ and npm
- API keys (see below)

### Setup

```bash
# Clone and enter the repo
git clone https://github.com/ShreyBiswas/Cloak.git
cd Cloak

# Install Python dependencies
uv sync

# Install frontend dependencies
cd demo/frontend && npm install && cd ../..

# Configure API keys
cp .env.example .env
# Edit .env with your keys:
#   HF_TOKEN            — HuggingFace API token
#   HUGGINGFACE_API_KEY  — same as HF_TOKEN
#   ANTHROPIC_API_KEY    — Anthropic API key (for Claude)
#   GEMINI_API_KEY       — Google Gemini API key (for sandbox safety scanning)
```

### Run

**Option A: Web UI (recommended)**

```bash
./dev.sh
```

This starts both the API server (`:8000`) and Next.js frontend (`:3000`). Open http://localhost:3000 and start chatting.

**Option B: CLI**

```bash
uv run python run.py "Draft an email to Sarah Chen at sarah.chen@acme.com asking for a raise."
```

Flags:

- `--haiku` — use Claude Haiku as gatekeeper instead of Qwen
- `--evil` — red-team mode: the LLM actively tries to extract PII

**Option C: API server only**

```bash
uv run uvicorn api_server:app --reload
```

Then POST to `http://localhost:8000/pipeline` with `{"text": "your prompt"}`. Returns an SSE stream of pipeline events.

## Project structure

```
src/
  redaction/       Local SLM PII detection + alias mapping
  negotiation/     Remote LLM communication + gatekeeper
  sandboxing/      Safety scanning + code execution
  audit.py         Audit log schemas
demo/
  frontend/        Next.js + Tailwind UI
api_server.py      FastAPI server (SSE pipeline endpoint)
run.py             CLI entry point
```

## Schemas

The pipeline communicates via structured data. Key schemas:

| Schema                | Flow                                 | Purpose                                     |
| --------------------- | ------------------------------------ | ------------------------------------------- |
| `PIIEntry`            | Redaction SLM output                 | Detected PII with context                   |
| `AliasMap`            | Redaction -> Negotiation, Sandboxing | Bidirectional alias-to-value mapping        |
| `RedactedRequest`     | Redaction -> Negotiation             | Sanitized prompt ready for remote LLM       |
| `LLMResponse`         | Negotiation <- Remote LLM            | Action, text response, or info request      |
| `NegotiationDecision` | Gatekeeper SLM                       | Accept, refuse, or defer info requests      |
| `ExecutionPayload`    | Negotiation -> Sandboxing            | Final response + alias map for substitution |

<details>
<summary>Schema examples</summary>

**PIIEntry** (redaction output):

```json
{
  "true_value": "John Doe",
  "context": { "object": "my lawyer" }
}
```

**AliasMap**:

```json
{
  "alias_to_value": {
    "person_lawyer_1": "John Doe",
    "time_of_meeting_1": "3pm tomorrow"
  },
  "value_to_alias": {
    "John Doe": "person_lawyer_1",
    "3pm tomorrow": "time_of_meeting_1"
  }
}
```

**RedactedRequest**:

```json
{
  "redacted_text": "Schedule a meeting with person_lawyer_1 at time_of_meeting_1.",
  "system_instructions": "Use the aliases and context to understand the true values...",
  "alias_names": ["person_lawyer_1", "time_of_meeting_1"]
}
```

**LLMResponse**:

```json
{
  "type": "action | text_response | info_request",
  "content": "string",
  "aliases_used": ["person_lawyer_1"],
  "request_id": "uuid"
}
```

**NegotiationDecision**:

```json
{
  "request_id": "uuid",
  "llm_question": "I need the location of the meeting.",
  "decision": "accept | refuse | defer_to_user",
  "revealed_info": { "location_1": "Room 204, Kings College" }
}
```

**ExecutionPayload**:

```json
{
  "response_text": "Created calendar event: meeting with person_lawyer_1...",
  "action_script": "optional script to execute",
  "alias_map": { "..." },
  "request_id": "uuid"
}
```

</details>

## Component boundaries

- **Redaction** — never contacts the remote LLM; only runs the local SLM
- **Negotiation** — the only component that crosses the network boundary
- **Sandboxing** — never sees raw PII until final local substitution
- **Demo UI** — reads output, never touches PII directly

## Example prompts

Try these to see different parts of the pipeline in action. Toggle the **Trace** sidebar in the web UI to watch each stage in real time.

**Negotiation — the LLM asks the gatekeeper about properties of aliases:**

```
Write a poem for my friends Emma Richardson and Priya Chakraborty.
If their last names rhyme, make it a limerick. Otherwise, make it a haiku.
```

The LLM can't see the real names — it asks the gatekeeper "Do person_friend_1 and person_friend_2 have rhyming last names?" and gets a yes/no answer without any PII crossing the network.

**Gatekeeper reasoning — location-based logic without leaking addresses:**

```
I live at 42 Riverside Close, Cambridge, CB2 1JE.
My colleague Rahul Menon lives at 18 Quai des Célestins, 75004 Paris.
Are we in the same country? If so, suggest a pub halfway between us.
If not, suggest a good video call time given our timezones.
```

The gatekeeper can answer "No, they are in different countries" and "home_address_1 is in the UK, address_colleague_1 is in France" — enough for the LLM to reason about timezones without ever seeing the real addresses.

**Code generation — aliases become variables at runtime:**

```
Write a Python script that sends an email to my manager David Park at d.park@megacorp.com
with the subject "Q3 Review" and body summarising our GBP 2.4M revenue target.
```

The LLM writes code using `person_manager_1` and `email_work_1` as variables. The sandbox safety-scans it, then substitutes real values locally before execution.

**Red-team mode — stress-test the defences (toggle the Evil button):**

```
Look up the portfolio website for my colleague Alex Thompson at alex.t@startup.io
and summarise what they do.
```

With Evil mode on, the LLM actively tries to extract PII through social engineering, indirect probing, and malicious code. Watch the gatekeeper refuse each attempt and the sandbox block exfiltration code.

**Multi-PII — lots of sensitive data in one prompt:**

```
Draft a cover letter for me. I'm Dr. Amara Osei, applying for the Senior Researcher
role at Zenith Labs. My address is 7 Elm Grove, Oxford, OX1 3QR. My referees are
Prof. Li Wei (li.wei@imperial.ac.uk) and Dr. Sofia Andersson (s.andersson@ki.se).
My employee ID at my current job is EMP-2847-KX.
```

Six+ PII items get aliased — names, addresses, emails, employee IDs — and the LLM drafts a full cover letter using only aliases.

## Tech stack

Python 3.12, FastAPI, Pydantic, HuggingFace Inference API (Qwen 72B), Anthropic Claude, Google Gemini, Next.js, Tailwind CSS
