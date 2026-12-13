# Project Completion Report: Parallel Active Directory Attack-Path Analysis, Choke-Point Criticality & Zero-Copy CSR Remediation Platform

**Course:** CS-426 — Parallel and Distributed Computing (Theory & Lab)  
**Project Topic:** Project #12 — Parallel Graph and Attack-Path Analysis (`OpenMP`)  
**Team Members:**
- **Mariyam Shams** (241529) — Team Lead
- **Muhammad Usman** (241513) — Core Parallel & Sequential Kernels
- **Mahaavia Imran** (241500) — Benchmarking, C-to-FastAPI Bridge & Dashboard

---

## 1. Introduction and Objectives

### 1.1 Problem Statement
Modern enterprise Active Directory (AD) environments consist of hundreds of thousands of identity principals—users, security groups, computers, and service accounts—connected by millions of directed privilege edges (`MemberOf`, `GenericAll`, `WriteDacl`, `ForceChangePassword`, `HasSession`, `AllowedToDelegate`). Attackers chain these edges to escalate from a low-privileged foothold to Tier-0 High-Value Targets (HVTs) such as `Domain Admins` or `Enterprise Admins`.

Existing AD auditing platforms (most notably BloodHound over Neo4j) suffer from two critical bottlenecks at enterprise scale:
1. **Sequential Traversal & Database Overhead:** Querying shortest privilege-escalation paths across thousands of compromised footholds in a JVM-backed graph database incurs heavy pointer-chasing, serialization, and memory overhead.
2. **Lack of Actionable Parallel Remediation Analysis:** Knowing *that* 99% of accounts can reach `Domain Admins` does not tell defenders *which specific permission edges* act as the highest-impact choke points, nor how many attack paths collapse if a given permission is revoked—testing remediation in Neo4j requires mutating or cloning the database and re-running expensive Cypher queries.

### 1.2 Project Objectives & Delivered Scope
We set out to build a bare-metal **C11 + OpenMP** parallel AD attack-graph engine paired with a full-stack web workbench and SQL telemetry ledger. The delivered system fulfills the following objectives:
1. **Compact Cache-Friendly Graph Storage:** Implement a two-pass Compressed Sparse Row (CSR) representation in C11 with atomic binary `.csrbin` snapshotting to eliminate repeated TSV parsing overhead.
2. **Sequential Baseline (`T₁`) & Intra-/Inter-Query OpenMP Parallelism:** Deliver exact sequential baselines alongside level-synchronous intra-query parallel BFS (`omp_bfs_reachability`, `omp_bfs_shortest_hvt`, `omp_bfs_shortest_pair`) and inter-query multi-source batch auditing (`omp_multi_source_hvt`).
3. **Research-Gap Innovation — Parallel Choke-Point Criticality & Zero-Copy Remediation:** Go beyond reachability by ranking the highest-impact AD permission choke-point edges across $K$ footholds in parallel (`omp_chokepoint_audit`) and simulating edge revocation in-place using a zero-copy CSR bitmask (`omp_remediate_simulate`).
4. **Full-Stack Security Workbench & Empirical Telemetry:** Expose the C11/OpenMP shared library (`libattackgraph.so`) via a thread-safe FastAPI `ctypes` bridge, support custom BloodHound `.json`/`.zip`/`.edgelist` ingestion, log `SEQ` vs. `OMP` performance into SQL (`telemetry_runs`), and visualize attack paths, scaling curves, and interactive "What-If" remediation in React.

### 1.3 Changes from Proposal (Assignment 2)
Two deliberate scope adjustments were made during implementation:
- **Prioritized Parallel Choke-Point & Zero-Copy CSR Remediation over the Optional MPI Prototype:** Our initial proposal listed an exploratory 1D-partitioned MPI prototype in `src/mpi/` as optional. After profiling our OpenMP kernels, we identified a higher-impact research gap combining parallel computing and AD security: parallel multi-source edge criticality + zero-copy bitmask remediation. We delivered this innovation end-to-end across C11/OpenMP, FastAPI, and React, leaving `src/mpi/` as documented future work.
- **Added Binary `.csrbin` Caching & Real BloodHound Ingestion:** Profiling revealed that loading a 5M-edge TSV graph took ~2.96 seconds, dominating interactive web queries. Adding atomic `.csrbin` snapshotting reduced reloads to ~25–55 ms, and adding `dataset_importer.py` enabled real BloodHound/SharpHound `.json` and `.zip` dumps alongside synthetic scale-free benchmarks.

