from contextlib import contextmanager
import ctypes
import os
import threading
import time
from typing import Dict, Iterator, List, Optional, Tuple

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB_PATH = os.path.join(BASE_DIR, "build", "libattackgraph.so")
DATA_ROOT = os.path.join(BASE_DIR, "data")


class NodeMeta(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char * 128),
        ("type", ctypes.c_char * 32),
        ("is_hvt", ctypes.c_uint8),
    ]


class CSRGraph(ctypes.Structure):
    _fields_ = [
        ("num_nodes", ctypes.c_int),
        ("num_edges", ctypes.c_longlong),
        ("row_ptr", ctypes.POINTER(ctypes.c_longlong)),
        ("col_idx", ctypes.POINTER(ctypes.c_int)),
        ("edge_type", ctypes.POINTER(ctypes.c_uint8)),
        ("nodes", ctypes.POINTER(NodeMeta)),
    ]


class PathResult(ctypes.Structure):
    _fields_ = [
        ("found", ctypes.c_int),
        ("hop_count", ctypes.c_int),
        ("target_id", ctypes.c_int),
        ("path_nodes", ctypes.POINTER(ctypes.c_int)),
        ("path_edges", ctypes.POINTER(ctypes.c_uint8)),
        ("nodes_visited", ctypes.c_int),
        ("edges_inspected", ctypes.c_longlong),
    ]


class BatchResult(ctypes.Structure):
    _fields_ = [
        ("num_queries", ctypes.c_int),
        ("paths_found", ctypes.c_int),
        ("total_nodes_visited", ctypes.c_longlong),
        ("total_edges_inspected", ctypes.c_longlong),
        ("avg_hops", ctypes.c_double),
    ]


class ChokePointEdge(ctypes.Structure):
    _fields_ = [
        ("edge_idx", ctypes.c_longlong),
        ("src_id", ctypes.c_int),
        ("dst_id", ctypes.c_int),
        ("edge_type", ctypes.c_uint8),
        ("path_hits", ctypes.c_int),
        ("coverage_pct", ctypes.c_double),
    ]


class ChokePointResult(ctypes.Structure):
    _fields_ = [
        ("num_queries", ctypes.c_int),
        ("paths_found", ctypes.c_int),
        ("num_top_edges", ctypes.c_int),
        ("top_edges", ctypes.POINTER(ChokePointEdge)),
        ("total_nodes_visited", ctypes.c_longlong),
        ("total_edges_inspected", ctypes.c_longlong),
        ("avg_hops", ctypes.c_double),
    ]


class RemediationResult(ctypes.Structure):
    _fields_ = [
        ("num_queries", ctypes.c_int),
        ("baseline_paths_found", ctypes.c_int),
        ("remaining_paths_found", ctypes.c_int),
        ("paths_collapsed", ctypes.c_int),
        ("collapse_pct", ctypes.c_double),
        ("baseline_avg_hops", ctypes.c_double),
        ("remaining_avg_hops", ctypes.c_double),
        ("total_nodes_visited", ctypes.c_longlong),
        ("total_edges_inspected", ctypes.c_longlong),
    ]


class _GraphEntry:
    def __init__(self, graph: CSRGraph):
        self.graph = graph
        self.refcount = 0
        self.evicted = False


