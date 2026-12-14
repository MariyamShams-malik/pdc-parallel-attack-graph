from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class DatasetInfo(BaseModel):
    name: str
    num_nodes: int
    num_edges: int
    num_hvts: int
    cached_bin: bool


class NodeItem(BaseModel):
    id: int
    name: str
    type: str
    is_hvt: bool


class PathStep(BaseModel):
    id: int
    name: str
    type: str
    is_hvt: bool
    edge_to_next: Optional[str] = None


class PathAnalyzeRequest(BaseModel):
    dataset: str = "large"
    source_id: Optional[int] = None
    target_id: Optional[int] = None
    mode: str = Field(default="both", pattern="^(seq|omp|both)$")
    threads: int = Field(default=8, ge=1, le=64)


class PathAnalyzeResponse(BaseModel):
    dataset: str
    source_id: int
    target_id: int
    found: bool
    hop_count: int
    steps: List[PathStep]
    seq_ms: Optional[float] = None
    omp_ms: Optional[float] = None
    speedup: Optional[float] = None
    efficiency_pct: Optional[float] = None
    nodes_visited: int
    edges_inspected: int


class BatchAnalyzeRequest(BaseModel):
    dataset: str = "large"
    queries: int = Field(default=1000, ge=10, le=10000)
    threads: int = Field(default=8, ge=1, le=64)
    mode: str = Field(default="both", pattern="^(seq|omp|both)$")


class BatchAnalyzeResponse(BaseModel):
    dataset: str
    queries: int
    threads: int
    paths_found: int
    avg_hops: float
    total_nodes_visited: int
    total_edges_inspected: int
    seq_ms: Optional[float] = None
    omp_ms: Optional[float] = None
    speedup: Optional[float] = None
    efficiency_pct: Optional[float] = None
    reach_seq_ms: Optional[float] = None
    reach_omp_ms: Optional[float] = None
    reach_speedup: Optional[float] = None
    reachable_nodes: Optional[int] = None


class ChokePointEdgeOut(BaseModel):
    edge_idx: int
    src_id: int
    src_name: str
    src_type: str
    dst_id: int
    dst_name: str
    dst_type: str
    dst_is_hvt: bool
    edge_type: str
    path_hits: int
    coverage_pct: float


class ChokePointAnalyzeRequest(BaseModel):
    dataset: str = "large"
    queries: int = Field(default=1000, ge=10, le=10000)
    top_k: int = Field(default=12, ge=1, le=50)
    threads: int = Field(default=8, ge=1, le=64)
    mode: str = Field(default="both", pattern="^(seq|omp|both)$")


class ChokePointAnalyzeResponse(BaseModel):
    dataset: str
    queries: int
    threads: int
    paths_found: int
    avg_hops: float
    top_edges: List[ChokePointEdgeOut]
    total_nodes_visited: int
    total_edges_inspected: int
    seq_ms: Optional[float] = None
    omp_ms: Optional[float] = None
    speedup: Optional[float] = None
    efficiency_pct: Optional[float] = None


class RemediateRequest(BaseModel):
    dataset: str = "large"
    queries: int = Field(default=1000, ge=10, le=10000)
    blocked_edge_ids: List[int] = Field(default_factory=list, max_length=256)
    threads: int = Field(default=8, ge=1, le=64)
    mode: str = Field(default="both", pattern="^(seq|omp|both)$")


class RemediateResponse(BaseModel):
    dataset: str
    queries: int
    threads: int
    blocked_count: int
    baseline_paths_found: int
    remaining_paths_found: int
    paths_collapsed: int
    collapse_pct: float
    baseline_avg_hops: float
    remaining_avg_hops: float
    total_nodes_visited: int
    total_edges_inspected: int
    seq_ms: Optional[float] = None
    omp_ms: Optional[float] = None
    speedup: Optional[float] = None
    efficiency_pct: Optional[float] = None


class MpiAnalyzeRequest(BaseModel):
    dataset: str = "large"
    ranks: int = Field(default=4, ge=1, le=32)
    omp_threads: int = Field(default=1, ge=1, le=16)
    queries: int = Field(default=1000, ge=10, le=20000)
    verify: bool = True


class MpiAnalyzeResponse(BaseModel):
    dataset: str
    paradigm: str
    ranks: int
    omp_threads: int
    workers: int
    queries: int
    paths_found: int
    num_nodes: int
    num_edges: int
    verified: Optional[bool] = None
    seq_reach_ms: float
    mpi_reach_ms: float
    reach_comm_ms: float
    reach_speedup: Optional[float] = None
    seq_batch_ms: float
    mpi_batch_ms: float
    batch_comm_ms: float
    batch_speedup: Optional[float] = None
    batch_efficiency_pct: Optional[float] = None


class TelemetryOut(BaseModel):
    id: int
    dataset: str
    operation: str
    mode: str
    threads: int
    num_nodes: int
    num_edges: int
    queries: int
    elapsed_ms: float
    baseline_ms: Optional[float]
    speedup: Optional[float]
    efficiency_pct: Optional[float]
    summary_text: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
