import type {
  ChatConfig,
  ChatMessageItem,
  CitationItem,
  ConversationDetail,
  ConversationSummary,
  MessageFeedback,
} from "../types/chat";
import { ApiError } from "./authApi";
import { withCsrfHeaders } from "./csrf";
import { getApiUrl } from "./healthApi";

async function fetchJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = withCsrfHeaders(init.method, {
    Accept: "application/json",
    ...(init.body ? { "Content-Type": "application/json" } : {}),
    ...init.headers,
  });
  const response = await fetch(getApiUrl(path), {
    ...init,
    credentials: "include",
    headers,
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const detail =
      payload && typeof payload.detail === "string"
        ? payload.detail
        : `Request failed (${response.status})`;
    throw new ApiError(detail, response.status);
  }
  return payload as T;
}

export function getChatConfig(): Promise<ChatConfig> {
  return fetchJson<ChatConfig>("/api/chat/config", { method: "GET" });
}

export function getChatHistory(): Promise<ConversationSummary[]> {
  return fetchJson<ConversationSummary[]>("/api/chat/history", {
    method: "GET",
  });
}

export function getConversation(
  conversationId: string,
): Promise<ConversationDetail> {
  return fetchJson<ConversationDetail>(
    `/api/chat/conversations/${conversationId}`,
    { method: "GET" },
  );
}

export function renameConversation(
  conversationId: string,
  title: string,
): Promise<ConversationSummary> {
  return fetchJson<ConversationSummary>(
    `/api/chat/conversations/${conversationId}`,
    {
      method: "PATCH",
      body: JSON.stringify({ title }),
    },
  );
}

export async function deleteConversation(conversationId: string): Promise<void> {
  await fetchJson(`/api/chat/conversations/${conversationId}`, {
    method: "DELETE",
  });
}

export function setMessageFeedback(
  messageId: string,
  feedback: MessageFeedback,
): Promise<ChatMessageItem> {
  return fetchJson<ChatMessageItem>(`/api/chat/messages/${messageId}/feedback`, {
    method: "POST",
    body: JSON.stringify({ feedback }),
  });
}

export interface StreamHandlers {
  onConversation?: (payload: {
    conversation_id: string;
    title: string;
    user_message?: ChatMessageItem;
  }) => void;
  onCitations?: (payload: {
    citations: CitationItem[];
    confidence_score: number;
    insufficient_information: boolean;
    injection_flagged: boolean;
  }) => void;
  onDelta?: (delta: string) => void;
  onDone?: (message: ChatMessageItem) => void;
  onError?: (detail: string, code?: string) => void;
}

async function consumeSseResponse(
  response: Response,
  handlers: StreamHandlers,
): Promise<void> {
  if (!response.ok || !response.body) {
    const payload = await response.json().catch(() => null);
    const detail =
      payload && typeof payload.detail === "string"
        ? payload.detail
        : `Chat request failed (${response.status})`;
    throw new ApiError(detail, response.status);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  const processBlock = (rawBlock: string) => {
    const lines = rawBlock.split(/\r?\n/);
    let eventName = "message";
    const dataLines: string[] = [];

    for (const line of lines) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }

    if (dataLines.length === 0) return;
    const rawJson = dataLines.join("\n");
    const parsed = JSON.parse(rawJson) as Record<string, unknown>;

    if (eventName === "conversation") {
      handlers.onConversation?.(
        parsed as {
          conversation_id: string;
          title: string;
          user_message?: ChatMessageItem;
        },
      );
    } else if (eventName === "citations") {
      handlers.onCitations?.(
        parsed as {
          citations: CitationItem[];
          confidence_score: number;
          insufficient_information: boolean;
          injection_flagged: boolean;
        },
      );
    } else if (eventName === "delta") {
      handlers.onDelta?.(String(parsed.text ?? ""));
    } else if (eventName === "done") {
      handlers.onDone?.(parsed.message as ChatMessageItem);
    } else if (eventName === "error") {
      handlers.onError?.(
        String(parsed.detail ?? "Chat error"),
        parsed.code ? String(parsed.code) : undefined,
      );
    }
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const parts = buffer.split(/\r?\n\r?\n/);
    buffer = parts.pop() ?? "";
    for (const block of parts) {
      if (block.trim()) {
        processBlock(block);
      }
    }
  }

  if (buffer.trim()) {
    processBlock(buffer);
  }
}

export async function streamChatMessage(
  params: {
    message: string;
    conversation_id?: string | null;
    document_ids?: string[] | null;
  },
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(getApiUrl("/api/chat"), {
    method: "POST",
    credentials: "include",
    headers: withCsrfHeaders("POST", {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    }),
    body: JSON.stringify(params),
    signal,
  });
  await consumeSseResponse(response, handlers);
}

export async function streamRegenerateMessage(
  params: {
    conversationId: string;
    messageId: string;
    documentIds?: string[] | null;
  },
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const query = new URLSearchParams();
  if (params.documentIds) {
    for (const id of params.documentIds) {
      query.append("document_ids", id);
    }
  }
  const qs = query.toString();
  const response = await fetch(
    getApiUrl(
      `/api/chat/conversations/${params.conversationId}/messages/${params.messageId}/regenerate${
        qs ? `?${qs}` : ""
      }`,
    ),
    {
      method: "POST",
      credentials: "include",
      headers: withCsrfHeaders("POST", { Accept: "text/event-stream" }),
      signal,
    },
  );
  await consumeSseResponse(response, handlers);
}
