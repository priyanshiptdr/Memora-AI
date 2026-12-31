import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  ClipboardEdit,
  FileImage,
  FileText,
  History,
  Loader2,
  Plus,
  Send,
  Trash2,
} from "lucide-react";

import { AdvancedAiTabs } from "@/components/advanced-ai/AdvancedAiTabs";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { extractApiErrorMessage } from "@/services/api";
import { evaluatorService } from "@/services/evaluatorService";
import { subjectService } from "@/services/subjectService";
import type {
  AnswerSubmissionDetail,
  RubricCriterion,
  SubmissionType,
} from "@/types/advancedAi";
import type { Subject } from "@/types/subject";

export function AnswerEvaluatorPage() {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState("");
  const [rubric, setRubric] = useState<RubricCriterion[]>([]);

  const [questionText, setQuestionText] = useState("");
  const [submissionType, setSubmissionType] = useState<SubmissionType>("typed");
  const [originalImageName, setOriginalImageName] = useState<string | null>(null);
  const [extractedOcrText, setExtractedOcrText] = useState<string | null>(null);
  const [answerText, setAnswerText] = useState("");

  const [history, setHistory] = useState<AnswerSubmissionDetail[]>([]);
  const [activeResult, setActiveResult] = useState<AnswerSubmissionDetail | null>(null);

  const [loading, setLoading] = useState(true);
  const [ocrLoading, setOcrLoading] = useState(false);
  const [evaluating, setEvaluating] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async (subjectId: string) => {
    setError(null);
    try {
      const [rubricRes, histRes] = await Promise.all([
        evaluatorService.getDefaultRubric(),
        evaluatorService.listSubmissions({ subject_id: subjectId || undefined, page: 1, page_size: 20 }),
      ]);
      setRubric((prev) => (prev.length > 0 ? prev : rubricRes));
      setHistory(histRes.items);
      if (histRes.items.length > 0) {
        setActiveResult((prev) => prev ?? histRes.items[0]);
      }
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  }, []);

  useEffect(() => {
    (async () => {
      setLoading(true);
      try {
        const subRes = await subjectService.listSubjects({ page: 1, page_size: 50 });
        setSubjects(subRes.items);
        const firstId = subRes.items[0]?.id ?? "";
        setSelectedSubjectId(firstId);
        await loadData(firstId);
      } catch (err) {
        setError(extractApiErrorMessage(err));
      } finally {
        setLoading(false);
      }
    })();
  }, [loadData]);

  useEffect(() => {
    if (selectedSubjectId) {
      void loadData(selectedSubjectId);
    }
  }, [selectedSubjectId, loadData]);

  const handleOcrUpload = async (file: File | null) => {
    if (!file) return;
    setError(null);
    setOcrLoading(true);
    try {
      const ocrRes = await evaluatorService.extractHandwritingOcr(file);
      setSubmissionType("handwritten");
      setOriginalImageName(ocrRes.filename);
      setExtractedOcrText(ocrRes.extracted_text);
      setAnswerText(ocrRes.extracted_text);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setOcrLoading(false);
    }
  };

  const handleEvaluate = async () => {
    if (!selectedSubjectId || !questionText.trim() || !answerText.trim()) return;
    setError(null);
    setEvaluating(true);
    try {
      const detail = await evaluatorService.evaluateAnswer({
        subject_id: selectedSubjectId,
        question_text: questionText.trim(),
        submission_type: submissionType,
        original_image_name: originalImageName,
        extracted_ocr_text: extractedOcrText,
        final_answer_text: answerText.trim(),
        rubric_criteria: rubric,
      });
      setActiveResult(detail);
      await loadData(selectedSubjectId);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setEvaluating(false);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await evaluatorService.deleteSubmission(id);
      setConfirmDeleteId(null);
      if (activeResult?.id === id) setActiveResult(null);
      await loadData(selectedSubjectId);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  const totalRubricMarks = rubric.reduce((acc, c) => acc + (Number(c.max_marks) || 0), 0);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">AI Answer Evaluator</h1>
          <p className="text-sm text-muted-foreground">
            Evaluate typed or OCR-extracted handwritten answers against an explicit rubric using your subject notes.
          </p>
        </div>
        <span className="inline-flex items-center rounded-full border border-amber-300 bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300">
          All marks are AI estimates, not official grades
        </span>
      </div>

      <AdvancedAiTabs />

      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-red-300 bg-red-50 p-4 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="h-[480px] animate-pulse rounded-xl bg-muted" />
          <div className="h-[480px] animate-pulse rounded-xl bg-muted" />
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          {/* Submission & Rubric Form */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-lg">
                <ClipboardEdit className="h-5 w-5 text-primary" />
                Submit Answer for Evaluation
              </CardTitle>
              <CardDescription>
                Type your answer directly or upload a photo to extract and edit OCR text before grading.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-1.5">
                <label className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                  Subject (grounded source pool)
                </label>
                <select
                  value={selectedSubjectId}
                  onChange={(e) => setSelectedSubjectId(e.target.value)}
                  className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm"
                >
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                  Exam Question
                </label>
                <Input
                  placeholder="e.g., Explain Third Normal Form (3NF) with an example."
                  value={questionText}
                  onChange={(e) => setQuestionText(e.target.value)}
                />
              </div>

              <div className="rounded-xl border border-dashed border-border bg-muted/30 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-xs font-medium">
                    <FileImage className="h-4 w-4 text-primary" />
                    <span>Handwritten Answer OCR (PNG / JPG / WEBP)</span>
                  </div>
                  <label className="cursor-pointer">
                    <input
                      type="file"
                      accept=".png,.jpg,.jpeg,.webp"
                      className="hidden"
                      onChange={(e) => void handleOcrUpload(e.target.files?.[0] ?? null)}
                    />
                    <span className="inline-flex items-center rounded-lg border border-input bg-background px-3 py-1.5 text-xs font-medium hover:bg-muted">
                      {ocrLoading ? (
                        <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <FileImage className="mr-1.5 h-3.5 w-3.5" />
                      )}
                      {ocrLoading ? "Extracting OCR..." : "Upload Handwritten Photo"}
                    </span>
                  </label>
                </div>
                {originalImageName && (
                  <p className="mt-1.5 text-[11px] text-muted-foreground">
                    Extracted from <strong>{originalImageName}</strong> — review and edit text below before submitting.
                  </p>
                )}
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                  Student Answer ({submissionType})
                </label>
                <textarea
                  rows={6}
                  value={answerText}
                  onChange={(e) => setAnswerText(e.target.value)}
                  placeholder="Write or edit your answer here..."
                  className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                />
              </div>

              {/* Configurable Rubric */}
              <div className="space-y-2 rounded-xl border border-border p-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    Grading Rubric (Total: {totalRubricMarks} marks)
                  </span>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() =>
                      setRubric((prev) => [
                        ...prev,
                        { name: "Additional Criterion", max_marks: 1, description: "" },
                      ])
                    }
                  >
                    <Plus className="mr-1 h-3.5 w-3.5" />
                    Add Criterion
                  </Button>
                </div>
                <div className="space-y-2">
                  {rubric.map((crit, idx) => (
                    <div key={idx} className="flex items-center gap-2">
                      <Input
                        value={crit.name}
                        onChange={(e) =>
                          setRubric((prev) =>
                            prev.map((c, i) => (i === idx ? { ...c, name: e.target.value } : c))
                          )
                        }
                        className="h-8 text-xs"
                      />
                      <Input
                        type="number"
                        min={0.5}
                        max={20}
                        step={0.5}
                        value={crit.max_marks}
                        onChange={(e) =>
                          setRubric((prev) =>
                            prev.map((c, i) =>
                              i === idx ? { ...c, max_marks: Number(e.target.value) || 1 } : c
                            )
                          )
                        }
                        className="h-8 w-20 text-xs"
                      />
                      {rubric.length > 1 && (
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-8 w-8 shrink-0"
                          onClick={() =>
                            setRubric((prev) => prev.filter((_, i) => i !== idx))
                          }
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              <Button
                className="w-full"
                onClick={handleEvaluate}
                disabled={!selectedSubjectId || !questionText.trim() || !answerText.trim() || evaluating}
              >
                {evaluating ? (
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                ) : (
                  <Send className="mr-2 h-4 w-4" />
                )}
                {evaluating ? "Evaluating against course notes..." : "Evaluate Answer"}
              </Button>
            </CardContent>
          </Card>

          {/* Evaluation Result & History */}
          <div className="space-y-6">
            {activeResult?.evaluation ? (
              <Card>
                <CardHeader>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <span className="inline-flex items-center rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                        {activeResult.evaluation.ai_estimate_label}
                      </span>
                      <CardTitle className="mt-2 text-xl">
                        {activeResult.evaluation.total_marks_awarded} / {activeResult.evaluation.max_marks} marks (
                        {activeResult.evaluation.percentage.toFixed(1)}%)
                      </CardTitle>
                    </div>
                    <span className="text-[11px] text-muted-foreground">
                      {activeResult.evaluation.methodology_label}
                    </span>
                  </div>
                  <CardDescription className="pt-1 font-medium text-foreground">
                    Q: {activeResult.question_text}
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="rounded-xl border border-border bg-muted/40 p-3 text-sm">
                    <strong className="block text-xs uppercase tracking-wide text-muted-foreground">
                      Evaluator Reasoning
                    </strong>
                    <p className="mt-1">{activeResult.evaluation.reasoning}</p>
                  </div>

                  <div>
                    <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                      Criterion Breakdown
                    </h4>
                    <div className="space-y-2">
                      {activeResult.evaluation.criterion_scores.map((cs, i) => (
                        <div key={i} className="rounded-lg border border-border p-2.5 text-xs">
                          <div className="flex items-center justify-between font-semibold">
                            <span>{cs.criterion}</span>
                            <span className="text-primary">
                              {cs.marks_awarded} / {cs.max_marks} (AI estimate)
                            </span>
                          </div>
                          <p className="mt-1 text-muted-foreground">{cs.feedback}</p>
                        </div>
                      ))}
                    </div>
                  </div>

                  {activeResult.evaluation.missing_points.length > 0 && (
                    <div>
                      <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-amber-600">
                        Missing Key Points
                      </h4>
                      <ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">
                        {activeResult.evaluation.missing_points.map((pt, i) => (
                          <li key={i}>{pt}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {activeResult.evaluation.factual_issues.length > 0 && (
                    <div>
                      <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-red-600">
                        Factual Issues Detected
                      </h4>
                      <ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">
                        {activeResult.evaluation.factual_issues.map((pt, i) => (
                          <li key={i}>{pt}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {activeResult.evaluation.suggestions.length > 0 && (
                    <div>
                      <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-emerald-600">
                        Improvement Suggestions
                      </h4>
                      <ul className="list-disc space-y-1 pl-5 text-xs text-muted-foreground">
                        {activeResult.evaluation.suggestions.map((pt, i) => (
                          <li key={i}>{pt}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  <div className="rounded-xl border border-border p-3 text-xs">
                    <strong className="flex items-center gap-1.5 text-xs uppercase tracking-wide text-primary">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Model Reference Answer
                    </strong>
                    <p className="mt-1.5 whitespace-pre-wrap leading-relaxed text-muted-foreground">
                      {activeResult.evaluation.model_answer}
                    </p>
                  </div>

                  {activeResult.evaluation.sources.length > 0 && (
                    <div className="flex flex-wrap gap-2">
                      {activeResult.evaluation.sources.map((src, i) => (
                        <span
                          key={i}
                          className="inline-flex items-center gap-1 rounded-lg border border-border bg-muted/40 px-2.5 py-1 text-xs"
                        >
                          <FileText className="h-3.5 w-3.5 text-primary" />
                          {src.document_name} · p.{src.page_number}
                        </span>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>
            ) : (
              <Card>
                <CardContent className="flex flex-col items-center justify-center py-14 text-center">
                  <ClipboardEdit className="mb-3 h-10 w-10 text-muted-foreground" />
                  <h3 className="text-base font-semibold">No Evaluation Selected</h3>
                  <p className="mt-1 max-w-sm text-sm text-muted-foreground">
                    Submit a typed or handwritten answer on the left to see criterion-by-criterion
                    AI estimates and grounded model answers.
                  </p>
                </CardContent>
              </Card>
            )}

            {/* Past Evaluations */}
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <History className="h-4 w-4 text-primary" />
                  Recent Evaluations ({history.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-2">
                {history.length === 0 ? (
                  <p className="text-xs text-muted-foreground">No past evaluations yet.</p>
                ) : (
                  history.map((item) => (
                    <div
                      key={item.id}
                      className="flex items-center justify-between gap-2 rounded-lg border border-border p-2.5 text-xs"
                    >
                      <button
                        type="button"
                        onClick={() => setActiveResult(item)}
                        className="flex-1 text-left hover:text-primary"
                      >
                        <div className="line-clamp-1 font-semibold">{item.question_text}</div>
                        <div className="text-muted-foreground">
                          {item.evaluation
                            ? `${item.evaluation.total_marks_awarded}/${item.evaluation.max_marks} AI estimate`
                            : "Pending"}{" "}
                          · {item.submission_type}
                        </div>
                      </button>

                      {confirmDeleteId === item.id ? (
                        <div className="flex gap-1">
                          <Button
                            size="sm"
                            variant="destructive"
                            onClick={() => void handleDelete(item.id)}
                          >
                            Confirm
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => setConfirmDeleteId(null)}
                          >
                            Cancel
                          </Button>
                        </div>
                      ) : (
                        <Button
                          size="icon"
                          variant="ghost"
                          className="h-7 w-7"
                          onClick={() => setConfirmDeleteId(item.id)}
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      )}
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
