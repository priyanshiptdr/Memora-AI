"""Rule-based adaptive learning path engine combining Knowledge Graph prerequisites and Phase 6 performance."""

import uuid

import networkx as nx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationAppError
from app.models.analytics import TopicPerformance
from app.models.document import Document
from app.models.knowledge_graph import KnowledgeNode, KnowledgeRelationship
from app.models.learning_path import LearningPath
from app.models.rag import DocumentChunk
from app.schemas.learning_path import (
    DifficultyLevel,
    LearningPathResponse,
    LearningPathStepResponse,
    LearningResourceRef,
    LearningStepStatus,
)
from app.services import ml_service
from app.services.analytics_service import normalize_topic_name
from app.services.subject_service import get_owned_subject
from app.services.unit_service import get_owned_unit

DEFAULT_MASTERY_THRESHOLD = 70.0


def _difficulty_for_mastery(mastery: float, attempts: int) -> DifficultyLevel:
    if attempts == 0 or mastery < 45.0:
        return "easy"
    if mastery < 75.0:
        return "medium"
    return "hard"


def _resolve_chunk_resources(
    db: Session,
    *,
    user_id: uuid.UUID,
    subject_id: uuid.UUID,
    chunk_ids: list[str],
    topic_name: str,
) -> list[dict]:
    """Resolve real document citations from chunk IDs or matching processed chunks."""
    rows = []
    parsed_ids: list[uuid.UUID] = []
    for raw_id in chunk_ids[:5]:
        try:
            parsed_ids.append(uuid.UUID(str(raw_id)))
        except ValueError:
            continue

    if parsed_ids:
        rows = db.execute(
            select(
                DocumentChunk.id,
                DocumentChunk.document_id,
                Document.original_name,
                DocumentChunk.page_number,
                DocumentChunk.content,
            )
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.id.in_(parsed_ids),
                DocumentChunk.user_id == user_id,
                DocumentChunk.subject_id == subject_id,
                Document.user_id == user_id,
                Document.subject_id == subject_id,
                Document.status == "Processed",
            )
        ).all()

    if not rows:
        # Fallback: locate processed chunks in the user's subject mentioning this topic
        rows = db.execute(
            select(
                DocumentChunk.id,
                DocumentChunk.document_id,
                Document.original_name,
                DocumentChunk.page_number,
                DocumentChunk.content,
            )
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.user_id == user_id,
                DocumentChunk.subject_id == subject_id,
                Document.user_id == user_id,
                Document.subject_id == subject_id,
                Document.status == "Processed",
                DocumentChunk.content.ilike(f"%{topic_name}%"),
            )
            .limit(3)
        ).all()

    refs: list[dict] = []
    seen: set[tuple[str, int]] = set()
    for cid, doc_id, doc_name, page_no, content in rows:
        key = (str(doc_id), int(page_no))
        if key in seen:
            continue
        seen.add(key)
        refs.append(
            {
                "document_id": str(doc_id),
                "document_name": doc_name,
                "page_number": int(page_no),
                "chunk_id": str(cid),
                "snippet": (content or "")[:200],
            }
        )
    return refs


def _build_step_response(
    row: LearningPath,
    *,
    ml_active: bool = False,
    mastery_map: dict[tuple[uuid.UUID, str], float] | None = None,
    forget_map: dict[tuple[uuid.UUID, str], float] | None = None,
) -> LearningPathStepResponse:
    sig_key = (row.subject_id, row.topic_key)
    has_signal = ml_active and bool(
        (mastery_map and sig_key in mastery_map) or (forget_map and sig_key in forget_map)
    )
    m_prob = mastery_map.get(sig_key) if mastery_map and has_signal else None
    f_risk = forget_map.get(sig_key) if forget_map and has_signal else None
    return LearningPathStepResponse(
        id=row.id,
        subject_id=row.subject_id,
        unit_id=row.unit_id,
        topic_key=row.topic_key,
        topic_name=row.topic_name,
        step_order=row.step_order,
        status=row.status,  # type: ignore[arg-type]
        mastery_score=float(row.mastery_score),
        attempts=int(row.attempts),
        prerequisite_topics=list(row.prerequisite_topics or []),
        is_unlocked=bool(row.is_unlocked),
        recommended_difficulty=row.recommended_difficulty,  # type: ignore[arg-type]
        why_explanation=row.why_explanation,
        resources=[LearningResourceRef.model_validate(r) for r in (row.resources or [])],
        updated_at=row.updated_at,
        ml_mastery_probability=m_prob,
        ml_forgetting_risk=f_risk,
        prediction_label="ML prediction" if has_signal else "Rule-based",
    )


