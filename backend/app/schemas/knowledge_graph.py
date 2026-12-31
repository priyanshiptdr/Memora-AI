"""Pydantic v2 schemas for Phase 8A AI Knowledge Graph."""

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.study_material import MaterialSourceRef

RelationType = Literal["prerequisite_of", "related_to", "part_of"]


class GraphGenerateRequest(BaseModel):
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None = None


class KnowledgeNodeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None
    normalized_name: str
    name: str
    description: str
    chunk_count: int
    is_thin_coverage: bool
    is_disconnected: bool
    source_chunk_ids: list[str] = Field(default_factory=list)
    sources: list[MaterialSourceRef] = Field(default_factory=list)


class KnowledgeEdgeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_node_id: uuid.UUID
    target_node_id: uuid.UUID
    source_name: str
    target_name: str
    relation_type: RelationType
    description: str


class GraphAnalysisSummary(BaseModel):
    node_count: int
    edge_count: int
    disconnected_node_ids: list[uuid.UUID]
    thin_coverage_node_ids: list[uuid.UUID]
    has_prerequisite_cycles: bool
    prerequisite_cycles: list[list[str]]
    prerequisite_order: list[str]


class KnowledgeGraphResponse(BaseModel):
    subject_id: uuid.UUID
    subject_name: str
    unit_id: uuid.UUID | None
    methodology_label: str = "LLM-based concept extraction + NetworkX graph analysis"
    nodes: list[KnowledgeNodeResponse]
    edges: list[KnowledgeEdgeResponse]
    analysis: GraphAnalysisSummary


# === Strict LLM Structured Output Schemas ===

class ExtractedConceptLLM(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    description: str = Field(..., min_length=5, max_length=1500)


class ExtractedRelationshipLLM(BaseModel):
    source_concept: str = Field(..., min_length=2, max_length=160)
    target_concept: str = Field(..., min_length=2, max_length=160)
    relation_type: RelationType = "related_to"
    description: str = Field(default="", max_length=500)


class KnowledgeGraphLLM(BaseModel):
    concepts: list[ExtractedConceptLLM] = Field(..., min_length=1, max_length=40)
    relationships: list[ExtractedRelationshipLLM] = Field(default_factory=list, max_length=80)
