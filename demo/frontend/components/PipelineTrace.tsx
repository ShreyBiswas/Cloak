'use client';

import { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Eye, EyeOff } from 'lucide-react';
import { PipelineData } from '../types/chat';
import { RedactionView } from './RedactionView';
import { NegotiationView } from './NegotiationView';
import { SafetyView } from './SafetyView';
import { PrivacyGuarantee } from './PrivacyGuarantee';

const EASE = [0.23, 1, 0.32, 1] as const;

const TABS = ['Redaction', 'Negotiation', 'Safety', 'Privacy'] as const;
type Tab = typeof TABS[number];

interface Props {
  data: PipelineData;
}

export function PipelineTrace({ data }: Props) {
  const [open, setOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<Tab>('Redaction');

  const roundCount = data.negotiationRounds.length;

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ ease: EASE, duration: 0.3 }}
      className="max-w-[85%]"
    >
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-2 px-3 py-1.5 rounded-lg text-[11px] font-medium transition-all"
        style={{
          border: '1px solid hsl(var(--border))',
          background: open ? 'hsl(var(--card))' : 'transparent',
          color: 'hsl(var(--muted-foreground))',
        }}
      >
        {open ? <EyeOff size={12} /> : <Eye size={12} />}
        {open ? 'Hide pipeline trace' : 'View pipeline trace'}
        {roundCount > 0 && (
          <span className="rounded-full px-1.5 py-0.5 text-[10px]"
            style={{ background: 'hsl(var(--cloak-amber) / 0.12)', color: 'hsl(var(--cloak-amber))' }}>
            {roundCount} round{roundCount !== 1 ? 's' : ''}
          </span>
        )}
      </button>

      <AnimatePresence>
        {open && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ ease: EASE, duration: 0.3 }}
            className="overflow-hidden"
          >
            <div className="mt-2 rounded-xl" style={{
              border: '1px solid hsl(var(--border))',
              background: 'hsl(var(--card) / 0.6)',
              backdropFilter: 'blur(8px)',
            }}>
              {/* Tabs */}
              <div className="flex gap-0.5 p-1.5" style={{ borderBottom: '1px solid hsl(var(--border))' }}>
                {TABS.map((tab) => (
                  <button
                    key={tab}
                    onClick={() => setActiveTab(tab)}
                    className="px-3 py-1.5 rounded-lg text-[11px] font-medium transition-all"
                    style={activeTab === tab ? {
                      background: 'hsl(var(--primary) / 0.1)',
                      color: 'hsl(var(--primary))',
                    } : {
                      color: 'hsl(var(--muted-foreground))',
                    }}
                  >
                    {tab}
                  </button>
                ))}
              </div>

              {/* Tab content */}
              <div className="p-4">
                {activeTab === 'Redaction' && data.redaction && (
                  <RedactionView data={data.redaction} />
                )}
                {activeTab === 'Redaction' && !data.redaction && (
                  <p className="text-sm py-4 text-center" style={{ color: 'hsl(var(--muted-foreground))' }}>
                    No redaction data available.
                  </p>
                )}
                {activeTab === 'Negotiation' && (
                  <NegotiationView rounds={data.negotiationRounds} />
                )}
                {activeTab === 'Safety' && data.execution && (
                  <SafetyView data={data.execution} />
                )}
                {activeTab === 'Safety' && !data.execution && (
                  <p className="text-sm py-4 text-center" style={{ color: 'hsl(var(--muted-foreground))' }}>
                    No execution data yet.
                  </p>
                )}
                {activeTab === 'Privacy' && data.redaction && (
                  <PrivacyGuarantee redaction={data.redaction} />
                )}
                {activeTab === 'Privacy' && !data.redaction && (
                  <p className="text-sm py-4 text-center" style={{ color: 'hsl(var(--muted-foreground))' }}>
                    No redaction data available.
                  </p>
                )}
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  );
}
