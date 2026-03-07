'use client';

import { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { ChevronDown } from 'lucide-react';
import { PipelineData } from '../types/chat';

type Round = PipelineData['negotiationRounds'][number];

const EASE = [0.23, 1, 0.32, 1] as const;

const decisionColors: Record<string, { bg: string; text: string; label: string }> = {
  accept: { bg: 'hsl(var(--cloak-green) / 0.12)', text: 'hsl(var(--cloak-green))', label: 'Accepted' },
  refuse: { bg: 'hsl(var(--cloak-red) / 0.12)', text: 'hsl(var(--cloak-red))', label: 'Refused' },
  defer_to_user: { bg: 'hsl(var(--cloak-amber) / 0.12)', text: 'hsl(var(--cloak-amber))', label: 'Deferred' },
};

function RoundCard({ round }: { round: Round }) {
  const [open, setOpen] = useState(false);
  const style = decisionColors[round.decision] ?? decisionColors.refuse;

  return (
    <div className="rounded-lg" style={{ border: '1px solid hsl(var(--border))', background: 'hsl(var(--card) / 0.5)' }}>
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-center justify-between px-3 py-2.5 text-left"
      >
        <div className="flex items-center gap-2.5">
          <span className="text-[11px] font-medium rounded-full px-2 py-0.5"
            style={{ background: 'hsl(var(--muted))', color: 'hsl(var(--muted-foreground))' }}>
            R{round.round}
          </span>
          <span className="text-sm" style={{ color: 'hsl(var(--foreground))' }}>
            {round.question.length > 80 ? round.question.slice(0, 80) + '...' : round.question}
          </span>
        </div>
        <div className="flex items-center gap-2 shrink-0 ml-2">
          <span className="text-[11px] font-medium rounded-full px-2 py-0.5" style={{ background: style.bg, color: style.text }}>
            {style.label}
          </span>
          <motion.div animate={{ rotate: open ? 180 : 0 }} transition={{ ease: EASE, duration: 0.2 }}>
            <ChevronDown size={14} style={{ color: 'hsl(var(--muted-foreground))' }} />
          </motion.div>
        </div>
      </button>

      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ ease: EASE, duration: 0.25 }}
            className="overflow-hidden"
          >
            <div className="px-3 pb-3 flex flex-col gap-2" style={{ borderTop: '1px solid hsl(var(--border))' }}>
              <div className="pt-2">
                <p className="text-[11px] font-medium uppercase tracking-wider mb-1" style={{ color: 'hsl(var(--muted-foreground))' }}>
                  LLM Reasoning
                </p>
                <p className="text-sm" style={{ color: 'hsl(var(--foreground))' }}>{round.reasoning}</p>
              </div>
              {round.gatekeeperReasoning && (
                <div>
                  <p className="text-[11px] font-medium uppercase tracking-wider mb-1" style={{ color: 'hsl(var(--muted-foreground))' }}>
                    Gatekeeper Reasoning
                  </p>
                  <p className="text-sm" style={{ color: 'hsl(var(--foreground))' }}>{round.gatekeeperReasoning}</p>
                </div>
              )}
              {round.toolResult && (
                <div>
                  <p className="text-[11px] font-medium uppercase tracking-wider mb-1" style={{ color: 'hsl(var(--muted-foreground))' }}>
                    Tool Result
                  </p>
                  <div className="rounded-md p-2 text-sm font-mono" style={{
                    background: 'hsl(var(--muted) / 0.5)',
                    color: 'hsl(var(--foreground))',
                  }}>
                    {round.toolResult}
                  </div>
                </div>
              )}
              {round.newAliases.length > 0 && (
                <div className="flex items-center gap-1.5 flex-wrap">
                  <span className="text-[11px] font-medium" style={{ color: 'hsl(var(--muted-foreground))' }}>New aliases:</span>
                  {round.newAliases.map((alias) => (
                    <span key={alias} className="text-[11px] font-mono rounded px-1.5 py-0.5"
                      style={{ background: 'hsl(var(--cloak-purple) / 0.1)', color: 'hsl(var(--cloak-purple))' }}>
                      {alias}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

interface Props {
  rounds: PipelineData['negotiationRounds'];
}

export function NegotiationView({ rounds }: Props) {
  if (rounds.length === 0) {
    return (
      <p className="text-sm py-4 text-center" style={{ color: 'hsl(var(--muted-foreground))' }}>
        No negotiation rounds — LLM responded directly.
      </p>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
      {rounds.map((round) => (
        <RoundCard key={round.round} round={round} />
      ))}
    </div>
  );
}
