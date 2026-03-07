export type MessageType = 'user' | 'agent' | 'approval';
export type ApprovalStatus = 'pending' | 'replied' | 'refused';
export type LogEventType = 'redaction' | 'negotiation' | 'decision' | 'execution' | 'tool_result';

export interface ChatMessage {
  id: string;
  type: MessageType;
  text: string;
  aliasedText?: string;
  approvalQuestion?: string;
  approvalStatus?: ApprovalStatus;
  approvalReplyText?: string;
  approvalRequestId?: string;
  exchangeId?: string;
  timestamp: Date;
}

export interface DebugLog {
  id: string;
  eventType: LogEventType;
  title: string;
  timestamp: Date;
  payload: Record<string, unknown>;
}

export interface PIIDetected {
  trueValue: string;
  alias: string;
  context: Record<string, string>;
}

export interface PipelineData {
  redaction: {
    originalText: string;
    redactedText: string;
    aliasToValue: Record<string, string>;
    aliasNames: string[];
    piiDetected: PIIDetected[];
  } | null;
  negotiationRounds: {
    round: number;
    question: string;
    reasoning: string;
    decision: string;
    gatekeeperReasoning?: string;
    newAliases: string[];
    toolResult: string;
  }[];
  execution: {
    status: string;
    actionScript?: string;
    unredactedScript?: string;
    safetyReport?: {
      language: string;
      is_safe: boolean;
      risk_level: string;
      issues: { severity: string; description: string }[];
      summary: string;
      recommendation: string;
    };
    output?: string;
    responseText?: string;
    error?: string;
  } | null;
}
