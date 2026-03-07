export type MessageType = 'user' | 'agent' | 'approval';
export type ApprovalStatus = 'pending' | 'granted' | 'denied';
export type LogEventType = 'redaction' | 'negotiation' | 'decision' | 'execution';

export interface ChatMessage {
  id: string;
  type: MessageType;
  text: string;
  approvalQuestion?: string;
  approvalStatus?: ApprovalStatus;
  approvalRequestId?: string;
  timestamp: Date;
}

export interface DebugLog {
  id: string;
  eventType: LogEventType;
  title: string;
  timestamp: Date;
  payload: Record<string, unknown>;
}
