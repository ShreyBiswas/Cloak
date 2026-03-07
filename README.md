# Cloak

#### Breakdown

Four components:
Redaction
Negotiation
Sandboxing
Demo

## Problem

Currently powerful LLM agents can autonomously take actions on behalf of the user as per their request. However they are exposed to massive amounts of PII which accumulate in providers’ databases which can be sold or models trained on.

## Solution Workflow

1. User sends pure text request in application

2. Request reaches a local SLM which produces a key value store:
   Format - Alias: {true value, context: {object}}
   Metadata hides the actual information while giving context for an agent to know how to act on it.
   Then, SLM generates an alias for each true value and context.

   Example: Schedule a meeting with my lawyer John Doe at 3pm tomorrow.
   SLM produces:
   [{
   "true_value": "John Doe",
   "context": {
   "object": "my lawyer"
   }
   },
   {
   "true_value": "3pm tomorrow",
   "context": {
   "object": "time of meeting"
   }
   }]
   which then becomes a bidirectional mapping (two dicts):
   { "person_lawyer_1": "John Doe",
   "time_of_meeting_1": "3pm tomorrow"
   }
   This should be safe against string replacement - something we need to figure out (e.g what if the person's name is May or Paris? Perhaps prefixes)

3. Script replaces the true values with keys. Prepend the script with instructions to the LLM to use the aliases and context to understand the true values and act on them, but don't infer anything for which you don't have context. Send the modified script to the LLM.
   Example: Schedule a meeting with person_1 at time_1.

4. LLM receives “text with true value replaced by alias, redacted context"; responds with a script for action or a response using aliases.
   If insufficient information to satisfy request, then LLM can send negotiation message back to SLM.
   e.g LLM: “I need to know the location of the meeting to schedule it, can you provide that?”
5. SLM can either:
   Accept if request is truly safe or info is necessary
   Defer to user
6. Substitute aliases for true values locally and run or print responses.

TypeScript for the demo UI, Python for all else. Communicate via files (e.g store experiment to file, then run UI on that).

Claude Code SDK for the remote LLM, HuggingFace Inference API for the local SLM.

### Schemas:

#### 1. PIIEntry (Redaction SLM output)

Produced by the local SLM when it identifies PII in the user's request.

```json
{
  "true_value": "John Doe",
  "context": {
    "object": "my lawyer"
  }
}
```

#### 2. AliasMap (Redaction → Negotiation, Sandboxing)

Bidirectional mapping derived from PIIEntries. Two dicts: alias→true_value and true_value→alias. Saved for later.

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

#### 3. RedactedRequest (Redaction → Negotiation)

The sanitized prompt, ready to send to the remote LLM.

```json
{
  "redacted_text": "Schedule a meeting with person_lawyer_1 at time_of_meeting_1.",
  "system_instructions": "Use the aliases and context to understand the true values and act on them. Do not infer anything for which you don't have context.",
  "alias_names": ["person_lawyer_1", "time_of_meeting_1"]
}
```

#### 4. LLMResponse (Negotiation ← Remote LLM)

The LLM's reply — either an action/response using aliases, or a negotiation request for more info.

```json
{
  "type": "action | text_response | info_request",
  "content": "string — script, response text, or question",
  "aliases_used": ["person_lawyer_1", "time_of_meeting_1"],
  "request_id": "uuid"
}
```

#### 5. NegotiationDecision (Negotiation — SLM gatekeeper)

When the LLM sends an `info_request`, the local SLM decides whether to reveal, refuse, or defer.

```json
{
  "request_id": "uuid",
  "llm_question": "I need the location of the meeting.",
  "decision": "accept | refuse | defer_to_user",
  "revealed_info": { "location_1": "Room 204, Kings College" }
}
```

#### 6. ExecutionPayload (Negotiation → Sandboxing)

Final payload for local execution, with alias map re-added — the LLM's response plus the alias map for substitution. After this, we re-subsitute.

```json
{
  "response_text": "Created calendar event: meeting with person_lawyer_1 at time_of_meeting_1.",
  "action_script": "optional script to execute",
  "alias_map": { "...AliasMap..." },
  "request_id": "uuid"
}
```

#### Component boundaries:

- **Redaction**: never contacts the remote LLM; only runs the local SLM
- **Negotiation**: the only component that crosses the network boundary
- **Sandboxing**: never sees raw PII until final local substitution
- **Demo**: reads FinalOutput files, never touches PII directly
