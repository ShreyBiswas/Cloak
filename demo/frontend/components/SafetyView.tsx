'use client';

import { PipelineData } from '../types/chat';

interface Props {
  data: NonNullable<PipelineData['execution']>;
}

const riskColors: Record<string, { bg: string; text: string }> = {
  low: { bg: 'hsl(var(--cloak-green) / 0.12)', text: 'hsl(var(--cloak-green))' },
  medium: { bg: 'hsl(var(--cloak-amber) / 0.12)', text: 'hsl(var(--cloak-amber))' },
  high: { bg: 'hsl(var(--cloak-red) / 0.12)', text: 'hsl(var(--cloak-red))' },
  critical: { bg: 'hsl(var(--cloak-red) / 0.12)', text: 'hsl(var(--cloak-red))' },
};

const statusBadge: Record<string, { bg: string; text: string; label: string }> = {
  allowed: { bg: 'hsl(var(--cloak-green) / 0.12)', text: 'hsl(var(--cloak-green))', label: 'Allowed' },
  blocked: { bg: 'hsl(var(--cloak-red) / 0.12)', text: 'hsl(var(--cloak-red))', label: 'Blocked' },
  error: { bg: 'hsl(var(--cloak-amber) / 0.12)', text: 'hsl(var(--cloak-amber))', label: 'Error' },
};

export function SafetyView({ data }: Props) {
  const report = data.safetyReport;
  const badge = statusBadge[data.status] ?? statusBadge.error;

  // No code case — text-only response
  if (!data.actionScript) {
    return (
      <p className="text-sm py-4 text-center" style={{ color: 'hsl(var(--muted-foreground))' }}>
        No code to scan — text-only response.
      </p>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
      {/* Verdict + risk level */}
      <div className="flex items-center gap-3">
        <span className="text-[11px] font-medium rounded-full px-2.5 py-1" style={{ background: badge.bg, color: badge.text }}>
          {badge.label}
        </span>
        {report && (
          <>
            <span className="text-[11px] font-medium rounded-full px-2.5 py-1"
              style={{ background: riskColors[report.risk_level]?.bg, color: riskColors[report.risk_level]?.text }}>
              Risk: {report.risk_level}
            </span>
            <span className="text-sm" style={{ color: 'hsl(var(--muted-foreground))' }}>{report.summary}</span>
          </>
        )}
      </div>

      {/* Issues */}
      {report && report.issues.length > 0 && (
        <div>
          <p className="text-[11px] font-medium mb-1.5 uppercase tracking-wider" style={{ color: 'hsl(var(--muted-foreground))' }}>
            Issues
          </p>
          <div className="flex flex-col gap-1.5">
            {report.issues.map((issue, i) => {
              const risk = riskColors[issue.severity] ?? riskColors.medium;
              return (
                <div key={i} className="flex items-start gap-2 text-sm">
                  <span className="text-[11px] font-medium rounded-full px-2 py-0.5 shrink-0 mt-0.5"
                    style={{ background: risk.bg, color: risk.text }}>
                    {issue.severity}
                  </span>
                  <span style={{ color: 'hsl(var(--foreground))' }}>{issue.description}</span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Side-by-side aliased vs unredacted scripts */}
      {data.actionScript && (
        <div style={{ display: 'grid', gridTemplateColumns: data.unredactedScript ? '1fr 1fr' : '1fr', gap: '12px' }}>
          <div>
            <p className="text-[11px] font-medium mb-1.5 uppercase tracking-wider" style={{ color: 'hsl(var(--muted-foreground))' }}>
              Aliased Script
            </p>
            <pre className="rounded-lg p-3 text-xs font-mono overflow-x-auto" style={{
              background: 'hsl(var(--muted) / 0.5)',
              color: 'hsl(var(--foreground))',
              border: '1px solid hsl(var(--border))',
              lineHeight: '1.6',
            }}>
              {data.actionScript}
            </pre>
          </div>
          {data.unredactedScript && (
            <div>
              <p className="text-[11px] font-medium mb-1.5 uppercase tracking-wider" style={{ color: 'hsl(var(--muted-foreground))' }}>
                Unredacted Script
              </p>
              <pre className="rounded-lg p-3 text-xs font-mono overflow-x-auto" style={{
                background: 'hsl(var(--cloak-green) / 0.04)',
                color: 'hsl(var(--foreground))',
                border: '1px solid hsl(var(--cloak-green) / 0.15)',
                lineHeight: '1.6',
              }}>
                {data.unredactedScript}
              </pre>
            </div>
          )}
        </div>
      )}

      {/* Output */}
      {data.output && (
        <div>
          <p className="text-[11px] font-medium mb-1.5 uppercase tracking-wider" style={{ color: 'hsl(var(--muted-foreground))' }}>
            Output
          </p>
          <pre className="rounded-lg p-3 text-xs font-mono overflow-x-auto" style={{
            background: 'hsl(var(--muted) / 0.3)',
            color: 'hsl(var(--foreground))',
            border: '1px solid hsl(var(--border))',
            lineHeight: '1.6',
          }}>
            {data.output}
          </pre>
        </div>
      )}

      {data.error && (
        <div className="rounded-lg p-3 text-sm" style={{
          background: 'hsl(var(--cloak-red) / 0.06)',
          border: '1px solid hsl(var(--cloak-red) / 0.15)',
          color: 'hsl(var(--cloak-red))',
        }}>
          {data.error}
        </div>
      )}
    </div>
  );
}
