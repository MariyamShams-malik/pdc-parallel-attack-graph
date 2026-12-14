import csv
import json
import os
import platform
from typing import List, Optional
from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from .c_bridge import BASE_DIR, DATA_ROOT, engine
from .database import Base, engine as db_engine, get_db
from .dataset_importer import import_uploaded_dataset
from .models import TelemetryRun
from .mpi_runner import analyze_mpi, mpi_available
from .schemas import (
    BatchAnalyzeRequest,
    BatchAnalyzeResponse,
    ChokePointAnalyzeRequest,
    ChokePointAnalyzeResponse,
    DatasetInfo,
    MpiAnalyzeRequest,
    MpiAnalyzeResponse,
    NodeItem,
    PathAnalyzeRequest,
    PathAnalyzeResponse,
    RemediateRequest,
    RemediateResponse,
    TelemetryOut,
)

Base.metadata.create_all(bind=db_engine)

app = FastAPI(
    title="Parallel AD Attack-Path Analyzer API",
    description="FastAPI orchestration over C11 + OpenMP CSR backbone with SQL telemetry",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "datasets": engine.list_datasets(),
        "cpu_count": os.cpu_count() or 1,
        "platform": platform.machine(),
        "mpi_available": mpi_available(),
    }


@app.get("/api/datasets", response_model=List[DatasetInfo])
def list_datasets():
    names = engine.list_datasets()
    return [engine.get_dataset_stats(name) for name in names]


@app.post("/api/datasets/upload", response_model=DatasetInfo)
async def upload_dataset(
    name: str = Form(...),
    files: List[UploadFile] = File(...),
):
    payloads = []
    for f in files:
        content = await f.read()
        payloads.append((f.filename or "upload.json", content))

    try:
        safe_name = import_uploaded_dataset(DATA_ROOT, name, payloads)
        engine.evict_graph(safe_name)
        return engine.get_dataset_stats(safe_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to import dataset: {exc}")


@app.get("/api/nodes", response_model=List[NodeItem])
def search_nodes(
    dataset: str = Query("large"),
    q: str = Query(""),
    hvt_only: bool = Query(False),
    limit: int = Query(40, ge=1, le=200),
):
    try:
        return engine.search_nodes(dataset, q, hvt_only, limit)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/analyze/path", response_model=PathAnalyzeResponse)
def analyze_path(req: PathAnalyzeRequest, db: Session = Depends(get_db)):
    try:
        res = engine.analyze_path(req.dataset, req.source_id, req.target_id, req.mode, req.threads)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    elapsed = res["omp_ms"] if res["omp_ms"] is not None else (res["seq_ms"] or 0.0)
    summary = (
        f"Path {'found (' + str(res['hop_count']) + ' hops)' if res['found'] else 'not found'}"
        f" from #{res['source_id']} to #{res['target_id']}"
    )

    row = TelemetryRun(
        dataset=req.dataset,
        operation="shortest_path",
        mode=req.mode,
        threads=req.threads if req.mode != "seq" else 1,
        num_nodes=res["num_nodes"],
        num_edges=res["num_edges"],
        queries=1,
        elapsed_ms=elapsed,
        baseline_ms=res["seq_ms"],
        speedup=res["speedup"],
        efficiency_pct=res["efficiency_pct"],
        summary_text=summary,
        path_json=json.dumps(res["steps"]),
    )
    db.add(row)
    db.commit()
    return res


@app.post("/api/analyze/batch", response_model=BatchAnalyzeResponse)
def analyze_batch(req: BatchAnalyzeRequest, db: Session = Depends(get_db)):
    try:
        res = engine.analyze_batch(req.dataset, req.queries, req.threads, req.mode)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    elapsed = res["omp_ms"] if res["omp_ms"] is not None else (res["seq_ms"] or 0.0)
    summary = f"Batch K={res['queries']}: {res['paths_found']} paths found (avg {res['avg_hops']} hops)"

    row = TelemetryRun(
        dataset=req.dataset,
        operation="multi_source_batch",
        mode=req.mode,
        threads=req.threads if req.mode != "seq" else 1,
        num_nodes=res["num_nodes"],
        num_edges=res["num_edges"],
        queries=res["queries"],
        elapsed_ms=elapsed,
        baseline_ms=res["seq_ms"],
        speedup=res["speedup"],
        efficiency_pct=res["efficiency_pct"],
        summary_text=summary,
    )
    db.add(row)
    db.commit()
    return res


@app.post("/api/analyze/chokepoints", response_model=ChokePointAnalyzeResponse)
def analyze_chokepoints(req: ChokePointAnalyzeRequest, db: Session = Depends(get_db)):
    try:
        res = engine.analyze_chokepoints(req.dataset, req.queries, req.top_k, req.threads, req.mode)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    elapsed = res["omp_ms"] if res["omp_ms"] is not None else (res["seq_ms"] or 0.0)
    top_cov = res["top_edges"][0]["coverage_pct"] if res["top_edges"] else 0.0
    summary = (
        f"Choke-Points K={res['queries']}: {len(res['top_edges'])} ranked "
        f"(top edge covers {top_cov}% of {res['paths_found']} paths)"
    )

    row = TelemetryRun(
        dataset=req.dataset,
        operation="chokepoint_audit",
        mode=req.mode,
        threads=req.threads if req.mode != "seq" else 1,
        num_nodes=res["num_nodes"],
        num_edges=res["num_edges"],
        queries=res["queries"],
        elapsed_ms=elapsed,
        baseline_ms=res["seq_ms"],
        speedup=res["speedup"],
        efficiency_pct=res["efficiency_pct"],
        summary_text=summary,
    )
    db.add(row)
    db.commit()
    return res


@app.post("/api/analyze/remediate", response_model=RemediateResponse)
def simulate_remediation(req: RemediateRequest, db: Session = Depends(get_db)):
    try:
        res = engine.simulate_remediation(
            req.dataset, req.queries, req.blocked_edge_ids, req.threads, req.mode
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    elapsed = res["omp_ms"] if res["omp_ms"] is not None else (res["seq_ms"] or 0.0)
    summary = (
        f"What-If Revoke ({res['blocked_count']} edges, K={res['queries']}): "
        f"{res['paths_collapsed']}/{res['baseline_paths_found']} paths collapsed ({res['collapse_pct']}%)"
    )

    row = TelemetryRun(
        dataset=req.dataset,
        operation="remediate_simulate",
        mode=req.mode,
        threads=req.threads if req.mode != "seq" else 1,
        num_nodes=res["num_nodes"],
        num_edges=res["num_edges"],
        queries=res["queries"],
        elapsed_ms=elapsed,
        baseline_ms=res["seq_ms"],
        speedup=res["speedup"],
        efficiency_pct=res["efficiency_pct"],
        summary_text=summary,
    )
    db.add(row)
    db.commit()
    return res


@app.post("/api/analyze/mpi", response_model=MpiAnalyzeResponse)
def analyze_mpi_endpoint(req: MpiAnalyzeRequest, db: Session = Depends(get_db)):
    try:
        res = analyze_mpi(req.dataset, req.ranks, req.omp_threads, req.queries, req.verify)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))

    summary = (
        f"{res['paradigm']} {res['ranks']}R x {res['omp_threads']}T: "
        f"{res['paths_found']}/{res['queries']} paths"
        + ("" if res["verified"] is None else (", verified" if res["verified"] else ", MISMATCH"))
    )
    row = TelemetryRun(
        dataset=req.dataset,
        operation="mpi_batch",
        mode="hybrid" if req.omp_threads > 1 else "mpi",
        threads=res["workers"],
        num_nodes=res["num_nodes"],
        num_edges=res["num_edges"],
        queries=res["queries"],
        elapsed_ms=res["mpi_batch_ms"],
        baseline_ms=res["seq_batch_ms"],
        speedup=res["batch_speedup"],
        efficiency_pct=res["batch_efficiency_pct"],
        summary_text=summary,
    )
    db.add(row)
    db.commit()
    return res


