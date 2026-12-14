"""Launches the MPI / hybrid engine (build/bfs_mpi) as a subprocess for the dashboard."""
import os
import shutil
import subprocess
from typing import Dict

from .c_bridge import BASE_DIR, DATA_ROOT, engine

MPI_BIN = os.path.join(BASE_DIR, "build", "bfs_mpi")
OMP_BIN = os.path.join(BASE_DIR, "build", "bfs_omp")
TIMEOUT_S = 180


def mpi_available() -> bool:
    return shutil.which("mpirun") is not None and os.path.exists(MPI_BIN)


def _num(v: str):
    try:
        return int(v)
    except ValueError:
        try:
            return float(v)
        except ValueError:
            return v


def _parse_summary(stdout: str, prefix: str) -> Dict[str, object]:
    for line in stdout.splitlines():
        if line.startswith(prefix):
            return {k: _num(v) for k, v in (p.split("=", 1) for p in line.split(",")[1:])}
    raise RuntimeError(f"Missing {prefix} in engine output")


def _run(cmd, **kw) -> str:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_S, **kw)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Engine timed out after {TIMEOUT_S}s")
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout).strip().splitlines()[-3:]
        raise RuntimeError("Engine failed: " + " | ".join(tail))
    return proc.stdout


def analyze_mpi(dataset: str, ranks: int, omp_threads: int, queries: int, verify: bool) -> dict:
    ds_dir = engine._validate_dataset_name(dataset)
    if not os.path.isdir(ds_dir):
        raise LookupError(f"Dataset '{dataset}' not found in {DATA_ROOT}")
    if not mpi_available():
        raise RuntimeError("MPI engine unavailable: need `mpirun` on PATH and build/bfs_mpi (run `make`)")

    cmd = [
        "mpirun", "--oversubscribe", "-np", str(ranks), MPI_BIN, ds_dir,
        "--omp-threads", str(omp_threads), "--queries", str(queries),
    ]
    if verify:
        cmd.append("--verify")
    out = _run(cmd)
    m = _parse_summary(out, "MPI_SUMMARY,")

    verified = None
    if verify:
        verified = "Verification  : PASS" in out

    # Single-threaded baseline for speedup (same default source and batch sources).
    base = _parse_summary(
        _run([OMP_BIN, ds_dir, "--threads", "1", "--queries", str(queries), "--mode", "seq"]),
        "OMP_SUMMARY,",
    )
    workers = m["workers"]
    seq_reach, seq_batch = base["seq_reach_ms"], base["seq_batch_ms"]
    reach_sp = seq_reach / m["mpi_reach_ms"] if m["mpi_reach_ms"] > 0 else None
    batch_sp = seq_batch / m["mpi_batch_ms"] if m["mpi_batch_ms"] > 0 else None

    return {
        "dataset": dataset,
        "paradigm": "Hybrid MPI+OpenMP" if omp_threads > 1 else "Pure MPI",
        "ranks": ranks,
        "omp_threads": omp_threads,
        "workers": workers,
        "queries": m["K"],
        "paths_found": m["paths_found"],
        "num_nodes": m["V"],
        "num_edges": m["E"],
        "verified": verified,
        "seq_reach_ms": round(seq_reach, 3),
        "mpi_reach_ms": m["mpi_reach_ms"],
        "reach_comm_ms": m["reach_comm_ms"],
        "reach_speedup": round(reach_sp, 3) if reach_sp else None,
        "seq_batch_ms": round(seq_batch, 3),
        "mpi_batch_ms": m["mpi_batch_ms"],
        "batch_comm_ms": m["batch_comm_ms"],
        "batch_speedup": round(batch_sp, 3) if batch_sp else None,
        "batch_efficiency_pct": round(100.0 * batch_sp / workers, 2) if batch_sp else None,
    }
