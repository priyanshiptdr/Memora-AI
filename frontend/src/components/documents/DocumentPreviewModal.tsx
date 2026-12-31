import { useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { Download, FileText, Image as ImageIcon, X } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { extractApiErrorMessage } from "@/services/api";
import { documentService } from "@/services/documentService";
import type { DocumentPagesResponse, StudyDocument } from "@/types/document";

interface DocumentPreviewModalProps {
  document: StudyDocument | null;
  initialPage?: number | null;
  onClose: () => void;
}

export function DocumentPreviewModal({
  document,
  initialPage = null,
  onClose,
}: DocumentPreviewModalProps) {
  const isInlineVisual =
    document?.file_type === "pdf" || document?.file_type === "image";

  const [tab, setTab] = useState<"visual" | "text">("visual");
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [pagesData, setPagesData] = useState<DocumentPagesResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!document) {
      setBlobUrl(null);
      setPagesData(null);
      setError(null);
      return;
    }

    setTab(isInlineVisual ? "visual" : "text");
    let active = true;
    let createdObjectUrl: string | null = null;

    async function loadPreview() {
      if (!document) return;
      setLoading(true);
      setError(null);

      try {
        const [pagesRes, mediaUrl] = await Promise.all([
          documentService.getDocumentPages(document.id),
          isInlineVisual
            ? documentService.fetchPreviewBlobUrl(document.id)
            : Promise.resolve(null),
        ]);

        if (!active) {
          if (mediaUrl) URL.revokeObjectURL(mediaUrl);
          return;
        }
        createdObjectUrl = mediaUrl;
        setPagesData(pagesRes);
        setBlobUrl(mediaUrl);
      } catch (err) {
        if (active) {
          setError(extractApiErrorMessage(err, "Unable to load document preview."));
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    loadPreview();
    return () => {
      active = false;
      if (createdObjectUrl) {
        URL.revokeObjectURL(createdObjectUrl);
      }
    };
  }, [document, isInlineVisual]);

  useEffect(() => {
    if (!loading && tab === "text" && initialPage) {
      const el = window.document.getElementById(`preview-page-${initialPage}`);
      el?.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [loading, tab, initialPage, pagesData]);

  const pdfViewerSrc =
    blobUrl && document?.file_type === "pdf" && initialPage
      ? `${blobUrl}#page=${initialPage}`
      : blobUrl || "";

  return (
    <Dialog.Root open={Boolean(document)} onOpenChange={(open) => !open && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 flex h-[86vh] w-[95vw] max-w-4xl -translate-x-1/2 -translate-y-1/2 flex-col rounded-2xl border border-border bg-card text-card-foreground shadow-2xl focus:outline-none">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-5 py-4">
            <div className="min-w-0">
              <Dialog.Title className="truncate text-base font-semibold">
                {document?.original_name}
              </Dialog.Title>
              <Dialog.Description className="text-xs text-muted-foreground">
                {document?.file_type.toUpperCase()} · {document?.page_count || 0} page(s)
                {initialPage ? ` · Cited page ${initialPage}` : ""} · Status: {document?.status}
              </Dialog.Description>
            </div>

            <div className="flex items-center gap-2">
              {isInlineVisual && (
                <div className="flex rounded-lg border border-border bg-muted/50 p-0.5 text-xs">
                  <button
                    type="button"
                    onClick={() => setTab("visual")}
                    className={`flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition-colors ${
                      tab === "visual"
                        ? "bg-card text-foreground shadow-sm"
                        : "text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    {document?.file_type === "image" ? (
                      <ImageIcon className="h-3.5 w-3.5" />
                    ) : (
                      <FileText className="h-3.5 w-3.5" />
                    )}
                    Inline Preview
                  </button>
                  <button
                    type="button"
                    onClick={() => setTab("text")}
                    className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                      tab === "text"
                        ? "bg-card text-foreground shadow-sm"
                        : "text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    Extracted Text
                  </button>
                </div>
              )}

              {document && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() =>
                    documentService.downloadDocument(document.id, document.original_name)
                  }
                >
                  <Download className="h-3.5 w-3.5" />
                  Download
                </Button>
              )}

              <Dialog.Close asChild>
                <Button type="button" variant="ghost" size="icon" aria-label="Close preview">
                  <X className="h-4 w-4" />
                </Button>
              </Dialog.Close>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-5">
            {loading && (
              <div className="space-y-3">
                <Skeleton className="h-6 w-1/3" />
                <Skeleton className="h-[55vh] w-full rounded-xl" />
              </div>
            )}

            {!loading && error && <Alert variant="error" message={error} />}

            {!loading && !error && tab === "visual" && isInlineVisual && blobUrl && (
              <div className="flex h-full min-h-[55vh] items-center justify-center rounded-xl border border-border bg-muted/20 p-2">
                {document?.file_type === "pdf" ? (
                  <iframe
                    src={pdfViewerSrc}
                    title={document.original_name}
                    className="h-[68vh] w-full rounded-lg bg-white"
                  />
                ) : (
                  <img
                    src={blobUrl}
                    alt={document?.original_name}
                    className="max-h-[68vh] max-w-full rounded-lg object-contain"
                  />
                )}
              </div>
            )}

            {!loading && !error && (tab === "text" || !isInlineVisual) && (
              <div className="space-y-4">
                {!pagesData || pagesData.pages.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-border bg-muted/30 p-8 text-center text-sm text-muted-foreground">
                    {document?.status === "Failed"
                      ? document.error_message || "Text extraction failed for this file."
                      : "No extracted text is available yet. If the document is still processing, wait a moment and refresh."}
                  </div>
                ) : (
                  pagesData.pages.map((page) => {
                    const isCited = initialPage === page.page_number;
                    return (
                      <div
                        key={page.page_number}
                        id={`preview-page-${page.page_number}`}
                        className={`rounded-xl border p-4 ${
                          isCited
                            ? "border-primary bg-primary/5 ring-2 ring-primary/30"
                            : "border-border bg-background/60"
                        }`}
                      >
                        <div className="mb-2 flex items-center justify-between">
                          <span className="rounded-md bg-primary/10 px-2.5 py-0.5 text-xs font-semibold text-primary">
                            {document?.file_type === "pptx" || document?.file_type === "ppt"
                              ? `Slide ${page.page_number}`
                              : `Page ${page.page_number}`}
                          </span>
                          {isCited && (
                            <span className="text-[11px] font-medium text-primary">
                              Cited source page
                            </span>
                          )}
                        </div>
                        <pre className="whitespace-pre-wrap break-words font-sans text-sm leading-relaxed text-foreground">
                          {page.text_content || "(No readable text detected on this page)"}
                        </pre>
                      </div>
                    );
                  })
                )}
              </div>
            )}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
