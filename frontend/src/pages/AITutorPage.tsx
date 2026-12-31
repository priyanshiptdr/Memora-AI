import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  BookOpen,
  Bot,
  FileText,
  History,
  Loader2,
  MessageSquarePlus,
  Send,
  Sparkles,
  Trash2,
  User as UserIcon,
} from "lucide-react";

import { DocumentPreviewModal } from "@/components/documents/DocumentPreviewModal";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { extractApiErrorMessage } from "@/services/api";
import { documentService } from "@/services/documentService";
import { ragService } from "@/services/ragService";
import { subjectService } from "@/services/subjectService";
import type { StudyDocument } from "@/types/document";
import type {
  AIConversation,
  AnswerMode,
  ChatMessage,
  SourceReference,
} from "@/types/rag";
import type { Subject } from "@/types/subject";
import { formatShortDate } from "@/utils/format";

const ANSWER_MODE_OPTIONS: Array<{ value: AnswerMode; label: string; hint: string }> = [
  { value: "simple_english", label: "Simple English", hint: "Clear & concise explanation" },
  { value: "hinglish", label: "Hinglish", hint: "Hindi + English conversational style" },
  { value: "exam_3_marks", label: "Exam · 3 Marks", hint: "Crisp definition + 3 points" },
  { value: "exam_5_marks", label: "Exam · 5 Marks", hint: "Structured explanation + example" },
  { value: "exam_7_marks", label: "Exam · 7 Marks", hint: "Detailed headings & derivation" },
];

