import { FormEvent, useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  BookOpen,
  Download,
  Eye,
  FileText,
  HelpCircle,
  Loader2,
  NotebookPen,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
} from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { extractApiErrorMessage } from "@/services/api";
import { documentService } from "@/services/documentService";
import { questionService } from "@/services/questionService";
import { studyMaterialService } from "@/services/studyMaterialService";
import { subjectService } from "@/services/subjectService";
import type { StudyDocument } from "@/types/document";
import type {
  AnswerLength,
  BankQuestion,
  DifficultyLevel,
  MaterialType,
  QuestionType,
  StudySummary,
} from "@/types/studyMaterial";
import type { Subject, Unit } from "@/types/subject";
import { formatShortDate } from "@/utils/format";

const MATERIAL_TYPES: Array<{ value: MaterialType; label: string }> = [
  { value: "short_summary", label: "Short Summary" },
  { value: "detailed_summary", label: "Detailed Summary" },
  { value: "chapter_notes", label: "Chapter Notes" },
  { value: "important_topics", label: "Important Topics" },
  { value: "definitions", label: "Definitions" },
  { value: "key_points", label: "Key Points" },
  { value: "formula_sheet", label: "Formula Sheet" },
  { value: "revision_notes", label: "Revision Notes" },
  { value: "exam_3_marks", label: "Exam Answers (3 Marks)" },
  { value: "exam_5_marks", label: "Exam Answers (5 Marks)" },
  { value: "exam_7_marks", label: "Exam Answers (7 Marks)" },
];

const QUESTION_TYPES: Array<{ value: QuestionType; label: string }> = [
  { value: "mcq", label: "MCQ (4 options)" },
  { value: "true_false", label: "True / False" },
  { value: "fill_blank", label: "Fill in the Blank" },
  { value: "short", label: "Short Answer" },
  { value: "long", label: "Long Answer" },
  { value: "exam_3_marks", label: "3-Mark Exam" },
  { value: "exam_5_marks", label: "5-Mark Exam" },
  { value: "exam_7_marks", label: "7-Mark Exam" },
];

