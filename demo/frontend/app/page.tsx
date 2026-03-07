'use client';

import { useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Shield, Sparkles, Terminal } from 'lucide-react';
import { ChatInterface } from '../components/ChatInterface';
import { DebugSidebar } from '../components/DebugSidebar';
import { ChatMessage, DebugLog, LogEventType } from '../types/chat';

export default function Home() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [logs, setLogs] = useState<DebugLog[]>([]);
  const [sidebarOpen, setSidebarOpen] = useState(false);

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
    setMessages((prev) => [...prev, {
      id: Math.random().toString(36).substring(7),
      type: 'user',
      text,
      timestamp: new Date(),
    }]);

    const response = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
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

        if (event.type === 'redaction' || event.type === 'negotiation' || event.type === 'execution' || event.type === 'decision') {
          addLog(event.type as LogEventType, event.title as string, event.data as Record<string, unknown>);
        } else if (event.type === 'approval_required') {
          setMessages((prev) => [...prev, {
            id: event.requestId as string,
            type: 'approval',
            text: 'The remote agent needs more information to proceed.',
            approvalQuestion: event.question as string,
            approvalStatus: 'pending',
            approvalRequestId: event.requestId as string,
            timestamp: new Date(),
          }]);
        } else if (event.type === 'agent_message') {
          setMessages((prev) => [...prev, {
            id: Math.random().toString(36).substring(7),
            type: 'agent',
            text: event.content as string,
            timestamp: new Date(),
          }]);
        }
      }
    }
  };

  const handleApproval = async (requestId: string, decision: 'accept' | 'refuse') => {
    setMessages((prev) =>
      prev.map(msg =>
        msg.type === 'approval' && msg.approvalRequestId === requestId
          ? { ...msg, approvalStatus: decision === 'accept' ? 'granted' : 'denied' }
          : msg
      )
    );
    await fetch(`/api/negotiate/${requestId}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ decision, revealed_info: {} }),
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
      </header>

      {/* Content */}
      <div className="flex flex-1 min-h-0 overflow-hidden">
        {/* Chat column */}
        <div className="flex-1 flex flex-col min-h-0 min-w-0">
          <ChatInterface messages={messages} onSend={handleSend} onApproval={handleApproval} />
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
