import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Download, Eye, FileText, RefreshCw, Search, Trash2 } from "lucide-react";

import { DocumentPreviewModal } from "@/components/documents/DocumentPreviewModal";
import { DocumentStatusBadge } from "@/components/documents/DocumentStatusBadge";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { extractApiErrorMessage } from "@/services/api";
import { documentService } from "@/services/documentService";
import { subjectService } from "@/services/subjectService";
import type { StudyDocument } from "@/types/document";
import type { Subject } from "@/types/subject";
import { formatBytes, formatShortDate } from "@/utils/format";

export function DocumentsPage() {
  const [documents, setDocuments] = useState<StudyDocument[]>([]);
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const [subjectFilter, setSubjectFilter] = useState("");
  const [fileTypeFilter, setFileTypeFilter] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [previewDoc, setPreviewDoc] = useState<StudyDocument | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<StudyDocument | null>(null);
  const [deleting, setDeleting] = useState(false);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [docsRes, subsRes] = await Promise.all([
        documentService.listDocuments({
          subject_id: subjectFilter || undefined,
          file_type: fileTypeFilter || undefined,
          search: search.trim() || undefined,
          page,
          page_size: pageSize,
        }),
        subjectService.listSubjects({ page: 1, page_size: 100 }),
      ]);
      setDocuments(docsRes.items);
      setTotal(docsRes.total);
      setSubjects(subsRes.items);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load documents."));
    } finally {
      setLoading(false);
    }
  }, [fileTypeFilter, page, search, subjectFilter]);

  useEffect(() => {
    const timer = setTimeout(fetchData, 150);
    return () => clearTimeout(timer);
  }, [fetchData]);

  async function handleReprocess(doc: StudyDocument) {
    setError(null);
    try {
      await documentService.reprocessDocument(doc.id);
      await fetchData();
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to reprocess document."));
    }
  }

  async function handleReembed(doc: StudyDocument) {
    setError(null);
    try {
      await documentService.reembedDocument(doc.id);
      await fetchData();
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to re-embed document."));
    }
  }

  async function handleDelete() {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await documentService.deleteDocument(deleteTarget.id);
      setDeleteTarget(null);
      await fetchData();
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to delete document."));
    } finally {
      setDeleting(false);
    }
  }

  const subjectMap = new Map(subjects.map((s) => [s.id, s]));
  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Documents Library</h1>
          <p className="text-sm text-muted-foreground">
            Browse, search, and preview all study documents across your subjects.
          </p>
        </div>
        <Button asChild variant="outline">
          <Link to="/subjects">Upload via Subjects →</Link>
        </Button>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative w-full sm:max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            type="search"
            placeholder="Search by file name..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            className="pl-9"
          />
        </div>

        <select
          aria-label="Filter by subject"
          value={subjectFilter}
          onChange={(e) => {
            setSubjectFilter(e.target.value);
            setPage(1);
          }}
          className="h-10 rounded-lg border border-input bg-card px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
        >
          <option value="">All subjects</option>
          {subjects.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>

        <select
          aria-label="Filter by file type"
          value={fileTypeFilter}
          onChange={(e) => {
            setFileTypeFilter(e.target.value);
            setPage(1);
          }}
          className="h-10 rounded-lg border border-input bg-card px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
        >
          <option value="">All types</option>
          <option value="pdf">PDF</option>
          <option value="pptx">PPTX</option>
          <option value="ppt">PPT</option>
          <option value="docx">DOCX</option>
          <option value="txt">TXT</option>
          <option value="image">Image</option>
        </select>
      </div>

      {error && <Alert variant="error" message={error} />}

      {loading ? (
        <div className="space-y-3">
          <Skeleton className="h-16 rounded-2xl" />
          <Skeleton className="h-16 rounded-2xl" />
          <Skeleton className="h-16 rounded-2xl" />
        </div>
      ) : documents.length === 0 ? (
        <Card className="border-dashed py-12 text-center">
          <CardHeader className="items-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-primary/10 text-primary">
              <FileText className="h-6 w-6" />
            </div>
            <CardTitle className="mt-2">No documents yet</CardTitle>
            <CardDescription>
              Open a subject to drag and drop PDFs, slides, DOCX, TXT, or scanned notes.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button asChild>
              <Link to="/subjects">Go to Subjects</Link>
            </Button>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardContent className="divide-y divide-border p-0">
            {documents.map((doc) => {
              const subj = subjectMap.get(doc.subject_id);
              return (
                <div
                  key={doc.id}
                  className="flex flex-col justify-between gap-3 p-4 sm:flex-row sm:items-center"
                >
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={() => setPreviewDoc(doc)}
                        className="truncate text-left text-sm font-semibold hover:text-primary hover:underline"
                      >
                        {doc.original_name}
                      </button>
                      <DocumentStatusBadge status={doc.status} errorMessage={doc.error_message} />
                    </div>
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
                      {subj && (
                        <Link
                          to={`/subjects/${subj.id}`}
                          className="font-medium text-primary hover:underline"
                        >
                          {subj.name}
                        </Link>
                      )}
                      <span>{doc.file_type.toUpperCase()}</span>
                      <span>{formatBytes(doc.size_bytes)}</span>
                      <span>{doc.page_count} page(s)</span>
                      <span>{formatShortDate(doc.uploaded_at)}</span>
                    </div>
                    {doc.status === "Failed" && doc.error_message && (
                      <p className="text-xs text-destructive">{doc.error_message}</p>
                    )}
                  </div>

                  <div className="flex items-center gap-1">
                    <Button type="button" variant="ghost" size="sm" onClick={() => setPreviewDoc(doc)}>
                      <Eye className="h-3.5 w-3.5" />
                      Preview
                    </Button>
                    <Button type="button" variant="ghost" size="sm" onClick={() => handleReprocess(doc)}>
                      <RefreshCw className="h-3.5 w-3.5" />
                      Reprocess
                    </Button>
                    <Button type="button" variant="ghost" size="sm" onClick={() => handleReembed(doc)}>
                      Re-embed
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      aria-label={`Download ${doc.original_name}`}
                      onClick={() => documentService.downloadDocument(doc.id, doc.original_name)}
                    >
                      <Download className="h-4 w-4" />
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      aria-label={`Delete ${doc.original_name}`}
                      className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                      onClick={() => setDeleteTarget(doc)}
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </div>
              );
            })}
          </CardContent>
        </Card>
      )}

      {totalPages > 1 && (
        <div className="flex items-center justify-end gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
          >
            Previous
          </Button>
          <span className="text-xs text-muted-foreground">
            Page {page} of {totalPages}
          </span>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={page >= totalPages}
            onClick={() => setPage((p) => p + 1)}
          >
            Next
          </Button>
        </div>
      )}

      <DocumentPreviewModal document={previewDoc} onClose={() => setPreviewDoc(null)} />

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        title="Delete Document?"
        description={`Are you sure you want to permanently delete "${deleteTarget?.original_name}" and its extracted text?`}
        confirmLabel="Delete Document"
        loading={deleting}
        onConfirm={handleDelete}
      />
    </div>
  );
}