export function StudyMaterialPage() {
  const [activeTab, setActiveTab] = useState<"notes" | "questions">("notes");

  // Shared scope selectors
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState("");
  const [units, setUnits] = useState<Unit[]>([]);
  const [selectedUnitId, setSelectedUnitId] = useState("");
  const [docs, setDocs] = useState<StudyDocument[]>([]);
  const [selectedDocId, setSelectedDocId] = useState("");

  const [loadingScope, setLoadingScope] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Study material generator + library state
  const [materialType, setMaterialType] = useState<MaterialType>("chapter_notes");
  const [difficulty, setDifficulty] = useState<DifficultyLevel>("Medium");
  const [answerLength, setAnswerLength] = useState<AnswerLength>("medium");
  const [focusTopic, setFocusTopic] = useState("");
  const [generatingMaterial, setGeneratingMaterial] = useState(false);

  const [summaries, setSummaries] = useState<StudySummary[]>([]);
  const [summaryTotal, setSummaryTotal] = useState(0);
  const [summaryPage, setSummaryPage] = useState(1);
  const [summarySearch, setSummarySearch] = useState("");
  const [activeSummary, setActiveSummary] = useState<StudySummary | null>(null);
  const [deleteSummaryTarget, setDeleteSummaryTarget] = useState<StudySummary | null>(null);
  const [deletingSummary, setDeletingSummary] = useState(false);

  // Question generator + bank state
  const [questionType, setQuestionType] = useState<QuestionType>("mcq");
  const [questionDifficulty, setQuestionDifficulty] = useState<DifficultyLevel>("Medium");
  const [questionCount, setQuestionCount] = useState(5);
  const [questionFocus, setQuestionFocus] = useState("");
  const [generatingQuestions, setGeneratingQuestions] = useState(false);

  const [questions, setQuestions] = useState<BankQuestion[]>([]);
  const [questionTotal, setQuestionTotal] = useState(0);
  const [questionPage, setQuestionPage] = useState(1);
  const [questionSearch, setQuestionSearch] = useState("");
  const [revealedAnswers, setRevealedAnswers] = useState<Record<string, boolean>>({});
  const [deleteQuestionTarget, setDeleteQuestionTarget] = useState<BankQuestion | null>(null);
  const [deletingQuestion, setDeletingQuestion] = useState(false);

  const loadScopeChildren = useCallback(async (subjectId: string) => {
    if (!subjectId) {
      setUnits([]);
      setDocs([]);
      return;
    }
    try {
      const [unitRes, docRes] = await Promise.all([
        subjectService.listUnits(subjectId, { page: 1, page_size: 100 }),
        documentService.listDocuments({
          subject_id: subjectId,
          status: "Processed",
          page: 1,
          page_size: 100,
        }),
      ]);
      setUnits(unitRes.items);
      setDocs(docRes.items);
    } catch {
      setUnits([]);
      setDocs([]);
    }
  }, []);

  const loadSummaries = useCallback(async () => {
    if (!selectedSubjectId) return;
    try {
      const res = await studyMaterialService.list({
        subject_id: selectedSubjectId,
        search: summarySearch.trim() || undefined,
        page: summaryPage,
        page_size: 10,
      });
      setSummaries(res.items);
      setSummaryTotal(res.total);
      setActiveSummary((prev) => prev ?? (res.items[0] || null));
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load saved study materials."));
    }
  }, [selectedSubjectId, summaryPage, summarySearch]);

  const loadQuestions = useCallback(async () => {
    if (!selectedSubjectId) return;
    try {
      const res = await questionService.list({
        subject_id: selectedSubjectId,
        search: questionSearch.trim() || undefined,
        page: questionPage,
        page_size: 10,
      });
      setQuestions(res.items);
      setQuestionTotal(res.total);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load question bank."));
    }
  }, [questionPage, questionSearch, selectedSubjectId]);

  useEffect(() => {
    let active = true;
    async function init() {
      setLoadingScope(true);
      try {
        const subRes = await subjectService.listSubjects({ page: 1, page_size: 100 });
        if (!active) return;
        setSubjects(subRes.items);
        if (subRes.items.length > 0) {
          const firstId = subRes.items[0].id;
          setSelectedSubjectId(firstId);
          await loadScopeChildren(firstId);
        }
      } catch (err) {
        if (active) setError(extractApiErrorMessage(err, "Failed to load subjects."));
      } finally {
        if (active) setLoadingScope(false);
      }
    }
    init();
    return () => {
      active = false;
    };
  }, [loadScopeChildren]);

  useEffect(() => {
    loadSummaries();
  }, [loadSummaries]);

  useEffect(() => {
    loadQuestions();
  }, [loadQuestions]);

  async function handleSubjectChange(nextId: string) {
    setSelectedSubjectId(nextId);
    setSelectedUnitId("");
    setSelectedDocId("");
    setActiveSummary(null);
    setSummaryPage(1);
    setQuestionPage(1);
    setError(null);
    await loadScopeChildren(nextId);
  }

  const filteredDocs = selectedUnitId
    ? docs.filter((d) => d.unit_id === selectedUnitId)
    : docs;

  const hasProcessedMaterial = filteredDocs.length > 0;

  async function handleGenerateMaterial(event: FormEvent) {
    event.preventDefault();
    if (!selectedSubjectId) return;
    setError(null);
    setGeneratingMaterial(true);
    try {
      const created = await studyMaterialService.generate({
        subject_id: selectedSubjectId,
        unit_id: selectedUnitId || null,
        document_id: selectedDocId || null,
        material_type: materialType,
        difficulty,
        answer_length: answerLength,
        focus_topic: focusTopic.trim() || null,
      });
      setActiveSummary(created);
      await loadSummaries();
    } catch (err) {
      setError(extractApiErrorMessage(err, "Could not generate study material."));
    } finally {
      setGeneratingMaterial(false);
    }
  }

  async function handleRegenerateMaterial(summary: StudySummary) {
    setError(null);
    setGeneratingMaterial(true);
    try {
      const updated = await studyMaterialService.regenerate(summary.id);
      setActiveSummary(updated);
      await loadSummaries();
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to regenerate study material."));
    } finally {
      setGeneratingMaterial(false);
    }
  }

  async function handleDeleteSummary() {
    if (!deleteSummaryTarget) return;
    setDeletingSummary(true);
    try {
      await studyMaterialService.delete(deleteSummaryTarget.id);
      if (activeSummary?.id === deleteSummaryTarget.id) {
        setActiveSummary(null);
      }
      setDeleteSummaryTarget(null);
      await loadSummaries();
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to delete study material."));
    } finally {
      setDeletingSummary(false);
    }
  }

  async function handleGenerateQuestions(event: FormEvent) {
    event.preventDefault();
    if (!selectedSubjectId) return;
    setError(null);
    setGeneratingQuestions(true);
    try {
      await questionService.generate({
        subject_id: selectedSubjectId,
        unit_id: selectedUnitId || null,
        document_id: selectedDocId || null,
        question_type: questionType,
        difficulty: questionDifficulty,
        count: questionCount,
        focus_topic: questionFocus.trim() || null,
      });
      await loadQuestions();
    } catch (err) {
      setError(extractApiErrorMessage(err, "Could not generate questions."));
    } finally {
      setGeneratingQuestions(false);
    }
  }

  async function handleRegenerateQuestion(q: BankQuestion) {
    setError(null);
    try {
      await questionService.regenerate(q.id);
      await loadQuestions();
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to regenerate question."));
    }
  }

  async function handleDeleteQuestion() {
    if (!deleteQuestionTarget) return;
    setDeletingQuestion(true);
    try {
      await questionService.delete(deleteQuestionTarget.id);
      setDeleteQuestionTarget(null);
      await loadQuestions();
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to delete question."));
    } finally {
      setDeletingQuestion(false);
    }
  }

  if (loadingScope) {
    return (
      <div className="mx-auto max-w-7xl space-y-4">
        <Skeleton className="h-16 w-full rounded-2xl" />
        <Skeleton className="h-96 w-full rounded-2xl" />
      </div>
    );
  }

  if (subjects.length === 0) {
    return (
      <div className="mx-auto max-w-2xl py-10">
        <Card className="p-8 text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-primary/10 text-primary">
            <BookOpen className="h-6 w-6" />
          </div>
          <h1 className="text-xl font-bold">No Subjects Found</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Create a subject and upload processed study documents before generating notes or questions.
          </p>
          <div className="mt-5">
            <Button asChild>
              <Link to="/subjects">Go to Subjects</Link>
            </Button>
          </div>
        </Card>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header & Tabs */}
      <div className="flex flex-col gap-4 rounded-2xl border border-border bg-card p-5 shadow-soft sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-bold tracking-tight">Study Material &amp; Question Bank</h1>
            <span className="inline-flex items-center gap-1 rounded-full bg-primary/10 px-2.5 py-0.5 text-[11px] font-medium text-primary">
              <Sparkles className="h-3 w-3" />
              LLM-based · Grounded Generation
            </span>
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            Generate structured study notes, formula sheets, PDF exports, and validated practice questions scoped by subject, unit, or document.
          </p>
        </div>

        <div className="flex rounded-xl border border-border bg-muted/50 p-1 text-sm">
          <button
            type="button"
            onClick={() => setActiveTab("notes")}
            className={`flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 font-medium transition-colors ${
              activeTab === "notes" ? "bg-card text-foreground shadow-sm" : "text-muted-foreground"
            }`}
          >
            <NotebookPen className="h-4 w-4" />
            Summaries &amp; Notes
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("questions")}
            className={`flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 font-medium transition-colors ${
              activeTab === "questions" ? "bg-card text-foreground shadow-sm" : "text-muted-foreground"
            }`}
          >
            <HelpCircle className="h-4 w-4" />
            Question Bank
          </button>
        </div>
      </div>

      {/* Shared Scope Bar */}
      <Card>
        <CardContent className="grid gap-3 pt-6 sm:grid-cols-3">
          <div className="space-y-1">
            <Label htmlFor="sm-subject">Subject</Label>
            <select
              id="sm-subject"
              value={selectedSubjectId}
              onChange={(e) => handleSubjectChange(e.target.value)}
              className="h-10 w-full rounded-lg border border-input bg-card px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
            >
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <Label htmlFor="sm-unit">Unit (optional)</Label>
            <select
              id="sm-unit"
              value={selectedUnitId}
              onChange={(e) => {
                setSelectedUnitId(e.target.value);
                setSelectedDocId("");
              }}
              className="h-10 w-full rounded-lg border border-input bg-card px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
            >
              <option value="">Entire Subject</option>
              {units.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <Label htmlFor="sm-doc">Document (optional)</Label>
            <select
              id="sm-doc"
              value={selectedDocId}
              onChange={(e) => setSelectedDocId(e.target.value)}
              className="h-10 w-full rounded-lg border border-input bg-card px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
            >
              <option value="">All Processed Documents ({filteredDocs.length})</option>
              {filteredDocs.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.original_name}
                </option>
              ))}
            </select>
          </div>
        </CardContent>
      </Card>

      {!hasProcessedMaterial && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-warning/30 bg-warning/10 p-4 text-sm text-warning">
          <div className="flex items-center gap-2.5">
            <AlertTriangle className="h-5 w-5 shrink-0" />
            <span>
              No processed documents exist in this selection yet. Upload and process at least one document to generate materials.
            </span>
          </div>
          <Button asChild size="sm" variant="outline">
            <Link to={`/subjects/${selectedSubjectId}`}>Upload Documents</Link>
          </Button>
        </div>
      )}

      {error && <Alert variant="error" message={error} />}

      {activeTab === "notes" ? (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Left: Generator Form + Saved Library */}
          <div className="space-y-6 lg:col-span-5">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Generate Study Material</CardTitle>
                <CardDescription>
                  Large documents automatically use map-reduce summarization.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form onSubmit={handleGenerateMaterial} className="space-y-3.5">
                  <div className="space-y-1">
                    <Label htmlFor="mat-type">Format</Label>
                    <select
                      id="mat-type"
                      value={materialType}
                      onChange={(e) => setMaterialType(e.target.value as MaterialType)}
                      className="h-10 w-full rounded-lg border border-input bg-card px-3 text-sm"
                    >
                      {MATERIAL_TYPES.map((t) => (
                        <option key={t.value} value={t.value}>
                          {t.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <div className="space-y-1">
                      <Label htmlFor="mat-diff">Difficulty</Label>
                      <select
                        id="mat-diff"
                        value={difficulty}
                        onChange={(e) => setDifficulty(e.target.value as DifficultyLevel)}
                        className="h-10 w-full rounded-lg border border-input bg-card px-3 text-sm"
                      >
                        <option value="Easy">Easy</option>
                        <option value="Medium">Medium</option>
                        <option value="Hard">Hard</option>
                      </select>
                    </div>
                    <div className="space-y-1">
                      <Label htmlFor="mat-len">Length</Label>
                      <select
                        id="mat-len"
                        value={answerLength}
                        onChange={(e) => setAnswerLength(e.target.value as AnswerLength)}
                        className="h-10 w-full rounded-lg border border-input bg-card px-3 text-sm"
                      >
                        <option value="short">Short</option>
                        <option value="medium">Medium</option>
                        <option value="detailed">Detailed</option>
                      </select>
                    </div>
                  </div>

                  <div className="space-y-1">
                    <Label htmlFor="mat-focus">Focus Topic (optional)</Label>
                    <Input
                      id="mat-focus"
                      placeholder="e.g. AVL Tree Rotations"
                      value={focusTopic}
                      onChange={(e) => setFocusTopic(e.target.value)}
                    />
                  </div>

                  <Button
                    type="submit"
                    className="w-full"
                    disabled={generatingMaterial || !hasProcessedMaterial}
                  >
                    {generatingMaterial ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        Generating...
                      </>
                    ) : (
                      <>
                        <Sparkles className="h-4 w-4" />
                        Generate Notes
                      </>
                    )}
                  </Button>
                </form>
              </CardContent>
            </Card>

            {/* Saved Library List */}
            <Card>
              <CardHeader className="space-y-2 pb-3">
                <CardTitle className="text-base">Saved Library ({summaryTotal})</CardTitle>
                <div className="relative">
                  <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
                  <Input
                    type="search"
                    placeholder="Search saved notes..."
                    value={summarySearch}
                    onChange={(e) => {
                      setSummarySearch(e.target.value);
                      setSummaryPage(1);
                    }}
                    className="h-8 pl-8 text-xs"
                  />
                </div>
              </CardHeader>
              <CardContent className="space-y-2">
                {summaries.length === 0 ? (
                  <p className="py-4 text-center text-xs text-muted-foreground">
                    No saved notes yet for this subject.
                  </p>
                ) : (
                  summaries.map((item) => (
                    <div
                      key={item.id}
                      className={`flex items-center justify-between rounded-xl border p-3 text-xs transition-colors ${
                        activeSummary?.id === item.id
                          ? "border-primary bg-primary/5"
                          : "border-border hover:bg-muted/50"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => setActiveSummary(item)}
                        className="min-w-0 flex-1 text-left"
                      >
                        <p className="truncate font-semibold text-foreground">{item.title}</p>
                        <p className="mt-0.5 text-[11px] text-muted-foreground">
                          {item.material_type.replace(/_/g, " ")} · {item.difficulty} ·{" "}
                          {formatShortDate(item.created_at)}
                        </p>
                      </button>
                      <button
                        type="button"
                        onClick={() => setDeleteSummaryTarget(item)}
                        className="ml-2 rounded p-1 text-destructive hover:bg-destructive/10"
                        aria-label={`Delete ${item.title}`}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))
                )}

                {summaryTotal > 10 && (
                  <div className="flex items-center justify-between pt-2 text-xs">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={summaryPage <= 1}
                      onClick={() => setSummaryPage((p) => p - 1)}
                    >
                      Prev
                    </Button>
                    <span className="text-muted-foreground">Page {summaryPage}</span>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={summaryPage * 10 >= summaryTotal}
                      onClick={() => setSummaryPage((p) => p + 1)}
                    >
                      Next
                    </Button>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          {/* Right: Result Viewer + PDF Export */}
          <Card className="lg:col-span-7">
            {!activeSummary ? (
              <div className="flex h-full min-h-[380px] flex-col items-center justify-center p-8 text-center">
                <NotebookPen className="mb-3 h-10 w-10 text-muted-foreground" />
                <p className="text-base font-semibold">Select or generate study notes</p>
                <p className="mt-1 max-w-sm text-xs text-muted-foreground">
                  Generated summaries, formula sheets, and exam answers can be regenerated or exported as clean PDFs.
                </p>
              </div>
            ) : (
              <>
                <CardHeader className="flex flex-col gap-3 border-b border-border sm:flex-row sm:items-start sm:justify-between">
                  <div className="space-y-1">
                    <CardTitle>{activeSummary.title}</CardTitle>
                    <CardDescription>
                      {activeSummary.material_type.replace(/_/g, " ")} · {activeSummary.difficulty} ·{" "}
                      {activeSummary.answer_length}
                      {activeSummary.structured_payload?.map_reduce_used
                        ? " · Map-Reduce used"
                        : ""}
                    </CardDescription>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={generatingMaterial}
                      onClick={() => handleRegenerateMaterial(activeSummary)}
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      Regenerate
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      onClick={() =>
                        studyMaterialService.exportPdf(activeSummary.id, activeSummary.title)
                      }
                    >
                      <Download className="h-3.5 w-3.5" />
                      Export PDF
                    </Button>
                  </div>
                </CardHeader>
                <CardContent className="space-y-5 pt-5">
                  <pre className="whitespace-pre-wrap break-words font-sans text-sm leading-relaxed text-foreground">
                    {activeSummary.content_markdown}
                  </pre>

                  {activeSummary.sources.length > 0 && (
                    <div className="border-t border-border pt-4">
                      <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                        Grounded Sources
                      </p>
                      <div className="flex flex-wrap gap-1.5">
                        {activeSummary.sources.map((src, idx) => (
                          <span
                            key={`${src.chunk_id}-${idx}`}
                            className="inline-flex items-center gap-1 rounded-lg border border-border bg-muted/40 px-2.5 py-1 text-xs"
                          >
                            <FileText className="h-3 w-3 text-primary" />
                            {src.document_name} · p.{src.page_number}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </CardContent>
              </>
            )}
          </Card>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          {/* Question Generator Form */}
          <Card className="h-fit lg:col-span-4">
            <CardHeader>
              <CardTitle className="text-base">Generate Practice Questions</CardTitle>
              <CardDescription>
                Strict schema validation ensures valid MCQs and answers.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleGenerateQuestions} className="space-y-3.5">
                <div className="space-y-1">
                  <Label htmlFor="q-type">Question Type</Label>
                  <select
                    id="q-type"
                    value={questionType}
                    onChange={(e) => setQuestionType(e.target.value as QuestionType)}
                    className="h-10 w-full rounded-lg border border-input bg-card px-3 text-sm"
                  >
                    {QUESTION_TYPES.map((t) => (
                      <option key={t.value} value={t.value}>
                        {t.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <Label htmlFor="q-diff">Difficulty</Label>
                    <select
                      id="q-diff"
                      value={questionDifficulty}
                      onChange={(e) => setQuestionDifficulty(e.target.value as DifficultyLevel)}
                      className="h-10 w-full rounded-lg border border-input bg-card px-3 text-sm"
                    >
                      <option value="Easy">Easy</option>
                      <option value="Medium">Medium</option>
                      <option value="Hard">Hard</option>
                    </select>
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="q-count">Count (1–15)</Label>
                    <Input
                      id="q-count"
                      type="number"
                      min={1}
                      max={15}
                      value={questionCount}
                      onChange={(e) =>
                        setQuestionCount(Math.min(15, Math.max(1, Number(e.target.value) || 1)))
                      }
                    />
                  </div>
                </div>

                <div className="space-y-1">
                  <Label htmlFor="q-focus">Focus Topic (optional)</Label>
                  <Input
                    id="q-focus"
                    placeholder="e.g. Dijkstra shortest path"
                    value={questionFocus}
                    onChange={(e) => setQuestionFocus(e.target.value)}
                  />
                </div>

                <Button
                  type="submit"
                  className="w-full"
                  disabled={generatingQuestions || !hasProcessedMaterial}
                >
                  {generatingQuestions ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Generating...
                    </>
                  ) : (
                    <>
                      <Sparkles className="h-4 w-4" />
                      Generate Questions
                    </>
                  )}
                </Button>
              </form>
            </CardContent>
          </Card>

          {/* Question Bank List */}
          <div className="space-y-4 lg:col-span-8">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="relative w-full sm:max-w-xs">
                <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                <Input
                  type="search"
                  placeholder="Search question bank..."
                  value={questionSearch}
                  onChange={(e) => {
                    setQuestionSearch(e.target.value);
                    setQuestionPage(1);
                  }}
                  className="pl-9"
                />
              </div>
              <span className="text-xs text-muted-foreground">
                {questionTotal} saved question(s)
              </span>
            </div>

            {questions.length === 0 ? (
              <Card className="border-dashed py-12 text-center">
                <CardHeader className="items-center">
                  <HelpCircle className="h-10 w-10 text-muted-foreground" />
                  <CardTitle className="text-base">Question bank is empty</CardTitle>
                  <CardDescription>
                    Generate MCQs, True/False, Fill-in-the-blank, or exam questions from your subject materials.
                  </CardDescription>
                </CardHeader>
              </Card>
            ) : (
              <div className="space-y-3">
                {questions.map((q) => {
                  const isRevealed = Boolean(revealedAnswers[q.id]);
                  return (
                    <Card key={q.id}>
                      <CardContent className="space-y-3 pt-5">
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-1.5 text-xs">
                            <span className="rounded-full bg-primary/10 px-2.5 py-0.5 font-semibold text-primary">
                              {q.question_type.replace(/_/g, " ").toUpperCase()}
                            </span>
                            <span className="rounded-full bg-muted px-2.5 py-0.5 font-medium">
                              {q.difficulty}
                            </span>
                            <span className="rounded-full bg-muted px-2.5 py-0.5 font-medium">
                              {q.marks} mark{q.marks === 1 ? "" : "s"}
                            </span>
                            <span className="text-muted-foreground">{q.topic}</span>
                          </div>

                          <div className="flex items-center gap-1">
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              onClick={() =>
                                setRevealedAnswers((prev) => ({
                                  ...prev,
                                  [q.id]: !prev[q.id],
                                }))
                              }
                            >
                              <Eye className="h-3.5 w-3.5" />
                              {isRevealed ? "Hide Answer" : "Show Answer"}
                            </Button>
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              onClick={() => handleRegenerateQuestion(q)}
                            >
                              <RefreshCw className="h-3.5 w-3.5" />
                            </Button>
                            <Button
                              type="button"
                              variant="ghost"
                              size="icon"
                              aria-label="Delete question"
                              className="text-destructive hover:bg-destructive/10"
                              onClick={() => setDeleteQuestionTarget(q)}
                            >
                              <Trash2 className="h-4 w-4" />
                            </Button>
                          </div>
                        </div>

                        <p className="text-sm font-medium leading-relaxed">{q.question_text}</p>

                        {q.options && q.options.length > 0 && (
                          <ul className="grid gap-1.5 sm:grid-cols-2">
                            {q.options.map((opt, idx) => (
                              <li
                                key={idx}
                                className={`rounded-lg border px-3 py-2 text-xs ${
                                  isRevealed && opt === q.correct_answer
                                    ? "border-success bg-success/10 font-semibold text-success"
                                    : "border-border bg-background/60"
                                }`}
                              >
                                {String.fromCharCode(65 + idx)}. {opt}
                              </li>
                            ))}
                          </ul>
                        )}

                        {isRevealed && (
                          <div className="rounded-xl border border-success/30 bg-success/5 p-3 text-xs space-y-1">
                            <p className="font-semibold text-success">
                              Answer: {q.correct_answer}
                            </p>
                            <p className="text-foreground/90">{q.explanation}</p>
                          </div>
                        )}
                      </CardContent>
                    </Card>
                  );
                })}
              </div>
            )}

            {questionTotal > 10 && (
              <div className="flex items-center justify-end gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={questionPage <= 1}
                  onClick={() => setQuestionPage((p) => p - 1)}
                >
                  Previous
                </Button>
                <span className="text-xs text-muted-foreground">Page {questionPage}</span>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={questionPage * 10 >= questionTotal}
                  onClick={() => setQuestionPage((p) => p + 1)}
                >
                  Next
                </Button>
              </div>
            )}
          </div>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteSummaryTarget)}
        onOpenChange={(open) => !open && setDeleteSummaryTarget(null)}
        title="Delete Study Material?"
        description={`Delete "${deleteSummaryTarget?.title}" permanently?`}
        confirmLabel="Delete"
        loading={deletingSummary}
        onConfirm={handleDeleteSummary}
      />

      <ConfirmDialog
        open={Boolean(deleteQuestionTarget)}
        onOpenChange={(open) => !open && setDeleteQuestionTarget(null)}
        title="Delete Question?"
        description="Remove this generated question from your question bank?"
        confirmLabel="Delete"
        loading={deletingQuestion}
        onConfirm={handleDeleteQuestion}
      />
    </div>
  );
}
