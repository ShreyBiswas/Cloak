import OpenAI from 'openai';
import { AliasMap, LLMResponse } from '../types/schemas';

const client = new OpenAI({ apiKey: process.env.OPENAI_API_KEY });

const SYSTEM_PROMPT = `You are a helpful agent. The user's message has had sensitive information replaced with safe aliases (e.g. person_lawyer_1, amount_fee_1).

Rules:
- Always use the aliases in your response, never invent or guess real values
- CRITICAL: If the user asks for a specific number, calculation, comparison, or any answer that depends on knowing the actual value behind an alias, you MUST use type "info_request" to ask for it. Do NOT give vague or generic answers when the user clearly needs a precise result.
- Examples where you MUST use info_request: calculating totals, comparing amounts, applying percentages, determining if a value exceeds a threshold
- If you have enough information to give a complete and precise answer, use type "text_response"
- Only make ONE info_request per turn — ask for the single most important missing value
- In info_request, list ALL alias names whose values you need in aliases_used
- Return ONLY a JSON object in this exact format:

For a normal response:
{ "type": "text_response", "content": "your response using aliases", "aliases_used": ["alias_1"], "request_id": "" }

For requesting more info:
{ "type": "info_request", "content": "I need the value of X to [specific reason]", "aliases_used": ["alias_1", "alias_2"], "request_id": "" }`;

export async function callLLM(
  redactedText: string,
  aliasMap: AliasMap,
  revealedInfo: Record<string, string> = {},
  requestId: string = ''
): Promise<LLMResponse> {
  const aliasContext = Object.entries(aliasMap.alias_to_value)
    .map(([alias]) => `- ${alias}: [REDACTED]`)
    .join('\n');

  const revealedContext = Object.keys(revealedInfo).length > 0
    ? '\n\nAdditional context provided by the user:\n' +
      Object.entries(revealedInfo).map(([alias, val]) => `- ${alias}: ${val}`).join('\n')
    : '';

  const userContent = `User request: ${redactedText}\n\nAlias context (real values are hidden):\n${aliasContext}${revealedContext}`;

  const response = await client.chat.completions.create({
    model: 'gpt-4o',
    response_format: { type: 'json_object' },
    messages: [
      { role: 'system', content: SYSTEM_PROMPT },
      { role: 'user', content: userContent },
    ],
    temperature: 0.3,
  });

  const raw = JSON.parse(response.choices[0].message.content ?? '{}');

  return {
    type: raw.type ?? 'text_response',
    content: raw.content ?? '',
    aliases_used: raw.aliases_used ?? [],
    request_id: requestId || raw.request_id || crypto.randomUUID(),
  };
}
