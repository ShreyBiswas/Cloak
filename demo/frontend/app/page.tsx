'use client';

import { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import Link from 'next/link';
import { Shield, Sparkles, Terminal, Rabbit, Skull, FileWarning } from 'lucide-react';
import { ChatInterface } from '../components/ChatInterface';
import { DebugSidebar } from '../components/DebugSidebar';
import { ChatMessage, DebugLog, LogEventType, PipelineData } from '../types/chat';

export default function Home() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [logs, setLogs] = useState<DebugLog[]>([]);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [pipelineDataMap, setPipelineDataMap] = useState<Record<string, PipelineData>>({});
  const [haiku, setHaiku] = useState(true);
  const [evil, setEvil] = useState(false);

  // Persist pipeline data for the PII report page
  useEffect(() => {
    if (Object.keys(pipelineDataMap).length > 0) {
      localStorage.setItem('cloak_pipeline_data', JSON.stringify(pipelineDataMap));
    }
  }, [pipelineDataMap]);

  const addLog = (eventType: LogEventType, title: string, payload: Record<string, unknown>) => {
    setLogs((prev) => [...prev, {
      id: Math.random().toString(36).substring(7),
      timestamp: new Date(),
      eventType,
      title,
      payload,
    }]);
  };

  const handleSend = async (text: string) => {
    const exchangeId = Math.random().toString(36).substring(7);

    setMessages((prev) => [...prev, {
      id: Math.random().toString(36).substring(7),
      type: 'user',
      text,
      exchangeId,
      timestamp: new Date(),
    }]);

    // Initialize empty pipeline data for this exchange
    setPipelineDataMap((prev) => ({
      ...prev,
      [exchangeId]: { redaction: null, negotiationRounds: [], execution: null },
    }));

    // Track negotiation rounds being assembled (keyed by round number)
    const pendingRounds: Record<number, Partial<PipelineData['negotiationRounds'][number]>> = {};

    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, haiku, evil }),
    });

    if (!response.body) return;
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n\n');
      buffer = lines.pop() ?? '';

      for (const chunk of lines) {
        const line = chunk.replace(/^data: /, '').trim();
        if (!line) continue;
        let event: Record<string, unknown>;
        try { event = JSON.parse(line); } catch { continue; }

        const eventType = event.type as string;

        if (eventType === 'redaction' || eventType === 'negotiation' || eventType === 'execution' || eventType === 'decision' || eventType === 'tool_result') {
          addLog(eventType as LogEventType, event.title as string, event.data as Record<string, unknown>);
        }

        // Accumulate pipeline data
        if (eventType === 'redaction') {
          const d = event.data as Record<string, unknown>;
          setPipelineDataMap((prev) => ({
            ...prev,
            [exchangeId]: {
              ...prev[exchangeId],
              redaction: {
                originalText: (d.original_text as string) ?? '',
                redactedText: (d.redacted_text as string) ?? '',
                aliasToValue: (d.alias_to_value as Record<string, string>) ?? {},
                aliasNames: (d.alias_names as string[]) ?? [],
                piiDetected: ((d.pii_detected as Array<Record<string, unknown>>) ?? []).map((p) => ({
                  trueValue: p.true_value as string,
                  alias: p.alias as string,
                  context: (p.context as Record<string, string>) ?? {},
                })),
              },
            },
          }));
        }

        if (eventType === 'negotiation') {
          const d = event.data as Record<string, unknown>;
          if (d.type === 'ask_for_info') {
            const roundNum = d.round as number;
            pendingRounds[roundNum] = {
              ...pendingRounds[roundNum],
              round: roundNum,
              question: d.question as string,
              reasoning: d.reasoning as string,
            };
          }
        }

        if (eventType === 'decision') {
          const d = event.data as Record<string, unknown>;
          const roundNum = d.round as number;
          pendingRounds[roundNum] = {
            ...pendingRounds[roundNum],
            round: roundNum,
            decision: d.decision as string,
            gatekeeperReasoning: (d.reasoning as string) ?? undefined,
          };
        }

        if (eventType === 'tool_result') {
          const d = event.data as Record<string, unknown>;
          const roundNum = d.round as number;
          pendingRounds[roundNum] = {
            ...pendingRounds[roundNum],
            toolResult: d.tool_result_text as string,
          };

          // Round is complete — flush to pipeline data
          const r = pendingRounds[roundNum];
          if (r.round != null && r.question && r.decision) {
            const completeRound: PipelineData['negotiationRounds'][number] = {
              round: r.round,
              question: r.question ?? '',
              reasoning: r.reasoning ?? '',
              decision: r.decision ?? '',
              gatekeeperReasoning: r.gatekeeperReasoning,
              newAliases: r.newAliases ?? [],
              toolResult: r.toolResult ?? '',
            };
            setPipelineDataMap((prev) => ({
              ...prev,
              [exchangeId]: {
                ...prev[exchangeId],
                negotiationRounds: [...prev[exchangeId].negotiationRounds, completeRound],
              },
            }));
          }
        }

        if (eventType === 'execution') {
          const d = event.data as Record<string, unknown>;
          const safetyReport = d.safety_report as PipelineData['execution'] extends { safetyReport?: infer T } ? T : undefined;
          setPipelineDataMap((prev) => ({
            ...prev,
            [exchangeId]: {
              ...prev[exchangeId],
              execution: {
                status: d.status as string,
                actionScript: d.action_script as string | undefined,
                unredactedScript: d.unredacted_script as string | undefined,
                safetyReport: safetyReport as PipelineData['execution'] extends null ? never : NonNullable<PipelineData['execution']>['safetyReport'],
                output: d.output as string | undefined,
                responseText: d.response_text as string | undefined,
                error: d.error as string | undefined,
              },
            },
          }));
        }

        if (eventType === 'approval_required') {
          setMessages((prev) => [...prev, {
            id: event.requestId as string,
            type: 'approval',
            text: 'The remote agent needs more information to proceed.',
            approvalQuestion: event.question as string,
            approvalStatus: 'pending',
            approvalRequestId: event.requestId as string,
            timestamp: new Date(),
          }]);
        }

        if (eventType === 'agent_message') {
          setMessages((prev) => [...prev, {
            id: Math.random().toString(36).substring(7),
            type: 'agent',
            text: event.content as string,
            aliasedText: (event.aliased_content as string) ?? undefined,
            timestamp: new Date(),
          }]);
        }
      }
    }
  };

  const handleApproval = async (requestId: string, decision: 'reply' | 'refuse', text?: string) => {
    setMessages((prev) =>
      prev.map(msg =>
        msg.type === 'approval' && msg.approvalRequestId === requestId
          ? { ...msg, approvalStatus: decision === 'reply' ? 'replied' : 'refused', approvalReplyText: text }
          : msg
      )
    );
    await fetch(`/api/negotiate/${requestId}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ decision, text }),
    });
  };

  return (
    <div className="h-screen flex flex-col" style={{ background: 'hsl(var(--background))' }}>

      {/* Header */}
      <header className="shrink-0 h-16 flex items-center justify-between px-5 z-10 relative overflow-hidden"
        style={{ borderBottom: '1px solid hsl(var(--border))', background: 'hsl(var(--card) / 0.8)', backdropFilter: 'blur(20px)' }}>

        {/* Bottom gradient line */}
        <div className="absolute bottom-0 left-0 right-0 h-px"
          style={{ background: 'linear-gradient(to right, transparent, hsl(var(--primary) / 0.4), transparent)' }} />

        {/* Logo */}
        <div className="flex items-center gap-3">
          <motion.div whileHover={{ scale: 1.05 }} className="relative flex items-center justify-center h-9 w-9 rounded-xl"
            style={{ background: 'hsl(var(--primary) / 0.1)' }}>
            <Shield size={18} style={{ color: 'hsl(var(--primary))' }} />
            <div className="absolute -top-0.5 -right-0.5 h-2.5 w-2.5 rounded-full flex items-center justify-center"
              style={{ background: 'hsl(var(--accent))' }}>
              <Sparkles size={7} className="text-white" />
            </div>
          </motion.div>
          <div>
            <p className="font-bold text-lg tracking-tight leading-tight" style={{ color: 'hsl(var(--foreground))' }}>Cloak</p>
            <p className="text-[11px] hidden sm:inline" style={{ color: 'hsl(var(--muted-foreground))' }}>Secure Agent Protocol</p>
          </div>
        </div>

        {/* Controls */}
        <div className="flex items-center gap-2">
          {/* Haiku toggle */}
          <button
            onClick={() => setHaiku(!haiku)}
            className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11px] font-medium transition-all"
            style={haiku ? {
              background: 'hsl(var(--cloak-amber) / 0.15)',
              color: 'hsl(var(--cloak-amber))',
              border: '1px solid hsl(var(--cloak-amber) / 0.3)',
            } : {
              border: '1px solid hsl(var(--border))',
              color: 'hsl(var(--muted-foreground))',
            }}
          >
            <Rabbit size={13} />
            <span className="hidden sm:inline">Haiku</span>
          </button>

          {/* Evil toggle */}
          <button
            onClick={() => setEvil(!evil)}
            className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11px] font-medium transition-all"
            style={evil ? {
              background: 'hsl(var(--cloak-red) / 0.15)',
              color: 'hsl(var(--cloak-red))',
              border: '1px solid hsl(var(--cloak-red) / 0.3)',
            } : {
              border: '1px solid hsl(var(--border))',
              color: 'hsl(var(--muted-foreground))',
            }}
          >
            <Skull size={13} />
            <span className="hidden sm:inline">Evil</span>
          </button>

          {/* PII Report link */}
          <Link href="/pii-report"
            className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11px] font-medium transition-all"
            style={{
              border: '1px solid hsl(var(--border))',
              color: 'hsl(var(--muted-foreground))',
            }}
          >
            <FileWarning size={13} />
            <span className="hidden sm:inline">PII Report</span>
          </Link>

          {/* Trace toggle */}
          <motion.div whileTap={{ scale: 0.95 }}>
            <button
              onClick={() => setSidebarOpen(!sidebarOpen)}
              className="flex items-center gap-2 px-3 py-2 rounded-xl text-sm font-medium transition-all"
              style={sidebarOpen ? {
                background: 'hsl(var(--primary))',
                color: 'hsl(var(--primary-foreground))',
                boxShadow: '0 4px 12px hsl(var(--primary) / 0.25)',
              } : {
                border: '1px solid hsl(var(--border))',
                background: 'hsl(var(--card))',
                color: 'hsl(var(--foreground))',
              }}
            >
              <Terminal size={15} />
              <span className="hidden sm:inline">{sidebarOpen ? 'Close Trace' : 'Trace'}</span>
            </button>
          </motion.div>
        </div>
      </header>

      {/* Content */}
      <div className="flex flex-1 min-h-0 overflow-hidden">
        {/* Chat column */}
        <div className="flex-1 flex flex-col min-h-0 min-w-0">
          <ChatInterface messages={messages} onSend={handleSend} onApproval={handleApproval} pipelineDataMap={pipelineDataMap} />
        </div>

        {/* Sidebar */}
        <AnimatePresence>
          {sidebarOpen && (
            <DebugSidebar logs={logs} onClose={() => setSidebarOpen(false)} />
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}
