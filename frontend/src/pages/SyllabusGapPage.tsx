import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  FileSearch,
  FileText,
  FileUp,
  HelpCircle,
  Loader2,
  RefreshCw,
  Sparkles,
  Trash2,
} from "lucide-react";

import { AdvancedAiTabs } from "@/components/advanced-ai/AdvancedAiTabs";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { extractApiErrorMessage } from "@/services/api";
import { subjectService } from "@/services/subjectService";
import { syllabusService } from "@/services/syllabusService";
import type { SyllabusAnalysis, TopicExplainResponse } from "@/types/advancedAi";
import type { BankQuestion } from "@/types/studyMaterial";
import type { Subject } from "@/types/subject";

export function SyllabusGapPage() {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState("");
  const [title, setTitle] = useState("");
  const [syllabusText, setSyllabusText] = useState("");

  const [analyses, setAnalyses] = useState<SyllabusAnalysis[]>([]);
  const [active, setActive] = useState<SyllabusAnalysis | null>(null);

  const [topicExplain, setTopicExplain] = useState<TopicExplainResponse | null>(null);
  const [topicQuestions, setTopicQuestions] = useState<{ topic: string; items: BankQuestion[] } | null>(
    null
  );

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [rescanning, setRescanning] = useState(false);
  const [busyTopicId, setBusyTopicId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAnalyses = useCallback(async (subjectId: string) => {
    setError(null);
    try {
      const res = await syllabusService.listAnalyses({
        subject_id: subjectId || undefined,
        page: 1,
        page_size: 20,
      });
      setAnalyses(res.items);
      setActive((prev) =>
        prev && res.items.some((a) => a.id === prev.id)
          ? res.items.find((a) => a.id === prev.id) ?? null
          : res.items[0] ?? null
      );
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
        await loadAnalyses(firstId);
      } catch (err) {
        setError(extractApiErrorMessage(err));
      } finally {
        setLoading(false);
      }
    })();
  }, [loadAnalyses]);

  useEffect(() => {
    if (selectedSubjectId) {
      void loadAnalyses(selectedSubjectId);
    }
  }, [selectedSubjectId, loadAnalyses]);

  const handleAnalyzeText = async () => {
    if (!selectedSubjectId || !title.trim() || !syllabusText.trim()) return;
    setError(null);
    setSubmitting(true);
    try {
      const created = await syllabusService.analyzeText({
        subject_id: selectedSubjectId,
        title: title.trim(),
        syllabus_text: syllabusText.trim(),
      });
      setActive(created);
      setTitle("");
      setSyllabusText("");
      await loadAnalyses(selectedSubjectId);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  const handleAnalyzeFile = async (file: File | null) => {
    if (!file || !selectedSubjectId) return;
    setError(null);
    setUploading(true);
    try {
      const created = await syllabusService.analyzeUpload(
        selectedSubjectId,
        file,
        title.trim() || file.name
      );
      setActive(created);
      setTitle("");
      await loadAnalyses(selectedSubjectId);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setUploading(false);
    }
  };

  const handleRescan = async () => {
    if (!active) return;
    setRescanning(true);
    setError(null);
    try {
      const updated = await syllabusService.rescan(active.id);
      setActive(updated);
      await loadAnalyses(selectedSubjectId);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setRescanning(false);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await syllabusService.deleteAnalysis(id);
      setConfirmDeleteId(null);
      if (active?.id === id) setActive(null);
      await loadAnalyses(selectedSubjectId);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  const handleExplainTopic = async (topicId: string) => {
    setBusyTopicId(topicId);
    setError(null);
    try {
      const res = await syllabusService.explainTopic(topicId);
      setTopicExplain(res);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setBusyTopicId(null);
    }
  };

  const handleGenerateQuestions = async (topicId: string, topicName: string) => {
    setBusyTopicId(topicId);
    setError(null);
    try {
      const res = await syllabusService.generateTopicQuestions(topicId, 3);
      setTopicQuestions({ topic: topicName, items: res.items });
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setBusyTopicId(null);
    }
  };

  const statusChip = (status: string) => {
    if (status === "Covered") {
      return "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300";
    }
    if (status === "Partially covered") {
      return "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300";
    }
    return "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-300";
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Smart Syllabus Gap Detector</h1>
          <p className="text-sm text-muted-foreground">
            Compare your syllabus topics against processed subject documents using semantic embeddings and LLM synonym verification.
          </p>
        </div>
        {active && (
          <span className="inline-flex items-center rounded-full border border-primary/20 bg-primary/10 px-3 py-1 text-xs font-medium text-primary">
            {active.methodology_label}
          </span>
        )}
      </div>

      <AdvancedAiTabs />

      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-red-300 bg-red-50 p-4 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="h-[420px] animate-pulse rounded-xl bg-muted" />
          <div className="h-[420px] animate-pulse rounded-xl bg-muted lg:col-span-2" />
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          {/* Input & Saved Syllabi */}
          <div className="space-y-6">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <FileSearch className="h-4 w-4 text-primary" />
                  Analyze Syllabus
                </CardTitle>
                <CardDescription>
                  Upload a syllabus file (PDF/PPT/DOCX/TXT/Image) or paste curriculum text.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-1.5">
                  <label className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    Subject Scope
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
                    Syllabus Title
                  </label>
                  <Input
                    placeholder="e.g., CS301 Mid-Sem Syllabus"
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                  />
                </div>

                <label className="flex cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-border bg-muted/30 p-3 text-xs font-medium hover:bg-muted/60">
                  <input
                    type="file"
                    accept=".pdf,.ppt,.pptx,.docx,.txt,.png,.jpg,.jpeg,.webp"
                    className="hidden"
                    onChange={(e) => void handleAnalyzeFile(e.target.files?.[0] ?? null)}
                  />
                  {uploading ? (
                    <Loader2 className="h-4 w-4 animate-spin text-primary" />
                  ) : (
                    <FileUp className="h-4 w-4 text-primary" />
                  )}
                  <span>
                    {uploading ? "Extracting & scanning file..." : "Upload Syllabus File"}
                  </span>
                </label>

                <div className="space-y-1.5">
                  <label className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    Or Paste Syllabus Text
                  </label>
                  <textarea
                    rows={5}
                    value={syllabusText}
                    onChange={(e) => setSyllabusText(e.target.value)}
                    placeholder="Unit 1: Backpropagation, Gradient Descent..."
                    className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm"
                  />
                </div>

                <Button
                  className="w-full"
                  onClick={handleAnalyzeText}
                  disabled={!selectedSubjectId || !title.trim() || !syllabusText.trim() || submitting}
                >
                  {submitting && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                  Detect Coverage Gaps
                </Button>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">Saved Scans ({analyses.length})</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2">
                {analyses.length === 0 ? (
                  <p className="text-xs text-muted-foreground">No syllabus scans saved yet.</p>
                ) : (
                  analyses.map((a) => (
                    <div
                      key={a.id}
                      className="flex items-center justify-between gap-2 rounded-lg border border-border p-2.5 text-xs"
                    >
                      <button
                        type="button"
                        onClick={() => setActive(a)}
                        className="flex-1 text-left hover:text-primary"
                      >
                        <div className="font-semibold">{a.title}</div>
                        <div className="text-muted-foreground">
                          {a.coverage_percentage.toFixed(0)}% covered · {a.missing_count} missing
                        </div>
                      </button>
                      {confirmDeleteId === a.id ? (
                        <div className="flex gap-1">
                          <Button
                            size="sm"
                            variant="destructive"
                            onClick={() => void handleDelete(a.id)}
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
                          onClick={() => setConfirmDeleteId(a.id)}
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

          {/* Checklist & Missing Topic Actions */}
          <div className="space-y-6 lg:col-span-2">
            {!active ? (
              <Card>
                <CardContent className="flex flex-col items-center justify-center py-16 text-center">
                  <FileSearch className="mb-3 h-10 w-10 text-muted-foreground" />
                  <h3 className="text-base font-semibold">No Syllabus Scan Selected</h3>
                  <p className="mt-1 max-w-md text-sm text-muted-foreground">
                    Upload or paste a syllabus on the left to identify missing or partially covered topics in this subject.
                  </p>
                </CardContent>
              </Card>
            ) : (
              <>
                <Card>
                  <CardHeader>
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <CardTitle>{active.title}</CardTitle>
                        <CardDescription>
                          {active.subject_name} · Source: {active.source_type.toUpperCase()}
                        </CardDescription>
                      </div>
                      <Button variant="outline" onClick={handleRescan} disabled={rescanning}>
                        {rescanning ? (
                          <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                        ) : (
                          <RefreshCw className="mr-2 h-4 w-4" />
                        )}
                        Re-scan Notes
                      </Button>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                      <div className="rounded-lg border border-border p-3">
                        <div className="text-xs text-muted-foreground">Coverage</div>
                        <div className="text-xl font-bold text-primary">
                          {active.coverage_percentage.toFixed(0)}%
                        </div>
                      </div>
                      <div className="rounded-lg border border-border p-3">
                        <div className="text-xs text-muted-foreground">Covered</div>
                        <div className="text-xl font-bold text-emerald-600">
                          {active.covered_count}
                        </div>
                      </div>
                      <div className="rounded-lg border border-border p-3">
                        <div className="text-xs text-muted-foreground">Partial</div>
                        <div className="text-xl font-bold text-amber-600">
                          {active.partially_covered_count}
                        </div>
                      </div>
                      <div className="rounded-lg border border-border p-3">
                        <div className="text-xs text-muted-foreground">Missing</div>
                        <div className="text-xl font-bold text-red-600">{active.missing_count}</div>
                      </div>
                    </div>

                    <div className="space-y-3">
                      {active.topics.map((topic) => (
                        <div
                          key={topic.id}
                          className="rounded-xl border border-border p-4 transition-colors hover:bg-muted/20"
                        >
                          <div className="flex flex-wrap items-start justify-between gap-3">
                            <div className="space-y-1">
                              <div className="flex flex-wrap items-center gap-2">
                                {topic.unit_label && (
                                  <span className="rounded bg-muted px-2 py-0.5 text-[11px] font-medium">
                                    {topic.unit_label}
                                  </span>
                                )}
                                <h4 className="text-sm font-semibold">{topic.topic_name}</h4>
                                <span
                                  className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${statusChip(
                                    topic.status
                                  )}`}
                                >
                                  {topic.status}
                                </span>
                                <span className="text-[11px] text-muted-foreground">
                                  Sim {(topic.similarity_score * 100).toFixed(0)}% · {topic.verification_method.replace(/_/g, " ")}
                                </span>
                              </div>
                              <p className="text-xs text-muted-foreground">
                                {topic.verification_reason}
                              </p>
                            </div>

                            {topic.status !== "Covered" && (
                              <div className="flex flex-wrap gap-2">
                                <Button
                                  size="sm"
                                  variant="outline"
                                  disabled={busyTopicId === topic.id}
                                  onClick={() => void handleExplainTopic(topic.id)}
                                >
                                  <Sparkles className="mr-1.5 h-3.5 w-3.5" />
                                  Explain
                                </Button>
                                <Button
                                  size="sm"
                                  variant="outline"
                                  disabled={busyTopicId === topic.id}
                                  onClick={() =>
                                    void handleGenerateQuestions(topic.id, topic.topic_name)
                                  }
                                >
                                  <HelpCircle className="mr-1.5 h-3.5 w-3.5" />
                                  Practice MCQs
                                </Button>
                              </div>
                            )}
                          </div>

                          {topic.evidence_chunks.length > 0 && (
                            <div className="mt-2.5 flex flex-wrap gap-2">
                              {topic.evidence_chunks.map((ev, i) => (
                                <span
                                  key={i}
                                  className="inline-flex items-center gap-1 rounded-lg border border-border bg-muted/40 px-2.5 py-1 text-[11px]"
                                >
                                  <FileText className="h-3 w-3 text-primary" />
                                  {ev.document_name} · p.{ev.page_number}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </CardContent>
                </Card>

                {topicExplain && (
                  <Card>
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2 text-base">
                        <Sparkles className="h-4 w-4 text-primary" />
                        Gap Study Guide: {topicExplain.topic_name}
                      </CardTitle>
                      <CardDescription>{topicExplain.methodology_label}</CardDescription>
                    </CardHeader>
                    <CardContent>
                      <p className="whitespace-pre-wrap text-sm leading-relaxed">
                        {topicExplain.explanation}
                      </p>
                    </CardContent>
                  </Card>
                )}

                {topicQuestions && (
                  <Card>
                    <CardHeader>
                      <CardTitle className="flex items-center gap-2 text-base">
                        <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                        Generated Practice Questions for {topicQuestions.topic} (Saved to Bank)
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-3">
                      {topicQuestions.items.map((q, idx) => (
                        <div key={q.id} className="rounded-lg border border-border p-3 text-xs">
                          <div className="font-semibold">
                            {idx + 1}. {q.question_text}
                          </div>
                          {q.options && (
                            <ul className="mt-1.5 grid gap-1 sm:grid-cols-2">
                              {q.options.map((opt, oi) => (
                                <li
                                  key={oi}
                                  className={
                                    opt === q.correct_answer
                                      ? "font-semibold text-emerald-600"
                                      : "text-muted-foreground"
                                  }
                                >
                                  · {opt}
                                </li>
                              ))}
                            </ul>
                          )}
                        </div>
                      ))}
                    </CardContent>
                  </Card>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