def generate_learning_path(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID,
    unit_id: uuid.UUID | None = None,
    mastery_threshold: float = DEFAULT_MASTERY_THRESHOLD,
    use_ml_signals: bool = True,
) -> LearningPathResponse:
    """Compute and persist a rule-based adaptive learning path scoped to user_id and subject_id."""
    subject = get_owned_subject(db, user_id, subject_id)
    if unit_id is not None:
        get_owned_unit(db, user_id, subject_id, unit_id)

    node_filters = [
        KnowledgeNode.user_id == user_id,
        KnowledgeNode.subject_id == subject_id,
    ]
    if unit_id is not None:
        node_filters.append(KnowledgeNode.unit_id == unit_id)

    nodes = list(db.scalars(select(KnowledgeNode).where(*node_filters)))
    node_ids = {n.id for n in nodes}

    rel_rows = list(
        db.scalars(
            select(KnowledgeRelationship).where(
                KnowledgeRelationship.user_id == user_id,
                KnowledgeRelationship.subject_id == subject_id,
                KnowledgeRelationship.relation_type == "prerequisite_of",
            )
        )
    )

    perf_rows = list(
        db.scalars(
            select(TopicPerformance).where(
                TopicPerformance.user_id == user_id,
                TopicPerformance.subject_id == subject_id,
            )
        )
    )
    perf_by_key: dict[str, TopicPerformance] = {}
    for perf in perf_rows:
        t_key, _ = normalize_topic_name(perf.topic)
        perf_by_key[t_key] = perf
        perf_by_key[perf.topic_key] = perf

    if not nodes and not perf_rows:
        raise ValidationAppError(
            "No Knowledge Graph concepts or quiz performance data exist for this subject yet. "
            "Generate a Knowledge Graph or complete a quiz first."
        )

    # Map nodes cleanly by normalized topic key
    key_to_display: dict[str, str] = {}
    key_to_unit: dict[str, uuid.UUID | None] = {}
    key_to_chunk_ids: dict[str, list[str]] = {}
    node_id_to_key: dict[uuid.UUID, str] = {}

    for node in nodes:
        t_key, display = normalize_topic_name(node.name)
        node_id_to_key[node.id] = t_key
        key_to_display.setdefault(t_key, node.name or display)
        if t_key not in key_to_unit:
            key_to_unit[t_key] = node.unit_id
        existing_cids = key_to_chunk_ids.setdefault(t_key, [])
        for cid in node.source_chunk_ids or []:
            if cid not in existing_cids:
                existing_cids.append(cid)

    if unit_id is None:
        for perf in perf_rows:
            t_key, display = normalize_topic_name(perf.topic)
            key_to_display.setdefault(t_key, perf.topic or display)
            key_to_unit.setdefault(t_key, None)
            key_to_chunk_ids.setdefault(t_key, [])

    G = nx.DiGraph()
    for t_key in key_to_display:
        G.add_node(t_key)

    for rel in rel_rows:
        if unit_id is not None and (rel.source_node_id not in node_ids or rel.target_node_id not in node_ids):
            continue
        src_key = node_id_to_key.get(rel.source_node_id)
        tgt_key = node_id_to_key.get(rel.target_node_id)
        if src_key and tgt_key and src_key != tgt_key:
            G.add_edge(src_key, tgt_key)

    # Break cycles deterministically if LLM extracted circular prerequisites
    while not nx.is_directed_acyclic_graph(G):
        cycle = next(nx.simple_cycles(G), None)
        if not cycle:
            break
        G.remove_edge(cycle[-1], cycle[0])

    topo_order = list(nx.topological_sort(G))

    mastery_by_key: dict[str, tuple[float, int]] = {}
    for t_key in topo_order:
        perf = perf_by_key.get(t_key)
        if perf is not None and perf.attempts > 0:
            score = (
                float(perf.weighted_score)
                if perf.weighted_score and perf.weighted_score > 0
                else float(perf.accuracy)
            )
            mastery_by_key[t_key] = (round(score, 2), int(perf.attempts))
        else:
            mastery_by_key[t_key] = (0.0, 0)

    # Identify weak attempted topics whose prerequisites are not yet mastered -> elevate those prerequisites
    weak_dependent_needs: dict[str, list[str]] = {}
    for t_key in topo_order:
        score, attempts = mastery_by_key[t_key]
        if attempts > 0 and score < mastery_threshold:
            for prereq_key in nx.ancestors(G, t_key):
                p_score, p_attempts = mastery_by_key[prereq_key]
                if p_attempts == 0 or p_score < mastery_threshold:
                    weak_dependent_needs.setdefault(prereq_key, []).append(key_to_display[t_key])

    # Clear existing path rows for this user + subject before persisting refreshed path
    db.execute(
        delete(LearningPath).where(
            LearningPath.user_id == user_id,
            LearningPath.subject_id == subject_id,
        )
    )
    db.flush()

    created_rows: list[LearningPath] = []
    # Sort unlocked unmet-prerequisite helpers first while keeping topological dependencies intact
    remaining_order = list(topo_order)
    priority_boost: dict[str, int] = {}
    for idx, t_key in enumerate(remaining_order):
        score, attempts = mastery_by_key[t_key]
        prereqs = list(G.predecessors(t_key))
        unmet = [
            p for p in prereqs if mastery_by_key[p][1] == 0 or mastery_by_key[p][0] < mastery_threshold
        ]
        is_mastered = attempts > 0 and score >= mastery_threshold
        if not unmet and not is_mastered and t_key in weak_dependent_needs:
            priority_boost[t_key] = 0
        elif not unmet and not is_mastered:
            priority_boost[t_key] = 1
        elif unmet:
            priority_boost[t_key] = 2
        else:
            priority_boost[t_key] = 3

    # Build final step order respecting DAG constraints via lexicographical topological sort
    ml_active = False
    mastery_map: dict[tuple[uuid.UUID, str], float] = {}
    forget_map: dict[tuple[uuid.UUID, str], float] = {}
    if use_ml_signals:
        ml_active, mastery_map, forget_map = ml_service.get_topic_signal_maps(
            db, user_id=user_id, subject_id=subject_id
        )

    ordered_keys = list(
        nx.lexicographical_topological_sort(
            G,
            key=lambda k: (
                priority_boost.get(k, 2),
                -forget_map.get((subject_id, k), 0.0) if ml_active else 0.0,
                topo_order.index(k),
            ),
        )
    )

    next_recommended_assigned = False
    next_topic_name: str | None = None
    next_topic_reason: str | None = None

    for step_idx, t_key in enumerate(ordered_keys, start=1):
        display_name = key_to_display[t_key]
        score, attempts = mastery_by_key[t_key]
        direct_prereq_keys = list(G.predecessors(t_key))
        direct_prereq_names = [key_to_display[p] for p in direct_prereq_keys]
        unmet_prereq_names = [
            key_to_display[p]
            for p in direct_prereq_keys
            if mastery_by_key[p][1] == 0 or mastery_by_key[p][0] < mastery_threshold
        ]

        is_unlocked = len(unmet_prereq_names) == 0
        difficulty = _difficulty_for_mastery(score, attempts)

        status: LearningStepStatus
        if not is_unlocked:
            status = "locked"
            if attempts > 0 and score < mastery_threshold:
                why = (
                    f"Locked: your current mastery in {display_name} is {score:.0f}% (below {mastery_threshold:.0f}%), "
                    f"and prerequisite(s) {', '.join(unmet_prereq_names)} must reach {mastery_threshold:.0f}% mastery first."
                )
            else:
                why = (
                    f"Locked until prerequisite(s) {', '.join(unmet_prereq_names)} reach at least "
                    f"{mastery_threshold:.0f}% mastery."
                )
        elif attempts > 0 and score >= mastery_threshold:
            status = "mastered"
            why = (
                f"Mastered at {score:.0f}% across {attempts} attempt(s), clearing the {mastery_threshold:.0f}% threshold. "
                f"Recommended challenge level: {difficulty}."
            )
        else:
            if not next_recommended_assigned:
                status = "recommended"
                next_recommended_assigned = True
                next_topic_name = display_name
                if t_key in weak_dependent_needs:
                    dependents = ", ".join(dict.fromkeys(weak_dependent_needs[t_key]))
                    why = (
                        f"Recommended first: master {display_name} ({score:.0f}% across {attempts} attempt(s)) "
                        f"to unlock {dependents} where extra foundation is needed."
                    )
                elif attempts > 0:
                    why = (
                        f"Recommended next: all prerequisites are satisfied and your accuracy in {display_name} "
                        f"is {score:.0f}% (target {mastery_threshold:.0f}%). Practice at {difficulty} difficulty."
                    )
                else:
                    why = (
                        f"Recommended next foundational topic: no unmet prerequisites. "
                        f"Start at {difficulty} difficulty."
                    )
                next_topic_reason = why
            else:
                status = "in_progress" if attempts > 0 else "recommended"
                if attempts > 0:
                    why = (
                        f"In progress at {score:.0f}% across {attempts} attempt(s). "
                        f"Reach {mastery_threshold:.0f}% at {difficulty} difficulty to unlock downstream concepts."
                    )
                else:
                    why = (
                        f"Unlocked and ready after completing earlier steps. Start with {difficulty} practice."
                    )

        resources = _resolve_chunk_resources(
            db,
            user_id=user_id,
            subject_id=subject_id,
            chunk_ids=key_to_chunk_ids.get(t_key, []),
            topic_name=display_name,
        )

        row = LearningPath(
            user_id=user_id,
            subject_id=subject_id,
            unit_id=key_to_unit.get(t_key),
            topic_key=t_key,
            topic_name=display_name,
            step_order=step_idx,
            status=status,
            mastery_score=score,
            attempts=attempts,
            prerequisite_topics=direct_prereq_names,
            is_unlocked=is_unlocked,
            recommended_difficulty=difficulty,
            why_explanation=why,
            resources=resources,
        )
        db.add(row)
        created_rows.append(row)

    db.commit()
    for row in created_rows:
        db.refresh(row)

    steps = [
        _build_step_response(
            r, ml_active=ml_active, mastery_map=mastery_map, forget_map=forget_map
        )
        for r in created_rows
    ]
    any_ml = any(s.prediction_label == "ML prediction" for s in steps)
    return LearningPathResponse(
        subject_id=subject.id,
        subject_name=subject.name,
        unit_id=unit_id,
        mastery_threshold=mastery_threshold,
        methodology_label=(
            "Rule-based adaptive engine + Phase 9 ML mastery/forgetting signal"
            if any_ml
            else "Rule-based adaptive engine (NetworkX prerequisite graph + TopicPerformance mastery)"
        ),
        ml_signals_active=any_ml,
        next_recommended_topic=next_topic_name,
        next_recommended_reason=next_topic_reason,
        total_topics=len(steps),
        mastered_count=sum(1 for s in steps if s.status == "mastered"),
        unlocked_count=sum(1 for s in steps if s.is_unlocked),
        locked_count=sum(1 for s in steps if not s.is_unlocked),
        steps=steps,
    )