class AttackGraphEngine:
    def __init__(self, lib_path: str = LIB_PATH):
        if not os.path.exists(lib_path):
            raise FileNotFoundError(f"Shared library not found at {lib_path}. Run 'make' first.")
        self.lib = ctypes.CDLL(lib_path)
        self._bind_functions()
        self._graphs: Dict[str, _GraphEntry] = {}
        self._lock = threading.Lock()

    def _bind_functions(self):
        self.lib.graph_load_auto.argtypes = [ctypes.c_char_p, ctypes.POINTER(CSRGraph)]
        self.lib.graph_load_auto.restype = ctypes.c_int

        self.lib.graph_free.argtypes = [ctypes.POINTER(CSRGraph)]
        self.lib.graph_free.restype = None

        self.lib.edge_type_str.argtypes = [ctypes.c_uint8]
        self.lib.edge_type_str.restype = ctypes.c_char_p

        self.lib.path_result_free.argtypes = [ctypes.POINTER(PathResult)]
        self.lib.path_result_free.restype = None

        self.lib.seq_bfs_reachability.argtypes = [
            ctypes.POINTER(CSRGraph),
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_longlong),
        ]
        self.lib.seq_bfs_reachability.restype = ctypes.c_int

        self.lib.omp_bfs_reachability.argtypes = [
            ctypes.POINTER(CSRGraph),
            ctypes.c_int,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_longlong),
        ]
        self.lib.omp_bfs_reachability.restype = ctypes.c_int

        self.lib.seq_bfs_shortest_hvt.argtypes = [ctypes.POINTER(CSRGraph), ctypes.c_int]
        self.lib.seq_bfs_shortest_hvt.restype = PathResult

        self.lib.seq_bfs_shortest_pair.argtypes = [ctypes.POINTER(CSRGraph), ctypes.c_int, ctypes.c_int]
        self.lib.seq_bfs_shortest_pair.restype = PathResult

        self.lib.omp_bfs_shortest_hvt.argtypes = [ctypes.POINTER(CSRGraph), ctypes.c_int, ctypes.c_int]
        self.lib.omp_bfs_shortest_hvt.restype = PathResult

        self.lib.omp_bfs_shortest_pair.argtypes = [
            ctypes.POINTER(CSRGraph),
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
        ]
        self.lib.omp_bfs_shortest_pair.restype = PathResult

        self.lib.seq_multi_source_hvt.argtypes = [
            ctypes.POINTER(CSRGraph),
            ctypes.POINTER(ctypes.c_int),
            ctypes.c_int,
        ]
        self.lib.seq_multi_source_hvt.restype = BatchResult

        self.lib.omp_multi_source_hvt.argtypes = [
            ctypes.POINTER(CSRGraph),
            ctypes.POINTER(ctypes.c_int),
            ctypes.c_int,
            ctypes.c_int,
        ]
        self.lib.omp_multi_source_hvt.restype = BatchResult

        self.lib.seq_chokepoint_audit.argtypes = [
            ctypes.POINTER(CSRGraph),
            ctypes.POINTER(ctypes.c_int),
            ctypes.c_int,
            ctypes.c_int,
        ]
        self.lib.seq_chokepoint_audit.restype = ChokePointResult

        self.lib.omp_chokepoint_audit.argtypes = [
            ctypes.POINTER(CSRGraph),
            ctypes.POINTER(ctypes.c_int),
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
        ]
        self.lib.omp_chokepoint_audit.restype = ChokePointResult

        self.lib.chokepoint_result_free.argtypes = [ctypes.POINTER(ChokePointResult)]
        self.lib.chokepoint_result_free.restype = None

        self.lib.seq_remediate_simulate.argtypes = [
            ctypes.POINTER(CSRGraph),
            ctypes.POINTER(ctypes.c_int),
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_longlong),
            ctypes.c_int,
        ]
        self.lib.seq_remediate_simulate.restype = RemediationResult

        self.lib.omp_remediate_simulate.argtypes = [
            ctypes.POINTER(CSRGraph),
            ctypes.POINTER(ctypes.c_int),
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_longlong),
            ctypes.c_int,
            ctypes.c_int,
        ]
        self.lib.omp_remediate_simulate.restype = RemediationResult

    def list_datasets(self) -> List[str]:
        if not os.path.isdir(DATA_ROOT):
            return []
        out = []
        for name in sorted(os.listdir(DATA_ROOT)):
            d = os.path.join(DATA_ROOT, name)
            if os.path.isdir(d) and os.path.exists(os.path.join(d, "nodes.tsv")):
                out.append(name)
        return out

    def _validate_dataset_name(self, dataset: str) -> str:
        if (
            not dataset
            or "/" in dataset
            or "\\" in dataset
            or ".." in dataset
            or dataset in (".", "..")
        ):
            raise ValueError(f"Invalid dataset name: '{dataset}'")
        ds_dir = os.path.realpath(os.path.join(DATA_ROOT, dataset))
        root_real = os.path.realpath(DATA_ROOT)
        if not ds_dir.startswith(root_real + os.sep):
            raise ValueError(f"Invalid dataset path: '{dataset}'")
        return ds_dir

    def evict_graph(self, dataset: str):
        to_free: Optional[CSRGraph] = None
        with self._lock:
            entry = self._graphs.pop(dataset, None)
            if entry is not None:
                entry.evicted = True
                if entry.refcount == 0:
                    to_free = entry.graph
        if to_free is not None:
            self.lib.graph_free(ctypes.byref(to_free))

    @contextmanager
    def _acquire_graph(self, dataset: str) -> Iterator[CSRGraph]:
        ds_dir = self._validate_dataset_name(dataset)
        with self._lock:
            entry = self._graphs.get(dataset)
            if entry is None:
                if not os.path.isdir(ds_dir):
                    raise LookupError(f"Dataset '{dataset}' not found in {DATA_ROOT}")
                g = CSRGraph()
                rc = self.lib.graph_load_auto(ds_dir.encode("utf-8"), ctypes.byref(g))
                if rc != 0:
                    raise RuntimeError(f"Failed to load CSR graph from {ds_dir}")
                entry = _GraphEntry(g)
                self._graphs[dataset] = entry
            entry.refcount += 1
        try:
            yield entry.graph
        finally:
            to_free: Optional[CSRGraph] = None
            with self._lock:
                entry.refcount -= 1
                if entry.evicted and entry.refcount == 0:
                    to_free = entry.graph
            if to_free is not None:
                self.lib.graph_free(ctypes.byref(to_free))

    def get_dataset_stats(self, dataset: str) -> dict:
        with self._acquire_graph(dataset) as g:
            hvts = sum(1 for i in range(g.num_nodes) if g.nodes[i].is_hvt)
            bin_exists = os.path.exists(os.path.join(DATA_ROOT, dataset, "graph.csrbin"))
            return {
                "name": dataset,
                "num_nodes": g.num_nodes,
                "num_edges": g.num_edges,
                "num_hvts": hvts,
                "cached_bin": bin_exists,
            }

    def search_nodes(self, dataset: str, query: str = "", hvt_only: bool = False, limit: int = 50) -> List[dict]:
        with self._acquire_graph(dataset) as g:
            q_lower = query.strip().lower()
            results = []
            for i in range(g.num_nodes):
                node = g.nodes[i]
                if hvt_only and not node.is_hvt:
                    continue
                name = node.name.decode("utf-8", errors="replace")
                if q_lower and q_lower not in name.lower():
                    continue
                results.append({
                    "id": i,
                    "name": name,
                    "type": node.type.decode("utf-8", errors="replace"),
                    "is_hvt": bool(node.is_hvt),
                })
                if len(results) >= limit:
                    break
            return results

    def default_source(self, g: CSRGraph) -> int:
        for i in range(g.num_nodes):
            if not g.nodes[i].is_hvt and g.nodes[i].type.decode("utf-8", errors="ignore") == "User":
                if g.row_ptr[i + 1] > g.row_ptr[i]:
                    return i
        return 0

    def _extract_path_steps(self, g: CSRGraph, res: PathResult) -> List[dict]:
        if not res.found:
            return []
        steps = []
        for i in range(res.hop_count + 1):
            nid = res.path_nodes[i]
            node = g.nodes[nid]
            edge_str = None
            if i < res.hop_count:
                edge_str = self.lib.edge_type_str(res.path_edges[i]).decode("utf-8")
            steps.append({
                "id": int(nid),
                "name": node.name.decode("utf-8", errors="replace"),
                "type": node.type.decode("utf-8", errors="replace"),
                "is_hvt": bool(node.is_hvt),
                "edge_to_next": edge_str,
            })
        return steps

    def analyze_path(
        self,
        dataset: str,
        source_id: Optional[int],
        target_id: Optional[int],
        mode: str,
        threads: int,
    ) -> dict:
        threads = max(1, int(threads))
        with self._acquire_graph(dataset) as g:
            if source_id is not None:
                if source_id < 0 or source_id >= g.num_nodes:
                    raise ValueError(f"source_id {source_id} out of range [0, {g.num_nodes - 1}]")
                src = source_id
            else:
                src = self.default_source(g)

            if target_id is not None:
                if target_id < 0 or target_id >= g.num_nodes:
                    raise ValueError(f"target_id {target_id} out of range [0, {g.num_nodes - 1}]")
                tgt = target_id
            else:
                tgt = -1

            seq_ms = None
            omp_ms = None
            chosen_res = None
            steps = []

            if mode in ("seq", "both"):
                t0 = time.perf_counter()
                if tgt >= 0:
                    res_seq = self.lib.seq_bfs_shortest_pair(ctypes.byref(g), src, tgt)
                else:
                    res_seq = self.lib.seq_bfs_shortest_hvt(ctypes.byref(g), src)
                seq_ms = (time.perf_counter() - t0) * 1000.0
                chosen_res = res_seq
                steps = self._extract_path_steps(g, res_seq)
                if mode == "both":
                    self.lib.path_result_free(ctypes.byref(res_seq))

            if mode in ("omp", "both"):
                t0 = time.perf_counter()
                if tgt >= 0:
                    res_omp = self.lib.omp_bfs_shortest_pair(ctypes.byref(g), src, tgt, threads)
                else:
                    res_omp = self.lib.omp_bfs_shortest_hvt(ctypes.byref(g), src, threads)
                omp_ms = (time.perf_counter() - t0) * 1000.0
                chosen_res = res_omp
                steps = self._extract_path_steps(g, res_omp)
                self.lib.path_result_free(ctypes.byref(res_omp))
            elif chosen_res is not None:
                self.lib.path_result_free(ctypes.byref(chosen_res))

            speedup = (seq_ms / omp_ms) if (seq_ms is not None and omp_ms and omp_ms > 0) else None
            eff = ((speedup / threads) * 100.0) if speedup is not None else None

            return {
                "dataset": dataset,
                "source_id": src,
                "target_id": int(chosen_res.target_id) if chosen_res else tgt,
                "found": bool(chosen_res.found) if chosen_res else False,
                "hop_count": int(chosen_res.hop_count) if chosen_res else 0,
                "steps": steps,
                "seq_ms": round(seq_ms, 3) if seq_ms is not None else None,
                "omp_ms": round(omp_ms, 3) if omp_ms is not None else None,
                "speedup": round(speedup, 3) if speedup is not None else None,
                "efficiency_pct": round(eff, 2) if eff is not None else None,
                "nodes_visited": int(chosen_res.nodes_visited) if chosen_res else 0,
                "edges_inspected": int(chosen_res.edges_inspected) if chosen_res else 0,
                "num_nodes": g.num_nodes,
                "num_edges": g.num_edges,
            }

    def _extract_chokepoints(self, g: CSRGraph, res: ChokePointResult) -> List[dict]:
        items = []
        for i in range(res.num_top_edges):
            ce = res.top_edges[i]
            src_node = g.nodes[ce.src_id]
            dst_node = g.nodes[ce.dst_id]
            items.append({
                "edge_idx": int(ce.edge_idx),
                "src_id": int(ce.src_id),
                "src_name": src_node.name.decode("utf-8", errors="replace"),
                "src_type": src_node.type.decode("utf-8", errors="replace"),
                "dst_id": int(ce.dst_id),
                "dst_name": dst_node.name.decode("utf-8", errors="replace"),
                "dst_type": dst_node.type.decode("utf-8", errors="replace"),
                "dst_is_hvt": bool(dst_node.is_hvt),
                "edge_type": self.lib.edge_type_str(ce.edge_type).decode("utf-8"),
                "path_hits": int(ce.path_hits),
                "coverage_pct": round(float(ce.coverage_pct), 2),
            })
        return items

    def analyze_chokepoints(
        self,
        dataset: str,
        queries: int,
        top_k: int,
        threads: int,
        mode: str,
    ) -> dict:
        threads = max(1, int(threads))
        with self._acquire_graph(dataset) as g:
            src_list = self._select_batch_sources(g, queries)
            actual_k = len(src_list)
            src_arr = (ctypes.c_int * actual_k)(*src_list)

            seq_ms = omp_ms = None
            chosen_res = None
            top_edges = []

            if mode in ("seq", "both"):
                t0 = time.perf_counter()
                res_seq = self.lib.seq_chokepoint_audit(ctypes.byref(g), src_arr, actual_k, top_k)
                seq_ms = (time.perf_counter() - t0) * 1000.0
                chosen_res = res_seq
                top_edges = self._extract_chokepoints(g, res_seq)
                if mode == "both":
                    self.lib.chokepoint_result_free(ctypes.byref(res_seq))

            if mode in ("omp", "both"):
                t0 = time.perf_counter()
                res_omp = self.lib.omp_chokepoint_audit(ctypes.byref(g), src_arr, actual_k, top_k, threads)
                omp_ms = (time.perf_counter() - t0) * 1000.0
                chosen_res = res_omp
                top_edges = self._extract_chokepoints(g, res_omp)
                self.lib.chokepoint_result_free(ctypes.byref(res_omp))
            elif chosen_res is not None:
                self.lib.chokepoint_result_free(ctypes.byref(chosen_res))

            speedup = (seq_ms / omp_ms) if (seq_ms is not None and omp_ms and omp_ms > 0) else None
            eff = ((speedup / threads) * 100.0) if speedup is not None else None

            return {
                "dataset": dataset,
                "queries": actual_k,
                "threads": threads if mode != "seq" else 1,
                "paths_found": int(chosen_res.paths_found) if chosen_res else 0,
                "avg_hops": round(float(chosen_res.avg_hops), 2) if chosen_res else 0.0,
                "top_edges": top_edges,
                "total_nodes_visited": int(chosen_res.total_nodes_visited) if chosen_res else 0,
                "total_edges_inspected": int(chosen_res.total_edges_inspected) if chosen_res else 0,
                "seq_ms": round(seq_ms, 3) if seq_ms is not None else None,
                "omp_ms": round(omp_ms, 3) if omp_ms is not None else None,
                "speedup": round(speedup, 3) if speedup is not None else None,
                "efficiency_pct": round(eff, 2) if eff is not None else None,
                "num_nodes": g.num_nodes,
                "num_edges": g.num_edges,
            }

    def simulate_remediation(
        self,
        dataset: str,
        queries: int,
        blocked_edge_ids: List[int],
        threads: int,
        mode: str,
    ) -> dict:
        threads = max(1, int(threads))
        with self._acquire_graph(dataset) as g:
            for eid in blocked_edge_ids:
                if eid < 0 or eid >= g.num_edges:
                    raise ValueError(f"blocked_edge_id {eid} out of range [0, {g.num_edges - 1}]")

            src_list = self._select_batch_sources(g, queries)
            actual_k = len(src_list)
            src_arr = (ctypes.c_int * actual_k)(*src_list)

            unique_blocked = sorted(set(int(e) for e in blocked_edge_ids))
            num_blocked = len(unique_blocked)
            blk_arr = (ctypes.c_longlong * num_blocked)(*unique_blocked) if num_blocked > 0 else None

            seq_ms = omp_ms = None
            chosen_res = None

            if mode in ("seq", "both"):
                t0 = time.perf_counter()
                chosen_res = self.lib.seq_remediate_simulate(
                    ctypes.byref(g), src_arr, actual_k, blk_arr, num_blocked
                )
                seq_ms = (time.perf_counter() - t0) * 1000.0

            if mode in ("omp", "both"):
                t0 = time.perf_counter()
                chosen_res = self.lib.omp_remediate_simulate(
                    ctypes.byref(g), src_arr, actual_k, blk_arr, num_blocked, threads
                )
                omp_ms = (time.perf_counter() - t0) * 1000.0

            speedup = (seq_ms / omp_ms) if (seq_ms is not None and omp_ms and omp_ms > 0) else None
            eff = ((speedup / threads) * 100.0) if speedup is not None else None

            return {
                "dataset": dataset,
                "queries": actual_k,
                "threads": threads if mode != "seq" else 1,
                "blocked_count": num_blocked,
                "baseline_paths_found": int(chosen_res.baseline_paths_found) if chosen_res else 0,
                "remaining_paths_found": int(chosen_res.remaining_paths_found) if chosen_res else 0,
                "paths_collapsed": int(chosen_res.paths_collapsed) if chosen_res else 0,
                "collapse_pct": round(float(chosen_res.collapse_pct), 2) if chosen_res else 0.0,
                "baseline_avg_hops": round(float(chosen_res.baseline_avg_hops), 2) if chosen_res else 0.0,
                "remaining_avg_hops": round(float(chosen_res.remaining_avg_hops), 2) if chosen_res else 0.0,
                "total_nodes_visited": int(chosen_res.total_nodes_visited) if chosen_res else 0,
                "total_edges_inspected": int(chosen_res.total_edges_inspected) if chosen_res else 0,
                "seq_ms": round(seq_ms, 3) if seq_ms is not None else None,
                "omp_ms": round(omp_ms, 3) if omp_ms is not None else None,
                "speedup": round(speedup, 3) if speedup is not None else None,
                "efficiency_pct": round(eff, 2) if eff is not None else None,
                "num_nodes": g.num_nodes,
                "num_edges": g.num_edges,
            }

    def _select_batch_sources(self, g: CSRGraph, queries: int) -> List[int]:
        step = max(1, g.num_nodes // max(1, queries))
        src_list: List[int] = []
        seen = set()
        for i in range(0, g.num_nodes, step):
            if not g.nodes[i].is_hvt:
                src_list.append(i)
                seen.add(i)
                if len(src_list) >= queries:
                    break
        if len(src_list) < queries:
            for i in range(g.num_nodes):
                if i not in seen and not g.nodes[i].is_hvt:
                    src_list.append(i)
                    seen.add(i)
                    if len(src_list) >= queries:
                        break
        return src_list

    def analyze_batch(self, dataset: str, queries: int, threads: int, mode: str) -> dict:
        threads = max(1, int(threads))
        with self._acquire_graph(dataset) as g:
            src_list = self._select_batch_sources(g, queries)

            actual_k = len(src_list)
            src_arr = (ctypes.c_int * actual_k)(*src_list)
            default_src = self.default_source(g)
            dummy_edges = ctypes.c_longlong(0)

            seq_ms = omp_ms = None
            reach_seq_ms = reach_omp_ms = None
            reachable_nodes = None
            chosen_batch = None

            if mode in ("seq", "both"):
                t0 = time.perf_counter()
                reachable_nodes = self.lib.seq_bfs_reachability(
                    ctypes.byref(g), default_src, ctypes.byref(dummy_edges)
                )
                reach_seq_ms = (time.perf_counter() - t0) * 1000.0

                t0 = time.perf_counter()
                chosen_batch = self.lib.seq_multi_source_hvt(ctypes.byref(g), src_arr, actual_k)
                seq_ms = (time.perf_counter() - t0) * 1000.0

            if mode in ("omp", "both"):
                t0 = time.perf_counter()
                reachable_nodes = self.lib.omp_bfs_reachability(
                    ctypes.byref(g), default_src, threads, ctypes.byref(dummy_edges)
                )
                reach_omp_ms = (time.perf_counter() - t0) * 1000.0

                t0 = time.perf_counter()
                chosen_batch = self.lib.omp_multi_source_hvt(ctypes.byref(g), src_arr, actual_k, threads)
                omp_ms = (time.perf_counter() - t0) * 1000.0

            speedup = (seq_ms / omp_ms) if (seq_ms is not None and omp_ms and omp_ms > 0) else None
            eff = ((speedup / threads) * 100.0) if speedup is not None else None
            reach_speedup = (
                (reach_seq_ms / reach_omp_ms)
                if (reach_seq_ms is not None and reach_omp_ms and reach_omp_ms > 0)
                else None
            )

            return {
                "dataset": dataset,
                "queries": actual_k,
                "threads": threads if mode != "seq" else 1,
                "paths_found": int(chosen_batch.paths_found) if chosen_batch else 0,
                "avg_hops": round(float(chosen_batch.avg_hops), 2) if chosen_batch else 0.0,
                "total_nodes_visited": int(chosen_batch.total_nodes_visited) if chosen_batch else 0,
                "total_edges_inspected": int(chosen_batch.total_edges_inspected) if chosen_batch else 0,
                "seq_ms": round(seq_ms, 3) if seq_ms is not None else None,
                "omp_ms": round(omp_ms, 3) if omp_ms is not None else None,
                "speedup": round(speedup, 3) if speedup is not None else None,
                "efficiency_pct": round(eff, 2) if eff is not None else None,
                "reach_seq_ms": round(reach_seq_ms, 3) if reach_seq_ms is not None else None,
                "reach_omp_ms": round(reach_omp_ms, 3) if reach_omp_ms is not None else None,
                "reach_speedup": round(reach_speedup, 3) if reach_speedup is not None else None,
                "reachable_nodes": int(reachable_nodes) if reachable_nodes is not None else None,
                "num_nodes": g.num_nodes,
                "num_edges": g.num_edges,
            }

    def _extract_chokepoints(self, g: CSRGraph, res: ChokePointResult) -> List[dict]:
        items = []
        for i in range(res.num_top_edges):
            ce = res.top_edges[i]
            src_node = g.nodes[ce.src_id]
            dst_node = g.nodes[ce.dst_id]
            items.append({
                "edge_idx": int(ce.edge_idx),
                "src_id": int(ce.src_id),
                "src_name": src_node.name.decode("utf-8", errors="replace"),
                "src_type": src_node.type.decode("utf-8", errors="replace"),
                "dst_id": int(ce.dst_id),
                "dst_name": dst_node.name.decode("utf-8", errors="replace"),
                "dst_type": dst_node.type.decode("utf-8", errors="replace"),
                "dst_is_hvt": bool(dst_node.is_hvt),
                "edge_type": self.lib.edge_type_str(ce.edge_type).decode("utf-8"),
                "path_hits": int(ce.path_hits),
                "coverage_pct": round(float(ce.coverage_pct), 2),
            })
        return items

    def analyze_chokepoints(
        self,
        dataset: str,
        queries: int,
        top_k: int,
        threads: int,
        mode: str,
    ) -> dict:
        threads = max(1, int(threads))
        with self._acquire_graph(dataset) as g:
            src_list = self._select_batch_sources(g, queries)
            actual_k = len(src_list)
            src_arr = (ctypes.c_int * actual_k)(*src_list)

            seq_ms = omp_ms = None
            chosen_res = None
            top_edges = []

            if mode in ("seq", "both"):
                t0 = time.perf_counter()
                res_seq = self.lib.seq_chokepoint_audit(ctypes.byref(g), src_arr, actual_k, top_k)
                seq_ms = (time.perf_counter() - t0) * 1000.0
                chosen_res = res_seq
                top_edges = self._extract_chokepoints(g, res_seq)
                if mode == "both":
                    self.lib.chokepoint_result_free(ctypes.byref(res_seq))

            if mode in ("omp", "both"):
                t0 = time.perf_counter()
                res_omp = self.lib.omp_chokepoint_audit(ctypes.byref(g), src_arr, actual_k, top_k, threads)
                omp_ms = (time.perf_counter() - t0) * 1000.0
                chosen_res = res_omp
                top_edges = self._extract_chokepoints(g, res_omp)
                self.lib.chokepoint_result_free(ctypes.byref(res_omp))
            elif chosen_res is not None:
                self.lib.chokepoint_result_free(ctypes.byref(chosen_res))

            speedup = (seq_ms / omp_ms) if (seq_ms is not None and omp_ms and omp_ms > 0) else None
            eff = ((speedup / threads) * 100.0) if speedup is not None else None

            return {
                "dataset": dataset,
                "queries": actual_k,
                "threads": threads if mode != "seq" else 1,
                "paths_found": int(chosen_res.paths_found) if chosen_res else 0,
                "avg_hops": round(float(chosen_res.avg_hops), 2) if chosen_res else 0.0,
                "top_edges": top_edges,
                "total_nodes_visited": int(chosen_res.total_nodes_visited) if chosen_res else 0,
                "total_edges_inspected": int(chosen_res.total_edges_inspected) if chosen_res else 0,
                "seq_ms": round(seq_ms, 3) if seq_ms is not None else None,
                "omp_ms": round(omp_ms, 3) if omp_ms is not None else None,
                "speedup": round(speedup, 3) if speedup is not None else None,
                "efficiency_pct": round(eff, 2) if eff is not None else None,
                "num_nodes": g.num_nodes,
                "num_edges": g.num_edges,
            }

    def simulate_remediation(
        self,
        dataset: str,
        queries: int,
        blocked_edge_ids: List[int],
        threads: int,
        mode: str,
    ) -> dict:
        threads = max(1, int(threads))
        with self._acquire_graph(dataset) as g:
            for eid in blocked_edge_ids:
                if eid < 0 or eid >= g.num_edges:
                    raise ValueError(f"blocked_edge_id {eid} out of range [0, {g.num_edges - 1}]")

            src_list = self._select_batch_sources(g, queries)
            actual_k = len(src_list)
            src_arr = (ctypes.c_int * actual_k)(*src_list)

            unique_blocked = sorted(set(int(e) for e in blocked_edge_ids))
            num_blocked = len(unique_blocked)
            blk_arr = (ctypes.c_longlong * num_blocked)(*unique_blocked) if num_blocked > 0 else None

            seq_ms = omp_ms = None
            chosen_res = None

            if mode in ("seq", "both"):
                t0 = time.perf_counter()
                chosen_res = self.lib.seq_remediate_simulate(
                    ctypes.byref(g), src_arr, actual_k, blk_arr, num_blocked
                )
                seq_ms = (time.perf_counter() - t0) * 1000.0

            if mode in ("omp", "both"):
                t0 = time.perf_counter()
                chosen_res = self.lib.omp_remediate_simulate(
                    ctypes.byref(g), src_arr, actual_k, blk_arr, num_blocked, threads
                )
                omp_ms = (time.perf_counter() - t0) * 1000.0

            speedup = (seq_ms / omp_ms) if (seq_ms is not None and omp_ms and omp_ms > 0) else None
            eff = ((speedup / threads) * 100.0) if speedup is not None else None

            return {
                "dataset": dataset,
                "queries": actual_k,
                "threads": threads if mode != "seq" else 1,
                "blocked_count": num_blocked,
                "baseline_paths_found": int(chosen_res.baseline_paths_found) if chosen_res else 0,
                "remaining_paths_found": int(chosen_res.remaining_paths_found) if chosen_res else 0,
                "paths_collapsed": int(chosen_res.paths_collapsed) if chosen_res else 0,
                "collapse_pct": round(float(chosen_res.collapse_pct), 2) if chosen_res else 0.0,
                "baseline_avg_hops": round(float(chosen_res.baseline_avg_hops), 2) if chosen_res else 0.0,
                "remaining_avg_hops": round(float(chosen_res.remaining_avg_hops), 2) if chosen_res else 0.0,
                "total_nodes_visited": int(chosen_res.total_nodes_visited) if chosen_res else 0,
                "total_edges_inspected": int(chosen_res.total_edges_inspected) if chosen_res else 0,
                "seq_ms": round(seq_ms, 3) if seq_ms is not None else None,
                "omp_ms": round(omp_ms, 3) if omp_ms is not None else None,
                "speedup": round(speedup, 3) if speedup is not None else None,
                "efficiency_pct": round(eff, 2) if eff is not None else None,
                "num_nodes": g.num_nodes,
                "num_edges": g.num_edges,
            }


engine = AttackGraphEngine()
