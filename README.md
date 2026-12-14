# Parallel Graph and Attack-Path Analysis Engine

**Course:** CS-426 — Parallel and Distributed Computing (Theory & Lab)  
**Project Topic:** Project #12 — Parallel Graph and Attack-Path Analysis `[OpenMP / MPI]`

## 1. Project Overview
Enterprise identity networks (such as Active Directory environments) can be modeled as large directed graphs containing tens of thousands to millions of entities and permission edges. Finding privilege-escalation paths via Breadth-First Search (BFS) and shortest-path traversal becomes a severe sequential bottleneck at scale due to irregular memory access and multi-source auditing workloads.

This repository hosts our **C + OpenMP** parallel graph and attack-path analysis engine built on a cache-friendly **Compressed Sparse Row (CSR)** representation, along with benchmarking scripts and our companion visualization stack.

## 2. Team Members & Independent Work Division
Each team member works independently against a shared CSR interface (`src/common/graph.h`), owning both a **Core (Difficult)** parallel-computing component and a **Supporting (Easy)** engineering task.

| Name | Roll Number | Role | Core (Difficult) Responsibilities | Supporting (Easy) Responsibilities |
| :--- | :--- | :--- | :--- | :--- |
| **Mariyam Shams** | 241529 | **Team Lead** | Intra-query level-synchronous parallel BFS in C/OpenMP (atomic CAS, dynamic scheduling, thread-local frontier merging) | Shared CSR header spec, Git branch/tag governance, Scope Pack & final report integration |
| **Muhammad Usman** | 241513 | Member | Inter-query multi-source batch shortest-path solver in OpenMP (lock-free CSR, thread-private buffers) & optional MPI prototype | Sequential CSR BFS baseline (`T1`) and serial-vs-parallel path correctness tests |
| **Mahaavia Imran** | 241500 | Member | Kernel timing isolation (`omp_get_wtime`), strong/weak scaling benchmark harness, `perf` cache profiling & C-to-FastAPI bridge | Synthetic power-law graph generator, BadBlood dataset prep, and PostgreSQL/React dashboard |

## 3. Parallelization Strategies
1. **Sequential Baseline (`src/serial/`):** Single-threaded queue-based BFS and shortest-path reconstruction over contiguous CSR arrays (`row_ptr`, `col_idx`, `edge_type`).
2. **Intra-Query Level-Synchronous Parallel BFS (`src/openmp/`):** OpenMP frontier-parallel BFS using dynamic scheduling, atomic compare-and-swap on `visited[]`, and thread-local frontier buffers merged per level.
3. **Inter-Query Multi-Source Batch Solver (`src/openmp/`):** Parallel traversal across `K` distinct compromised footholds sharing read-only CSR arrays lock-free with thread-private `visited[]` and `parent[]` arrays.
4. **Distributed / Hybrid Engine (`src/mpi/`):** 1D vertex-partitioned MPI BFS and rank-split batch solver; with `--omp-threads T > 1` it runs hybrid MPI + OpenMP.
5. **Choke-Point Audit & What-If Remediation:** ranks the edges shared by the most attack paths and simulates revoking them without rebuilding the graph.

## 4. Repository Structure
```text
pdc-parallel-attack-graph/
├── Makefile                   # Builds serial, OpenMP, MPI binaries and the shared library
├── requirements.txt           # Python deps for the FastAPI backend
├── src/
│   ├── common/                # graph.h / graph.c: CSR graph, loader, timers
│   ├── serial/                # bfs_seq.c, main.c: sequential baseline
│   ├── openmp/                # bfs_omp.c, main_omp.c: level-sync BFS, batch, choke-points
│   └── mpi/                   # bfs_mpi.c: MPI and hybrid MPI+OpenMP
├── backend/                   # FastAPI + SQLite telemetry, ctypes bridge to libattackgraph.so
├── frontend/                  # React + Vite dashboard
├── scripts/                   # Graph generator, benchmark / scaling runners
├── benchmarks/                # CSV results (OpenMP strong, MPI strong, weak scaling)
├── external/                  # Seed AD CSVs (fadwen/TestEnvironment, see its LICENSE)
└── docs/                      # Scope pack, reports, presentation
```

## 5. Build & Run
```bash
# Build everything (needs gcc with OpenMP and an MPI toolchain such as OpenMPI)
make

# Generate datasets (written to data/{small,medium,large}, git-ignored)
make datasets

# Serial baseline: <dataset_dir> [K]
./build/bfs_serial data/small 500

# OpenMP engine
./build/bfs_omp data/large --threads 8 --queries 1000 --mode both

# MPI (4 ranks) and hybrid (2 ranks x 4 threads), with serial cross-check
mpirun -np 4 ./build/bfs_mpi data/large --verify
mpirun -np 2 ./build/bfs_mpi data/large --omp-threads 4 --verify

# Scaling experiments (overwrite the CSVs in benchmarks/)
python3 scripts/run_omp_scaling.py
python3 scripts/run_mpi_scaling.py
```

### Dashboard
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn backend.main:app --port 8000      # API (needs `make` first)
cd frontend && npm install && npm run dev            # UI at http://127.0.0.1:5173
```
The **Evaluation** tab can launch MPI and hybrid runs live (`POST /api/analyze/mpi`, which shells out to `mpirun`) and shows the strong/weak scaling CSVs. See `docs/DEMO_SCRIPT.md` for a walkthrough.

Optional: `scripts/build_presentation.py` additionally needs `python-pptx` and `matplotlib`.

## 6. Branch & Tag Strategy
- **`main`**: Protected branch holding verified, compilable milestones and official submissions.
- **`dev`**: Integration branch where feature branches are merged and validated.
- **`feature/<name>`**: Independent task branches (e.g., `feature/omp-level-bfs`, `feature/serial-and-batch`, `feature/benchmark-and-gen`).

### Milestone Tags
- `v0.1-scope` — Initial repository setup, directory scaffold, README, and Scope Pack.
- `v0.2-serial-baseline` — Verified sequential CSR BFS and test harness.
- `v0.3-openmp-engine` — Completed OpenMP parallel kernels and scaling scripts.
- `v1.0-final` — Final evaluated release with full experimental results and report.

## 7. Ethics & Authorized Datasets Policy
No live organizational or university networks are scanned. All experiments use strictly authorized synthetic datasets: locally generated scale-free (power-law) directed graphs (`10^5` to `10^7` edges) and isolated open-source **BadBlood** lab exports.