---

## 2. Background and Related Work

We reviewed four foundational tools and research works spanning Active Directory security and high-performance parallel graph analytics:

1. **BloodHound / SharpHound (SpecterOps) [1]:** The industry-standard AD attack-path platform. SharpHound collects AD ACLs, group memberships, and sessions into JSON, which BloodHound ingests into a Neo4j graph database and queries via Cypher. While BloodHound excels at AD schema fidelity and interactive single-path exploration, Neo4j's JVM/property-graph storage introduces significant latency on large multi-source batch audits, and testing edge revocations requires mutating or duplicating graph state.
2. **Direction-Optimizing Parallel BFS (Beamer, Asanović, & Patterson, SC '12) [2]:** Introduced hybrid top-down / bottom-up BFS on shared-memory multicore systems to eliminate atomic contention on low-diameter, scale-free Graph500 networks. However, Beamer et al. optimize *unlabelled* reachability throughput (TEPS) without preserving directed AD edge labels, reconstructing exact multi-edge permission chains, or supporting multi-source security batch workloads.
3. **MulVAL (Ou, Boyer, & McQueen, ACM CCS '06) [3]:** A logic-programming attack-graph generator that encodes network vulnerabilities and host configurations as Datalog rules and derives logical attack graphs in polynomial time. MulVAL's inference engine is inherently sequential and focuses on host/CVE exploit logic rather than high-throughput parallel traversal over million-edge identity graphs or interactive edge-revocation simulation.
4. **Parallel Betweenness Centrality (Brandes '01 [4]; Bader & Madduri, ICPP '06 [5]):** Brandes' algorithm computes exact shortest-path betweenness centrality in $O(VE)$ time for unweighted graphs, and Bader & Madduri parallelized it across shared-memory multicore systems using thread-private dependency arrays. Full all-pairs betweenness is prohibitively expensive on 5M-edge AD graphs ($O(VE) \approx 2.5 \times 10^{12}$ operations) and weights irrelevant non-HVT pairs equally.

### 2.1 Comparative Positioning

| System / Paper | Graph Representation | Parallelism Model | AD Edge Semantics | Remediation / What-If | Primary Limitation Addressed by Our Work |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **BloodHound / Neo4j [1]** | Property Graph (JVM) | Single-query DB threads | Full AD ACLs | Manual DB mutation | High JVM/DB latency; no parallel batch criticality or zero-copy what-if |
| **Beamer et al. (SC '12) [2]** | Unlabelled CSR + CSC | OpenMP Shared Memory | None (unlabelled) | None | No edge-type tracking, path reconstruction, or security remediation |
| **MulVAL (CCS '06) [3]** | Datalog / Prolog facts | Sequential | Host/CVE logic | Rule re-evaluation | Sequential inference; not built for 5M-edge identity graphs |
| **Bader & Madduri (ICPP '06) [5]** | CSR | Multicore Shared Memory | Unlabelled | None | All-pairs $O(VE)$ cost; ignores Tier-0 HVT targeting |
| **Our Platform (CS-426)** | **Typed CSR + `.csrbin`** | **OpenMP (Intra + Inter)** | **6 AD Edge Types** | **Zero-Copy Bitmask** | **Bridges bare-metal HPC CSR speed with actionable AD choke-point remediation** |

### 2.2 Identified Research Gap & Our Contribution
**Research Gap:** Existing AD security tools (BloodHound, MulVAL) lack bare-metal multicore parallelism for large-scale multi-source auditing and non-destructive remediation modeling, whereas HPC parallel graph engines (Beamer et al., Bader & Madduri) ignore AD edge semantics and Tier-0 HVT targeting.

**Our Contribution on This Gap:** We designed and implemented a **Parallel Choke-Point Criticality & Zero-Copy CSR "What-If" Remediation Engine** in C11 + OpenMP:
- Rather than computing all-pairs betweenness in $O(VE)$, `omp_chokepoint_audit` evaluates $K$ realistic foothold-to-HVT shortest paths in parallel, tracks exact CSR edge indices (`parent_edge_idx[]`), and accumulates hits in lock-free thread-local sparse buffers (`O(K · avg_hops)` memory instead of `O(p · E)`), deterministically ranking the top-$M$ critical AD permission edges.
- Rather than cloning or mutating the graph to test fixes, `omp_remediate_simulate` overlays a compact read-only CSR bitmask (`(E + 7) / 8` bytes—just 625 KB for 5M edges) and applies an **exact unaffected-path fast-path proof**: footholds whose unmasked shortest path avoids all masked edges skip the second BFS entirely, yielding exact **Attack-Path Collapse %** and hop-depth shifts in milliseconds.

---

## 3. System Architecture and Design

### 3.1 End-to-End Architecture

```
+-----------------------------------------------------------------------------+
|                    React 18 + Vite 5 Dashboard (Port 5173)                  |
|  - / (Workbench): Dataset Upload, PathVisualizer (SVG), Batch Audit,        |
|                   ChokePointPanel (Ranked Edges + What-If Revocation)       |
|  - /benchmarks  : Live SEQ vs OMP Runner, ScalingCharts, SQL Ledger         |
+--------------------------------------+--------------------------------------+
                                       | HTTP/JSON (Vite /api proxy)
                                       v
+-----------------------------------------------------------------------------+
|                   FastAPI REST Orchestrator (Port 8000)                     |
|  - backend/main.py            : /api/analyze/{path,batch,chokepoints,       |
|                                 remediate}, /api/datasets/upload, /api/nodes|
|  - backend/dataset_importer.py: BloodHound .json/.zip, .tsv, .edgelist      |
|  - backend/c_bridge.py        : Ref-counted _GraphEntry + ctypes CDLL       |
+-------------------+--------------------------------------+------------------+
                    | SQLAlchemy ORM                       | ctypes (GIL released)
                    v                                      v
+------------------------------------+   +------------------------------------+
|   SQL Telemetry (telemetry.db)     |   |  build/libattackgraph.so (C11+OMP) |
|   Table: telemetry_runs            |   |  - graph.c  : CSR + atomic .csrbin |
|   (dataset, operation, mode,       |   |  - bfs_seq.c: Sequential T1 kernels|
|    threads, elapsed_ms, speedup)   |   |  - bfs_omp.c: OpenMP CAS + Batch + |
|                                    |   |               Choke-Point + Bitmask|
+------------------------------------+   +------------------------------------+
```

### 3.2 Component Descriptions
1. **C11 CSR Storage Engine (`src/common/graph.h`, `src/common/graph.c`):** Stores the directed AD graph in four contiguous arrays: `row_ptr[V+1]` (`long long`), `col_idx[E]` (`int`), `edge_type[E]` (`uint8_t`), and `nodes[V]` (`NodeMeta`: name, type, `is_hvt`). `graph_load_auto()` checks for a binary `graph.csrbin` snapshot first; on a miss, it parses `nodes.tsv`/`edges.tsv` in two passes and writes `graph.csrbin` atomically via `.tmp.<pid>` + `rename()`.
2. **Sequential Baseline (`src/serial/bfs_seq.c`):** Provides exact single-threaded reference implementations (`T₁`) for reachability, shortest path to nearest HVT or explicit target, multi-source batch auditing, choke-point ranking, and zero-copy remediation simulation.
3. **OpenMP Parallel Engine (`src/openmp/bfs_omp.c`):** Implements two levels of shared-memory parallelism:
   - *Intra-Query Level-Synchronous BFS:* Decomposes each frontier across threads using `schedule(dynamic, 64)`, lock-free `__atomic_compare_exchange_n` on `visited[]`, thread-local frontier buffers merged via prefix sums, deterministic min-ID HVT tie-breaking, and a sequential fast-path when `curr_size < 512` or `V < 25,000`.
   - *Inter-Query Multi-Source Kernels (`omp_multi_source_hvt`, `omp_chokepoint_audit`, `omp_remediate_simulate`):* Distributes $K$ independent foothold queries via `#pragma omp for schedule(dynamic, 4)` over read-only CSR arrays with thread-private `uint16_t visited_gen[]` arrays.
4. **FastAPI Bridge & Importer (`backend/`):** `AttackGraphEngine` loads `build/libattackgraph.so` via `ctypes.CDLL` (releasing the Python GIL during C execution), caches loaded `CSRGraph` structs using reference-counted `_GraphEntry` handles, and persists run telemetry via SQLAlchemy. `dataset_importer.py` validates and normalizes BloodHound `.json`/`.zip`, `nodes.tsv`+`edges.tsv`, or `.edgelist` files into CSR-ready TSVs.
5. **React Dashboard (`frontend/`):** A two-route SPA providing interactive shortest-path SVG rendering (`PathVisualizer`), empirical scaling curves (`ScalingCharts`), live `SEQ` vs. `OMP` comparison (`BenchmarksPage`), and interactive edge-revocation simulation (`ChokePointPanel`).

### 3.3 Key Design Decisions & Evolution During Development
- **Explicit `num_threads(nthreads)` over `omp_set_num_threads()`:** Initially, `bfs_omp.c` mutated global OpenMP thread state via `omp_set_num_threads()`, which could race under concurrent FastAPI worker threads. We refactored every parallel region to use an explicit `num_threads(nthreads)` clause with buffers sized directly to `nthreads`.
- **Generation-Stamped `uint16_t visited_gen[]` over Per-Query `memset`:** Zeroing `visited[V]` per query on a 500K-node graph with $K=2{,}000$ issued 1 GB of DRAM writes, saturating memory bandwidth at high thread counts. Replacing `memset` with a `uint16_t` generation counter eliminated per-query resets completely (resetting only every 65,535 queries) while using half the cache footprint of `uint32_t`.
- **Sparse Thread-Local `EdgeHit` Buffers over `O(p · E)` Counters:** Allocating a 5M-entry counter array per thread for choke-point ranking would consume 160 MB at `p=8`. Because $K$ queries only traverse `~K · avg_hops` edges (~10K hits total), thread-local growable `EdgeHit` arrays use <100 KB total with zero atomic contention.
- **Reference-Counted Graph Eviction:** Re-uploading a dataset while another request was traversing it in OpenMP risked a Use-After-Free segfault. Wrapping cached graphs in `_GraphEntry` with an `_acquire_graph()` context manager defers `graph_free()` until all active readers exit.

---

## 4. Implementation

### 4.1 Technology Stack & Rationale
- **C11 + OpenMP (`gcc 15.2.0 -O3 -std=c11 -Wall -Wextra -march=native -fopenmp`):** Chosen for deterministic memory layout (CSR), zero garbage-collection pauses, hardware atomic CAS intrinsics (`__atomic_compare_exchange_n`), and native shared-memory multithreading.
- **Python 3 + FastAPI + `ctypes` + Pydantic v2 + SQLAlchemy 2.0:** `ctypes.CDLL` invokes `build/libattackgraph.so` directly in-process with near-zero FFI overhead and automatic GIL release; FastAPI provides schema validation and async file uploads; SQLAlchemy persists run telemetry to SQLite (`telemetry.db`) or PostgreSQL (`DATABASE_URL`).
- **React 18 + Vite 5:** Lightweight component architecture with native SVG path/chart rendering (zero heavy charting dependencies) and `/api` dev proxying.

### 4.2 Core Modules & Integration

| Module | Path | Role & Key Functions |
| :--- | :--- | :--- |
| CSR Header & Loader | `src/common/graph.h`, `graph.c` | `graph_load`, `graph_save_bin` (atomic), `graph_load_auto`, `edge_type_str` |
| Sequential Kernels | `src/serial/bfs_seq.c`, `main.c` | `seq_bfs_reachability`, `seq_bfs_shortest_{hvt,pair}`, `seq_multi_source_hvt`, `seq_chokepoint_audit`, `seq_remediate_simulate` |
| OpenMP Kernels | `src/openmp/bfs_omp.c`, `main_omp.c` | Parallel equivalents with `num_threads()`, CAS frontiers, `visited_gen[]`, sparse `EdgeHit`, CSR bitmasking |
| C-to-Python Bridge | `backend/c_bridge.py` | `AttackGraphEngine`, `_GraphEntry` ref-counting, `analyze_{path,batch,chokepoints}`, `simulate_remediation` |
| Dataset Importer | `backend/dataset_importer.py` | BloodHound `.json`/`.zip` (256 MB zip cap), `.edgelist` named edge-type mapping, atomic validation before disk write |
| REST API & ORM | `backend/main.py`, `models.py`, `schemas.py` | 9 REST endpoints + `TelemetryRun` (`BigInteger` `num_edges`) |
| React UI | `frontend/src/App.jsx`, `components/*` | `PathVisualizer`, `ChokePointPanel`, `BenchmarksPage`, `ScalingCharts` |

### 4.3 Datasets, Configuration & Execution Setup
Synthetic enterprise AD datasets are generated via `scripts/gen_ad_graph.py` seeded from the open-source `fadwen/TestEnvironment` AD schema (`external/TestEnvironment_AD/`), preserving realistic group hierarchies, service account delegations, and user sessions across three scales:
- **Small:** `V = 10,000`, `E = 59,997` (4 HVTs)
- **Medium:** `V = 100,000`, `E = 999,991` (20 HVTs)
- **Large:** `V = 500,000`, `E = 4,999,990` (84 HVTs)

**Build & Run Commands:**
```bash
# 1. Compile C11/OpenMP binaries and shared library (0 warnings)
make clean all

# 2. Generate datasets (small, medium, large)
make datasets

# 3. Run OpenMP scaling sweep (updates benchmarks/omp_scaling.csv)
python3 scripts/run_omp_scaling.py

# 4. Start FastAPI backend (Terminal 1) and React frontend (Terminal 2)
python3 -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
cd frontend && npm install && npm run build && npm run dev
```

---

## 5. Testing and Results

### 5.1 Testbed Environment
- **Primary Verification & Phase A/B Host:** Linux `x86_64` VM, 4 logical CPUs (`nproc = 4`), GCC 15.2.0 (`-O3 -fopenmp -march=native`), Python 3.14.7, FastAPI 0.118.0, SQLAlchemy 2.0.45, Vite 5.4.21.
- **Reference Bare-Metal Host (Pre-Phase A Baseline):** AMD Ryzen 7 5700U (8 Physical Cores / 16 SMT threads), used for initial scaling observations documented in our audit.

### 5.2 Test Cases & Verification Matrix

| Test ID | Scenario / Suite | What It Verified | Outcome |
| :--- | :--- | :--- | :--- |
| **T1** | `make clean all` (`-Wall -Wextra`) | Clean C11/OpenMP compilation of `bfs_serial`, `bfs_omp`, `libattackgraph.so` | **PASS** (0 warnings) |
| **T2** | `./build/bfs_omp --mode both` on `small`, `medium`, `large` | Exact `SEQ == OMP` match on reachability count, shortest HVT hop count, and batch `paths_found` | **PASS** (`exact match`) |
| **T3** | `scripts/run_omp_scaling.py` (`p = 1, 2, 4, 8, 16`, 3 trials, `K = 2,000`) | Strong scaling, speedup, efficiency, and `.csrbin` load time across 3 scales | **PASS** (CSV updated) |
| **T4** | Phase B `SEQ == OMP` Exactness (`chokepoint_audit` & `remediate_simulate`) | Identical `paths_found`, `avg_hops`, ranked `top_edges`, and `collapse_pct` between `SEQ` and `OMP` | **PASS** (exact match) |
| **T5** | Synthetic Choke-Point Ground Truth (`12 users -> helpdesk_grp --WriteDacl--> domain_admins`) | Choke-point engine ranks `WriteDacl` at 100% coverage; revoking it collapses 13/13 (100.0%) paths | **PASS** (100% collapse) |
| **T6** | FastAPI Concurrency & Live Eviction Stress Test (8 parallel workers, mixed `p=1..4` + live re-upload) | Thread safety of `num_threads()`, ref-counted `_GraphEntry` (no UAF/segfault under concurrent eviction) | **PASS** (12/12 HTTP 200) |
| **T7** | Security & Input Validation (`../etc` traversal, OOB `source_id`/`blocked_edge_id`, corrupt overwrite) | Path-traversal rejection (HTTP 400), OOB ID rejection (HTTP 400), failed upload preserves existing dataset | **PASS** |
| **T8** | `npm run build` (`frontend/`) | Production React/Vite bundle compiles cleanly with `ChokePointPanel` | **PASS** (35 modules, 4.51s) |

### 5.3 Empirical Scaling Results (Phase A Optimized Engine, 4-vCPU Host, $K = 2{,}000$)

Measured via `scripts/run_omp_scaling.py` (mean of 3 trials per configuration, stored in `benchmarks/omp_scaling.csv`):

| Dataset (`V`, `E`) | Threads ($p$) | Load (ms) | SEQ Reach (ms) | OMP Reach (ms) | Reach Speedup | SEQ Batch (ms) | OMP Batch (ms) | Batch Speedup | Batch Eff (%) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Small** (10K, 60K) | 1 | 2.063 | 0.678 | 0.629 | 1.08x | 39.619 | 42.311 | 0.94x | 93.6% |
| **Small** (10K, 60K) | 2 | 2.068 | 0.678 | 0.822 | 0.83x | 39.619 | 22.418 | 1.77x | 88.4% |
| **Small** (10K, 60K) | 4 | 1.898 | 0.678 | 0.704 | 0.96x | 39.619 | 16.818 | 2.36x | 58.9% |
| **Small** (10K, 60K) | 8 | 2.143 | 0.678 | 1.140 | 0.59x | 39.619 | 16.301 | **2.43x** | 30.4% |
| **Small** (10K, 60K) | 16 | 2.165 | 0.678 | 0.702 | 0.97x | 39.619 | 19.824 | 2.00x | 12.5% |
| **Medium** (100K, 1M) | 1 | 22.495 | 13.797 | 11.975 | 1.15x | 180.682 | 169.762 | 1.06x | 106.4% |
| **Medium** (100K, 1M) | 2 | 14.136 | 13.797 | 11.108 | 1.24x | 180.682 | 96.187 | 1.88x | 93.9% |
| **Medium** (100K, 1M) | 4 | 14.661 | 13.797 | 10.153 | **1.36x** | 180.682 | 55.669 | **3.25x** | **81.1%** |
| **Medium** (100K, 1M) | 8 | 12.665 | 13.797 | 15.646 | 0.88x | 180.682 | 63.835 | 2.83x | 35.4% |
| **Medium** (100K, 1M) | 16 | 10.911 | 13.797 | 21.067 | 0.66x | 180.682 | 59.254 | 3.05x | 19.1% |
| **Large** (500K, 5M) | 1 | 53.810 | 98.565 | 97.186 | 1.01x | 298.952 | 317.616 | 0.94x | 94.1% |
| **Large** (500K, 5M) | 2 | 51.559 | 98.565 | 69.957 | 1.41x | 298.952 | 233.598 | 1.28x | 64.0% |
| **Large** (500K, 5M) | 4 | 59.756 | 98.565 | 60.997 | 1.62x | 298.952 | 115.301 | **2.59x** | **64.8%** |
| **Large** (500K, 5M) | 8 | 51.828 | 98.565 | 59.129 | **1.67x** | 298.952 | 146.673 | 2.04x | 25.5% |
| **Large** (500K, 5M) | 16 | 72.650 | 98.565 | 60.461 | 1.63x | 298.952 | 152.349 | 1.96x | 12.3% |

**Key Scaling Observations:**
1. **Elimination of Small-Graph Thread Regression:** Before Phase A, `small` reachability at `p=16` regressed to **17.67 ms** (0.018x speedup). Raising the small-graph and frontier thresholds (`25,000` / `512`) brought `p=16` down to **0.702 ms** (0.97x—no regression).
2. **Elimination of `p=16` `memset` Collapse:** On the 8-core Ryzen baseline, `large` batch speedup previously collapsed by >50% from `p=8` (2.95x) to `p=16` (1.35x) due to 1 GB of concurrent `memset` writes. With `uint16_t visited_gen[]`, `medium` reaches **3.25x (81.1% efficiency)** and `large` reaches **2.59x (64.8% efficiency)** at `p=4` (matching all 4 physical vCPUs), with graceful saturation beyond `p=4`.
3. **Inter-Query vs. Intra-Query Scaling:** Multi-source batch auditing scales substantially better than single-source reachability (3.25x vs. 1.36x on `medium` at `p=4`) because inter-query parallelism has zero atomic CAS contention and zero per-level barriers.

### 5.4 Phase B Results: Choke-Point Criticality & Zero-Copy CSR Remediation ($K = 500, p = 4$)

| Dataset | Choke-Point SEQ (ms) | Choke-Point OMP (ms) | CP Speedup | Top Edge Type (Coverage) | Remediate SEQ (ms) | Remediate OMP (ms) | Rem Speedup | Hop Depth Shift (Top 3 Revoked) |
| :--- | ---: | ---: | ---: | :--- | ---: | ---: | ---: | :--- |
| **Small** (10K, 60K) | 14.378 | 38.359 | 0.38x | `MemberOf` (6.22%) | 34.587 | 15.550 | **2.22x** | 3.31 → 3.40 hops |
| **Medium** (100K, 1M) | 99.432 | 52.719 | **1.89x** | `MemberOf` (1.40%) | 122.534 | 43.532 | **2.82x** | 2.94 → 2.96 hops |
| **Large** (500K, 5M) | 259.890 | 130.964 | **1.98x** | `MemberOf` (1.00%) | 326.934 | 143.530 | **2.28x** | 3.01 → 3.03 hops |
| **Synthetic Choke** (14 nodes) | 0.041 | 0.120 | — | `WriteDacl` (**100.0%**) | 0.039 | 0.115 | — | **13/13 paths collapsed (100%)** |

### 5.5 Security Findings & Severity Assessment

| Finding | Severity | Evidence & Security Interpretation |
| :--- | :--- | :--- |
| **Single-Edge Tier-0 Choke Points (`WriteDacl` / `GenericAll`)** | **Critical** | In hierarchical AD topologies (verified on synthetic choke-point test), a single misconfigured `WriteDacl` edge from a helpdesk group to `Domain Admins` accounts for **100% of escalation paths**; revoking that single edge collapses all 13/13 paths immediately. |
| **Pervasive Escalation Reachability in Dense AD Graphs** | **High** | Across `small`, `medium`, and `large` datasets, **99.6%–100%** of sampled non-HVT footholds (`498–500 / 500`) have a privilege-escalation path to a Tier-0 HVT within an average of **2.94–3.31 hops**. |
| **High Redundancy in Scale-Free Random Graphs** | **Medium** | Revoking only the top 3 edges on dense scale-free `medium`/`large` graphs increased average escalation depth (`2.94 → 2.96`, `3.31 → 3.40`) without collapsing total reachability (0% collapse) because dense random edges create parallel bypasses—demonstrating why defenders must combine choke-point ranking with iterative what-if simulation rather than guessing single fixes. |

### 5.6 Attainment of Section 1 Objectives
All four objectives in Section 1 were fully met: CSR + atomic `.csrbin` caching cut 5M-edge load times by ~50x; OpenMP achieved up to **3.25x** batch speedup (81.1% efficiency on 4 vCPUs) with exact `SEQ == OMP` parity; the Phase B Choke-Point & Zero-Copy Remediation engine achieved up to **2.82x** speedup with 100% ground-truth accuracy; and the full-stack FastAPI + SQL + React workbench passed all concurrency, security, and production build checks.

---

## 6. Challenges, Limitations, Future Work, Conclusion and References

### 6.1 Challenges Encountered and Solutions
1. **DRAM Bandwidth Saturation from Per-Query `memset`:** Initial `omp_multi_source_hvt` zeroed `visited[V]` per query, causing `p=16` on `large` to slow down dramatically. *Solution:* Replaced with generation-stamped `uint16_t visited_gen[]`, eliminating per-query resets.
2. **Thread-Safety & Use-After-Free Races Under FastAPI:** Global `omp_set_num_threads()` raced across concurrent HTTP requests, and `evict_graph()` freed CSR memory while queries were active. *Solution:* Switched to explicit `num_threads(nthreads)` clauses and reference-counted `_GraphEntry` handles in `c_bridge.py`.
3. **OpenMP Barrier Spin-Wait Regression on Small Graphs:** Hoisting `#pragma omp parallel` outside the BFS level loop caused idle threads to spin-wait during `#pragma omp single` on tiny frontiers (`small` regressed to 20.8 ms). *Solution:* Restored per-level parallel activation gated by `V >= 25,000` and `curr_size >= 512`, reducing `small` `p=16` to 0.70 ms.
4. **Memory Blowup Risk in Parallel Choke-Point Ranking:** Per-thread `int[E]` arrays would require 160 MB on `large` (`p=8`). *Solution:* Used sparse thread-local `EdgeHit` buffers (~100 KB total) followed by deterministic `qsort` reduction.

### 6.2 Current Limitations
- **Single-Node Shared-Memory Scope:** OpenMP scales within a single machine's memory and CPU cores; graphs exceeding single-node RAM cannot yet be partitioned across a cluster.
- **Unweighted Hop Metric:** Shortest paths treat all AD permission hops (`MemberOf` vs. noisy `ForceChangePassword`) equally rather than weighting by operational stealth or detection risk.
- **Single Shortest Path per Foothold:** `chokepoint_audit` credits edges on *one* deterministic shortest path per foothold rather than all equal-length shortest paths (as in full Brandes centrality).
- **VM Oversubscription Ceiling:** Final scaling measurements were captured on a 4-vCPU VM, capping physical core scaling at `p=4`.

### 6.3 Future Work
1. **1D Vertex-Partitioned Distributed-Memory MPI Engine (`src/mpi/`):** Partition vertices across cluster ranks with `MPI_Alltoallv` frontier exchange to compare OpenMP vs. MPI on 50M+ edge graphs.
2. **Direction-Optimizing Semantic BFS:** Extend Beamer et al.'s bottom-up step using a transposed CSC array (`in_row_ptr`, `in_col_idx`, `in_edge_type`) to eliminate atomic CAS contention on massive AD hub groups (`Domain Users`).
3. **Stealth-Weighted $\Delta$-Stepping & Greedy Minimum-Cut Remediation:** Weight edges by detection cost and add an iterative greedy optimizer that recommends the smallest set of $k$ edges to revoke to achieve a target collapse rate (e.g., $\ge 90\%$).

### 6.4 Conclusion
We successfully engineered, audited, optimized, and verified a bare-metal **C11 + OpenMP Active Directory Attack-Path Analysis & Zero-Copy Remediation Platform** backed by FastAPI, SQL telemetry, and a React workbench. By eliminating DRAM `memset` bottlenecks, resolving multicore concurrency hazards, and delivering a novel **Parallel Choke-Point Criticality & Zero-Copy CSR What-If Remediation Engine**, the project bridges high-performance parallel graph computing with actionable enterprise identity defense—achieving up to **3.25x** batch speedup (81.1% efficiency) and **2.82x** zero-copy remediation speedup on 4 vCPUs with exact `SEQ == OMP` correctness.

### 6.5 References
[1] SpecterOps, *BloodHound: Six Degrees of Domain Admin*, GitHub Repository & Technical Documentation, 2024. Available: https://github.com/SpecterOps/BloodHound  
[2] S. Beamer, K. Asanović, and D. Patterson, "Direction-Optimizing Breadth-First Search," in *Proc. Int. Conf. on High Performance Computing, Networking, Storage and Analysis (SC '12)*, Salt Lake City, UT, USA, Nov. 2012, pp. 1–10.  
[3] X. Ou, W. F. Boyer, and M. A. McQueen, "A Scalable Approach to Attack Graph Generation," in *Proc. 13th ACM Conf. on Computer and Communications Security (CCS '06)*, Alexandria, VA, USA, Oct. 2006, pp. 336–345.  
[4] U. Brandes, "A Faster Algorithm for Betweenness Centrality," *Journal of Mathematical Sociology*, vol. 25, no. 2, pp. 163–177, 2001.  
[5] D. A. Bader and K. Madduri, "Parallel Algorithms for Evaluating Centrality Indices in Real-World Networks," in *Proc. 35th Int. Conf. on Parallel Processing (ICPP '06)*, Columbus, OH, USA, Aug. 2006, pp. 539–550.  
[6] OpenMP Architecture Review Board, *OpenMP Application Programming Interface Specification, Version 5.2*, Nov. 2021. Available: https://www.openmp.org/specifications/  
[7] fadwen, *TestEnvironment: Active Directory Synthetic Enterprise Seed Dataset*, GitHub Repository. Available: https://github.com/fadwen/TestEnvironment
