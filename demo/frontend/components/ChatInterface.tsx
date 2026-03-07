'use client';

import React, { useState, useRef, useEffect } from 'react';
import { motion } from 'framer-motion';
import ReactMarkdown from 'react-markdown';
import { Bot, ShieldAlert, SendHorizontal, X, MessageSquare, Eye, EyeOff } from 'lucide-react';
import { ChatMessage, PipelineData } from '../types/chat';
import { PipelineTrace } from './PipelineTrace';

interface Props {
  messages: ChatMessage[];
  onSend: (text: string) => void;
  onApproval: (requestId: string, decision: 'reply' | 'refuse', text?: string) => void;
  pipelineDataMap: Record<string, PipelineData>;
}

const EASE = [0.23, 1, 0.32, 1] as const;

export function ChatInterface({ messages, onSend, onApproval, pipelineDataMap }: Props) {
  const [input, setInput] = useState('');
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (input.trim()) { onSend(input.trim()); setInput(''); }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (input.trim()) { onSend(input.trim()); setInput(''); }
    }
  };

  return (
    <div className="flex flex-col h-full min-h-0">

      {/* Feed */}
      <div className="flex-1 overflow-y-auto min-h-0">
        {messages.length === 0 ? (
          <EmptyChatState />
        ) : (
          <div className="max-w-2xl mx-auto py-8 px-4 flex flex-col gap-5">
            {messages.map((msg, idx) => (
              <React.Fragment key={msg.id}>
                <MessageBubble msg={msg} onApproval={onApproval} />
                {/* Show pipeline trace after user messages that have pipeline data */}
                {msg.type === 'user' && msg.exchangeId && pipelineDataMap[msg.exchangeId] && (
                  <PipelineTrace data={pipelineDataMap[msg.exchangeId]} />
                )}
              </React.Fragment>
            ))}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      {/* Input */}
      <div className="shrink-0 px-4 py-3"
        style={{ borderTop: '1px solid hsl(var(--border))', background: 'hsl(var(--card) / 0.8)', backdropFilter: 'blur(20px)' }}>
        <form onSubmit={handleSubmit} className="max-w-2xl mx-auto">
          <div className="flex items-end gap-2 rounded-xl px-3.5 py-2 shadow-sm transition-all"
            style={{ border: '1px solid hsl(var(--input))', background: 'hsl(var(--background))' }}
            onFocus={(e) => { e.currentTarget.style.boxShadow = '0 4px 12px hsl(var(--primary) / 0.1)'; e.currentTarget.style.borderColor = 'hsl(var(--primary) / 0.3)'; }}
            onBlur={(e) => { e.currentTarget.style.boxShadow = ''; e.currentTarget.style.borderColor = 'hsl(var(--input))'; }}
          >
            <textarea
              rows={1}
              value={input}
              onChange={(e) => { setInput(e.target.value); e.target.style.height = 'auto'; e.target.style.height = `${e.target.scrollHeight}px`; }}
              onKeyDown={handleKeyDown}
              placeholder="Message Cloak..."
              className="flex-1 bg-transparent text-sm outline-none resize-none overflow-hidden"
              style={{ color: 'hsl(var(--foreground))', maxHeight: '160px', lineHeight: '1.5' }}
            />
            <motion.div whileTap={{ scale: 0.9 }}>
              <button type="submit" disabled={!input.trim()}
                className="h-7 w-7 rounded-lg flex items-center justify-center transition-all"
                style={input.trim() ? {
                  background: 'linear-gradient(135deg, hsl(var(--primary)), hsl(var(--accent)))',
                  color: 'white',
                  boxShadow: '0 2px 8px hsl(var(--primary) / 0.25)',
                } : {
                  background: 'hsl(var(--muted))',
                  color: 'hsl(var(--muted-foreground))',
                }}>
                <SendHorizontal size={14} />
              </button>
            </motion.div>
          </div>
          <p className="text-[11px] text-center mt-2 tracking-wide" style={{ color: 'hsl(var(--muted-foreground))' }}>
            PII is redacted locally before any remote call.
          </p>
        </form>
      </div>
    </div>
  );
}

function EmptyChatState() {
  return (
    <div className="h-full flex flex-col items-center justify-center text-center px-4 gap-3">
      <div className="h-14 w-14 rounded-2xl flex items-center justify-center shadow-lg"
        style={{ background: 'linear-gradient(135deg, hsl(var(--primary)), hsl(var(--accent)))', boxShadow: '0 8px 24px hsl(var(--primary) / 0.2)' }}>
        <Bot size={28} className="text-white" />
      </div>
      <p className="text-xl font-semibold" style={{ color: 'hsl(var(--foreground))' }}>How can I help you?</p>
      <p className="text-sm max-w-sm leading-relaxed" style={{ color: 'hsl(var(--muted-foreground))' }}>
        I&apos;m your privacy-first agent. Sensitive data is redacted locally before reaching any remote model.
      </p>
    </div>
  );
}

function MessageBubble({ msg, onApproval }: { msg: ChatMessage; onApproval: (id: string, d: 'reply' | 'refuse', text?: string) => void }) {
  const [replyText, setReplyText] = useState('');
  const [showAliased, setShowAliased] = useState(false);

  if (msg.type === 'user') {
    return (
      <motion.div className="flex justify-end"
        initial={{ opacity: 0, y: 12, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ ease: EASE, duration: 0.35 }}>
        <div className="max-w-[75%] rounded-2xl rounded-br-sm px-4 py-2.5 text-sm shadow-lg"
          style={{ background: 'linear-gradient(135deg, hsl(var(--primary)), hsl(var(--accent)))', color: 'white', boxShadow: '0 4px 16px hsl(var(--primary) / 0.2)' }}>
          <p className="whitespace-pre-wrap leading-relaxed">{msg.text}</p>
        </div>
      </motion.div>
    );
  }

  if (msg.type === 'agent') {
    const displayText = showAliased && msg.aliasedText ? msg.aliasedText : msg.text;
    return (
      <motion.div className="flex gap-3 max-w-[85%]"
        initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}
        transition={{ ease: EASE, duration: 0.35 }}>
        <div className="h-8 w-8 rounded-xl flex items-center justify-center shrink-0 ring-1"
          style={{ background: 'hsl(var(--muted))', ringColor: 'hsl(var(--border))' }}>
          <Bot size={16} style={{ color: 'hsl(var(--muted-foreground))' }} />
        </div>
        <div className="flex-1 min-w-0">
          {msg.aliasedText && (
            <div className="flex items-center gap-1.5 mb-1.5">
              <button
                onClick={() => setShowAliased(!showAliased)}
                className="flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium transition-all"
                style={showAliased ? {
                  background: 'hsl(var(--cloak-amber) / 0.12)',
                  color: 'hsl(var(--cloak-amber))',
                } : {
                  background: 'hsl(var(--muted) / 0.5)',
                  color: 'hsl(var(--muted-foreground))',
                }}
              >
                {showAliased ? <EyeOff size={10} /> : <Eye size={10} />}
                {showAliased ? 'Aliased' : 'Unredacted'}
              </button>
            </div>
          )}
          <div className="text-sm leading-relaxed prose prose-sm max-w-none" style={{ color: 'hsl(var(--foreground))' }}>
            <ReactMarkdown>{displayText}</ReactMarkdown>
          </div>
        </div>
      </motion.div>
    );
  }

  // Approval
  return (
    <motion.div className="flex gap-3 max-w-[85%]"
      initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}
      transition={{ ease: EASE, duration: 0.35 }}>
      <motion.div className="h-8 w-8 rounded-xl flex items-center justify-center shrink-0 ring-1"
        animate={{ rotate: [0, -5, 5, 0] }} transition={{ delay: 0.2, duration: 0.4 }}
        style={{ background: 'hsl(var(--destructive) / 0.1)', outline: '1px solid hsl(var(--destructive) / 0.2)' }}>
        <ShieldAlert size={16} style={{ color: 'hsl(var(--destructive))' }} />
      </motion.div>
      <div className="flex-1">
        <p className="text-sm leading-relaxed mb-3" style={{ color: 'hsl(var(--foreground))' }}>{msg.text}</p>
        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15 }}
          className="rounded-xl p-3.5 shadow-sm"
          style={{ border: '1px solid hsl(var(--border))', background: 'hsl(var(--card) / 0.6)', backdropFilter: 'blur(8px)' }}>
          <p className="text-sm mb-3" style={{ color: 'hsl(var(--foreground))' }}>{msg.approvalQuestion}</p>
          {msg.approvalStatus === 'pending' ? (
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={replyText}
                onChange={(e) => setReplyText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && replyText.trim()) {
                    onApproval(msg.approvalRequestId!, 'reply', replyText);
                    setReplyText('');
                  }
                }}
                placeholder="Type a response..."
                className="flex-1 bg-transparent text-sm outline-none rounded-lg px-3 py-1.5"
                style={{
                  border: '1px solid hsl(var(--input))',
                  color: 'hsl(var(--foreground))',
                }}
              />
              <button onClick={() => { onApproval(msg.approvalRequestId!, 'reply', replyText); setReplyText(''); }}
                disabled={!replyText.trim()}
                className="h-7 px-3 rounded-lg text-xs font-medium text-white transition-all shrink-0"
                style={replyText.trim() ? {
                  background: 'linear-gradient(135deg, hsl(var(--primary)), hsl(var(--accent)))',
                } : {
                  background: 'hsl(var(--muted))',
                  color: 'hsl(var(--muted-foreground))',
                }}>
                <span className="flex items-center gap-1"><MessageSquare size={11} /> Reply</span>
              </button>
              <button onClick={() => onApproval(msg.approvalRequestId!, 'refuse')}
                className="h-7 px-3 rounded-lg text-xs font-medium transition-all shrink-0"
                style={{ border: '1px solid hsl(var(--border))', background: 'hsl(var(--card))', color: 'hsl(var(--foreground))' }}>
                <span className="flex items-center gap-1"><X size={11} /> Deny</span>
              </button>
            </div>
          ) : (
            <div className="flex flex-col gap-1.5">
              <motion.span initial={{ scale: 0.9 }} animate={{ scale: 1 }}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium self-start"
                style={msg.approvalStatus === 'replied' ? {
                  background: 'hsl(var(--cloak-blue) / 0.15)',
                  color: 'hsl(var(--cloak-blue))',
                } : {
                  background: 'hsl(var(--destructive))',
                  color: 'white',
                }}>
                {msg.approvalStatus === 'replied' ? <><MessageSquare size={11} /> Replied</> : <><X size={11} /> Denied</>}
              </motion.span>
              {msg.approvalStatus === 'replied' && msg.approvalReplyText && (
                <p className="text-sm font-mono rounded-md px-2.5 py-1.5" style={{
                  background: 'hsl(var(--muted) / 0.5)',
                  color: 'hsl(var(--foreground))',
                }}>
                  {msg.approvalReplyText}
                </p>
              )}
            </div>
          )}
        </motion.div>
      </div>
    </motion.div>
  );
}
