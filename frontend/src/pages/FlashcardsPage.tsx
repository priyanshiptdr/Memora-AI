import { FormEvent, useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import * as Dialog from "@radix-ui/react-dialog";
import {
  BookOpen,
  CheckCircle2,
  Edit3,
  Layers,
  Loader2,
  Plus,
  RotateCw,
  Search,
  Sparkles,
  Star,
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
import { flashcardService } from "@/services/flashcardService";
import { subjectService } from "@/services/subjectService";
import type { Flashcard, FlashcardRating } from "@/types/flashcardQuiz";
import type { Subject } from "@/types/subject";
import { formatShortDate } from "@/utils/format";

type FilterTab = "due" | "all" | "favorites" | "mastered";

export function FlashcardsPage() {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState("");
  const [tab, setTab] = useState<FilterTab>("due");
  const [search, setSearch] = useState("");

  const [cards, setCards] = useState<Flashcard[]>([]);
  const [total, setTotal] = useState(0);
  const [dueCount, setDueCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Active review card index & flip state
  const [studyIndex, setStudyIndex] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const [ratingSubmitting, setRatingSubmitting] = useState(false);

  // Create / Edit custom card modal
  const [cardModalOpen, setCardModalOpen] = useState(false);
  const [editingCard, setEditingCard] = useState<Flashcard | null>(null);
  const [front, setFront] = useState("");
  const [back, setBack] = useState("");
  const [topic, setTopic] = useState("General");
  const [savingCard, setSavingCard] = useState(false);

  // AI Generate modal
  const [genOpen, setGenOpen] = useState(false);
  const [genCount, setGenCount] = useState(8);
  const [genTopic, setGenTopic] = useState("");
  const [generating, setGenerating] = useState(false);

  const [deleteTarget, setDeleteTarget] = useState<Flashcard | null>(null);
  const [deleting, setDeleting] = useState(false);

  const fetchCards = useCallback(async (subjectId: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await flashcardService.list({
        subject_id: subjectId || undefined,
        due_only: tab === "due",
        favorites_only: tab === "favorites",
        status: tab === "mastered" ? "mastered" : undefined,
        search: search.trim() || undefined,
        page: 1,
        page_size: 100,
      });
      setCards(res.items);
      setTotal(res.total);
      setDueCount(res.due_count);
      setStudyIndex(0);
      setFlipped(false);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load flashcards."));
    } finally {
      setLoading(false);
    }
  }, [search, tab]);

  useEffect(() => {
    let active = true;
    async function init() {
      try {
        const subRes = await subjectService.listSubjects({ page: 1, page_size: 100 });
        if (!active) return;
        setSubjects(subRes.items);
        if (subRes.items.length > 0) {
          setSelectedSubjectId(subRes.items[0].id);
        } else {
          setLoading(false);
        }
      } catch (err) {
        if (active) {
          setError(extractApiErrorMessage(err, "Failed to load subjects."));
          setLoading(false);
        }
      }
    }
    init();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (selectedSubjectId) {
      fetchCards(selectedSubjectId);
    }
  }, [fetchCards, selectedSubjectId]);

  const activeCard = cards[studyIndex] ?? null;

  async function handleRate(rating: FlashcardRating) {
    if (!activeCard || ratingSubmitting) return;
    setRatingSubmitting(true);
    setError(null);
    try {
      await flashcardService.review(activeCard.id, rating);
      await fetchCards(selectedSubjectId);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Could not record flashcard review."));
    } finally {
      setRatingSubmitting(false);
    }
  }

  async function handleToggleFavorite(card: Flashcard) {
    try {
      const updated = await flashcardService.update(card.id, {
        is_favorite: !card.is_favorite,
      });
      setCards((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to update favorite."));
    }
  }

  async function handleToggleMastered(card: Flashcard) {
    const nextStatus = card.status === "mastered" ? "learning" : "mastered";
    try {
      const updated = await flashcardService.update(card.id, { status: nextStatus });
      setCards((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to update mastery status."));
    }
  }

  async function handleSaveCustomCard(event: FormEvent) {
    event.preventDefault();
    if (!front.trim() || !back.trim() || !selectedSubjectId) return;
    setSavingCard(true);
    setError(null);
    try {
      if (editingCard) {
        await flashcardService.update(editingCard.id, {
          front: front.trim(),
          back: back.trim(),
          topic: topic.trim() || "General",
        });
      } else {
        await flashcardService.create({
          subject_id: selectedSubjectId,
          front: front.trim(),
          back: back.trim(),
          topic: topic.trim() || "General",
        });
      }
      setCardModalOpen(false);
      await fetchCards(selectedSubjectId);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Could not save flashcard."));
    } finally {
      setSavingCard(false);
    }
  }

  async function handleGenerateCards(event: FormEvent) {
    event.preventDefault();
    if (!selectedSubjectId) return;
    setGenerating(true);
    setError(null);
    try {
      await flashcardService.generate({
        subject_id: selectedSubjectId,
        count: genCount,
        focus_topic: genTopic.trim() || null,
      });
      setGenOpen(false);
      setTab("due");
      await fetchCards(selectedSubjectId);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Could not auto-generate flashcards."));
    } finally {
      setGenerating(false);
    }
  }

  async function handleDelete() {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await flashcardService.delete(deleteTarget.id);
      setDeleteTarget(null);
      await fetchCards(selectedSubjectId);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to delete flashcard."));
    } finally {
      setDeleting(false);
    }
  }

  if (!loading && subjects.length === 0) {
    return (
      <div className="mx-auto max-w-2xl py-10">
        <Card className="p-8 text-center">
          <BookOpen className="mx-auto mb-3 h-10 w-10 text-primary" />
          <h1 className="text-xl font-bold">Create a Subject First</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Create a subject to build custom flashcards or auto-generate SM-2 decks from your notes.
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
    <div className="mx-auto max-w-6xl space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 rounded-2xl border border-border bg-card p-5 shadow-soft sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-bold tracking-tight">Spaced Repetition Flashcards</h1>
            <span className="rounded-full bg-primary/10 px-2.5 py-0.5 text-[11px] font-medium text-primary">
              Rule-based · SM-2
            </span>
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            Daily due queue powered by simplified SM-2 scheduling (Hard resets, Medium/Easy grow intervals).
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Select subject"
            value={selectedSubjectId}
            onChange={(e) => setSelectedSubjectId(e.target.value)}
            className="h-9 rounded-lg border border-input bg-background px-3 text-sm"
          >
            {subjects.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>

          <Button type="button" variant="outline" size="sm" onClick={() => setGenOpen(true)}>
            <Sparkles className="h-4 w-4" />
            Auto-Generate
          </Button>
          <Button
            type="button"
            size="sm"
            onClick={() => {
              setEditingCard(null);
              setFront("");
              setBack("");
              setTopic("General");
              setCardModalOpen(true);
            }}
          >
            <Plus className="h-4 w-4" />
            New Card
          </Button>
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap gap-1.5 rounded-xl border border-border bg-card p-1 text-xs font-medium">
          {(
            [
              { id: "due", label: `Due Today (${dueCount})` },
              { id: "all", label: "All Cards" },
              { id: "favorites", label: "Favorites" },
              { id: "mastered", label: "Mastered" },
            ] as const
          ).map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`rounded-lg px-3 py-1.5 transition-colors ${
                tab === item.id ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="relative w-full sm:w-64">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            type="search"
            placeholder="Search cards or topics..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="h-9 pl-9 text-xs"
          />
        </div>
      </div>

      {error && <Alert variant="error" message={error} />}

      {loading ? (
        <Skeleton className="h-72 w-full rounded-2xl" />
      ) : cards.length === 0 ? (
        <Card className="border-dashed py-12 text-center">
          <CardHeader className="items-center">
            <Layers className="h-10 w-10 text-muted-foreground" />
            <CardTitle className="mt-2">
              {tab === "due" ? "No cards due right now" : "No flashcards found"}
            </CardTitle>
            <CardDescription>
              {tab === "due"
                ? "Great work! Switch to All Cards, add a custom card, or auto-generate from your materials."
                : "Create a custom flashcard or auto-generate cards from processed subject documents."}
            </CardDescription>
          </CardHeader>
        </Card>
      ) : (
        <>
          {/* Interactive Flip Card */}
          {activeCard && (
            <Card className="overflow-hidden border-primary/20">
              <div className="flex items-center justify-between border-b border-border bg-muted/30 px-5 py-3 text-xs">
                <div className="flex items-center gap-2">
                  <span className="rounded-md bg-primary/10 px-2 py-0.5 font-semibold text-primary">
                    {activeCard.topic}
                  </span>
                  <span className="text-muted-foreground">
                    Card {studyIndex + 1} of {cards.length} · Interval {activeCard.interval_days}d · EF{" "}
                    {activeCard.ease_factor.toFixed(2)}
                  </span>
                </div>
                <div className="flex items-center gap-1">
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label="Toggle favorite"
                    onClick={() => handleToggleFavorite(activeCard)}
                  >
                    <Star
                      className={`h-4 w-4 ${
                        activeCard.is_favorite ? "fill-warning text-warning" : "text-muted-foreground"
                      }`}
                    />
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => handleToggleMastered(activeCard)}
                  >
                    <CheckCircle2
                      className={`h-4 w-4 ${
                        activeCard.status === "mastered" ? "text-success" : "text-muted-foreground"
                      }`}
                    />
                    {activeCard.status === "mastered" ? "Mastered" : "Mark Mastered"}
                  </Button>
                </div>
              </div>

              <button
                type="button"
                onClick={() => setFlipped((f) => !f)}
                className="flex min-h-[210px] w-full flex-col items-center justify-center p-8 text-center transition-colors hover:bg-muted/20 focus:outline-none"
              >
                <span className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                  {flipped ? "Answer (Back)" : "Prompt (Front) · Click to flip"}
                </span>
                <p className="max-w-2xl text-lg font-medium leading-relaxed text-foreground">
                  {flipped ? activeCard.back : activeCard.front}
                </p>
              </button>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border bg-muted/20 px-5 py-3.5">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setFlipped((f) => !f)}
                >
                  <RotateCw className="h-3.5 w-3.5" />
                  Flip Card
                </Button>

                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={ratingSubmitting}
                    onClick={() => handleRate("Hard")}
                    className="border-destructive/40 text-destructive hover:bg-destructive/10"
                  >
                    Hard (Reset · 1d)
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={ratingSubmitting}
                    onClick={() => handleRate("Medium")}
                    className="border-warning/40 text-warning hover:bg-warning/10"
                  >
                    Medium (Good)
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    disabled={ratingSubmitting}
                    onClick={() => handleRate("Easy")}
                  >
                    Easy (Boost)
                  </Button>
                </div>

                <div className="flex items-center gap-1.5">
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    disabled={studyIndex <= 0}
                    onClick={() => {
                      setStudyIndex((i) => i - 1);
                      setFlipped(false);
                    }}
                  >
                    Prev
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    disabled={studyIndex >= cards.length - 1}
                    onClick={() => {
                      setStudyIndex((i) => i + 1);
                      setFlipped(false);
                    }}
                  >
                    Next
                  </Button>
                </div>
              </div>
            </Card>
          )}

          {/* Deck Table */}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {cards.map((card, idx) => (
              <Card
                key={card.id}
                className={`flex flex-col justify-between transition-colors ${
                  idx === studyIndex ? "border-primary/50" : ""
                }`}
              >
                <CardHeader className="space-y-2 pb-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate rounded-md bg-muted px-2 py-0.5 text-[11px] font-medium">
                      {card.topic}
                    </span>
                    <div className="flex items-center gap-1">
                      <button
                        type="button"
                        onClick={() => handleToggleFavorite(card)}
                        aria-label="Favorite card"
                        className="rounded p-1 hover:bg-muted"
                      >
                        <Star
                          className={`h-3.5 w-3.5 ${
                            card.is_favorite ? "fill-warning text-warning" : "text-muted-foreground"
                          }`}
                        />
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setEditingCard(card);
                          setFront(card.front);
                          setBack(card.back);
                          setTopic(card.topic);
                          setCardModalOpen(true);
                        }}
                        aria-label="Edit card"
                        className="rounded p-1 text-muted-foreground hover:bg-muted"
                      >
                        <Edit3 className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setDeleteTarget(card)}
                        aria-label="Delete card"
                        className="rounded p-1 text-destructive hover:bg-destructive/10"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setStudyIndex(idx);
                      setFlipped(false);
                    }}
                    className="text-left text-sm font-semibold hover:text-primary line-clamp-2"
                  >
                    {card.front}
                  </button>
                </CardHeader>
                <CardContent className="flex items-center justify-between pt-2 text-[11px] text-muted-foreground">
                  <span>Due: {formatShortDate(card.due_date)}</span>
                  <span
                    className={
                      card.status === "mastered" ? "font-semibold text-success" : ""
                    }
                  >
                    {card.status === "mastered" ? "Mastered" : `${card.interval_days}d interval`}
                  </span>
                </CardContent>
              </Card>
            ))}
          </div>
          <p className="text-xs text-muted-foreground">Showing {cards.length} of {total} cards.</p>
        </>
      )}

      {/* Custom Flashcard Dialog */}
      <Dialog.Root open={cardModalOpen} onOpenChange={setCardModalOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-2xl border border-border bg-card p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <Dialog.Title className="text-lg font-semibold">
                {editingCard ? "Edit Flashcard" : "New Flashcard"}
              </Dialog.Title>
              <Dialog.Close asChild>
                <button type="button" className="rounded p-1 hover:bg-muted" aria-label="Close">
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>
            <form onSubmit={handleSaveCustomCard} className="mt-4 space-y-3.5">
              <div className="space-y-1">
                <Label htmlFor="fc-topic">Topic</Label>
                <Input id="fc-topic" value={topic} onChange={(e) => setTopic(e.target.value)} />
              </div>
              <div className="space-y-1">
                <Label htmlFor="fc-front">Front (Question / Term)</Label>
                <textarea
                  id="fc-front"
                  rows={2}
                  value={front}
                  onChange={(e) => setFront(e.target.value)}
                  className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="fc-back">Back (Answer)</Label>
                <textarea
                  id="fc-back"
                  rows={3}
                  value={back}
                  onChange={(e) => setBack(e.target.value)}
                  className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <Button type="button" variant="outline" onClick={() => setCardModalOpen(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={savingCard}>
                  {savingCard ? <Loader2 className="h-4 w-4 animate-spin" /> : "Save"}
                </Button>
              </div>
            </form>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      {/* Auto-Generate Dialog */}
      <Dialog.Root open={genOpen} onOpenChange={setGenOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-2xl border border-border bg-card p-6 shadow-xl">
            <div className="flex items-center justify-between">
              <Dialog.Title className="text-lg font-semibold">Auto-Generate Flashcards</Dialog.Title>
              <Dialog.Close asChild>
                <button type="button" className="rounded p-1 hover:bg-muted" aria-label="Close">
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>
            <Dialog.Description className="mt-1 text-xs text-muted-foreground">
              LLM-based generation grounded in processed documents for this subject.
            </Dialog.Description>
            <form onSubmit={handleGenerateCards} className="mt-4 space-y-3.5">
              <div className="space-y-1">
                <Label htmlFor="gen-count">Number of Cards (1–20)</Label>
                <Input
                  id="gen-count"
                  type="number"
                  min={1}
                  max={20}
                  value={genCount}
                  onChange={(e) => setGenCount(Math.min(20, Math.max(1, Number(e.target.value) || 1)))}
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="gen-topic">Focus Topic (optional)</Label>
                <Input
                  id="gen-topic"
                  placeholder="e.g. Graph Traversal"
                  value={genTopic}
                  onChange={(e) => setGenTopic(e.target.value)}
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <Button type="button" variant="outline" onClick={() => setGenOpen(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={generating}>
                  {generating ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Generating...
                    </>
                  ) : (
                    "Generate Cards"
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
        title="Delete Flashcard?"
        description="Permanently delete this flashcard?"
        confirmLabel="Delete"
        loading={deleting}
        onConfirm={handleDelete}
      />
    </div>
  );
}
