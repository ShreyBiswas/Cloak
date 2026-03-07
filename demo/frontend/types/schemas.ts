export interface PIIEntry {
  true_value: string;
  context: {
    object: string;
  };
}

export interface AliasMap {
  alias_to_value: Record<string, string>;
  value_to_alias: Record<string, string>;
}

export interface RedactedRequest {
  redacted_text: string;
  system_instructions: string;
  alias_names: string[];
}

export interface LLMResponse {
  type: "action" | "text_response" | "info_request";
  content: string;
  aliases_used: string[];
  request_id: string;
}

export interface NegotiationDecision {
  request_id: string;
  llm_question: string;
  decision: "accept" | "refuse" | "defer_to_user";
  revealed_info?: Record<string, string>;
}

export interface ExecutionPayload {
  response_text: string;
  action_script?: string;
  alias_map: AliasMap;
  request_id: string;
}
