import { NextRequest } from 'next/server';
import { detectPII, applyRedaction, restoreAliases } from '../../../lib/slm';
import { callLLM } from '../../../lib/llm';
import { writePendingAliasMap, pollDecision, cleanupPending } from '../../../lib/pending';

function sseEvent(data: object): string {
  return `data: ${JSON.stringify(data)}\n\n`;
}

function sleep(ms: number) {
  return new Promise((r) => setTimeout(r, ms));
}

export async function POST(req: NextRequest) {
  const { text } = await req.json();
  const sessionId = crypto.randomUUID();

  const stream = new ReadableStream({
    async start(controller) {
      const send = (data: object) => controller.enqueue(new TextEncoder().encode(sseEvent(data)));

      try {
        console.log(`\n[CHAT ${sessionId.slice(0, 8)}] ── New request ──────────────────`);
        console.log(`[CHAT] User text: "${text.slice(0, 100)}${text.length > 100 ? '...' : ''}"`);

        // Step 1: SLM — detect PII
        console.log(`[CHAT] → Calling SLM (detectPII)...`);
        const aliasMap = await detectPII(text);
        console.log(`[CHAT] ← SLM returned ${Object.keys(aliasMap.alias_to_value).length} aliases:`, Object.keys(aliasMap.alias_to_value));
        send({ type: 'redaction', title: 'SLM: Redaction Map', data: aliasMap });

        // Step 2: Build redacted request
        const redactedText = applyRedaction(text, aliasMap);
        console.log(`[CHAT] Redacted text: "${redactedText.slice(0, 120)}${redactedText.length > 120 ? '...' : ''}"`);
        send({
          type: 'redaction',
          title: 'SLM: Sanitized Request',
          data: { original_text: text, redacted_text: redactedText, alias_names: Object.keys(aliasMap.alias_to_value) },
        });

        // Step 3: LLM — first call
        const requestId = sessionId;
        console.log(`[CHAT] → Calling LLM (first call)...`);
        let llmResponse = await callLLM(redactedText, aliasMap, {}, requestId);
        console.log(`[CHAT] ← LLM responded: type="${llmResponse.type}", aliases_used=${JSON.stringify(llmResponse.aliases_used)}`);
        console.log(`[CHAT]   content: "${llmResponse.content.slice(0, 120)}${llmResponse.content.length > 120 ? '...' : ''}"`);
        send({ type: 'negotiation', title: `LLM: ${llmResponse.type === 'info_request' ? 'Info Request' : 'Response'}`, data: llmResponse });

        // Step 4: If LLM needs more info, pause and ask user
        if (llmResponse.type === 'info_request') {
          console.log(`[CHAT] LLM wants info_request — storing aliasMap in file, polling for decision...`);
          console.log(`[CHAT]   requestId: ${requestId}`);
          console.log(`[CHAT]   requestedAliases: ${JSON.stringify(llmResponse.aliases_used)}`);

          writePendingAliasMap(requestId, aliasMap, llmResponse.aliases_used);

          send({
            type: 'approval_required',
            requestId,
            question: llmResponse.content,
            requestedAliases: llmResponse.aliases_used,
          });

          console.log(`[CHAT] ⏸  Stream paused — polling for decision at .pending/${requestId}.decision.json`);

          // Poll for decision file (written by /api/negotiate/[id])
          const timeoutMs = 120_000;
          const start = Date.now();
          let userDecision: { decision: 'accept' | 'refuse'; revealed_info: Record<string, string> } | null = null;
          while (!userDecision && Date.now() - start < timeoutMs) {
            await sleep(500);
            userDecision = pollDecision(requestId);
          }

          cleanupPending(requestId);

          if (!userDecision) {
            console.log(`[CHAT] ⏰  Timed out waiting for user decision`);
            send({ type: 'agent_message', content: 'Request timed out waiting for your decision.' });
            controller.close();
            return;
          }

          console.log(`[CHAT] ▶  Stream resumed — user decision: "${userDecision.decision}"`);
          console.log(`[CHAT]   revealed_info: ${JSON.stringify(userDecision.revealed_info)}`);

          send({
            type: 'decision',
            title: `SLM: User Decision → ${userDecision.decision.toUpperCase()}`,
            data: {
              request_id: requestId,
              llm_question: llmResponse.content,
              decision: userDecision.decision,
              revealed_info: userDecision.revealed_info,
            },
          });

          // Step 5: Resume LLM with decision
          console.log(`[CHAT] → Calling LLM (second call) with revealed_info...`);
          llmResponse = await callLLM(redactedText, aliasMap, userDecision.revealed_info, requestId);
          console.log(`[CHAT] ← LLM second response: type="${llmResponse.type}"`);
          console.log(`[CHAT]   content: "${llmResponse.content.slice(0, 120)}${llmResponse.content.length > 120 ? '...' : ''}"`);
        }

        // Step 6: Restore aliases and send to frontend
        const finalContent = restoreAliases(llmResponse.content, aliasMap);
        console.log(`[CHAT] Final content (after alias restore): "${finalContent.slice(0, 120)}${finalContent.length > 120 ? '...' : ''}"`);
        console.log(`[CHAT ${sessionId.slice(0, 8)}] ── Done ──────────────────────────\n`);

        send({
          type: 'execution',
          title: 'LLM: Action Executed',
          data: { response_text: llmResponse.content, alias_map: aliasMap, request_id: requestId },
        });
        send({ type: 'agent_message', content: finalContent });

      } catch (err) {
        console.error(`[CHAT ${sessionId.slice(0, 8)}] ERROR:`, err);
        send({ type: 'agent_message', content: 'Something went wrong. Please try again.' });
      } finally {
        controller.close();
      }
    },
  });

  return new Response(stream, {
    headers: {
      'Content-Type': 'text/event-stream',
      'Cache-Control': 'no-cache',
      'Connection': 'keep-alive',
    },
  });
}
