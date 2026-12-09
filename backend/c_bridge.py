import ctypes
import os
import threading
import time
from typing import Dict, List, Optional, Tuple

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


class AttackGraphEngine:
    def __init__(self, lib_path: str = LIB_PATH):
        if not os.path.exists(lib_path):
            raise FileNotFoundError(f"Shared library not found at {lib_path}. Run 'make' first.")
        self.lib = ctypes.CDLL(lib_path)
        self._bind_functions()
        self._graphs: Dict[str, CSRGraph] = {}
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

    def list_datasets(self) -> List[str]:
        if not os.path.isdir(DATA_ROOT):
            return []
        out = []
        for name in sorted(os.listdir(DATA_ROOT)):
            d = os.path.join(DATA_ROOT, name)
            if os.path.isdir(d) and os.path.exists(os.path.join(d, "nodes.tsv")):
                out.append(name)
        return out

    def evict_graph(self, dataset: str):
        with self._lock:
            if dataset in self._graphs:
                g = self._graphs.pop(dataset)
                self.lib.graph_free(ctypes.byref(g))

    def get_graph(self, dataset: str) -> CSRGraph:
        with self._lock:
            if dataset in self._graphs:
                return self._graphs[dataset]
            ds_dir = os.path.join(DATA_ROOT, dataset)
            if not os.path.isdir(ds_dir):
                raise ValueError(f"Dataset '{dataset}' not found in {DATA_ROOT}")
            g = CSRGraph()
            rc = self.lib.graph_load_auto(ds_dir.encode("utf-8"), ctypes.byref(g))
            if rc != 0:
                raise RuntimeError(f"Failed to load CSR graph from {ds_dir}")
            self._graphs[dataset] = g
            return g

    def get_dataset_stats(self, dataset: str) -> dict:
        g = self.get_graph(dataset)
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
        g = self.get_graph(dataset)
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
        g = self.get_graph(dataset)
        src = source_id if (source_id is not None and 0 <= source_id < g.num_nodes) else self.default_source(g)
        tgt = target_id if (target_id is not None and 0 <= target_id < g.num_nodes) else -1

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

    def analyze_batch(self, dataset: str, queries: int, threads: int, mode: str) -> dict:
        g = self.get_graph(dataset)
        step = max(1, g.num_nodes // max(1, queries))
        src_list = [i for i in range(0, g.num_nodes, step) if not g.nodes[i].is_hvt][:queries]
        if len(src_list) < queries:
            for i in range(g.num_nodes):
                if not g.nodes[i].is_hvt:
                    src_list.append(i)
                    if len(src_list) >= queries:
                        break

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
            reachable_nodes = self.lib.seq_bfs_reachability(ctypes.byref(g), default_src, ctypes.byref(dummy_edges))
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


engine = AttackGraphEngine()
