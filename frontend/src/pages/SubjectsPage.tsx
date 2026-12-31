import { FormEvent, useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import * as Dialog from "@radix-ui/react-dialog";
import {
  BookOpen,
  Edit3,
  FileText,
  FolderTree,
  Loader2,
  Plus,
  Search,
  Trash2,
  X,
} from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { extractApiErrorMessage } from "@/services/api";
import { subjectService } from "@/services/subjectService";
import type { Subject } from "@/types/subject";

const SUBJECT_COLORS = ["#6366F1", "#8B5CF6", "#0EA5E9", "#16A34A", "#F59E0B", "#EC4899"];

export function SubjectsPage() {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 12;

  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [formOpen, setFormOpen] = useState(false);
  const [editingSubject, setEditingSubject] = useState<Subject | null>(null);
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [description, setDescription] = useState("");
  const [color, setColor] = useState(SUBJECT_COLORS[0]);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [deleteTarget, setDeleteTarget] = useState<Subject | null>(null);
  const [deleting, setDeleting] = useState(false);

  const fetchSubjects = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await subjectService.listSubjects({
        search: search.trim() || undefined,
        page,
        page_size: pageSize,
      });
      setSubjects(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load subjects."));
    } finally {
      setLoading(false);
    }
  }, [page, search]);

  useEffect(() => {
    const timer = setTimeout(fetchSubjects, 150);
    return () => clearTimeout(timer);
  }, [fetchSubjects]);

  function openCreateModal() {
    setEditingSubject(null);
    setName("");
    setCode("");
    setDescription("");
    setColor(SUBJECT_COLORS[0]);
    setFormError(null);
    setFormOpen(true);
  }

  function openEditModal(subject: Subject) {
    setEditingSubject(subject);
    setName(subject.name);
    setCode(subject.code || "");
    setDescription(subject.description || "");
    setColor(subject.color || SUBJECT_COLORS[0]);
    setFormError(null);
    setFormOpen(true);
  }

  async function handleSaveSubject(event: FormEvent) {
    event.preventDefault();
    setFormError(null);
    if (!name.trim()) {
      setFormError("Subject name is required.");
      return;
    }

    setSaving(true);
    try {
      if (editingSubject) {
        await subjectService.updateSubject(editingSubject.id, {
          name: name.trim(),
          code: code.trim() || null,
          description: description.trim() || null,
          color,
        });
      } else {
        await subjectService.createSubject({
          name: name.trim(),
          code: code.trim() || null,
          description: description.trim() || null,
          color,
        });
      }
      setFormOpen(false);
      await fetchSubjects();
    } catch (err) {
      setFormError(extractApiErrorMessage(err, "Could not save subject."));
    } finally {
      setSaving(false);
    }
  }

  async function handleDeleteSubject() {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await subjectService.deleteSubject(deleteTarget.id);
      setDeleteTarget(null);
      await fetchSubjects();
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to delete subject."));
    } finally {
      setDeleting(false);
    }
  }

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Subjects</h1>
          <p className="text-sm text-muted-foreground">
            Create isolated subject workspaces for your units, notes, and study documents.
          </p>
        </div>
        <Button type="button" onClick={openCreateModal}>
          <Plus className="h-4 w-4" />
          New Subject
        </Button>
      </div>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative w-full max-w-sm">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            type="search"
            placeholder="Search subjects by name or code..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            className="pl-9"
          />
        </div>
        <p className="text-xs text-muted-foreground">
          {total} {total === 1 ? "subject" : "subjects"}
        </p>
      </div>

      {error && <Alert variant="error" message={error} />}

      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, idx) => (
            <Skeleton key={idx} className="h-44 rounded-2xl" />
          ))}
        </div>
      ) : subjects.length === 0 ? (
        <Card className="border-dashed py-12 text-center">
          <CardHeader className="items-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-primary/10 text-primary">
              <BookOpen className="h-6 w-6" />
            </div>
            <CardTitle className="mt-2">
              {search.trim() ? "No matching subjects" : "No subjects yet"}
            </CardTitle>
            <CardDescription className="max-w-md">
              {search.trim()
                ? "Try clearing your search filter or create a new subject."
                : "Create your first subject to organize units and upload study PDFs, slides, DOCX files, or handwritten notes."}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button type="button" onClick={openCreateModal}>
              <Plus className="h-4 w-4" />
              Create your first subject
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {subjects.map((subject) => (
            <Card
              key={subject.id}
              className="group relative flex flex-col justify-between transition-all hover:border-primary/40 hover:shadow-md"
            >
              <CardHeader className="space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <span
                      className="h-3.5 w-3.5 shrink-0 rounded-full"
                      style={{ backgroundColor: subject.color }}
                    />
                    {subject.code && (
                      <span className="rounded-md bg-muted px-2 py-0.5 text-xs font-medium text-muted-foreground">
                        {subject.code}
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-1">
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      aria-label={`Edit ${subject.name}`}
                      onClick={() => openEditModal(subject)}
                    >
                      <Edit3 className="h-4 w-4" />
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      aria-label={`Delete ${subject.name}`}
                      className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                      onClick={() => setDeleteTarget(subject)}
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </div>

                <Link to={`/subjects/${subject.id}`} className="block space-y-1">
                  <CardTitle className="truncate text-lg group-hover:text-primary">
                    {subject.name}
                  </CardTitle>
                  <CardDescription className="line-clamp-2 min-h-[2.5rem]">
                    {subject.description || "Open subject to manage units and upload documents."}
                  </CardDescription>
                </Link>
              </CardHeader>

              <CardContent className="flex items-center justify-between border-t border-border pt-4 text-xs text-muted-foreground">
                <div className="flex items-center gap-4">
                  <span className="inline-flex items-center gap-1">
                    <FolderTree className="h-3.5 w-3.5" />
                    {subject.unit_count} units
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <FileText className="h-3.5 w-3.5" />
                    {subject.document_count} docs
                  </span>
                </div>
                <Link
                  to={`/subjects/${subject.id}`}
                  className="font-semibold text-primary hover:underline"
                >
                  Open →
                </Link>
              </CardContent>
            </Card>
          ))}
        </div>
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

      {/* Create / Edit Subject Dialog */}
      <Dialog.Root open={formOpen} onOpenChange={setFormOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-2xl border border-border bg-card p-6 text-card-foreground shadow-xl focus:outline-none">
            <div className="flex items-center justify-between">
              <Dialog.Title className="text-lg font-semibold">
                {editingSubject ? "Edit Subject" : "Create Subject"}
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
              Subjects keep your documents and future AI study sessions cleanly isolated.
            </Dialog.Description>

            <form onSubmit={handleSaveSubject} className="mt-4 space-y-4">
              {formError && <Alert variant="error" message={formError} />}

              <div className="space-y-1.5">
                <Label htmlFor="subject-name">Subject Name</Label>
                <Input
                  id="subject-name"
                  placeholder="e.g. Data Structures & Algorithms"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="subject-code">Course Code (optional)</Label>
                <Input
                  id="subject-code"
                  placeholder="e.g. CS301"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="subject-desc">Description (optional)</Label>
                <textarea
                  id="subject-desc"
                  rows={3}
                  placeholder="Syllabus overview or exam focus..."
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="flex w-full rounded-lg border border-input bg-card px-3 py-2 text-sm text-foreground shadow-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                />
              </div>

              <div className="space-y-1.5">
                <Label>Accent Color</Label>
                <div className="flex items-center gap-2.5">
                  {SUBJECT_COLORS.map((swatch) => (
                    <button
                      key={swatch}
                      type="button"
                      onClick={() => setColor(swatch)}
                      className={`h-7 w-7 rounded-full border-2 transition-transform ${
                        color === swatch ? "scale-110 border-foreground" : "border-transparent"
                      }`}
                      style={{ backgroundColor: swatch }}
                      aria-label={`Select color ${swatch}`}
                    />
                  ))}
                </div>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setFormOpen(false)}
                >
                  Cancel
                </Button>
                <Button type="submit" disabled={saving}>
                  {saving ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Saving...
                    </>
                  ) : editingSubject ? (
                    "Save changes"
                  ) : (
                    "Create subject"
                  )}
                </Button>
              </div>
            </form>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        title="Delete Subject?"
        description={`Deleting "${deleteTarget?.name}" will permanently delete all its units, documents, extracted pages, and uploaded files on disk.`}
        confirmLabel="Delete Subject"
        loading={deleting}
        onConfirm={handleDeleteSubject}
      />
    </div>
  );
}
