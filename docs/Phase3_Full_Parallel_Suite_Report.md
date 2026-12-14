# CS-426 Phase 3 — Full Parallel Suite & Draft Technical Report (Week 13)

**Course:** CS-426 — Parallel and Distributed Computing (Theory)  
**Project:** #12 — Parallel Graph and Attack-Path Analysis (`[OpenMP / MPI / Hybrid]`)  
**Repository:** `https://github.com/MariyamShams-malik/pdc-parallel-attack-graph`  
**Team Members:**
- **Mariyam Shams** (`241529`) — Team Lead
- **Muhammad Usman** (`241513`) — Core Kernels (OpenMP Batch, Sequential Baseline, MPI/Hybrid)
- **Mahaavia Imran** (`241500`) — Benchmarking, Profiling, C-to-FastAPI Bridge & Dashboard

---

## 1. Executive Summary & Full Parallel Suite Architecture

In Phase 3, we completed our **full multi-paradigm parallel suite** for Active Directory (AD) attack-graph traversal over Compressed Sparse Row (CSR) graphs up to $V = 500{,}000$ nodes and $E = 4{,}999{,}990$ directed privilege edges:

1. **Sequential Baseline (`build/bfs_serial`, `src/serial/bfs_seq.c`):** Single-threaded CSR reference ($T_1$) with generation-stamped `uint16_t visited_gen[]` arrays and atomic binary `.csrbin` caching.
2. **Paradigm 1 — Shared-Memory OpenMP (`build/bfs_omp`, `src/openmp/bfs_omp.c`):**
   - *Intra-Query Level-Synchronous BFS:* Explicit `num_threads(nthreads)`, `#pragma omp for schedule(dynamic, 64)`, lock-free `__atomic_compare_exchange_n` on `visited[]`, thread-local frontier buffers merged via prefix sums, and adaptive sequential fast-path (`V < 25,000` / `curr_size < 512`).
   - *Inter-Query Multi-Source Batch, Choke-Point Criticality & Zero-Copy CSR Bitmask Remediation:* Coarse-grained `#pragma omp for schedule(dynamic, 4)` with lock-free CSR reads and `uint16_t visited_gen[]`.
3. **Paradigm 2 — Distributed-Memory Pure MPI (`build/bfs_mpi --omp-threads 1`, `src/mpi/bfs_mpi.c`):**
   - *Distributed Level-Synchronous BFS:* Partitions each frontier across $P$ MPI ranks and exchanges newly discovered vertices via `MPI_Allgather` + `MPI_Allgatherv` using a **3-state `visited[]` deduplication protocol** (`0 = unvisited`, `1 = locally claimed`, `2 = globally committed`) so cross-rank duplicates are deterministically eliminated without buffer overflow.
   - *Distributed Multi-Source Batch Solver:* Cyclically partitions $K$ footholds (`q = rank; q < K; q += size`) across ranks for natural load balancing and aggregates metrics via `MPI_Allreduce`.
4. **Hybrid Paradigm — MPI + OpenMP (`build/bfs_mpi --omp-threads T`):**
   - Initializes MPI with `MPI_THREAD_FUNNELED`. Each MPI rank spawns $T$ OpenMP threads to parallelize its local frontier slice (via atomic CAS + prefix sums) and its cyclic slice of $K$ batch footholds (via `schedule(dynamic, 4)`), combining distributed-memory scalability with shared-memory cache efficiency.

---

## 2. Correctness Verification Across All Paradigms

Before collecting timing data, every paradigm is verified against the sequential baseline (`bfs_seq.c`) using `--verify` / `--mode both`:

| Dataset (`V`, `E`) | Paradigm | Configuration | Reachable Nodes | Edges Inspected | Batch Paths ($K$) | Status |
| :--- | :--- | :--- | ---: | ---: | ---: | :--- |
| **Small** (10K, 60K) | OpenMP / MPI / Hybrid | 4T / 4R / 2R×2T | Exact match | Exact match | Exact match | **PASS** |
| **Medium** (100K, 1M) | Pure MPI | `Ranks=4, OMP=1` | `96,595` | `966,847` | `1000 / 1000` | **PASS** |
| **Medium** (100K, 1M) | Hybrid MPI+OMP | `Ranks=2, OMP=2` | `96,595` | `966,847` | `1000 / 1000` | **PASS** |
| **Large** (500K, 5M) | OpenMP / MPI / Hybrid | 4T / 4R / 2R×2T | `482,583` | `4,830,929` | `1999 / 2000` | **PASS** |

