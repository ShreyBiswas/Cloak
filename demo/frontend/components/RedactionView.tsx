'use client';

import { PipelineData } from '../types/chat';

interface Props {
  data: NonNullable<PipelineData['redaction']>;
}

export function RedactionView({ data }: Props) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
      {/* Side-by-side original vs redacted */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
        <div>
          <p className="text-[11px] font-medium mb-1.5 uppercase tracking-wider" style={{ color: 'hsl(var(--muted-foreground))' }}>
            Original Prompt
          </p>
          <div className="rounded-lg p-3 text-sm font-mono" style={{
            background: 'hsl(var(--cloak-red) / 0.06)',
            border: '1px solid hsl(var(--cloak-red) / 0.15)',
            color: 'hsl(var(--foreground))',
            lineHeight: '1.6',
          }}>
            {data.originalText}
          </div>
        </div>
        <div>
          <p className="text-[11px] font-medium mb-1.5 uppercase tracking-wider" style={{ color: 'hsl(var(--muted-foreground))' }}>
            Redacted Prompt
          </p>
          <div className="rounded-lg p-3 text-sm font-mono" style={{
            background: 'hsl(var(--cloak-green) / 0.06)',
            border: '1px solid hsl(var(--cloak-green) / 0.15)',
            color: 'hsl(var(--foreground))',
            lineHeight: '1.6',
          }}>
            {data.redactedText}
          </div>
        </div>
      </div>

      {/* PII table */}
      {data.piiDetected.length > 0 && (
        <div>
          <p className="text-[11px] font-medium mb-1.5 uppercase tracking-wider" style={{ color: 'hsl(var(--muted-foreground))' }}>
            PII Detected
          </p>
          <div className="rounded-lg overflow-hidden" style={{ border: '1px solid hsl(var(--border))' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr style={{ background: 'hsl(var(--muted) / 0.5)' }}>
                  <th className="text-[11px] font-medium px-3 py-2 text-left" style={{ color: 'hsl(var(--muted-foreground))' }}>True Value</th>
                  <th className="text-[11px] font-medium px-3 py-2 text-left" style={{ color: 'hsl(var(--muted-foreground))' }}>Alias</th>
                  <th className="text-[11px] font-medium px-3 py-2 text-left" style={{ color: 'hsl(var(--muted-foreground))' }}>Context</th>
                </tr>
              </thead>
              <tbody>
                {data.piiDetected.map((pii, i) => (
                  <tr key={i} style={{ borderTop: i > 0 ? '1px solid hsl(var(--border))' : undefined }}>
                    <td className="px-3 py-2 text-sm font-mono" style={{ color: 'hsl(var(--cloak-red))' }}>{pii.trueValue}</td>
                    <td className="px-3 py-2 text-sm font-mono" style={{ color: 'hsl(var(--cloak-green))' }}>{pii.alias}</td>
                    <td className="px-3 py-2 text-sm" style={{ color: 'hsl(var(--muted-foreground))' }}>
                      {Object.entries(pii.context).map(([k, v]) => `${k}: ${v}`).join(', ')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
