import OpenAI from 'openai';
import { AliasMap, PIIEntry } from '../types/schemas';

const client = new OpenAI({ apiKey: process.env.OPENAI_API_KEY });

const SYSTEM_PROMPT = `You are a strict PII (Personally Identifiable Information) and sensitive data redaction model.
Given a user message, identify ALL sensitive information and return ONLY a JSON object.

Redact ALL of the following — be aggressive and err on the side of over-redaction:
- Personal names (first, last, full) — including names of people mentioned in passing
- Company names, organisation names, brand names, law firm names, hospital names, school names
- Job titles when tied to a specific person (e.g. "CEO of Acme Corp")
- Specific locations: addresses, building names, room numbers, cities, postcodes, countries if specific
- Dates and times: specific dates, years, times, deadlines, durations tied to events
- Phone numbers, fax numbers
- Email addresses
- Financial data: amounts, account numbers, invoice numbers, contract IDs, policy numbers
- Document identifiers: contract IDs, reference numbers, case numbers, file paths, folder names
- Any unique identifier that could link back to a real person or organisation

Rules for aliases:
- Use the pattern: <category>_<descriptor>_<index> — e.g. person_ceo_1, org_law_firm_1, amount_fee_1, date_deadline_1
- The descriptor should hint at the role/context, not the real value
- Aliases must be safe against naive string replacement — no common words, always underscored prefixed keys
- Each unique real value gets its own alias (do not reuse aliases)

Return exactly this JSON structure, nothing else:
{
  "pii_entries": [
    { "true_value": "John Doe", "alias": "person_lawyer_1", "context": { "object": "my lawyer" } },
    { "true_value": "Acme Corp", "alias": "org_client_1", "context": { "object": "the client company" } }
  ]
}

If there is no sensitive information, return: { "pii_entries": [] }`;

export async function detectPII(text: string): Promise<AliasMap> {
  const response = await client.chat.completions.create({
    model: 'gpt-4o',
    response_format: { type: 'json_object' },
    messages: [
      { role: 'system', content: SYSTEM_PROMPT },
      { role: 'user', content: text },
    ],
    temperature: 0,
  });

  const raw = JSON.parse(response.choices[0].message.content ?? '{"pii_entries":[]}');
  const entries: Array<PIIEntry & { alias: string }> = raw.pii_entries ?? [];

  const alias_to_value: Record<string, string> = {};
  const value_to_alias: Record<string, string> = {};

  for (const entry of entries) {
    alias_to_value[entry.alias] = entry.true_value;
    value_to_alias[entry.true_value] = entry.alias;
  }

  return { alias_to_value, value_to_alias };
}

export function applyRedaction(text: string, aliasMap: AliasMap): string {
  let redacted = text;
  for (const [trueValue, alias] of Object.entries(aliasMap.value_to_alias)) {
    redacted = redacted.replace(new RegExp(trueValue.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi'), alias);
  }
  return redacted;
}

export function restoreAliases(text: string, aliasMap: AliasMap): string {
  let restored = text;
  for (const [alias, trueValue] of Object.entries(aliasMap.alias_to_value)) {
    restored = restored.replace(new RegExp(alias.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi'), trueValue);
  }
  return restored;
}