---

## 3. Systematic Experimental Campaign

All Phase 3 multi-paradigm benchmarks were executed via `scripts/run_mpi_scaling.py` (2 trials per configuration, mean reported, compiled with `gcc`/`mpicc -O3 -std=c11 -Wall -Wextra -march=native -fopenmp`) on our 4-vCPU Linux `x86_64` host (`nproc = 4`). Raw data is archived in `benchmarks/mpi_scaling.csv` and `benchmarks/weak_scaling.csv`.

### 3.1 Strong Scaling Results ($K = 2{,}000$ Fixed Workload)

| Dataset | Paradigm | Ranks ($R$) | OMP ($T$) | Workers ($W$) | Reach (ms) | Reach $S_p$ | Comm (ms) | Batch (ms) | Batch $S_p$ | Batch Eff (%) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Small** (10K, 60K) | Serial | 1 | 1 | 1 | 1.03 | 1.00x | 0.00 | 48.37 | 1.00x | 100.0% |
| **Small** | OpenMP | 1 | 2 | 2 | 1.40 | 0.74x | 0.00 | **26.41** | **1.83x** | **91.6%** |
| **Small** | OpenMP | 1 | 4 | 4 | 1.03 | 1.00x | 0.00 | 34.62 | 1.40x | 34.9% |
| **Small** | Pure MPI | 2 | 1 | 2 | 2.33 | 0.44x | 1.41 | 33.28 | 1.45x | 72.7% |
| **Small** | Pure MPI | 4 | 1 | 4 | 61.80 | 0.02x | 45.48 | 63.12 | 0.77x | 19.2% |
| **Small** | Hybrid MPI+OMP | 2 | 2 | 4 | 11.08 | 0.09x | 3.96 | 32.33 | 1.50x | 37.4% |
| **Medium** (100K, 1M) | Serial | 1 | 1 | 1 | 22.75 | 1.00x | 0.00 | 225.51 | 1.00x | 100.0% |
| **Medium** | OpenMP | 1 | 2 | 2 | 22.27 | 1.02x | 0.00 | 139.37 | 1.62x | 80.9% |
| **Medium** | OpenMP | 1 | 4 | 4 | 241.29 | 0.09x | 0.00 | **111.02** | **2.03x** | **50.8%** |
| **Medium** | Pure MPI | 2 | 1 | 2 | **20.14** | **1.13x** | 3.94 | 149.54 | 1.51x | 75.4% |
| **Medium** | Pure MPI | 4 | 1 | 4 | 274.67 | 0.08x | 258.71 | 204.52 | 1.10x | 27.6% |
| **Medium** | Hybrid MPI+OMP | 2 | 2 | 4 | 41.52 | 0.55x | 17.75 | 146.49 | 1.54x | 38.5% |
| **Large** (500K, 5M) | Serial | 1 | 1 | 1 | 142.82 | 1.00x | 0.00 | 416.11 | 1.00x | 100.0% |
| **Large** | OpenMP | 1 | 2 | 2 | **106.22** | **1.34x** | 0.00 | **251.93** | **1.65x** | **82.6%** |
| **Large** | OpenMP | 1 | 4 | 4 | 286.95 | 0.50x | 0.00 | 254.22 | 1.64x | 40.9% |
| **Large** | Pure MPI | 2 | 1 | 2 | 395.10 | 0.36x | 156.26 | 721.44 | 0.58x | 28.8% |
| **Large** | Pure MPI | 4 | 1 | 4 | 455.36 | 0.31x | 283.46 | 399.88 | 1.04x | 26.0% |
| **Large** | Hybrid MPI+OMP | 2 | 2 | 4 | 172.06 | 0.83x | 37.35 | 337.20 | 1.23x | 30.9% |

### 3.2 Weak Scaling Results ($K = 500 \times W$ Constant Work per Worker)

Weak-scaling efficiency is measured as $E_{\text{weak}}(W) = T(1, K_0) / T(W, W \cdot K_0) \times 100\%$ where $K_0 = 500$:

