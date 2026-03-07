import { NextRequest } from 'next/server';
import { readPendingAliasMap, writeDecision } from '../../../../lib/pending';

export async function POST(req: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const { decision } = await req.json();

  console.log(`\n[NEGOTIATE] Received decision for id: ${id}`);
  console.log(`[NEGOTIATE] Decision: "${decision}"`);

  const pending = readPendingAliasMap(id);
  if (!pending) {
    console.log(`[NEGOTIATE] ERROR: No pending aliasMap file found for id: ${id}`);
    return new Response(JSON.stringify({ error: 'No pending request for this id' }), { status: 404 });
  }

  let revealed_info: Record<string, string> = {};

  if (decision === 'accept') {
    console.log(`[NEGOTIATE] Requested aliases: ${JSON.stringify(pending.requestedAliases)}`);
    for (const alias of pending.requestedAliases) {
      const trueValue = pending.aliasMap.alias_to_value[alias];
      if (trueValue) {
        revealed_info[alias] = trueValue;
        console.log(`[NEGOTIATE]   Revealing: ${alias} → "${trueValue}"`);
      } else {
        console.log(`[NEGOTIATE]   WARNING: alias "${alias}" not found in aliasMap`);
      }
    }
  } else {
    console.log(`[NEGOTIATE] User refused — nothing revealed`);
  }

  console.log(`[NEGOTIATE] Writing decision file: ${JSON.stringify(revealed_info)}`);
  writeDecision(id, decision, revealed_info);

  return new Response(JSON.stringify({ ok: true }), { status: 200 });
}