export function AITutorPage() {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState<string>("");
  const [subjectDocs, setSubjectDocs] = useState<StudyDocument[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [answerMode, setAnswerMode] = useState<AnswerMode>("simple_english");

  const [conversations, setConversations] = useState<AIConversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);

  const [question, setQuestion] = useState("");
  const [loadingInit, setLoadingInit] = useState(true);
  const [loadingThread, setLoadingThread] = useState(false);
  const [sending, setSending] = useState(false);
  const [streamingContent, setStreamingContent] = useState<string | null>(null);
  const [streamingSources, setStreamingSources] = useState<SourceReference[]>([]);
  const [streamingInsufficient, setStreamingInsufficient] = useState(false);

  const [error, setError] = useState<string | null>(null);
  const [historyOpenMobile, setHistoryOpenMobile] = useState(false);

  const [deleteTarget, setDeleteTarget] = useState<AIConversation | null>(null);
  const [deletingConv, setDeletingConv] = useState(false);

  const [previewDoc, setPreviewDoc] = useState<StudyDocument | null>(null);
  const [previewPage, setPreviewPage] = useState<number | null>(null);

  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  const loadConversations = useCallback(async (subjectId: string) => {
    if (!subjectId) {
      setConversations([]);
      return;
    }
    try {
      const res = await ragService.listConversations({
        subject_id: subjectId,
        page: 1,
        page_size: 50,
      });
      setConversations(res.items);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load conversation history."));
    }
  }, []);

  const loadSubjectDocuments = useCallback(async (subjectId: string) => {
    if (!subjectId) {
      setSubjectDocs([]);
      return;
    }
    try {
      const res = await documentService.listDocuments({
        subject_id: subjectId,
        status: "Processed",
        page: 1,
        page_size: 100,
      });
      setSubjectDocs(res.items);
    } catch {
      setSubjectDocs([]);
    }
  }, []);

  useEffect(() => {
    let active = true;
    async function init() {
      setLoadingInit(true);
      try {
        const res = await subjectService.listSubjects({ page: 1, page_size: 100 });
        if (!active) return;
        setSubjects(res.items);
        if (res.items.length > 0) {
          const firstId = res.items[0].id;
          setSelectedSubjectId(firstId);
          await Promise.all([
            loadConversations(firstId),
            loadSubjectDocuments(firstId),
          ]);
        }
      } catch (err) {
        if (active) setError(extractApiErrorMessage(err, "Failed to load subjects."));
      } finally {
        if (active) setLoadingInit(false);
      }
    }
    init();
    return () => {
      active = false;
    };
  }, [loadConversations, loadSubjectDocuments]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streamingContent]);

  async function handleSubjectChange(nextSubjectId: string) {
    setSelectedSubjectId(nextSubjectId);
    setActiveConversationId(null);
    setMessages([]);
    setSelectedDocIds([]);
    setError(null);
    await Promise.all([
      loadConversations(nextSubjectId),
      loadSubjectDocuments(nextSubjectId),
    ]);
  }

  async function handleSelectConversation(conv: AIConversation) {
    setLoadingThread(true);
    setError(null);
    setHistoryOpenMobile(false);
    try {
      const detail = await ragService.getConversation(conv.id);
      setActiveConversationId(detail.conversation.id);
      setAnswerMode(detail.conversation.answer_mode);
      setSelectedDocIds(detail.conversation.selected_document_ids || []);
      setMessages(detail.messages);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to open conversation."));
    } finally {
      setLoadingThread(false);
    }
  }

  function handleNewChat() {
    setActiveConversationId(null);
    setMessages([]);
    setError(null);
    setHistoryOpenMobile(false);
  }

  function toggleDocumentSelection(docId: string) {
    setSelectedDocIds((prev) =>
      prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId]
    );
  }

  async function handleOpenSource(source: SourceReference) {
    setError(null);
    try {
      const localMatch = subjectDocs.find((d) => d.id === source.document_id);
      const doc = localMatch ?? (await documentService.getDocument(source.document_id));
      setPreviewPage(source.page_number);
      setPreviewDoc(doc);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Could not open cited source document."));
    }
  }

  async function handleDeleteConversation() {
    if (!deleteTarget) return;
    setDeletingConv(true);
    try {
      await ragService.deleteConversation(deleteTarget.id);
      if (activeConversationId === deleteTarget.id) {
        setActiveConversationId(null);
        setMessages([]);
      }
      setDeleteTarget(null);
      await loadConversations(selectedSubjectId);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to delete conversation."));
    } finally {
      setDeletingConv(false);
    }
  }

  async function handleSendQuestion(event: FormEvent) {
    event.preventDefault();
    const trimmed = question.trim();
    if (!trimmed || !selectedSubjectId || sending) return;

    setError(null);
    setSending(true);
    setQuestion("");

    const optimisticUserMsg: ChatMessage = {
      id: `temp-${Date.now()}`,
      conversation_id: activeConversationId || "pending",
      role: "user",
      content: trimmed,
      answer_mode: answerMode,
      insufficient_info: false,
      sources: [],
      created_at: new Date().toISOString(),
    };
    setMessages((prev) => [...prev, optimisticUserMsg]);
    setStreamingContent("");
    setStreamingSources([]);
    setStreamingInsufficient(false);

    try {
      await ragService.streamChat(
        {
          subject_id: selectedSubjectId,
          message: trimmed,
          answer_mode: answerMode,
          conversation_id: activeConversationId,
          document_ids: selectedDocIds,
        },
        {
          onMetadata: (meta) => {
            setActiveConversationId(meta.conversation_id);
            setStreamingSources(meta.sources);
            setStreamingInsufficient(meta.insufficient_info);
          },
          onDelta: (delta) => {
            setStreamingContent((prev) => (prev ?? "") + delta);
          },
          onDone: (turn) => {
            setActiveConversationId(turn.conversation.id);
            setMessages((prev) => [
              ...prev.filter((m) => m.id !== optimisticUserMsg.id),
              turn.user_message,
              turn.assistant_message,
            ]);
            setStreamingContent(null);
            setStreamingSources([]);
            setStreamingInsufficient(false);
            loadConversations(selectedSubjectId);
          },
        }
      );
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id !== optimisticUserMsg.id));
      setStreamingContent(null);
      setStreamingSources([]);
      setError(extractApiErrorMessage(err, "Failed to get AI Tutor response."));
    } finally {
      setSending(false);
    }
  }

  if (loadingInit) {
    return (
      <div className="mx-auto max-w-7xl space-y-4">
        <Skeleton className="h-16 w-full rounded-2xl" />
        <Skeleton className="h-[68vh] w-full rounded-2xl" />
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
          <h1 className="text-xl font-bold">Create a Subject First</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Memora AI Tutor isolates answers strictly per subject. Create a subject and upload at least one processed document to start chatting.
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
    <div className="mx-auto flex max-w-7xl flex-col gap-4">
      {/* Header & Controls */}
      <div className="flex flex-col gap-3 rounded-2xl border border-border bg-card p-4 shadow-soft lg:flex-row lg:items-center lg:justify-between">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-primary to-secondary text-white">
            <Bot className="h-5 w-5" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-lg font-bold tracking-tight">AI Document Tutor</h1>
              <span className="inline-flex items-center gap-1 rounded-full bg-primary/10 px-2.5 py-0.5 text-[11px] font-medium text-primary">
                <Sparkles className="h-3 w-3" />
                LLM-based · Grounded RAG
              </span>
            </div>
            <p className="text-xs text-muted-foreground">
              Answers are grounded in your selected subject documents with clickable page citations.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="lg:hidden"
            onClick={() => setHistoryOpenMobile((v) => !v)}
          >
            <History className="h-4 w-4" />
            History ({conversations.length})
          </Button>

          <select
            aria-label="Select subject"
            value={selectedSubjectId}
            onChange={(e) => handleSubjectChange(e.target.value)}
            className="h-9 rounded-lg border border-input bg-background px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
          >
            {subjects.map((sub) => (
              <option key={sub.id} value={sub.id}>
                {sub.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Select answer mode"
            value={answerMode}
            onChange={(e) => setAnswerMode(e.target.value as AnswerMode)}
            className="h-9 rounded-lg border border-input bg-background px-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-ring"
          >
            {ANSWER_MODE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          <Button type="button" variant="outline" size="sm" onClick={handleNewChat}>
            <MessageSquarePlus className="h-4 w-4" />
            New Chat
          </Button>
        </div>
      </div>

      {error && <Alert variant="error" message={error} />}

      <div className="grid gap-4 lg:grid-cols-12">
        {/* History + Document Scope Sidebar */}
        <aside
          className={`space-y-4 lg:col-span-4 xl:col-span-3 ${
            historyOpenMobile ? "block" : "hidden lg:block"
          }`}
        >
          {/* Document Scope Filter */}
          <Card className="p-4">
            <div className="flex items-center justify-between">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                Document Scope ({selectedDocIds.length === 0 ? "All" : selectedDocIds.length})
              </h2>
              {selectedDocIds.length > 0 && (
                <button
                  type="button"
                  onClick={() => setSelectedDocIds([])}
                  className="text-xs font-medium text-primary hover:underline"
                >
                  Clear
                </button>
              )}
            </div>
            <div className="mt-2.5 max-h-40 space-y-1.5 overflow-y-auto">
              {subjectDocs.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  No processed documents in this subject yet.{" "}
                  <Link to={`/subjects/${selectedSubjectId}`} className="text-primary underline">
                    Upload materials
                  </Link>
                </p>
              ) : (
                subjectDocs.map((doc) => (
                  <label
                    key={doc.id}
                    className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-xs hover:bg-muted/60"
                  >
                    <input
                      type="checkbox"
                      checked={selectedDocIds.includes(doc.id)}
                      onChange={() => toggleDocumentSelection(doc.id)}
                      className="h-3.5 w-3.5 rounded border-input accent-primary"
                    />
                    <span className="truncate font-medium">{doc.original_name}</span>
                  </label>
                ))
              )}
            </div>
          </Card>

          {/* Conversation History */}
          <Card className="p-4">
            <div className="mb-2.5 flex items-center justify-between">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                Chat History
              </h2>
              <span className="text-xs text-muted-foreground">{conversations.length}</span>
            </div>
            <div className="max-h-[40vh] space-y-1.5 overflow-y-auto">
              {conversations.length === 0 ? (
                <p className="py-4 text-center text-xs text-muted-foreground">
                  No conversations yet for this subject.
                </p>
              ) : (
                conversations.map((conv) => (
                  <div
                    key={conv.id}
                    className={`group flex items-center justify-between rounded-xl px-2.5 py-2 text-xs transition-colors ${
                      activeConversationId === conv.id
                        ? "bg-primary/10 text-primary"
                        : "hover:bg-muted/70"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => handleSelectConversation(conv)}
                      className="min-w-0 flex-1 text-left"
                    >
                      <p className="truncate font-medium">{conv.title}</p>
                      <p className="mt-0.5 text-[11px] text-muted-foreground">
                        {formatShortDate(conv.updated_at)}
                      </p>
                    </button>
                    <button
                      type="button"
                      aria-label={`Delete ${conv.title}`}
                      onClick={() => setDeleteTarget(conv)}
                      className="ml-2 rounded p-1 text-destructive opacity-70 hover:bg-destructive/10 group-hover:opacity-100"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))
              )}
            </div>
          </Card>
        </aside>

        {/* Main Chat Area */}
        <Card className="flex h-[68vh] flex-col overflow-hidden lg:col-span-8 xl:col-span-9">
          <div className="flex-1 space-y-4 overflow-y-auto p-4 sm:p-6">
            {loadingThread ? (
              <div className="space-y-3">
                <Skeleton className="h-16 w-2/3" />
                <Skeleton className="h-24 w-4/5" />
              </div>
            ) : messages.length === 0 && streamingContent === null ? (
              <div className="flex h-full flex-col items-center justify-center text-center">
                <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-primary/10 text-primary">
                  <Bot className="h-6 w-6" />
                </div>
                <h2 className="text-lg font-semibold">Ask anything from your subject materials</h2>
                <p className="mt-1 max-w-md text-xs text-muted-foreground">
                  Choose Simple English, Hinglish, or Exam-oriented (3, 5, or 7 marks). Every answer cites real pages from your uploaded documents.
                </p>
                {subjectDocs.length === 0 && (
                  <div className="mt-4 inline-flex items-center gap-2 rounded-xl border border-warning/30 bg-warning/10 px-4 py-2 text-xs text-warning">
                    <AlertTriangle className="h-4 w-4 shrink-0" />
                    <span>
                      This subject has 0 processed documents yet — questions will report insufficient material.
                    </span>
                  </div>
                )}
              </div>
            ) : (
              <>
                {messages.map((msg) => (
                  <div
                    key={msg.id}
                    className={`flex gap-3 ${msg.role === "user" ? "justify-end" : "justify-start"}`}
                  >
                    {msg.role === "assistant" && (
                      <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-primary to-secondary text-white">
                        <Bot className="h-4 w-4" />
                      </div>
                    )}

                    <div
                      className={`max-w-[85%] space-y-2.5 rounded-2xl px-4 py-3 text-sm ${
                        msg.role === "user"
                          ? "bg-primary text-primary-foreground"
                          : "border border-border bg-background/80 text-foreground"
                      }`}
                    >
                      {msg.insufficient_info && (
                        <div className="inline-flex items-center gap-1.5 rounded-full bg-warning/15 px-2.5 py-0.5 text-[11px] font-medium text-warning">
                          <AlertTriangle className="h-3 w-3" />
                          Insufficient information in selected material
                        </div>
                      )}

                      <div className="whitespace-pre-wrap leading-relaxed">{msg.content}</div>

                      {msg.role === "assistant" && msg.sources.length > 0 && (
                        <div className="border-t border-border pt-2.5">
                          <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                            Verified Sources
                          </p>
                          <div className="flex flex-wrap gap-1.5">
                            {msg.sources.map((src) => (
                              <button
                                key={src.chunk_id}
                                type="button"
                                onClick={() => handleOpenSource(src)}
                                title={src.excerpt}
                                className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-card px-2.5 py-1 text-xs font-medium text-foreground transition-colors hover:border-primary hover:text-primary"
                              >
                                <FileText className="h-3.5 w-3.5 text-primary" />
                                <span className="max-w-[160px] truncate">{src.document_name}</span>
                                <span className="text-muted-foreground">p.{src.page_number}</span>
                              </button>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>

                    {msg.role === "user" && (
                      <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-muted text-foreground">
                        <UserIcon className="h-4 w-4" />
                      </div>
                    )}
                  </div>
                ))}

                {streamingContent !== null && (
                  <div className="flex gap-3 justify-start">
                    <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-primary to-secondary text-white">
                      <Bot className="h-4 w-4" />
                    </div>
                    <div className="max-w-[85%] space-y-2.5 rounded-2xl border border-border bg-background/80 px-4 py-3 text-sm">
                      {streamingInsufficient && (
                        <div className="inline-flex items-center gap-1.5 rounded-full bg-warning/15 px-2.5 py-0.5 text-[11px] font-medium text-warning">
                          <AlertTriangle className="h-3 w-3" />
                          Insufficient information in selected material
                        </div>
                      )}
                      <div className="whitespace-pre-wrap leading-relaxed">
                        {streamingContent || "Thinking..."}
                      </div>
                      {streamingSources.length > 0 && (
                        <div className="flex flex-wrap gap-1.5 border-t border-border pt-2">
                          {streamingSources.map((src) => (
                            <span
                              key={src.chunk_id}
                              className="inline-flex items-center gap-1 rounded-lg border border-border bg-card px-2 py-0.5 text-xs text-muted-foreground"
                            >
                              <FileText className="h-3 w-3 text-primary" />
                              {src.document_name} · p.{src.page_number}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </>
            )}
            <div ref={messagesEndRef} />
          </div>

          {/* Input Bar */}
          <form
            onSubmit={handleSendQuestion}
            className="flex items-end gap-2 border-t border-border bg-card p-3 sm:p-4"
          >
            <textarea
              rows={2}
              placeholder="Ask a question about your subject notes..."
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSendQuestion(e);
                }
              }}
              disabled={sending}
              className="flex-1 resize-none rounded-xl border border-input bg-background px-3.5 py-2.5 text-sm text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
            <Button type="submit" disabled={sending || !question.trim()}>
              {sending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Send className="h-4 w-4" />
              )}
              <span className="hidden sm:inline">Send</span>
            </Button>
          </form>
        </Card>
      </div>

      <DocumentPreviewModal
        document={previewDoc}
        initialPage={previewPage}
        onClose={() => {
          setPreviewDoc(null);
          setPreviewPage(null);
        }}
      />

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        title="Delete Conversation?"
        description={`Delete "${deleteTarget?.title}" and all its messages?`}
        confirmLabel="Delete"
        loading={deletingConv}
        onConfirm={handleDeleteConversation}
      />
    </div>
  );
}
