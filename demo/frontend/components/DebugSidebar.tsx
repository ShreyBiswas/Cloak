'use client';

import React, { useState, useRef, useEffect } from 'react';
import { motion } from 'framer-motion';
import { X, ChevronDown, ChevronRight, Activity, Code2, Server, Zap } from 'lucide-react';
import { DebugLog, LogEventType } from '../types/chat';

interface Props {
  logs: DebugLog[];
  onClose: () => void;
}

function getEventStyle(type: LogEventType) {
  switch (type) {
    case 'redaction':    return { color: 'hsl(var(--cloak-blue))',   icon: <Code2 size={13} />,   label: 'REDACT' };
    case 'negotiation':  return { color: 'hsl(var(--cloak-purple))', icon: <Server size={13} />,  label: 'LLM' };
    case 'decision':     return { color: 'hsl(var(--cloak-amber))',  icon: <Activity size={13} />, label: 'DECIDE' };
    case 'tool_result':  return { color: 'hsl(var(--cloak-amber))',  icon: <Activity size={13} />, label: 'RESULT' };
    case 'execution':    return { color: 'hsl(var(--cloak-green))',  icon: <Zap size={13} />,     label: 'EXEC' };
  }
}

function LogEntry({ log }: { log: DebugLog }) {
  const [expanded, setExpanded] = useState(false);
  const style = getEventStyle(log.eventType);

  return (
    <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}
      className="rounded-xl overflow-hidden"
      style={{ border: `1px solid ${style.color}22`, background: 'hsl(var(--card))' }}>
      <div className="flex items-center justify-between p-3.5 cursor-pointer hover:opacity-80 transition-opacity"
        onClick={() => setExpanded(!expanded)}>
        <div className="flex items-center gap-3 overflow-hidden">
          <div className="shrink-0 h-6 w-6 rounded-full flex items-center justify-center"
            style={{ background: `${style.color}18`, color: style.color }}>
            {style.icon}
          </div>
          <div className="overflow-hidden">
            <p className="text-sm font-medium truncate" style={{ color: 'hsl(var(--foreground))' }}>{log.title}</p>
            <p className="text-[10px] font-mono" style={{ color: 'hsl(var(--muted-foreground))' }}>
              {log.timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit', fractionalSecondDigits: 2 })}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <span className="text-[10px] font-bold px-2 py-0.5 rounded"
            style={{ background: `${style.color}18`, color: style.color }}>
            {style.label}
          </span>
          {expanded ? <ChevronDown size={15} style={{ color: 'hsl(var(--muted-foreground))' }} /> : <ChevronRight size={15} style={{ color: 'hsl(var(--muted-foreground))' }} />}
        </div>
      </div>

      {expanded && (
        <div className="border-t" style={{ borderColor: 'hsl(var(--border))' }}>
          <div className="rounded-lg overflow-hidden mx-3 mb-3 mt-2" style={{ border: '1px solid hsl(var(--border))' }}>
            <div className="flex items-center gap-1.5 px-3 py-1.5" style={{ background: 'hsl(var(--muted))', borderBottom: '1px solid hsl(var(--border))' }}>
              <span className="text-[10px] font-mono tracking-wider uppercase" style={{ color: 'hsl(var(--muted-foreground))' }}>payload</span>
            </div>
            <div className="p-3 overflow-y-auto" style={{ background: 'hsl(var(--background))', maxHeight: '45vh' }}>
              <pre className="text-[11px] leading-relaxed whitespace-pre-wrap break-all" style={{ fontFamily: "'JetBrains Mono', monospace", color: 'hsl(var(--foreground))' }}>
                {JSON.stringify(log.payload, null, 2)}
              </pre>
            </div>
          </div>
        </div>
      )}
    </motion.div>
  );
}

export function DebugSidebar({ logs, onClose }: Props) {
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
  }, [logs.length]);

  return (
    <motion.div
      initial={{ width: 0, opacity: 0 }}
      animate={{ width: 700, opacity: 1 }}
      exit={{ width: 0, opacity: 0 }}
      transition={{ ease: [0.23, 1, 0.32, 1], duration: 0.35 }}
      className="flex flex-col h-full overflow-hidden shrink-0"
      style={{ borderLeft: '1px solid hsl(var(--border))', background: 'hsl(var(--card))' }}>

      {/* Header */}
      <div className="shrink-0 flex items-center justify-between p-4"
        style={{ borderBottom: '1px solid hsl(var(--border))' }}>
        <div className="flex items-center gap-2.5">
          <div className="h-8 w-8 rounded-lg flex items-center justify-center"
            style={{ background: 'hsl(var(--primary) / 0.1)' }}>
            <Activity size={16} style={{ color: 'hsl(var(--primary))' }} />
          </div>
          <div>
            <p className="text-sm font-semibold" style={{ color: 'hsl(var(--foreground))' }}>System Trace</p>
            <p className="text-[11px]" style={{ color: 'hsl(var(--muted-foreground))' }}>SLM/LLM Network Events</p>
          </div>
        </div>
        <button onClick={onClose} className="h-7 w-7 rounded-lg flex items-center justify-center transition-all hover:opacity-70"
          style={{ background: 'hsl(var(--muted))', color: 'hsl(var(--muted-foreground))' }}>
          <X size={15} />
        </button>
      </div>

      {/* Logs */}
      <div ref={scrollRef} className="flex-1 overflow-y-auto p-3 space-y-2">
        {logs.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center px-6 gap-3">
            <div className="h-10 w-10 rounded-full flex items-center justify-center"
              style={{ background: 'hsl(var(--muted))' }}>
              <Activity size={20} style={{ color: 'hsl(var(--muted-foreground))' }} />
            </div>
            <p className="text-sm font-medium" style={{ color: 'hsl(var(--foreground))' }}>Awaiting Events</p>
            <p className="text-xs leading-relaxed" style={{ color: 'hsl(var(--muted-foreground))' }}>
              Send a message to monitor the local redaction and remote LLM negotiation process.
            </p>
          </div>
        ) : (
          logs.map(log => <LogEntry key={log.id} log={log} />)
        )}
      </div>
    </motion.div>
  );
}
