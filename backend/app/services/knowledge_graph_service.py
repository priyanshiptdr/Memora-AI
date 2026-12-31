"""Phase 8A AI Knowledge Graph extraction, deduplication, and NetworkX analysis service."""

import uuid

import networkx as nx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.knowledge_graph import KnowledgeNode, KnowledgeRelationship
from app.schemas.knowledge_graph import (
    GraphAnalysisSummary,
    KnowledgeEdgeResponse,
    KnowledgeGraphLLM,
    KnowledgeGraphResponse,
    KnowledgeNodeResponse,
)
from app.schemas.study_material import MaterialSourceRef
from app.services import analytics_service, gemini_service
from app.services.scope_service import ScopedChunkItem, build_generation_context, load_scoped_chunks
from app.services.subject_service import get_owned_subject
from app.services.unit_service import get_owned_unit


def _match_chunk_sources_for_concept(
    concept_name: str,
    chunks: list[ScopedChunkItem],
    fallback_sources: list[MaterialSourceRef],
) -> tuple[list[str], list[MaterialSourceRef]]:
    """Find real chunks in the scoped material that mention the concept (or fall back safely)."""
    terms = [t for t in concept_name.lower().split() if len(t) > 2]
    matched = [
        c
        for c in chunks
        if concept_name.lower() in c.content.lower()
        or (terms and sum(1 for t in terms if t in c.content.lower()) >= max(1, len(terms) // 2))
    ]
    chosen = matched if matched else chunks[:2]
    chunk_ids = [str(c.chunk_id) for c in chosen]

    seen_doc_pages: set[tuple[uuid.UUID, int]] = set()
    refs: list[MaterialSourceRef] = []
    for c in chosen:
        key = (c.document_id, c.page_number)
        if key in seen_doc_pages:
            continue
        seen_doc_pages.add(key)
        refs.append(
            MaterialSourceRef(
                document_id=c.document_id,
                document_name=c.document_name,
                page_number=c.page_number,
                chunk_id=c.chunk_id,
                excerpt=c.content[:180].strip() + ("..." if len(c.content) > 180 else ""),
            )
        )
    if not refs and fallback_sources:
        refs = fallback_sources[:1]
    return chunk_ids, refs


def analyze_graph_with_networkx(
    nodes: list[KnowledgeNode],
    edges: list[KnowledgeRelationship],
) -> GraphAnalysisSummary:
    """Analyze concept graph for isolates, thin coverage, prerequisite order, and cycles."""
    undirected = nx.Graph()
    prereq_dg = nx.DiGraph()

    id_to_node = {n.id: n for n in nodes}
    for n in nodes:
        undirected.add_node(n.id)
        prereq_dg.add_node(n.id)

    for e in edges:
        if e.source_node_id in id_to_node and e.target_node_id in id_to_node:
            undirected.add_edge(e.source_node_id, e.target_node_id)
            if e.relation_type == "prerequisite_of":
                prereq_dg.add_edge(e.source_node_id, e.target_node_id)

    disconnected_ids = [nid for nid in nx.isolates(undirected)]
    thin_ids = [n.id for n in nodes if n.chunk_count < 2]

    is_dag = nx.is_directed_acyclic_graph(prereq_dg)
    cycles_names: list[list[str]] = []
    if is_dag:
        topo_ids = list(nx.topological_sort(prereq_dg))
    else:
        raw_cycles = list(nx.simple_cycles(prereq_dg))[:10]
        cycles_names = [[id_to_node[nid].name for nid in cyc] for cyc in raw_cycles]
        # Condense strongly connected components so ordering succeeds even with cycles
        condensation = nx.condensation(prereq_dg)
        topo_ids = []
        for scc_id in nx.topological_sort(condensation):
            members = sorted(
                condensation.nodes[scc_id]["members"],
                key=lambda nid: id_to_node[nid].name,
            )
            topo_ids.extend(members)

    prereq_order = [id_to_node[nid].name for nid in topo_ids if nid in id_to_node]

    return GraphAnalysisSummary(
        node_count=len(nodes),
        edge_count=len(edges),
        disconnected_node_ids=disconnected_ids,
        thin_coverage_node_ids=thin_ids,
        has_prerequisite_cycles=not is_dag,
        prerequisite_cycles=cycles_names,
        prerequisite_order=prereq_order,
    )


def generate_knowledge_graph(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID,
    unit_id: uuid.UUID | None = None,
) -> KnowledgeGraphResponse:
    """Extract concepts & relationships via LLM, deduplicate/upsert, and analyze with NetworkX."""
    gemini_service.check_user_ai_rate_limit(user_id)
    scoped = load_scoped_chunks(
        db,
        user_id=user_id,
        subject_id=subject_id,
        unit_id=unit_id,
    )
    context_text, _ = build_generation_context(scoped.chunks, user_id=user_id)

    prompt = (
        f"Subject: {scoped.subject_name}\n"
        + (f"Unit: {scoped.unit_name}\n" if scoped.unit_name else "")
        + "Extract key concepts and directed relationships strictly from the study material below.\n"
        + "Use relation_type 'prerequisite_of' when source_concept must be learned before target_concept, "
        + "'part_of' for subtopics, and 'related_to' for general conceptual links.\n\n"
        + f"Study Material:\n{context_text}"
    )

    extracted = gemini_service.generate_json_validated(
        prompt,
        KnowledgeGraphLLM,
        system_instruction="You are Memora AI Knowledge Graph Extractor. Return valid JSON matching the schema.",
        user_id=None,
    )

    # Deduplicate concepts by normalized key and upsert without creating duplicate rows
    existing_nodes = {
        n.normalized_name: n
        for n in db.scalars(
            select(KnowledgeNode).where(
                KnowledgeNode.user_id == user_id,
                KnowledgeNode.subject_id == subject_id,
            )
        )
    }

    concept_map: dict[str, KnowledgeNode] = dict(existing_nodes)
    for item in extracted.concepts:
        norm_key, display_name = analytics_service.normalize_topic_name(item.name)
        chunk_ids, refs = _match_chunk_sources_for_concept(
            display_name, scoped.chunks, scoped.sources
        )
        serialized_refs = [r.model_dump(mode="json") for r in refs]

        if norm_key in concept_map:
            node = concept_map[norm_key]
            node.description = item.description.strip()
            node.source_chunk_ids = chunk_ids
            node.sources = serialized_refs
            node.chunk_count = len(chunk_ids)
            if unit_id is not None:
                node.unit_id = unit_id
        else:
            node = KnowledgeNode(
                user_id=user_id,
                subject_id=subject_id,
                unit_id=unit_id,
                normalized_name=norm_key,
                name=display_name,
                description=item.description.strip(),
                source_chunk_ids=chunk_ids,
                sources=serialized_refs,
                chunk_count=len(chunk_ids),
            )
            db.add(node)
            db.flush()
            concept_map[norm_key] = node

    # Upsert relationships cleanly (skip self-loops and duplicates)
    existing_edges = {
        (e.source_node_id, e.target_node_id, e.relation_type): e
        for e in db.scalars(
            select(KnowledgeRelationship).where(
                KnowledgeRelationship.user_id == user_id,
                KnowledgeRelationship.subject_id == subject_id,
            )
        )
    }

    for rel in extracted.relationships:
        src_key, _ = analytics_service.normalize_topic_name(rel.source_concept)
        tgt_key, _ = analytics_service.normalize_topic_name(rel.target_concept)
        src_node = concept_map.get(src_key)
        tgt_node = concept_map.get(tgt_key)
        if src_node is None or tgt_node is None or src_node.id == tgt_node.id:
            continue

        edge_key = (src_node.id, tgt_node.id, rel.relation_type)
        if edge_key in existing_edges:
            existing_edges[edge_key].description = rel.description.strip()
        else:
            edge = KnowledgeRelationship(
                user_id=user_id,
                subject_id=subject_id,
                source_node_id=src_node.id,
                target_node_id=tgt_node.id,
                relation_type=rel.relation_type,
                description=rel.description.strip(),
                source_chunk_ids=list(
                    dict.fromkeys(src_node.source_chunk_ids + tgt_node.source_chunk_ids)
                )[:10],
            )
            db.add(edge)
            existing_edges[edge_key] = edge

    db.commit()
    return get_knowledge_graph(db, user_id, subject_id=subject_id, unit_id=unit_id)


def get_knowledge_graph(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID,
    unit_id: uuid.UUID | None = None,
) -> KnowledgeGraphResponse:
    """Return subject-scoped knowledge graph and NetworkX structural analysis."""
    subject = get_owned_subject(db, user_id, subject_id)
    node_filters = [
        KnowledgeNode.user_id == user_id,
        KnowledgeNode.subject_id == subject_id,
    ]
    if unit_id is not None:
        get_owned_unit(db, user_id, subject_id, unit_id)
        node_filters.append(KnowledgeNode.unit_id == unit_id)

    nodes = list(
        db.scalars(select(KnowledgeNode).where(*node_filters).order_by(KnowledgeNode.name.asc()))
    )
    node_ids = {n.id for n in nodes}

    all_edges = list(
        db.scalars(
            select(KnowledgeRelationship).where(
                KnowledgeRelationship.user_id == user_id,
                KnowledgeRelationship.subject_id == subject_id,
            )
        )
    )
    edges = [
        e for e in all_edges if e.source_node_id in node_ids and e.target_node_id in node_ids
    ]

    analysis = analyze_graph_with_networkx(nodes, edges)
    disconnected_set = set(analysis.disconnected_node_ids)
    thin_set = set(analysis.thin_coverage_node_ids)
    id_to_name = {n.id: n.name for n in nodes}

    return KnowledgeGraphResponse(
        subject_id=subject.id,
        subject_name=subject.name,
        unit_id=unit_id,
        nodes=[
            KnowledgeNodeResponse(
                id=n.id,
                subject_id=n.subject_id,
                unit_id=n.unit_id,
                normalized_name=n.normalized_name,
                name=n.name,
                description=n.description,
                chunk_count=n.chunk_count,
                is_thin_coverage=n.id in thin_set,
                is_disconnected=n.id in disconnected_set,
                source_chunk_ids=n.source_chunk_ids or [],
                sources=[MaterialSourceRef.model_validate(s) for s in (n.sources or [])],
            )
            for n in nodes
        ],
        edges=[
            KnowledgeEdgeResponse(
                id=e.id,
                source_node_id=e.source_node_id,
                target_node_id=e.target_node_id,
                source_name=id_to_name.get(e.source_node_id, ""),
                target_name=id_to_name.get(e.target_node_id, ""),
                relation_type=e.relation_type,  # type: ignore[arg-type]
                description=e.description,
            )
            for e in edges
        ],
        analysis=analysis,
    )


def delete_knowledge_graph(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID,
) -> None:
    """Clear a user's knowledge graph for a subject."""
    get_owned_subject(db, user_id, subject_id)
    db.execute(
        delete(KnowledgeRelationship).where(
            KnowledgeRelationship.user_id == user_id,
            KnowledgeRelationship.subject_id == subject_id,
        )
    )
    db.execute(
        delete(KnowledgeNode).where(
            KnowledgeNode.user_id == user_id,
            KnowledgeNode.subject_id == subject_id,
        )
    )
    db.commit()
