import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Background,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  BookOpen,
  FileText,
  Loader2,
  Network,
  RefreshCw,
  Trash2,
} from "lucide-react";

import { AdvancedAiTabs } from "@/components/advanced-ai/AdvancedAiTabs";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { extractApiErrorMessage } from "@/services/api";
import { knowledgeGraphService } from "@/services/knowledgeGraphService";
import { subjectService } from "@/services/subjectService";
import type { KnowledgeGraphResponse, KnowledgeNode } from "@/types/advancedAi";
import type { Subject, Unit } from "@/types/subject";

export function KnowledgeGraphPage() {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [units, setUnits] = useState<Unit[]>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState<string>("");
  const [selectedUnitId, setSelectedUnitId] = useState<string>("");

  const [graph, setGraph] = useState<KnowledgeGraphResponse | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      setLoading(true);
      try {
        const res = await subjectService.listSubjects({ page: 1, page_size: 50 });
        setSubjects(res.items);
        if (res.items.length > 0) {
          setSelectedSubjectId(res.items[0].id);
        }
      } catch (err) {
        setError(extractApiErrorMessage(err));
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const loadUnitsAndGraph = useCallback(async (subjectId: string, unitId?: string) => {
    if (!subjectId) return;
    setError(null);
    setLoading(true);
    try {
      const [unitRes, graphRes] = await Promise.all([
        subjectService.listUnits(subjectId, { page: 1, page_size: 50 }),
        knowledgeGraphService.getGraph(subjectId, unitId || null),
      ]);
      setUnits(unitRes.items);
      setGraph(graphRes);
      setSelectedNodeId((prev) =>
        graphRes.nodes.some((n) => n.id === prev) ? prev : graphRes.nodes[0]?.id ?? null
      );
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (selectedSubjectId) {
      void loadUnitsAndGraph(selectedSubjectId, selectedUnitId || undefined);
    }
  }, [selectedSubjectId, selectedUnitId, loadUnitsAndGraph]);

  const handleGenerate = async () => {
    if (!selectedSubjectId) return;
    setError(null);
    setGenerating(true);
    try {
      const res = await knowledgeGraphService.generateGraph(
        selectedSubjectId,
        selectedUnitId || null
      );
      setGraph(res);
      setSelectedNodeId(res.nodes[0]?.id ?? null);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setGenerating(false);
    }
  };

  const handleClear = async () => {
    if (!selectedSubjectId) return;
    setClearing(true);
    setError(null);
    try {
      await knowledgeGraphService.clearGraph(selectedSubjectId);
      setConfirmClear(false);
      await loadUnitsAndGraph(selectedSubjectId, selectedUnitId || undefined);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setClearing(false);
    }
  };

  const flowNodes: Node[] = useMemo(() => {
    if (!graph) return [];
    const cols = 3;
    return graph.nodes.map((node, idx) => {
      const isSelected = node.id === selectedNodeId;
      const borderColor = node.is_disconnected
        ? "#F59E0B"
        : node.is_thin_coverage
          ? "#8B5CF6"
          : "#6366F1";

      return {
        id: node.id,
        position: {
          x: (idx % cols) * 280 + 40,
          y: Math.floor(idx / cols) * 145 + 30,
        },
        data: {
          label: (
            <div className="text-left">
              <div className="font-semibold text-xs leading-tight">{node.name}</div>
              <div className="mt-1 flex flex-wrap gap-1 text-[10px] opacity-80">
                <span>{node.chunk_count} source chunk(s)</span>
                {node.is_disconnected && <span>· Isolated</span>}
                {node.is_thin_coverage && <span>· Thin coverage</span>}
              </div>
            </div>
          ),
        },
        style: {
          width: 220,
          borderRadius: 12,
          padding: 10,
          background: isSelected ? "#EEF2FF" : "#FFFFFF",
          color: "#111827",
          border: `2px solid ${isSelected ? "#4F46E5" : borderColor}`,
          boxShadow: isSelected
            ? "0 8px 20px rgba(99, 102, 241, 0.25)"
            : "0 2px 8px rgba(15, 23, 42, 0.06)",
        },
      };
    });
  }, [graph, selectedNodeId]);

  const flowEdges: Edge[] = useMemo(() => {
    if (!graph) return [];
    return graph.edges.map((edge) => ({
      id: edge.id,
      source: edge.source_node_id,
      target: edge.target_node_id,
      label: edge.relation_type.replace("_", " "),
      animated: edge.relation_type === "prerequisite_of",
      markerEnd: { type: MarkerType.ArrowClosed, width: 16, height: 16 },
      style: {
        stroke: edge.relation_type === "prerequisite_of" ? "#6366F1" : "#94A3B8",
        strokeWidth: edge.relation_type === "prerequisite_of" ? 2 : 1.5,
      },
      labelStyle: { fontSize: 10, fill: "#475569" },
    }));
  }, [graph]);

  const selectedNode: KnowledgeNode | null = useMemo(
    () => graph?.nodes.find((n) => n.id === selectedNodeId) ?? null,
    [graph, selectedNodeId]
  );

  const neighborEdges = useMemo(() => {
    if (!graph || !selectedNode) return [];
    return graph.edges.filter(
      (e) => e.source_node_id === selectedNode.id || e.target_node_id === selectedNode.id
    );
  }, [graph, selectedNode]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">AI Knowledge Graph</h1>
          <p className="text-sm text-muted-foreground">
            Interactive subject-scoped concept map with NetworkX gap & prerequisite analysis.
          </p>
        </div>
        {graph && (
          <span className="inline-flex items-center rounded-full border border-primary/20 bg-primary/10 px-3 py-1 text-xs font-medium text-primary">
            {graph.methodology_label}
          </span>
        )}
      </div>

      <AdvancedAiTabs />

      {/* Controls */}
      <Card>
        <CardContent className="flex flex-col gap-4 pt-6 sm:flex-row sm:items-end">
          <div className="flex-1 space-y-1.5">
            <label className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              Subject (strict isolation)
            </label>
            <select
              value={selectedSubjectId}
              onChange={(e) => {
                setSelectedSubjectId(e.target.value);
                setSelectedUnitId("");
              }}
              className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm"
            >
              {subjects.length === 0 && <option value="">No subjects available</option>}
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>

          <div className="flex-1 space-y-1.5">
            <label className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              Unit scope (optional)
            </label>
            <select
              value={selectedUnitId}
              onChange={(e) => setSelectedUnitId(e.target.value)}
              className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm"
            >
              <option value="">All units in subject</option>
              {units.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name}
                </option>
              ))}
            </select>
          </div>

          <div className="flex flex-wrap gap-2">
            <Button onClick={handleGenerate} disabled={!selectedSubjectId || generating}>
              {generating ? (
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              ) : (
                <RefreshCw className="mr-2 h-4 w-4" />
              )}
              {graph && graph.nodes.length > 0 ? "Regenerate Graph" : "Generate Graph"}
            </Button>

            {graph && graph.nodes.length > 0 && (
              confirmClear ? (
                <div className="flex items-center gap-1.5">
                  <Button
                    variant="destructive"
                    size="sm"
                    onClick={handleClear}
                    disabled={clearing}
                  >
                    Confirm Clear
                  </Button>
                  <Button variant="outline" size="sm" onClick={() => setConfirmClear(false)}>
                    Cancel
                  </Button>
                </div>
              ) : (
                <Button variant="outline" onClick={() => setConfirmClear(true)}>
                  <Trash2 className="mr-2 h-4 w-4" />
                  Clear
                </Button>
              )
            )}
          </div>
        </CardContent>
      </Card>

      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-red-300 bg-red-50 p-4 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="h-[460px] animate-pulse rounded-xl bg-muted lg:col-span-2" />
          <div className="h-[460px] animate-pulse rounded-xl bg-muted" />
        </div>
      ) : !graph || graph.nodes.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-14 text-center">
            <Network className="mb-3 h-10 w-10 text-muted-foreground" />
            <h3 className="text-base font-semibold">No Knowledge Graph Generated Yet</h3>
            <p className="mt-1 max-w-md text-sm text-muted-foreground">
              Upload and process documents in this subject, then click Generate Graph to map concepts
              and prerequisites with NetworkX analysis.
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          {/* Graph Canvas */}
          <div className="space-y-4 lg:col-span-2">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <Card>
                <CardContent className="pt-4">
                  <div className="text-xs text-muted-foreground">Concepts</div>
                  <div className="text-xl font-bold">{graph.analysis.node_count}</div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="pt-4">
                  <div className="text-xs text-muted-foreground">Connections</div>
                  <div className="text-xl font-bold">{graph.analysis.edge_count}</div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="pt-4">
                  <div className="text-xs text-muted-foreground">Disconnected</div>
                  <div className="text-xl font-bold text-amber-600">
                    {graph.analysis.disconnected_node_ids.length}
                  </div>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="pt-4">
                  <div className="text-xs text-muted-foreground">Thin Coverage</div>
                  <div className="text-xl font-bold text-violet-600">
                    {graph.analysis.thin_coverage_node_ids.length}
                  </div>
                </CardContent>
              </Card>
            </div>

            {graph.analysis.has_prerequisite_cycles && (
              <div className="flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs text-amber-800 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-300">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>
                  NetworkX detected prerequisite cycles (handled gracefully in ordering):{" "}
                  {graph.analysis.prerequisite_cycles.map((c) => c.join(" -> ")).join(" | ")}
                </span>
              </div>
            )}

            <div className="h-[460px] w-full overflow-hidden rounded-xl border border-border bg-card shadow-sm">
              <ReactFlow
                nodes={flowNodes}
                edges={flowEdges}
                onNodeClick={(_, node) => setSelectedNodeId(node.id)}
                fitView
              >
                <Background />
                <Controls />
                <MiniMap />
              </ReactFlow>
            </div>
          </div>

          {/* Concept Inspector */}
          <Card className="h-fit">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-lg">
                <BookOpen className="h-5 w-5 text-primary" />
                {selectedNode ? selectedNode.name : "Select a Concept"}
              </CardTitle>
              <CardDescription>
                Click any node in the graph to inspect details, neighbors, and source pages.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {selectedNode ? (
                <>
                  <p className="text-sm leading-relaxed text-foreground">
                    {selectedNode.description}
                  </p>

                  <div className="flex flex-wrap gap-2">
                    {selectedNode.is_disconnected && (
                      <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-medium text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                        Isolated node (study gap)
                      </span>
                    )}
                    {selectedNode.is_thin_coverage && (
                      <span className="rounded-full bg-violet-100 px-2.5 py-0.5 text-xs font-medium text-violet-800 dark:bg-violet-950 dark:text-violet-300">
                        Thin coverage (&le; 1 chunk)
                      </span>
                    )}
                  </div>

                  <div>
                    <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                      Neighbors & Prerequisites ({neighborEdges.length})
                    </h4>
                    {neighborEdges.length === 0 ? (
                      <p className="text-xs text-muted-foreground">No connected neighbors yet.</p>
                    ) : (
                      <div className="space-y-1.5">
                        {neighborEdges.map((edge) => {
                          const targetId =
                            edge.source_node_id === selectedNode.id
                              ? edge.target_node_id
                              : edge.source_node_id;
                          return (
                            <button
                              key={edge.id}
                              type="button"
                              onClick={() => setSelectedNodeId(targetId)}
                              className="flex w-full items-center justify-between rounded-lg border border-border bg-muted/40 px-3 py-2 text-left text-xs hover:bg-muted"
                            >
                              <span>
                                <strong>{edge.source_name}</strong>{" "}
                                <span className="text-muted-foreground">
                                  ({edge.relation_type.replace("_", " ")})
                                </span>{" "}
                                <strong>{edge.target_name}</strong>
                              </span>
                              <ArrowRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  <div>
                    <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                      Grounded Source Documents ({selectedNode.sources.length})
                    </h4>
                    {selectedNode.sources.length === 0 ? (
                      <p className="text-xs text-muted-foreground">
                        No direct document chunk citations matched this node.
                      </p>
                    ) : (
                      <div className="space-y-2">
                        {selectedNode.sources.map((src) => (
                          <div
                            key={`${src.chunk_id}-${src.page_number}`}
                            className="rounded-lg border border-border p-2.5 text-xs"
                          >
                            <div className="flex items-center gap-1.5 font-semibold text-primary">
                              <FileText className="h-3.5 w-3.5" />
                              <span>
                                {src.document_name} · Page {src.page_number}
                              </span>
                            </div>
                            <p className="mt-1 line-clamp-3 text-muted-foreground">{src.excerpt}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </>
              ) : (
                <p className="text-sm text-muted-foreground">No node selected.</p>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
