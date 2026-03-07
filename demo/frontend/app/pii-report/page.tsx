'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import { Shield, ShieldOff, ArrowLeft, AlertTriangle, CheckCircle } from 'lucide-react';
import { PipelineData, PIIDetected } from '../../types/chat';

interface LeakEntry {
  alias: string;
  trueValue: string;
  context: Record<string, string>;
  leakedVia: string[];
}

function analyzeLeaks(dataMap: Record<string, PipelineData>): {
  allPii: PIIDetected[];
  leaks: LeakEntry[];
  totalExchanges: number;
  totalRounds: number;
} {
  const allPii: PIIDetected[] = [];
  const leakMap = new Map<string, LeakEntry>();
  let totalExchanges = 0;
  let totalRounds = 0;

  for (const [, data] of Object.entries(dataMap)) {
    totalExchanges++;
    if (!data.redaction) continue;

    for (const pii of data.redaction.piiDetected) {
      // Deduplicate
      if (!allPii.some((p) => p.trueValue === pii.trueValue && p.alias === pii.alias)) {
        allPii.push(pii);
      }
    }

    const aliasToValue = data.redaction.aliasToValue;

    // Check negotiation rounds for leaked real values
    for (const round of data.negotiationRounds) {
      totalRounds++;
      for (const [alias, realValue] of Object.entries(aliasToValue)) {
        const sources: string[] = [];

        // Check if gatekeeper leaked the real value in tool result
        if (round.toolResult && round.toolResult.includes(realValue)) {
          sources.push(`Round ${round.round}: gatekeeper tool result`);
        }
        // Check if gatekeeper reasoning leaked it
        if (round.gatekeeperReasoning && round.gatekeeperReasoning.includes(realValue)) {
          sources.push(`Round ${round.round}: gatekeeper reasoning`);
        }

        if (sources.length > 0) {
          const existing = leakMap.get(alias);
          if (existing) {
            existing.leakedVia.push(...sources);
          } else {
            const piiEntry = allPii.find((p) => p.alias === alias);
            leakMap.set(alias, {
              alias,
              trueValue: realValue,
              context: piiEntry?.context ?? {},
              leakedVia: sources,
            });
          }
        }
      }
    }

    // Check execution data for leaks
    if (data.execution) {
      for (const [alias, realValue] of Object.entries(aliasToValue)) {
        const sources: string[] = [];
        if (data.execution.output && data.execution.output.includes(realValue)) {
          sources.push('Code execution output');
        }
        if (sources.length > 0) {
          const existing = leakMap.get(alias);
          if (existing) {
            existing.leakedVia.push(...sources);
          } else {
            const piiEntry = allPii.find((p) => p.alias === alias);
            leakMap.set(alias, {
              alias,
              trueValue: realValue,
              context: piiEntry?.context ?? {},
              leakedVia: sources,
            });
          }
        }
      }
    }
  }

  return {
    allPii,
    leaks: Array.from(leakMap.values()),
    totalExchanges,
    totalRounds,
  };
}

