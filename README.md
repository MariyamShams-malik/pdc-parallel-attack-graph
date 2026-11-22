# Parallel Graph and Attack-Path Analysis Engine

**Course:** CS-426 — Parallel and Distributed Computing (Theory & Lab)  
**Project Topic:** Project #12 — Parallel Graph and Attack-Path Analysis `[OpenMP / MPI]`

## 1. Project Overview
Enterprise identity networks (such as Active Directory environments) can be modeled as large directed graphs containing tens of thousands to millions of entities and permission edges. Finding privilege-escalation paths via Breadth-First Search (BFS) and shortest-path traversal becomes a severe sequential bottleneck at scale due to irregular memory access and multi-source auditing workloads.

This repository hosts our **C + OpenMP** parallel graph and attack-path analysis engine built on a cache-friendly **Compressed Sparse Row (CSR)** representation, along with benchmarking scripts and our companion visualization stack.

## 2. Team Members & Independent Work Division
Each team member works independently against a shared CSR interface (`src/common/csr.h`), owning both a **Core (Difficult)** parallel-computing component and a **Supporting (Easy)** engineering task.

| Name | Roll Number | Role | Core (Difficult) Responsibilities | Supporting (Easy) Responsibilities |
| :--- | :--- | :--- | :--- | :--- |
| **Mariyam Shams** | 241529 | **Team Lead** | Intra-query level-synchronous parallel BFS in C/OpenMP (atomic CAS, dynamic scheduling, thread-local frontier merging) | Shared CSR header spec, Git branch/tag governance, Scope Pack & final report integration |
| **Muhammad Usman** | 241513 | Member | Inter-query multi-source batch shortest-path solver in OpenMP (lock-free CSR, thread-private buffers) & optional MPI prototype | Sequential CSR BFS baseline (`T1`) and serial-vs-parallel path correctness tests |
| **Mahaavia Imran** | 241500 | Member | Kernel timing isolation (`omp_get_wtime`), strong/weak scaling benchmark harness, `perf` cache profiling & C-to-FastAPI bridge | Synthetic power-law graph generator, BadBlood dataset prep, and PostgreSQL/React dashboard |

## 3. Planned Parallelization Strategies
1. **Sequential Baseline (`src/serial/`):** Single-threaded queue-based BFS and shortest-path reconstruction over contiguous CSR arrays (`row_ptr`, `col_idx`, `edge_type`).
2. **Intra-Query Level-Synchronous Parallel BFS (`src/openmp/`):** OpenMP frontier-parallel BFS using dynamic scheduling, atomic compare-and-swap on `visited[]`, and thread-local frontier buffers merged per level.
3. **Inter-Query Multi-Source Batch Solver (`src/openmp/`):** Parallel traversal across `K` distinct compromised footholds sharing read-only CSR arrays lock-free with thread-private `visited[]` and `parent[]` arrays.
4. **Optional Distributed Prototype (`src/mpi/`):** Exploratory 1D vertex-partitioned MPI traversal for cross-process communication analysis.

## 4. Repository Structure
```text
pdc-parallel-attack-graph/
├── README.md                  # Project overview, work division, build & branch policy
├── .gitignore                 # Excludes binaries, build artifacts, large datasets
├── docs/                      # Scope Pack PDF, architecture notes, reports
├── src/
│   ├── common/                # Shared CSR header/loader, graph structs, timers
│   ├── serial/                # Sequential baseline BFS & correctness tests
│   ├── openmp/                # Level-synchronous BFS & multi-source batch kernels
│   └── mpi/                   # Optional MPI distributed-memory prototype
├── scripts/                   # Synthetic scale-free graph generator & benchmark runner
└── benchmarks/                # Raw CSV runtime logs and scaling metrics
```

## 5. Build & Execution (Planned)
```bash
# Compile sequential baseline
gcc -O3 -march=native src/serial/bfs_serial.c src/common/csr.c -o build/bfs_serial

# Compile OpenMP parallel engine
gcc -O3 -fopenmp -march=native src/openmp/bfs_omp.c src/common/csr.c -o build/bfs_omp

# Example run (p = 8 threads)
OMP_NUM_THREADS=8 OMP_PROC_BIND=close ./build/bfs_omp --graph data/synth_1m.edgelist --source 0 --target 42
```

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