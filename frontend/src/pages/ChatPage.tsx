import { useCallback, useEffect, useRef, useState } from "react";
import { KeyRound, MessageSquareText } from "lucide-react";
import { ChatInput } from "../components/chat/ChatInput";
import { ChatMessage } from "../components/chat/ChatMessage";
import { ConversationSidebar } from "../components/chat/ConversationSidebar";
import { PDFViewer } from "../components/chat/PDFViewer";
import { EmptyState, ErrorState, LoadingSkeleton } from "../components/ui";
import { useToast } from "../hooks/useToast";
import {
  deleteConversation,
  getChatConfig,
  getChatHistory,
  getConversation,
  renameConversation,
  setMessageFeedback,
  streamChatMessage,
  streamRegenerateMessage,
} from "../services/chatApi";
import { listDocuments } from "../services/documentsApi";
import type {
  ChatConfig,
  ChatMessageItem,
  CitationItem,
  ConversationSummary,
  MessageFeedback,
} from "../types/chat";
import type { DocumentItem } from "../types/documents";

export function ChatPage() {
  const { pushToast } = useToast();
  const streamAbortRef = useRef<AbortController | null>(null);

  const [config, setConfig] = useState<ChatConfig | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<
    string | null
  >(null);
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);

  const [loadingInitial, setLoadingInitial] = useState(true);
  const [loadingThread, setLoadingThread] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [streamingDraft, setStreamingDraft] = useState<ChatMessageItem | null>(
    null,
  );
  const [error, setError] = useState<string | null>(null);
  const [activeCitation, setActiveCitation] = useState<CitationItem | null>(
    null,
  );

  const loadInitialData = useCallback(async () => {
    setLoadingInitial(true);
    setError(null);
    try {
      const [cfg, history, docsRes] = await Promise.all([
        getChatConfig(),
        getChatHistory(),
        listDocuments({ status: "completed", page_size: 100 }),
      ]);
      setConfig(cfg);
      setConversations(history);
      setDocuments(docsRes.items);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to initialize chat.",
      );
    } finally {
      setLoadingInitial(false);
    }
  }, []);

  useEffect(() => {
    void loadInitialData();
    return () => {
      streamAbortRef.current?.abort();
    };
  }, [loadInitialData]);

  async function refreshHistory() {
    const history = await getChatHistory();
    setConversations(history);
  }

  async function handleSelectConversation(id: string) {
    setLoadingThread(true);
    setError(null);
    try {
      const detail = await getConversation(id);
      setActiveConversationId(detail.id);
      setMessages(detail.messages);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load conversation.",
      );
    } finally {
      setLoadingThread(false);
    }
  }

  function handleNewConversation() {
    streamAbortRef.current?.abort();
    setActiveConversationId(null);
    setMessages([]);
    setStreamingDraft(null);
    setError(null);
  }

  async function handleRenameConversation(id: string, title: string) {
    const updated = await renameConversation(id, title);
    setConversations((prev) =>
      prev.map((c) => (c.id === id ? updated : c)),
    );
    pushToast({ tone: "success", title: "Conversation renamed" });
  }

  async function handleDeleteConversation(id: string) {
    await deleteConversation(id);
    setConversations((prev) => prev.filter((c) => c.id !== id));
    if (activeConversationId === id) {
      handleNewConversation();
    }
    pushToast({ tone: "info", title: "Conversation deleted" });
  }

  function handleToggleDocumentId(docId: string) {
    setSelectedDocIds((prev) =>
      prev.includes(docId)
        ? prev.filter((id) => id !== docId)
        : [...prev, docId],
    );
  }

  async function handleSend(text: string) {
    setError(null);
    setStreaming(true);

    const controller = new AbortController();
    streamAbortRef.current = controller;

    const draftId = `draft-${Date.now()}`;
    setStreamingDraft({
      id: draftId,
      conversation_id: activeConversationId ?? "",
      role: "assistant",
      content: "",
      structured_json: null,
      citations_json: [],
      feedback: null,
      model_name: null,
      created_at: new Date().toISOString(),
    });

    try {
      await streamChatMessage(
        {
          message: text,
          conversation_id: activeConversationId,
          document_ids: selectedDocIds.length > 0 ? selectedDocIds : null,
        },
        {
          onConversation: (payload) => {
            setActiveConversationId(payload.conversation_id);
            if (payload.user_message) {
              setMessages((prev) => [...prev, payload.user_message!]);
            }
          },
          onCitations: (payload) => {
            setStreamingDraft((prev) =>
              prev ? { ...prev, citations_json: payload.citations } : prev,
            );
          },
          onDelta: (delta) => {
            setStreamingDraft((prev) =>
              prev ? { ...prev, content: prev.content + delta } : prev,
            );
          },
          onDone: (finalMessage) => {
            setStreamingDraft(null);
            setMessages((prev) => [...prev, finalMessage]);
            void refreshHistory();
          },
          onError: (detail) => {
            setStreamingDraft(null);
            setError(detail);
          },
        },
        controller.signal,
      );
    } catch (err) {
      if (!controller.signal.aborted) {
        setStreamingDraft(null);
        setError(
          err instanceof Error ? err.message : "Failed to stream answer.",
        );
      }
    } finally {
      setStreaming(false);
    }
  }

  async function handleRegenerate(messageId: string) {
    if (!activeConversationId) return;
    setError(null);
    setStreaming(true);

    const controller = new AbortController();
    streamAbortRef.current = controller;

    setStreamingDraft({
      id: `regen-${Date.now()}`,
      conversation_id: activeConversationId,
      role: "assistant",
      content: "",
      structured_json: null,
      citations_json: [],
      feedback: null,
      model_name: null,
      created_at: new Date().toISOString(),
    });

    try {
      await streamRegenerateMessage(
        {
          conversationId: activeConversationId,
          messageId,
          documentIds: selectedDocIds.length > 0 ? selectedDocIds : null,
        },
        {
          onCitations: (payload) => {
            setStreamingDraft((prev) =>
              prev ? { ...prev, citations_json: payload.citations } : prev,
            );
          },
          onDelta: (delta) => {
            setStreamingDraft((prev) =>
              prev ? { ...prev, content: prev.content + delta } : prev,
            );
          },
          onDone: (finalMessage) => {
            setStreamingDraft(null);
            setMessages((prev) => [...prev, finalMessage]);
            void refreshHistory();
          },
          onError: (detail) => {
            setStreamingDraft(null);
            setError(detail);
          },
        },
        controller.signal,
      );
    } catch (err) {
      if (!controller.signal.aborted) {
        setStreamingDraft(null);
        setError(
          err instanceof Error ? err.message : "Regeneration failed.",
        );
      }
    } finally {
      setStreaming(false);
    }
  }

  async function handleFeedback(messageId: string, feedback: MessageFeedback) {
    try {
      const updated = await setMessageFeedback(messageId, feedback);
      setMessages((prev) =>
        prev.map((m) => (m.id === messageId ? updated : m)),
      );
    } catch (err) {
      pushToast({
        tone: "error",
        title: "Feedback error",
        description: err instanceof Error ? err.message : "Could not save.",
      });
    }
  }

  if (loadingInitial) {
    return (
      <div className="space-y-4">
        <LoadingSkeleton lines={4} showHeader />
        <LoadingSkeleton lines={3} />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-5 lg:flex-row">
      <ConversationSidebar
        conversations={conversations}
        activeConversationId={activeConversationId}
        onSelectConversation={(id) => void handleSelectConversation(id)}
        onNewConversation={handleNewConversation}
        onRenameConversation={handleRenameConversation}
        onDeleteConversation={handleDeleteConversation}
        documents={documents}
        selectedDocumentIds={selectedDocIds}
        onToggleDocumentId={handleToggleDocumentId}
      />

      <div className="flex min-w-0 flex-1 flex-col gap-4">
        {config && !config.llm_configured ? (
          <div
            role="status"
            className="flex items-start gap-3 rounded-lg border border-risk-medium-border bg-risk-medium-bg/50 p-4 shadow-sm"
          >
            <KeyRound
              className="mt-0.5 h-4 w-4 shrink-0 text-risk-medium"
              aria-hidden="true"
            />
            <div className="text-xs leading-relaxed text-ink-primary">
              <p className="font-semibold">LLM API Key Setup Required</p>
              <p className="mt-0.5 text-ink-secondary">
                No API key is configured for provider{" "}
                <span className="font-mono font-medium">{config.provider}</span>{" "}
                (<span className="font-mono">{config.model}</span>). Add{" "}
                <span className="font-mono">GEMINI_API_KEY</span> or{" "}
                <span className="font-mono">OPENAI_API_KEY</span> to your{" "}
                <span className="font-mono">.env</span> file and restart the
                backend server to generate grounded answers.
              </p>
            </div>
          </div>
        ) : null}

        {error ? (
          <ErrorState
            title="Chat request issue"
            message={error}
            onRetry={() => setError(null)}
            retryLabel="Dismiss"
          />
        ) : null}

        <div className="flex-1 space-y-4">
          {loadingThread ? (
            <LoadingSkeleton lines={5} showHeader />
          ) : messages.length === 0 && !streamingDraft ? (
            <EmptyState
              icon={<MessageSquareText className="h-6 w-6" aria-hidden="true" />}
              title="Grounded Legal Document Q&A"
              description="Ask questions about your indexed contracts. Answers are generated solely from retrieved chunks with server-verified citations and clickable page previews."
            />
          ) : (
            <>
              {messages.map((msg) => (
                <ChatMessage
                  key={msg.id}
                  message={msg}
                  onSelectCitation={setActiveCitation}
                  onRegenerate={(id) => void handleRegenerate(id)}
                  onFeedback={(id, fb) => void handleFeedback(id, fb)}
                />
              ))}
              {streamingDraft ? (
                <ChatMessage
                  message={streamingDraft}
                  isStreaming
                  onSelectCitation={setActiveCitation}
                />
              ) : null}
            </>
          )}
        </div>

        <ChatInput
          disabled={streaming}
          selectedDocCount={selectedDocIds.length}
          onSend={(text) => void handleSend(text)}
        />
      </div>

      <PDFViewer
        citation={activeCitation}
        onClose={() => setActiveCitation(null)}
      />
    </div>
  );
}
