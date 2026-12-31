import { ChangeEvent, DragEvent, FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import * as Dialog from "@radix-ui/react-dialog";
import {
  ArrowLeft,
  Download,
  Edit3,
  Eye,
  FileText,
  FolderTree,
  Loader2,
  Plus,
  RefreshCw,
  Replace,
  Search,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";

import { DocumentPreviewModal } from "@/components/documents/DocumentPreviewModal";
import { DocumentStatusBadge } from "@/components/documents/DocumentStatusBadge";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { extractApiErrorMessage } from "@/services/api";
import { documentService } from "@/services/documentService";
import { subjectService } from "@/services/subjectService";
import type { StudyDocument, UploadFileError } from "@/types/document";
import type { Subject, Unit } from "@/types/subject";
import { formatBytes, formatShortDate } from "@/utils/format";

const ACCEPTED_EXTENSIONS = ".pdf,.pptx,.ppt,.docx,.txt,.png,.jpg,.jpeg,.webp";

export function SubjectDetailsPage() {
  const { subjectId = "" } = useParams();

  const [subject, setSubject] = useState<Subject | null>(null);
  const [units, setUnits] = useState<Unit[]>([]);
  const [documents, setDocuments] = useState<StudyDocument[]>([]);
  const [docTotal, setDocTotal] = useState(0);

  const [selectedUnitFilter, setSelectedUnitFilter] = useState<string>("all");
  const [fileTypeFilter, setFileTypeFilter] = useState<string>("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const pageSize = 15;

  const [loadingInitial, setLoadingInitial] = useState(true);
  const [loadingDocs, setLoadingDocs] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Unit form modal
  const [unitModalOpen, setUnitModalOpen] = useState(false);
  const [editingUnit, setEditingUnit] = useState<Unit | null>(null);
  const [unitName, setUnitName] = useState("");
  const [unitDesc, setUnitDesc] = useState("");
  const [unitError, setUnitError] = useState<string | null>(null);
  const [savingUnit, setSavingUnit] = useState(false);
  const [deleteUnitTarget, setDeleteUnitTarget] = useState<Unit | null>(null);
  const [deletingUnit, setDeletingUnit] = useState(false);

  // Upload state
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const replaceInputRef = useRef<HTMLInputElement | null>(null);
  const [replaceTargetDoc, setReplaceTargetDoc] = useState<StudyDocument | null>(null);

  const [uploadUnitId, setUploadUnitId] = useState<string>("");
  const [isDragging, setIsDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadMessage, setUploadMessage] = useState<string | null>(null);
  const [uploadErrors, setUploadErrors] = useState<UploadFileError[]>([]);

  // Preview & Delete document state
  const [previewDoc, setPreviewDoc] = useState<StudyDocument | null>(null);
  const [deleteDocTarget, setDeleteDocTarget] = useState<StudyDocument | null>(null);
  const [deletingDoc, setDeletingDoc] = useState(false);

  const loadSubjectAndUnits = useCallback(async () => {
    if (!subjectId) return;
    try {
      const [subRes, unitRes] = await Promise.all([
        subjectService.getSubject(subjectId),
        subjectService.listUnits(subjectId, { page: 1, page_size: 100 }),
      ]);
      setSubject(subRes);
      setUnits(unitRes.items);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load subject details."));
    }
  }, [subjectId]);

  const loadDocuments = useCallback(
    async (silent = false) => {
      if (!subjectId) return;
      if (!silent) setLoadingDocs(true);
      try {
        const res = await documentService.listDocuments({
          subject_id: subjectId,
          unit_id: selectedUnitFilter === "all" ? undefined : selectedUnitFilter,
          file_type: fileTypeFilter || undefined,
          search: search.trim() || undefined,
          page,
          page_size: pageSize,
        });
        setDocuments(res.items);
        setDocTotal(res.total);
      } catch (err) {
        if (!silent) setError(extractApiErrorMessage(err, "Failed to load documents."));
      } finally {
        if (!silent) setLoadingDocs(false);
      }
    },
    [fileTypeFilter, page, search, selectedUnitFilter, subjectId]
  );

  useEffect(() => {
    let active = true;
    async function init() {
      setLoadingInitial(true);
      await loadSubjectAndUnits();
      await loadDocuments();
      if (active) setLoadingInitial(false);
    }
    init();
    return () => {
      active = false;
    };
  }, [loadSubjectAndUnits, loadDocuments]);

  // Poll every 3 seconds while any document is Uploaded or Processing
  useEffect(() => {
    const hasPending = documents.some(
      (doc) => doc.status === "Uploaded" || doc.status === "Processing"
    );
    if (!hasPending) return;

    const interval = setInterval(() => {
      loadDocuments(true);
      loadSubjectAndUnits();
    }, 3000);
    return () => clearInterval(interval);
  }, [documents, loadDocuments, loadSubjectAndUnits]);

  async function handleFilesUpload(fileList: FileList | File[]) {
    const files = Array.from(fileList);
    if (files.length === 0 || !subjectId) return;

    setUploading(true);
    setUploadProgress(0);
    setUploadMessage(null);
    setUploadErrors([]);
    setError(null);

    const targetUnitId =
      uploadUnitId ||
      (selectedUnitFilter !== "all" && selectedUnitFilter !== "unassigned"
        ? selectedUnitFilter
        : "");

    try {
      const result = await documentService.uploadDocuments(
        subjectId,
        files,
        targetUnitId || null,
        setUploadProgress
      );
      if (result.uploaded.length > 0) {
        setUploadMessage(
          `Uploaded ${result.uploaded.length} file(s). Background extraction queued.`
        );
      }
      if (result.errors.length > 0) {
        setUploadErrors(result.errors);
      }
      await Promise.all([loadDocuments(), loadSubjectAndUnits()]);
    } catch (err) {
      setUploadErrors([
        {
          filename: files.length === 1 ? files[0].name : "Upload",
          code: "UPLOAD_ERROR",
          message: extractApiErrorMessage(err, "Upload failed."),
        },
      ]);
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setIsDragging(false);
    if (event.dataTransfer.files?.length) {
      handleFilesUpload(event.dataTransfer.files);
    }
  }

  async function handleReplaceFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file || !replaceTargetDoc) return;

    setError(null);
    try {
      await documentService.replaceDocument(replaceTargetDoc.id, file);
      setUploadMessage(`Replaced "${replaceTargetDoc.original_name}" and re-queued extraction.`);
      await Promise.all([loadDocuments(), loadSubjectAndUnits()]);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to replace document."));
    } finally {
      setReplaceTargetDoc(null);
      if (replaceInputRef.current) replaceInputRef.current.value = "";
    }
  }

  async function handleReprocess(doc: StudyDocument) {
    setError(null);
    try {
      await documentService.reprocessDocument(doc.id);
      await loadDocuments();
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to reprocess document."));
    }
  }

  async function handleReembed(doc: StudyDocument) {
    setError(null);
    try {
      await documentService.reembedDocument(doc.id);
      await loadDocuments();
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to re-embed document."));
    }
  }

  async function handleDeleteDocument() {
    if (!deleteDocTarget) return;
    setDeletingDoc(true);
    try {
      await documentService.deleteDocument(deleteDocTarget.id);
      setDeleteDocTarget(null);
      await Promise.all([loadDocuments(), loadSubjectAndUnits()]);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to delete document."));
    } finally {
      setDeletingDoc(false);
    }
  }

  async function handleSaveUnit(event: FormEvent) {
    event.preventDefault();
    setUnitError(null);
    if (!unitName.trim()) {
      setUnitError("Unit name is required.");
      return;
    }

    setSavingUnit(true);
    try {
      if (editingUnit) {
        await subjectService.updateUnit(subjectId, editingUnit.id, {
          name: unitName.trim(),
          description: unitDesc.trim() || null,
        });
      } else {
        await subjectService.createUnit(subjectId, {
          name: unitName.trim(),
          description: unitDesc.trim() || null,
          order_index: units.length,
        });
      }
      setUnitModalOpen(false);
      await loadSubjectAndUnits();
    } catch (err) {
      setUnitError(extractApiErrorMessage(err, "Could not save unit."));
    } finally {
      setSavingUnit(false);
    }
  }

  async function handleDeleteUnit() {
    if (!deleteUnitTarget) return;
    setDeletingUnit(true);
    try {
      await subjectService.deleteUnit(subjectId, deleteUnitTarget.id);
      if (selectedUnitFilter === deleteUnitTarget.id) {
        setSelectedUnitFilter("all");
      }
      setDeleteUnitTarget(null);
      await Promise.all([loadSubjectAndUnits(), loadDocuments()]);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to delete unit."));
    } finally {
      setDeletingUnit(false);
    }
  }

  if (loadingInitial) {
    return (
      <div className="mx-auto max-w-6xl space-y-6">
        <Skeleton className="h-24 w-full rounded-2xl" />
        <div className="grid gap-6 lg:grid-cols-12">
          <Skeleton className="h-80 rounded-2xl lg:col-span-4" />
          <Skeleton className="h-80 rounded-2xl lg:col-span-8" />
        </div>
      </div>
    );
  }

  if (!subject) {
    return (
      <div className="mx-auto max-w-2xl space-y-4 py-10">
        <Alert variant="error" message={error || "Subject not found."} />
        <Button asChild variant="outline">
          <Link to="/subjects">
            <ArrowLeft className="h-4 w-4" />
            Back to Subjects
          </Link>
        </Button>
      </div>
    );
  }

  const totalPages = Math.max(1, Math.ceil(docTotal / pageSize));
  const unitNameMap = new Map(units.map((u) => [u.id, u.name]));

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="space-y-1">
          <Link
            to="/subjects"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-primary"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            All Subjects
          </Link>
          <div className="flex flex-wrap items-center gap-2.5">
            <span
              className="h-4 w-4 rounded-full"
              style={{ backgroundColor: subject.color }}
            />
            <h1 className="text-2xl font-bold tracking-tight">{subject.name}</h1>
            {subject.code && (
              <span className="rounded-md bg-muted px-2.5 py-0.5 text-xs font-semibold text-muted-foreground">
                {subject.code}
              </span>
            )}
          </div>
          {subject.description && (
            <p className="text-sm text-muted-foreground">{subject.description}</p>
          )}
        </div>
      </div>

      {error && <Alert variant="error" message={error} />}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Unit Tree Panel */}
        <aside className="lg:col-span-4 xl:col-span-3">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-3">
              <div className="flex items-center gap-2">
                <FolderTree className="h-4 w-4 text-primary" />
                <CardTitle className="text-base">Units</CardTitle>
              </div>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => {
                  setEditingUnit(null);
                  setUnitName("");
                  setUnitDesc("");
                  setUnitError(null);
                  setUnitModalOpen(true);
                }}
              >
                <Plus className="h-3.5 w-3.5" />
                Add
              </Button>
            </CardHeader>
            <CardContent className="space-y-1.5">
              <button
                type="button"
                onClick={() => {
                  setSelectedUnitFilter("all");
                  setPage(1);
                }}
                className={`flex w-full items-center justify-between rounded-xl px-3 py-2 text-left text-sm font-medium transition-colors ${
                  selectedUnitFilter === "all"
                    ? "bg-primary/10 text-primary"
                    : "text-muted-foreground hover:bg-muted/70 hover:text-foreground"
                }`}
              >
                <span>All Documents</span>
                <span className="text-xs">{subject.document_count}</span>
              </button>

              <button
                type="button"
                onClick={() => {
                  setSelectedUnitFilter("unassigned");
                  setPage(1);
                }}
                className={`flex w-full items-center justify-between rounded-xl px-3 py-2 text-left text-sm font-medium transition-colors ${
                  selectedUnitFilter === "unassigned"
                    ? "bg-primary/10 text-primary"
                    : "text-muted-foreground hover:bg-muted/70 hover:text-foreground"
                }`}
              >
                <span>Unassigned</span>
              </button>

              <div className="my-2 border-t border-border" />

              {units.length === 0 ? (
                <p className="px-2 py-3 text-xs text-muted-foreground">
                  No units yet. Group chapters or modules into units for cleaner study navigation.
                </p>
              ) : (
                units.map((unit) => (
                  <div
                    key={unit.id}
                    className={`group flex items-center justify-between rounded-xl px-2.5 py-2 text-sm transition-colors ${
                      selectedUnitFilter === unit.id
                        ? "bg-primary/10 text-primary"
                        : "text-foreground hover:bg-muted/70"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedUnitFilter(unit.id);
                        setPage(1);
                      }}
                      className="min-w-0 flex-1 truncate text-left font-medium"
                    >
                      {unit.name}
                    </button>
                    <div className="ml-2 flex items-center gap-1">
                      <span className="text-xs text-muted-foreground">{unit.document_count}</span>
                      <button
                        type="button"
                        onClick={() => {
                          setEditingUnit(unit);
                          setUnitName(unit.name);
                          setUnitDesc(unit.description || "");
                          setUnitError(null);
                          setUnitModalOpen(true);
                        }}
                        className="rounded p-1 text-muted-foreground opacity-70 hover:bg-muted hover:text-foreground group-hover:opacity-100"
                        aria-label={`Edit ${unit.name}`}
                      >
                        <Edit3 className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setDeleteUnitTarget(unit)}
                        className="rounded p-1 text-destructive opacity-70 hover:bg-destructive/10 group-hover:opacity-100"
                        aria-label={`Delete ${unit.name}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </aside>

        {/* Main Documents & Upload Column */}
        <div className="space-y-6 lg:col-span-8 xl:col-span-9">
          {/* Drag-and-Drop Upload Card */}
          <Card>
            <CardHeader className="pb-3">
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <CardTitle className="text-base">Upload Study Materials</CardTitle>
                  <CardDescription>
                    PDF, PPTX, PPT, DOCX, TXT, PNG, JPG, or WebP (max 25 MB per file)
                  </CardDescription>
                </div>
                <div className="flex items-center gap-2">
                  <Label htmlFor="upload-unit-select" className="text-xs text-muted-foreground">
                    Assign to unit:
                  </Label>
                  <select
                    id="upload-unit-select"
                    value={uploadUnitId}
                    onChange={(e) => setUploadUnitId(e.target.value)}
                    className="h-8 rounded-lg border border-input bg-card px-2.5 text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                  >
                    <option value="">Unassigned</option>
                    {units.map((u) => (
                      <option key={u.id} value={u.id}>
                        {u.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            </CardHeader>
            <CardContent className="space-y-3">
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setIsDragging(true);
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={onDrop}
                className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-7 text-center transition-colors ${
                  isDragging
                    ? "border-primary bg-primary/5"
                    : "border-border bg-muted/20 hover:border-primary/50"
                }`}
              >
                <UploadCloud className="mb-2 h-8 w-8 text-primary" />
                <p className="text-sm font-medium">
                  Drag &amp; drop files here, or{" "}
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    className="text-primary underline hover:opacity-80"
                    disabled={uploading}
                  >
                    browse files
                  </button>
                </p>
                <p className="mt-1 text-xs text-muted-foreground">
                  Duplicate files are checked automatically by SHA-256 hash.
                </p>
                <input
                  ref={fileInputRef}
                  type="file"
                  multiple
                  accept={ACCEPTED_EXTENSIONS}
                  className="hidden"
                  onChange={(e) => e.target.files && handleFilesUpload(e.target.files)}
                />
                <input
                  ref={replaceInputRef}
                  type="file"
                  accept={ACCEPTED_EXTENSIONS}
                  className="hidden"
                  onChange={handleReplaceFileChange}
                />
              </div>

              {uploading && (
                <div className="space-y-1.5">
                  <div className="flex justify-between text-xs font-medium">
                    <span>Uploading files...</span>
                    <span>{uploadProgress}%</span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
                    <div
                      className="h-full bg-gradient-to-r from-primary to-secondary transition-all"
                      style={{ width: `${uploadProgress}%` }}
                    />
                  </div>
                </div>
              )}

              {uploadMessage && <Alert variant="success" message={uploadMessage} />}
              {uploadErrors.map((item, idx) => (
                <Alert
                  key={`${item.filename}-${idx}`}
                  variant="error"
                  message={`${item.filename}: ${item.message}`}
                />
              ))}
            </CardContent>
          </Card>

          {/* Document Filters & Table */}
          <Card>
            <CardHeader className="space-y-3">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <CardTitle className="text-base">Documents ({docTotal})</CardTitle>
                <div className="flex flex-wrap items-center gap-2">
                  <div className="relative w-full sm:w-56">
                    <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
                    <Input
                      type="search"
                      placeholder="Search filename..."
                      value={search}
                      onChange={(e) => {
                        setSearch(e.target.value);
                        setPage(1);
                      }}
                      className="h-8 pl-8 text-xs"
                    />
                  </div>
                  <select
                    aria-label="Filter by file type"
                    value={fileTypeFilter}
                    onChange={(e) => {
                      setFileTypeFilter(e.target.value);
                      setPage(1);
                    }}
                    className="h-8 rounded-lg border border-input bg-card px-2.5 text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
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
              </div>
            </CardHeader>

            <CardContent>
              {loadingDocs ? (
                <div className="space-y-3">
                  <Skeleton className="h-12 w-full" />
                  <Skeleton className="h-12 w-full" />
                  <Skeleton className="h-12 w-full" />
                </div>
              ) : documents.length === 0 ? (
                <div className="rounded-xl border border-dashed border-border bg-muted/20 p-8 text-center">
                  <FileText className="mx-auto mb-2 h-8 w-8 text-muted-foreground" />
                  <p className="text-sm font-medium">No documents found</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Upload files above or adjust your unit/type filters.
                  </p>
                </div>
              ) : (
                <div className="space-y-2.5">
                  {documents.map((doc) => (
                    <div
                      key={doc.id}
                      className="flex flex-col justify-between gap-3 rounded-xl border border-border bg-background/60 p-3.5 sm:flex-row sm:items-center"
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
                          <span>{doc.file_type.toUpperCase()}</span>
                          <span>{formatBytes(doc.size_bytes)}</span>
                          <span>{doc.page_count} page(s)</span>
                          <span>
                            Unit: {doc.unit_id ? unitNameMap.get(doc.unit_id) || "Unit" : "Unassigned"}
                          </span>
                          <span>{formatShortDate(doc.uploaded_at)}</span>
                        </div>
                        {doc.status === "Failed" && doc.error_message && (
                          <p className="text-xs text-destructive">{doc.error_message}</p>
                        )}
                      </div>

                      <div className="flex flex-wrap items-center gap-1">
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={() => setPreviewDoc(doc)}
                        >
                          <Eye className="h-3.5 w-3.5" />
                          Preview
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={() => handleReprocess(doc)}
                          title="Reprocess document"
                        >
                          <RefreshCw className="h-3.5 w-3.5" />
                          Reprocess
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={() => handleReembed(doc)}
                          title="Re-embed document chunks"
                        >
                          Re-embed
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={() => {
                            setReplaceTargetDoc(doc);
                            replaceInputRef.current?.click();
                          }}
                        >
                          <Replace className="h-3.5 w-3.5" />
                          Replace
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          aria-label={`Download ${doc.original_name}`}
                          onClick={() =>
                            documentService.downloadDocument(doc.id, doc.original_name)
                          }
                        >
                          <Download className="h-4 w-4" />
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          aria-label={`Delete ${doc.original_name}`}
                          className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                          onClick={() => setDeleteDocTarget(doc)}
                        >
                          <Trash2 className="h-4 w-4" />
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {totalPages > 1 && (
                <div className="mt-4 flex items-center justify-end gap-2">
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
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Create / Edit Unit Dialog */}
      <Dialog.Root open={unitModalOpen} onOpenChange={setUnitModalOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-xl focus:outline-none">
            <div className="flex items-center justify-between">
              <Dialog.Title className="text-lg font-semibold">
                {editingUnit ? "Edit Unit" : "Add Unit"}
              </Dialog.Title>
              <Dialog.Close asChild>
                <button
                  type="button"
                  className="rounded-lg p-1 text-muted-foreground hover:bg-muted"
                  aria-label="Close modal"
                >
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>
            <Dialog.Description className="mt-1 text-xs text-muted-foreground">
              Organize chapters or modules under {subject.name}.
            </Dialog.Description>

            <form onSubmit={handleSaveUnit} className="mt-4 space-y-4">
              {unitError && <Alert variant="error" message={unitError} />}
              <div className="space-y-1.5">
                <Label htmlFor="unit-name">Unit Name</Label>
                <Input
                  id="unit-name"
                  placeholder="e.g. Unit 1: Trees & Graphs"
                  value={unitName}
                  onChange={(e) => setUnitName(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="unit-desc">Description (optional)</Label>
                <Input
                  id="unit-desc"
                  placeholder="Topics covered in this unit..."
                  value={unitDesc}
                  onChange={(e) => setUnitDesc(e.target.value)}
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <Button type="button" variant="outline" onClick={() => setUnitModalOpen(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={savingUnit}>
                  {savingUnit ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Saving...
                    </>
                  ) : editingUnit ? (
                    "Save changes"
                  ) : (
                    "Add unit"
                  )}
                </Button>
              </div>
            </form>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <DocumentPreviewModal document={previewDoc} onClose={() => setPreviewDoc(null)} />

      <ConfirmDialog
        open={Boolean(deleteUnitTarget)}
        onOpenChange={(open) => !open && setDeleteUnitTarget(null)}
        title="Delete Unit?"
        description={`Deleting "${deleteUnitTarget?.name}" removes the unit grouping. Documents inside it will remain in this subject as Unassigned.`}
        confirmLabel="Delete Unit"
        loading={deletingUnit}
        onConfirm={handleDeleteUnit}
      />

      <ConfirmDialog
        open={Boolean(deleteDocTarget)}
        onOpenChange={(open) => !open && setDeleteDocTarget(null)}
        title="Delete Document?"
        description={`Are you sure you want to permanently delete "${deleteDocTarget?.original_name}" and its extracted pages?`}
        confirmLabel="Delete Document"
        loading={deletingDoc}
        onConfirm={handleDeleteDocument}
      />
    </div>
  );
}