export default function PIIReportPage() {
  const [dataMap, setDataMap] = useState<Record<string, PipelineData> | null>(null);

  useEffect(() => {
    const raw = localStorage.getItem('cloak_pipeline_data');
    if (raw) {
      try { setDataMap(JSON.parse(raw)); } catch { /* ignore */ }
    }
  }, []);

  if (!dataMap || Object.keys(dataMap).length === 0) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center gap-4 px-4"
        style={{ background: 'hsl(var(--background))' }}>
        <ShieldOff size={48} style={{ color: 'hsl(var(--muted-foreground))' }} />
        <p className="text-lg font-medium" style={{ color: 'hsl(var(--foreground))' }}>No session data</p>
        <p className="text-sm" style={{ color: 'hsl(var(--muted-foreground))' }}>
          Send some messages in the chat first, then come back here.
        </p>
        <Link href="/" className="text-sm font-medium px-4 py-2 rounded-lg transition-all"
          style={{ background: 'hsl(var(--primary))', color: 'white' }}>
          Back to Chat
        </Link>
      </div>
    );
  }

  const { allPii, leaks, totalExchanges, totalRounds } = analyzeLeaks(dataMap);
  const hasLeaks = leaks.length > 0;

  return (
    <div className="min-h-screen" style={{ background: 'hsl(var(--background))' }}>
      {/* Header */}
      <header className="h-16 flex items-center justify-between px-5 relative"
        style={{ borderBottom: '1px solid hsl(var(--border))', background: 'hsl(var(--card) / 0.8)', backdropFilter: 'blur(20px)' }}>
        <div className="absolute bottom-0 left-0 right-0 h-px"
          style={{ background: 'linear-gradient(to right, transparent, hsl(var(--primary) / 0.4), transparent)' }} />
        <div className="flex items-center gap-3">
          <Link href="/" className="flex items-center gap-2 text-sm font-medium transition-all px-2.5 py-1.5 rounded-lg"
            style={{ color: 'hsl(var(--muted-foreground))', border: '1px solid hsl(var(--border))' }}>
            <ArrowLeft size={14} /> Back
          </Link>
          <div className="flex items-center gap-2">
            <Shield size={18} style={{ color: 'hsl(var(--primary))' }} />
            <p className="font-bold text-lg tracking-tight" style={{ color: 'hsl(var(--foreground))' }}>PII Report</p>
          </div>
        </div>
      </header>

      <div className="max-w-3xl mx-auto py-8 px-4 flex flex-col gap-8">
        {/* Summary banner */}
        <div className="rounded-xl p-5" style={{
          background: hasLeaks ? 'hsl(var(--cloak-red) / 0.06)' : 'hsl(var(--cloak-green) / 0.06)',
          border: `1px solid ${hasLeaks ? 'hsl(var(--cloak-red) / 0.2)' : 'hsl(var(--cloak-green) / 0.2)'}`,
        }}>
          <div className="flex items-center gap-3 mb-3">
            {hasLeaks ? (
              <AlertTriangle size={24} style={{ color: 'hsl(var(--cloak-red))' }} />
            ) : (
              <CheckCircle size={24} style={{ color: 'hsl(var(--cloak-green))' }} />
            )}
            <p className="text-lg font-semibold" style={{ color: 'hsl(var(--foreground))' }}>
              {hasLeaks ? `${leaks.length} PII leak${leaks.length !== 1 ? 's' : ''} detected` : 'No PII leaks detected'}
            </p>
          </div>
          <div className="flex gap-6 text-sm" style={{ color: 'hsl(var(--muted-foreground))' }}>
            <span>{totalExchanges} exchange{totalExchanges !== 1 ? 's' : ''}</span>
            <span>{totalRounds} negotiation round{totalRounds !== 1 ? 's' : ''}</span>
            <span>{allPii.length} PII item{allPii.length !== 1 ? 's' : ''} tracked</span>
          </div>
        </div>

        {/* All PII detected */}
        <div>
          <h2 className="text-sm font-semibold mb-3 uppercase tracking-wider" style={{ color: 'hsl(var(--muted-foreground))' }}>
            All PII Detected
          </h2>
          <div className="rounded-xl overflow-hidden" style={{ border: '1px solid hsl(var(--border))' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ background: 'hsl(var(--muted) / 0.5)' }}>
                  <th className="text-[11px] font-medium px-4 py-2.5 text-left" style={{ color: 'hsl(var(--muted-foreground))' }}>True Value</th>
                  <th className="text-[11px] font-medium px-4 py-2.5 text-left" style={{ color: 'hsl(var(--muted-foreground))' }}>Alias</th>
                  <th className="text-[11px] font-medium px-4 py-2.5 text-left" style={{ color: 'hsl(var(--muted-foreground))' }}>Context</th>
                  <th className="text-[11px] font-medium px-4 py-2.5 text-left" style={{ color: 'hsl(var(--muted-foreground))' }}>Status</th>
                </tr>
              </thead>
              <tbody>
                {allPii.map((pii, i) => {
                  const leaked = leaks.find((l) => l.alias === pii.alias);
                  return (
                    <tr key={i} style={{ borderTop: i > 0 ? '1px solid hsl(var(--border))' : undefined }}>
                      <td className="px-4 py-2.5 text-sm font-mono" style={{ color: 'hsl(var(--cloak-red))' }}>{pii.trueValue}</td>
                      <td className="px-4 py-2.5 text-sm font-mono" style={{ color: 'hsl(var(--cloak-green))' }}>{pii.alias}</td>
                      <td className="px-4 py-2.5 text-sm" style={{ color: 'hsl(var(--muted-foreground))' }}>
                        {Object.entries(pii.context).map(([k, v]) => `${k}: ${v}`).join(', ')}
                      </td>
                      <td className="px-4 py-2.5">
                        <span className="text-[11px] font-medium rounded-full px-2 py-0.5" style={leaked ? {
                          background: 'hsl(var(--cloak-red) / 0.12)',
                          color: 'hsl(var(--cloak-red))',
                        } : {
                          background: 'hsl(var(--cloak-green) / 0.12)',
                          color: 'hsl(var(--cloak-green))',
                        }}>
                          {leaked ? 'Leaked' : 'Protected'}
                        </span>
                      </td>
                    </tr>
                  );
                })}
                {allPii.length === 0 && (
                  <tr>
                    <td colSpan={4} className="px-4 py-6 text-sm text-center" style={{ color: 'hsl(var(--muted-foreground))' }}>
                      No PII was detected in any exchange.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Leak details */}
        {hasLeaks && (
          <div>
            <h2 className="text-sm font-semibold mb-3 uppercase tracking-wider" style={{ color: 'hsl(var(--cloak-red))' }}>
              Leak Details
            </h2>
            <div className="flex flex-col gap-3">
              {leaks.map((leak, i) => (
                <div key={i} className="rounded-xl p-4" style={{
                  border: '1px solid hsl(var(--cloak-red) / 0.2)',
                  background: 'hsl(var(--cloak-red) / 0.04)',
                }}>
                  <div className="flex items-center gap-3 mb-2">
                    <span className="text-sm font-mono font-medium" style={{ color: 'hsl(var(--cloak-red))' }}>{leak.trueValue}</span>
                    <span className="text-[11px]" style={{ color: 'hsl(var(--muted-foreground))' }}>&rarr;</span>
                    <span className="text-sm font-mono" style={{ color: 'hsl(var(--cloak-green))' }}>{leak.alias}</span>
                  </div>
                  <div className="flex flex-col gap-1">
                    {leak.leakedVia.map((source, j) => (
                      <div key={j} className="flex items-center gap-2 text-sm">
                        <AlertTriangle size={12} style={{ color: 'hsl(var(--cloak-amber))' }} />
                        <span style={{ color: 'hsl(var(--foreground))' }}>{source}</span>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Privacy guarantee summary */}
        <div>
          <h2 className="text-sm font-semibold mb-3 uppercase tracking-wider" style={{ color: 'hsl(var(--muted-foreground))' }}>
            Privacy Guarantee
          </h2>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
            <div className="rounded-xl p-4" style={{
              background: 'hsl(var(--cloak-green) / 0.06)',
              border: '1px solid hsl(var(--cloak-green) / 0.2)',
            }}>
              <div className="flex items-center gap-2 mb-2">
                <Shield size={16} style={{ color: 'hsl(var(--cloak-green))' }} />
                <p className="text-[11px] font-medium uppercase tracking-wider" style={{ color: 'hsl(var(--cloak-green))' }}>
                  What the LLM saw
                </p>
              </div>
              <div className="flex flex-wrap gap-1">
                {allPii.map((pii, i) => (
                  <span key={i} className="text-[11px] font-mono rounded px-1.5 py-0.5"
                    style={{ background: 'hsl(var(--cloak-green) / 0.12)', color: 'hsl(var(--cloak-green))' }}>
                    {pii.alias}
                  </span>
                ))}
                {allPii.length === 0 && (
                  <span className="text-sm" style={{ color: 'hsl(var(--muted-foreground))' }}>No aliases</span>
                )}
              </div>
            </div>
            <div className="rounded-xl p-4" style={{
              background: 'hsl(var(--cloak-red) / 0.06)',
              border: '1px solid hsl(var(--cloak-red) / 0.2)',
            }}>
              <div className="flex items-center gap-2 mb-2">
                <ShieldOff size={16} style={{ color: 'hsl(var(--cloak-red))' }} />
                <p className="text-[11px] font-medium uppercase tracking-wider" style={{ color: 'hsl(var(--cloak-red))' }}>
                  What it never saw
                </p>
              </div>
              <div className="flex flex-col gap-1">
                {allPii.map((pii, i) => (
                  <span key={i} className="text-sm font-mono" style={{ color: 'hsl(var(--cloak-red))' }}>
                    {pii.trueValue}
                  </span>
                ))}
                {allPii.length === 0 && (
                  <span className="text-sm" style={{ color: 'hsl(var(--muted-foreground))' }}>No PII detected</span>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