def get_learning_path(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID,
    unit_id: uuid.UUID | None = None,
) -> LearningPathResponse:
    """Fetch stored adaptive learning path for an owned subject."""
    subject = get_owned_subject(db, user_id, subject_id)
    filters = [
        LearningPath.user_id == user_id,
        LearningPath.subject_id == subject_id,
    ]
    if unit_id is not None:
        get_owned_unit(db, user_id, subject_id, unit_id)
        filters.append(LearningPath.unit_id == unit_id)

    rows = list(
        db.scalars(select(LearningPath).where(*filters).order_by(LearningPath.step_order.asc()))
    )
    ml_active, mastery_map, forget_map = ml_service.get_topic_signal_maps(
        db, user_id=user_id, subject_id=subject_id
    )
    steps = [
        _build_step_response(
            r, ml_active=ml_active, mastery_map=mastery_map, forget_map=forget_map
        )
        for r in rows
    ]
    any_ml = any(s.prediction_label == "ML prediction" for s in steps)
    next_step = next((s for s in steps if s.status == "recommended"), None)
    return LearningPathResponse(
        subject_id=subject.id,
        subject_name=subject.name,
        unit_id=unit_id,
        mastery_threshold=DEFAULT_MASTERY_THRESHOLD,
        ml_signals_active=any_ml,
        next_recommended_topic=next_step.topic_name if next_step else None,
        next_recommended_reason=next_step.why_explanation if next_step else None,
        total_topics=len(steps),
        mastered_count=sum(1 for s in steps if s.status == "mastered"),
        unlocked_count=sum(1 for s in steps if s.is_unlocked),
        locked_count=sum(1 for s in steps if not s.is_unlocked),
        steps=steps,
    )
