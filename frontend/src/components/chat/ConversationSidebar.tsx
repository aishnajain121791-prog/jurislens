import { useState } from "react";
import {
  Check,
  FileText,
  MessageSquarePlus,
  Pencil,
  Trash2,
  X,
} from "lucide-react";
import type { ConversationSummary } from "../../types/chat";
import type { DocumentItem } from "../../types/documents";

export interface ConversationSidebarProps {
  conversations: ConversationSummary[];
  activeConversationId: string | null;
  onSelectConversation: (id: string) => void;
  onNewConversation: () => void;
  onRenameConversation: (id: string, title: string) => Promise<void>;
  onDeleteConversation: (id: string) => Promise<void>;
  documents: DocumentItem[];
  selectedDocumentIds: string[];
  onToggleDocumentId: (id: string) => void;
}

export function ConversationSidebar({
  conversations,
  activeConversationId,
  onSelectConversation,
  onNewConversation,
  onRenameConversation,
  onDeleteConversation,
  documents,
  selectedDocumentIds,
  onToggleDocumentId,
}: ConversationSidebarProps) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");

  async function saveRename(id: string) {
    if (!editTitle.trim()) return;
    await onRenameConversation(id, editTitle.trim());
    setEditingId(null);
  }

  return (
    <aside className="flex w-full flex-col gap-4 rounded-xl border border-border bg-surface p-4 shadow-sm lg:w-72 lg:shrink-0">
      <button
        type="button"
        onClick={onNewConversation}
        className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-accent px-3 py-2 text-xs font-medium text-accent-foreground shadow-sm transition-colors hover:bg-accent-hover"
      >
        <MessageSquarePlus className="h-4 w-4" aria-hidden="true" />
        New conversation
      </button>

      {/* Document scope filter */}
      <div>
        <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
          Document Scope ({selectedDocumentIds.length || "All"})
        </p>
        {documents.length === 0 ? (
          <p className="text-xs text-ink-muted">
            No indexed documents available yet.
          </p>
        ) : (
          <ul className="max-h-40 space-y-1 overflow-y-auto pr-1">
            {documents.map((doc) => {
              const checked = selectedDocumentIds.includes(doc.id);
              return (
                <li key={doc.id}>
                  <label className="flex cursor-pointer items-center gap-2 rounded-sm px-2 py-1 text-xs text-ink-secondary hover:bg-elevated hover:text-ink-primary">
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => onToggleDocumentId(doc.id)}
                      className="rounded-xs border-border-strong text-accent focus:ring-0"
                    />
                    <FileText
                      className="h-3.5 w-3.5 shrink-0 text-ink-muted"
                      aria-hidden="true"
                    />
                    <span className="truncate">{doc.original_filename}</span>
                  </label>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Conversation History */}
      <div className="flex-1 overflow-hidden border-t border-border pt-3">
        <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
          History ({conversations.length})
        </p>
        {conversations.length === 0 ? (
          <p className="text-xs text-ink-muted">No conversations yet.</p>
        ) : (
          <ul className="max-h-[340px] space-y-1 overflow-y-auto pr-1">
            {conversations.map((conv) => {
              const isActive = conv.id === activeConversationId;
              const isEditing = editingId === conv.id;
              return (
                <li
                  key={conv.id}
                  className={`group flex items-center justify-between gap-1 rounded-md px-2.5 py-2 text-xs transition-colors ${
                    isActive
                      ? "bg-accent-subtle text-accent"
                      : "text-ink-secondary hover:bg-elevated hover:text-ink-primary"
                  }`}
                >
                  {isEditing ? (
                    <div className="flex w-full items-center gap-1">
                      <input
                        type="text"
                        value={editTitle}
                        onChange={(e) => setEditTitle(e.target.value)}
                        aria-label="Rename conversation title"
                        className="min-w-0 flex-1 rounded-sm border border-border-strong bg-surface px-2 py-0.5 text-xs text-ink-primary focus:outline-none"
                      />
                      <button
                        type="button"
                        onClick={() => void saveRename(conv.id)}
                        aria-label="Save conversation title"
                        className="rounded-sm p-1 text-risk-low hover:bg-surface"
                      >
                        <Check className="h-3 w-3" aria-hidden="true" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        aria-label="Cancel rename conversation"
                        className="rounded-sm p-1 text-ink-muted hover:bg-surface"
                      >
                        <X className="h-3 w-3" aria-hidden="true" />
                      </button>
                    </div>
                  ) : (
                    <>
                      <button
                        type="button"
                        onClick={() => onSelectConversation(conv.id)}
                        className="min-w-0 flex-1 truncate text-left font-medium"
                      >
                        {conv.title}
                      </button>
                      <div className="flex shrink-0 items-center gap-0.5 opacity-80 group-hover:opacity-100">
                        <button
                          type="button"
                          onClick={() => {
                            setEditingId(conv.id);
                            setEditTitle(conv.title);
                          }}
                          aria-label={`Rename ${conv.title}`}
                          className="rounded-sm p-1 hover:bg-surface"
                        >
                          <Pencil className="h-3 w-3" aria-hidden="true" />
                        </button>
                        <button
                          type="button"
                          onClick={() => void onDeleteConversation(conv.id)}
                          aria-label={`Delete ${conv.title}`}
                          className="rounded-sm p-1 hover:bg-surface hover:text-risk-high"
                        >
                          <Trash2 className="h-3 w-3" aria-hidden="true" />
                        </button>
                      </div>
                    </>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </aside>
  );
}
