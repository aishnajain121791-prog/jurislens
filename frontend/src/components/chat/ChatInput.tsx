import { useState, type FormEvent, type KeyboardEvent } from "react";
import { Send } from "lucide-react";

export interface ChatInputProps {
  disabled?: boolean;
  selectedDocCount: number;
  onSend: (message: string) => void;
}

export function ChatInput({
  disabled = false,
  selectedDocCount,
  onSend,
}: ChatInputProps) {
  const [value, setValue] = useState("");

  function submit() {
    const trimmed = value.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed);
    setValue("");
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    submit();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="rounded-xl border border-border-strong bg-surface p-3 shadow-sm"
    >
      <textarea
        rows={2}
        value={value}
        disabled={disabled}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={handleKeyDown}
        placeholder="Ask a question grounded in your uploaded legal documents..."
        aria-label="Legal research question"
        className="w-full resize-none bg-transparent text-sm text-ink-primary placeholder:text-ink-muted focus:outline-none disabled:opacity-60"
      />
      <div className="mt-2 flex items-center justify-between border-t border-border pt-2">
        <span className="text-[11px] text-ink-muted">
          {selectedDocCount > 0
            ? `Searching ${selectedDocCount} selected document${selectedDocCount === 1 ? "" : "s"}`
            : "Searching all indexed documents in your library"}
        </span>

        <button
          type="submit"
          disabled={disabled || !value.trim()}
          className="inline-flex items-center gap-1.5 rounded-md bg-accent px-3.5 py-1.5 text-xs font-medium text-accent-foreground shadow-sm transition-colors hover:bg-accent-hover disabled:opacity-50"
        >
          <Send className="h-3.5 w-3.5" aria-hidden="true" />
          <span>{disabled ? "Generating..." : "Ask"}</span>
        </button>
      </div>
    </form>
  );
}