| Dataset | Paradigm | Config ($R \times T = W$) | Queries ($K$) | Base $T(1, 500)$ (ms) | Measured Batch (ms) | Weak Efficiency (%) |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: |
| **Medium** | OpenMP | `1 × 1 = 1` | 500 | 60.22 | 59.50 | 101.2% |
| **Medium** | OpenMP | `1 × 2 = 2` | 1,000 | 60.22 | 77.28 | 77.9% |
| **Medium** | OpenMP | `1 × 4 = 4` | 2,000 | 60.22 | **90.41** | **66.6%** |
| **Medium** | Pure MPI | `2 × 1 = 2` | 1,000 | 60.22 | **67.29** | **89.5%** |
| **Medium** | Pure MPI | `4 × 1 = 4` | 2,000 | 60.22 | 286.93 | 21.0% |
| **Medium** | Hybrid MPI+OMP | `2 × 2 = 4` | 2,000 | 60.22 | 161.64 | 37.3% |
| **Large** | OpenMP | `1 × 1 = 1` | 500 | 109.83 | 142.58 | 77.0% |
| **Large** | OpenMP | `1 × 2 = 2` | 1,000 | 109.83 | **134.63** | **81.6%** |
| **Large** | OpenMP | `1 × 4 = 4` | 2,000 | 109.83 | 264.40 | 41.5% |
| **Large** | Pure MPI | `2 × 1 = 2` | 1,000 | 109.83 | 151.32 | 72.6% |
| **Large** | Pure MPI | `4 × 1 = 4` | 2,000 | 109.83 | 649.07 | 16.9% |
| **Large** | Hybrid MPI+OMP | `2 × 2 = 4` | 2,000 | 109.83 | 367.46 | 29.9% |

---

## 4. Paradigm Trade-Off Analysis (OpenMP vs. Pure MPI vs. Hybrid)

| Dimension | Shared-Memory OpenMP | Distributed Pure MPI | Hybrid MPI + OpenMP |
| :--- | :--- | :--- | :--- |
| **Memory Footprint (Large)** | **1× CSR (~105 MB)** shared read-only | **P× CSR (~420 MB at P=4)** replicated per rank | **R× CSR (~210 MB at R=2)** — halves replication |
| **Communication Overhead** | **0.00 ms** (direct L3/RAM pointers) | High in level-sync BFS (**283.5 ms** `MPI_Allgatherv` on Large) | **7.6× lower comm** (**37.35 ms** vs. 283.46 ms at W=4) |
| **Single-Node Performance** | **Fastest** (2.03x Med, 1.65x Large; 66.6% weak eff) | Slowest at W=4 due to L3/DRAM contention across 4 processes | **Beats Pure MPI on every single dataset & kernel** |
| **Multi-Node Scalability** | Bounded to 1 shared-memory node | Scales across multi-node clusters | **Optimal for clusters** (1 rank/node × $T$ local cores) |
| **Best Use Case** | Enterprise AD graphs fitting in single-node RAM (≤50M edges) | Independent cluster jobs with minimal collectives | Multi-node enterprise clusters combining low comm + low RAM |

**Key Empirical Insights:**
1. **Why Hybrid Beats Pure MPI on Every Test:** At $W = 4$ total workers, `Hybrid (2×2)` outperformed `Pure MPI (4×1)` by **6.6×** on `Medium` Reachability (`41.52 ms` vs. `274.67 ms`), **2.6×** on `Large` Reachability (`172.06 ms` vs. `455.36 ms`), and **1.77×** on `Large` Weak Scaling (`367.46 ms` vs. `649.07 ms`). Halving the number of MPI ranks cuts both `MPI_Allgatherv` synchronization latency and per-process CSR memory replication in half.
2. **Communication vs. Computation Ratio:** In distributed level-synchronous BFS, `MPI_Allgatherv` accounts for **62%–94%** of total runtime on `Pure MPI (4R)` because every BFS level exchanges global frontiers. In contrast, distributed multi-source batch auditing spends **< 1% of runtime** in `MPI_Allreduce` (only 4 `long long` scalars reduced once at the end!).
3. **Why OpenMP Wins Single-Node Execution:** On a single 4-vCPU host, OpenMP avoids process-boundary duplication and IPC serialization completely, sustaining up to **82.6% strong efficiency** and **81.6% weak efficiency** at $W = 2$.

