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
