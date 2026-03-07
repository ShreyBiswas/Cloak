'use client';

import { useEffect, useState, useCallback } from 'react';
import { motion } from 'framer-motion';
import { Shield, Sparkles, ArrowLeft, RefreshCw, AlertTriangle, FileSearch } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import Link from 'next/link';

type State =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'success'; markdown: string; generatedAt: Date }
  | { status: 'error'; message: string };

export default function PiiReportPage() {
  const [state, setState] = useState<State>({ status: 'idle' });

  const generate = useCallback(async () => {
    setState({ status: 'loading' });
    try {
      const res = await fetch('/api/pii-report', { cache: 'no-store' });
      const data = await res.json();
      if (!res.ok) {
        setState({ status: 'error', message: data.error ?? 'Unknown error.' });
        return;
      }
      setState({ status: 'success', markdown: data.markdown, generatedAt: new Date() });
    } catch {
      setState({ status: 'error', message: 'Could not reach the API. Is the backend running?' });
    }
  }, []);

  useEffect(() => { generate(); }, [generate]);

  return (
    <div className="h-screen flex flex-col overflow-hidden" style={{ background: 'hsl(var(--background))' }}>

      {/* Header — matches main app */}
      <header
        className="shrink-0 h-16 flex items-center justify-between px-5 z-10 relative overflow-hidden"
        style={{ borderBottom: '1px solid hsl(var(--border))', background: 'hsl(var(--card) / 0.8)', backdropFilter: 'blur(20px)' }}
      >
        <div className="absolute bottom-0 left-0 right-0 h-px"
          style={{ background: 'linear-gradient(to right, transparent, hsl(var(--primary) / 0.4), transparent)' }} />

        {/* Logo + back */}
        <div className="flex items-center gap-3">
          <Link href="/" className="flex items-center justify-center h-8 w-8 rounded-lg transition-colors"
            style={{ border: '1px solid hsl(var(--border))', color: 'hsl(var(--muted-foreground))' }}
            title="Back to chat">
            <ArrowLeft size={15} />
          </Link>

          <motion.div whileHover={{ scale: 1.05 }} className="relative flex items-center justify-center h-9 w-9 rounded-xl"
            style={{ background: 'hsl(var(--primary) / 0.1)' }}>
            <Shield size={18} style={{ color: 'hsl(var(--primary))' }} />
            <div className="absolute -top-0.5 -right-0.5 h-2.5 w-2.5 rounded-full flex items-center justify-center"
              style={{ background: 'hsl(var(--accent))' }}>
              <Sparkles size={7} className="text-white" />
            </div>
          </motion.div>

          <div>
            <p className="font-bold text-lg tracking-tight leading-tight" style={{ color: 'hsl(var(--foreground))' }}>
              PII Audit Report
            </p>
            <p className="text-[11px] hidden sm:inline" style={{ color: 'hsl(var(--muted-foreground))' }}>
              Gemini 2.5 Pro · session log analysis
            </p>
          </div>
        </div>

        {/* Refresh */}
        <motion.button
          whileTap={{ scale: 0.95 }}
          onClick={generate}
          disabled={state.status === 'loading'}
          className="flex items-center gap-2 px-3 py-2 rounded-xl text-sm font-medium transition-all disabled:opacity-50 disabled:cursor-not-allowed"
          style={{ border: '1px solid hsl(var(--border))', background: 'hsl(var(--card))', color: 'hsl(var(--foreground))' }}
        >
          <motion.span animate={state.status === 'loading' ? { rotate: 360 } : { rotate: 0 }}
            transition={state.status === 'loading' ? { duration: 1, repeat: Infinity, ease: 'linear' } : {}}>
            <RefreshCw size={14} />
          </motion.span>
          <span className="hidden sm:inline">{state.status === 'loading' ? 'Analysing…' : 'Re-run'}</span>
        </motion.button>
      </header>

      {/* Content */}
      <div className="flex-1 overflow-y-auto">
        <div className="max-w-3xl mx-auto px-6 py-10">

          {/* Loading */}
          {state.status === 'loading' && (
            <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }}
              className="flex flex-col items-center justify-center gap-4 py-32">
              <div className="relative flex items-center justify-center h-16 w-16 rounded-2xl"
                style={{ background: 'hsl(var(--primary) / 0.08)' }}>
                <FileSearch size={28} style={{ color: 'hsl(var(--primary))' }} />
                <motion.div
                  className="absolute inset-0 rounded-2xl"
                  animate={{ opacity: [0.4, 0.1, 0.4] }}
                  transition={{ duration: 2, repeat: Infinity }}
                  style={{ border: '2px solid hsl(var(--primary))' }}
                />
              </div>
              <p className="font-medium text-base" style={{ color: 'hsl(var(--foreground))' }}>
                Analysing session logs…
              </p>
              <p className="text-sm text-center max-w-xs" style={{ color: 'hsl(var(--muted-foreground))' }}>
                Gemini 2.5 Pro is scanning all conversation turns for PII emergence and alias-inference risk.
              </p>
            </motion.div>
          )}

          {/* Error */}
          {state.status === 'error' && (
            <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
              className="flex flex-col items-center gap-4 py-32">
              <div className="flex items-center justify-center h-14 w-14 rounded-2xl"
                style={{ background: 'hsl(var(--cloak-red) / 0.1)' }}>
                <AlertTriangle size={24} style={{ color: 'hsl(var(--cloak-red))' }} />
              </div>
              <p className="font-semibold text-base" style={{ color: 'hsl(var(--foreground))' }}>Report failed</p>
              <p className="text-sm text-center max-w-sm rounded-xl px-4 py-3"
                style={{ background: 'hsl(var(--muted))', color: 'hsl(var(--muted-foreground))' }}>
                {state.message}
              </p>
              <button onClick={generate}
                className="mt-2 px-4 py-2 rounded-xl text-sm font-medium"
                style={{ background: 'hsl(var(--primary))', color: 'hsl(var(--primary-foreground))' }}>
                Try again
              </button>
            </motion.div>
          )}

          {/* Report */}
          {state.status === 'success' && (
            <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
              {/* Meta bar */}
              <div className="flex items-center justify-between mb-6 pb-4"
                style={{ borderBottom: '1px solid hsl(var(--border))' }}>
                <div className="flex items-center gap-2">
                  <div className="h-2 w-2 rounded-full" style={{ background: 'hsl(var(--cloak-green))' }} />
                  <span className="text-xs font-medium" style={{ color: 'hsl(var(--muted-foreground))' }}>
                    Report generated
                  </span>
                </div>
                <span className="text-xs font-mono" style={{ color: 'hsl(var(--muted-foreground))' }}>
                  {state.generatedAt.toLocaleTimeString()}
                </span>
              </div>

              {/* Markdown */}
              <div
                className="prose prose-sm max-w-none
                  prose-headings:font-bold prose-headings:tracking-tight
                  prose-h2:text-xl prose-h2:mt-8 prose-h2:mb-3
                  prose-h3:text-base prose-h3:mt-6 prose-h3:mb-2
                  prose-p:leading-relaxed
                  prose-li:leading-relaxed
                  prose-strong:font-semibold
                  prose-code:font-mono prose-code:text-xs prose-code:px-1.5 prose-code:py-0.5 prose-code:rounded
                  prose-pre:rounded-xl prose-pre:text-xs
                  prose-hr:my-6"
                style={{
                  '--tw-prose-body': 'hsl(var(--foreground))',
                  '--tw-prose-headings': 'hsl(var(--foreground))',
                  '--tw-prose-bold': 'hsl(var(--foreground))',
                  '--tw-prose-links': 'hsl(var(--primary))',
                  '--tw-prose-code': 'hsl(var(--accent))',
                  '--tw-prose-pre-bg': 'hsl(var(--muted))',
                  '--tw-prose-pre-code': 'hsl(var(--foreground))',
                  '--tw-prose-bullets': 'hsl(var(--muted-foreground))',
                  '--tw-prose-hr': 'hsl(var(--border))',
                  '--tw-prose-quotes': 'hsl(var(--muted-foreground))',
                } as React.CSSProperties}
              >
                <ReactMarkdown>{state.markdown}</ReactMarkdown>
              </div>
            </motion.div>
          )}
        </div>
      </div>
    </div>
  );
}
