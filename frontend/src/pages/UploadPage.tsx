import { Link } from "react-router-dom";
import { ArrowRight, LockKeyhole, ShieldCheck } from "lucide-react";
import { UploadDropzone } from "../components/documents/UploadDropzone";
import { useToast } from "../hooks/useToast";

export function UploadPage() {
  const { pushToast } = useToast();

  return (
    <div className="space-y-section">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-lg border border-border bg-surface p-4 shadow-sm">
        <div className="flex items-start gap-3">
          <LockKeyhole
            className="mt-0.5 h-4 w-4 shrink-0 text-accent"
            aria-hidden="true"
          />
          <div className="text-xs leading-relaxed text-ink-secondary">
            <span className="font-semibold text-ink-primary">
              Validated & Encrypted Storage:
            </span>{" "}
            Files are checked by extension, MIME type, magic-byte signature,
            and parser integrity, then encrypted at rest with AES-256-GCM.
            Uploaded documents are treated strictly as untrusted input.
          </div>
        </div>

        <Link
          to="/library"
          className="inline-flex items-center gap-1.5 rounded-md border border-border bg-elevated px-3 py-1.5 text-xs font-medium text-ink-primary transition-colors hover:border-border-strong"
        >
          <span>Open Library</span>
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </div>

      <UploadDropzone
        onDocumentUploaded={(doc) => {
          pushToast({
            tone: "success",
            title: "Document uploaded",
            description: `${doc.original_filename} encrypted and added to your library.`,
          });
        }}
      />

      <div className="flex items-center justify-center gap-2 text-xs text-ink-muted">
        <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
        <span>Informational research assistant only — not legal advice.</span>
      </div>
    </div>
  );
}