def _read_csv_rows(name: str, int_cols, float_cols):
    csv_path = os.path.join(BASE_DIR, "benchmarks", name)
    if not os.path.exists(csv_path):
        return []
    with open(csv_path, "r", newline="") as f:
        rows = []
        for r in csv.DictReader(f):
            row = dict(r)
            for c in int_cols:
                row[c] = int(r[c])
            for c in float_cols:
                row[c] = float(r[c])
            rows.append(row)
        return rows


@app.get("/api/scaling/mpi")
def get_mpi_scaling_csv():
    return _read_csv_rows(
        "mpi_scaling.csv",
        ["V", "E", "K", "ranks", "omp_threads", "workers"],
        ["seq_reach_ms", "reach_ms", "reach_speedup", "reach_comm_ms", "seq_batch_ms",
         "batch_ms", "batch_speedup", "batch_efficiency_pct", "batch_comm_ms"],
    )


@app.get("/api/scaling/weak")
def get_weak_scaling_csv():
    return _read_csv_rows(
        "weak_scaling.csv",
        ["ranks", "omp_threads", "workers", "K"],
        ["base_t1_ms", "batch_ms", "weak_efficiency_pct"],
    )


@app.get("/api/telemetry", response_model=List[TelemetryOut])
def get_telemetry(limit: int = Query(30, ge=1, le=200), db: Session = Depends(get_db)):
    return (
        db.query(TelemetryRun)
        .order_by(TelemetryRun.id.desc())
        .limit(limit)
        .all()
    )


@app.get("/api/scaling")
def get_scaling_csv():
    csv_path = os.path.join(BASE_DIR, "benchmarks", "omp_scaling.csv")
    if not os.path.exists(csv_path):
        return []
    with open(csv_path, "r", newline="") as f:
        reader = csv.DictReader(f)
        rows = []
        for r in reader:
            rows.append({
                "dataset": r["dataset"],
                "V": int(r["V"]),
                "E": int(r["E"]),
                "K": int(r["K"]),
                "threads": int(r["threads"]),
                "seq_reach_ms": float(r["seq_reach_ms"]),
                "omp_reach_ms": float(r["omp_reach_ms"]),
                "reach_speedup": float(r["reach_speedup"]),
                "seq_batch_ms": float(r["seq_batch_ms"]),
                "omp_batch_ms": float(r["omp_batch_ms"]),
                "batch_speedup": float(r["batch_speedup"]),
                "batch_efficiency_pct": float(r["batch_efficiency_pct"]),
            })
        return rows
