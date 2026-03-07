import { AliasMap } from './slm';
import fs from 'fs';
import path from 'path';

const TMP = path.join(process.cwd(), '.pending');

function ensureDir() {
  if (!fs.existsSync(TMP)) fs.mkdirSync(TMP, { recursive: true });
}

export function writePendingAliasMap(id: string, aliasMap: AliasMap, requestedAliases: string[]) {
  ensureDir();
  fs.writeFileSync(path.join(TMP, `${id}.aliases.json`), JSON.stringify({ aliasMap, requestedAliases }));
}

export function readPendingAliasMap(id: string): { aliasMap: AliasMap; requestedAliases: string[] } | null {
  const f = path.join(TMP, `${id}.aliases.json`);
  if (!fs.existsSync(f)) return null;
  return JSON.parse(fs.readFileSync(f, 'utf-8'));
}

export function writeDecision(id: string, decision: 'accept' | 'refuse', revealed_info: Record<string, string>) {
  ensureDir();
  fs.writeFileSync(path.join(TMP, `${id}.decision.json`), JSON.stringify({ decision, revealed_info }));
}

export function pollDecision(id: string): { decision: 'accept' | 'refuse'; revealed_info: Record<string, string> } | null {
  const f = path.join(TMP, `${id}.decision.json`);
  if (!fs.existsSync(f)) return null;
  const data = JSON.parse(fs.readFileSync(f, 'utf-8'));
  return data;
}

export function cleanupPending(id: string) {
  for (const suffix of ['aliases.json', 'decision.json']) {
    const f = path.join(TMP, `${id}.${suffix}`);
    if (fs.existsSync(f)) fs.unlinkSync(f);
  }
}
