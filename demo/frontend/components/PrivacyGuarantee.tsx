'use client';

import { Shield, ShieldOff } from 'lucide-react';
import { PipelineData } from '../types/chat';

interface Props {
  redaction: NonNullable<PipelineData['redaction']>;
}

export function PrivacyGuarantee({ redaction }: Props) {
  const realValues = redaction.piiDetected.map((p) => p.trueValue);

  return (
    <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
      {/* Green box: what LLM saw */}
      <div className="rounded-xl p-4" style={{
        background: 'hsl(var(--cloak-green) / 0.06)',
        border: '1px solid hsl(var(--cloak-green) / 0.2)',
      }}>
        <div className="flex items-center gap-2 mb-3">
          <Shield size={16} style={{ color: 'hsl(var(--cloak-green))' }} />
          <p className="text-[11px] font-medium uppercase tracking-wider" style={{ color: 'hsl(var(--cloak-green))' }}>
            What the LLM saw
          </p>
        </div>
        <div className="flex flex-col gap-2">
          <div>
            <p className="text-[11px] mb-1" style={{ color: 'hsl(var(--muted-foreground))' }}>Redacted prompt:</p>
            <p className="text-sm font-mono" style={{ color: 'hsl(var(--foreground))', lineHeight: '1.5' }}>
              {redaction.redactedText}
            </p>
          </div>
          {redaction.aliasNames.length > 0 && (
            <div>
              <p className="text-[11px] mb-1" style={{ color: 'hsl(var(--muted-foreground))' }}>Alias names only:</p>
              <div className="flex flex-wrap gap-1">
                {redaction.aliasNames.map((name) => (
                  <span key={name} className="text-[11px] font-mono rounded px-1.5 py-0.5"
                    style={{ background: 'hsl(var(--cloak-green) / 0.12)', color: 'hsl(var(--cloak-green))' }}>
                    {name}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Red box: what it never saw */}
      <div className="rounded-xl p-4" style={{
        background: 'hsl(var(--cloak-red) / 0.06)',
        border: '1px solid hsl(var(--cloak-red) / 0.2)',
      }}>
        <div className="flex items-center gap-2 mb-3">
          <ShieldOff size={16} style={{ color: 'hsl(var(--cloak-red))' }} />
          <p className="text-[11px] font-medium uppercase tracking-wider" style={{ color: 'hsl(var(--cloak-red))' }}>
            What it never saw
          </p>
        </div>
        {realValues.length > 0 ? (
          <div className="flex flex-col gap-1">
            {realValues.map((val, i) => (
              <div key={i} className="flex items-center gap-2">
                <span className="text-sm font-mono" style={{ color: 'hsl(var(--cloak-red))' }}>
                  {val}
                </span>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-sm" style={{ color: 'hsl(var(--muted-foreground))' }}>
            No PII was detected in this prompt.
          </p>
        )}
      </div>
    </div>
  );
}