---

## 5. Complex Computing Problem (CP) Mapping Table

| CP Attribute | Description (Washington / Seoul Accord) | Concrete Mapping to Project #12 Artifacts |
| :--- | :--- | :--- |
| **CP1 — Depth of Knowledge Required** | Requires in-depth engineering fundamentals in parallel architecture, memory hierarchies, and graph algorithms. | Applied CSR cache-line layout (`graph.c`), hardware atomic CAS (`__atomic_compare_exchange_n`), OpenMP dynamic scheduling, MPI collectives (`MPI_Allgatherv`, `MPI_Allreduce`), and `MPI_THREAD_FUNNELED` hybrid threading (`bfs_mpi.c`). |
| **CP2 — Range of Conflicting Requirements** | Balancing competing constraints: throughput vs. memory footprint, parallelism vs. synchronization overhead, and speed vs. exactness. | Resolved `memset` DRAM saturation via `uint16_t visited_gen[]`; balanced thread-wake overhead via `OMP_PARALLEL_FRONTIER_THRESHOLD = 512`; avoided $O(p \cdot E)$ memory blowup (160 MB) using <100 KB sparse `EdgeHit` arrays; traded off Pure MPI replication vs. Hybrid `R×T` configurations. |
| **CP3 — Depth of Analysis** | No obvious single solution; requires empirical profiling, hypothesis testing, and theoretical modeling. | Conducted Amdahl's Law serial-I/O analysis (`2.96s` TSV $\to$ `28–53 ms` `.csrbin`), Strong & Weak Scaling sweeps (`omp_scaling.csv`, `mpi_scaling.csv`, `weak_scaling.csv`), and formal unaffected-path fast-path proof for zero-copy CSR bitmask remediation. |
| **CP4 — Familiarity of Issues** | Involves non-trivial real-world engineering challenges beyond textbook examples. | Diagnosed and resolved FastAPI + OpenMP `omp_set_num_threads()` races, graph-eviction Use-After-Free hazards (`_GraphEntry` ref-counting), and cross-rank duplicate frontier vertices in `MPI_Allgatherv` via 3-state `visited[]`. |
| **CP5 — Extent of Applicable Codes / Standards** | Adherence to C11, OpenMP 5.2, MPI-3.1, REST/OpenAPI, and secure input-handling standards. | Zero-warning C11 compilation (`-std=c11 -Wall -Wextra`), POSIX atomic `rename()` for `.csrbin`, Pydantic v2 schema validation, path-traversal protection, and 256 MB zip-bomb limits in `dataset_importer.py`. |
| **CP6 — Extent of Stakeholder / Ethical Constraints** | Responsible cybersecurity research without scanning unauthorized live networks. | Strictly uses authorized synthetic AD datasets (`fadwen/TestEnvironment`) and isolated BloodHound lab exports; includes transparent AI disclosure and ethical policy in `PDC Theory Project Scope Pack.pdf`. |
| **CP7 — Interdependence** | Multiple tightly coupled subsystems requiring clean interfaces across team members. | Shared CSR ABI (`src/common/graph.h`) cleanly decouples serial (`bfs_seq.c`), OpenMP (`bfs_omp.c`), MPI/Hybrid (`bfs_mpi.c`), `ctypes` bridge (`c_bridge.py`), SQL telemetry (`models.py`), and React UI (`ChokePointPanel.jsx`, `BenchmarksPage.jsx`). |

---

## 6. Reproducibility Commands
```bash
# Build all 4 targets: bfs_serial, bfs_omp, bfs_mpi, libattackgraph.so
make clean all

# Verify Pure MPI & Hybrid MPI+OpenMP exactness against Serial
mpirun --oversubscribe -np 4 ./build/bfs_mpi data/medium --omp-threads 1 --queries 1000 --verify
mpirun --oversubscribe -np 2 ./build/bfs_mpi data/medium --omp-threads 2 --queries 1000 --verify

# Re-run full Phase 3 Strong + Weak Scaling campaign
python3 scripts/run_mpi_scaling.py
```
