# Everything in This Project Explained Simply (Including All PDC Concepts)

If you are presenting this project, preparing for a viva, or just want to understand **what every file does and how it connects to CS-426 (Parallel & Distributed Computing)**, this guide explains everything in plain, easy English.

---

## 1. What Is This Project in 30 Seconds?

Imagine a huge company using **Active Directory (AD)**—the system Windows networks use to manage users, groups, and computers.
- Every **User**, **Group**, **Computer**, or **Service Account** is a **Node** (a dot).
- Every **Permission** (like *"Alice is a MemberOf Helpdesk"* or *"Helpdesk has WriteDacl over Domain Admins"*) is a **Directed Edge** (an arrow).
- The most powerful accounts (like **Domain Admins** or **Enterprise Admins**) are called **HVTs (High-Value Targets)**—think of them as the bank vault.

**The Problem:** In a big company, there can be **500,000 nodes and 5,000,000 edges**. If a hacker breaks into a random employee's laptop (a **foothold**), can they chain permissions to reach the vault? And if you want to check **2,000 different footholds** at once, doing it one-by-one in Python or Neo4j (like BloodHound) is slow.

**What We Built:**
1. A super-fast **C11 + OpenMP** engine that uses **multiple CPU cores at the same time** to search this 5-million-edge graph in milliseconds.
2. A **Research-Gap Feature (Phase B)**:
   - **Choke-Point Criticality:** Finds which specific permission arrows are used by the *most* attack paths.
   - **Zero-Copy "What-If" Remediation:** Lets a defender click a checkbox to "revoke" 1–3 dangerous permissions and instantly see how many attack paths collapse—**without copying or rebuilding the graph**.
3. A **FastAPI + SQLite + React Web Dashboard** so you can upload real BloodHound dumps, visualize attack chains, test remediations, and see live parallel speedup charts.

---

## 2. How the Whole System Fits Together (When You Click a Button)

Suppose you open the React dashboard (`http://127.0.0.1:5173`) and click **"Rank Choke-Points"**:

1. **React (`frontend/src/App.jsx` & `ChokePointPanel.jsx`)** sends a JSON HTTP request (`POST /api/analyze/chokepoints`) to FastAPI.
2. **FastAPI (`backend/main.py`)** checks that your inputs are valid using Pydantic (`backend/schemas.py`).
3. **The C Bridge (`backend/c_bridge.py`)** uses Python's `ctypes` library to call our compiled C shared library (`build/libattackgraph.so`).
   - *Important trick:* `ctypes.CDLL` **releases Python's GIL (Global Interpreter Lock)** while C runs, so OpenMP threads run at full native speed!
   - It also keeps the loaded graph in RAM using a **reference counter** (`_GraphEntry`) so two users can query the same graph safely at the same time, even if someone uploads a new version.
4. **C11 + OpenMP (`src/openmp/bfs_omp.c`)** spawns `p` CPU threads, runs the parallel BFS / choke-point / remediation kernel over the CSR arrays, and returns the result struct to Python.
5. **SQL Telemetry (`backend/models.py` & `database.py`)** saves the run (dataset, threads, `SEQ` time, `OMP` time, speedup) into `telemetry.db`.
6. **React** displays the ranked choke-point table, progress bars, and speedup numbers on screen.

---

## 3. Folder-by-Folder Map of the Codebase

| Folder / File | What It Does in Plain English |
| :--- | :--- |
| `src/common/graph.h` & `graph.c` | Defines the **CSR graph format** and loads graphs from `nodes.tsv`/`edges.tsv` or from the ultra-fast binary cache `graph.csrbin`. |
| `src/serial/bfs_seq.c` | **Single-threaded (1 CPU core) baseline** (`T₁`). Every parallel function has a matching serial version here so we can prove exactness (`SEQ == OMP`) and measure true speedup. |
| `src/openmp/bfs_omp.c` | **The heart of the PDC project.** Contains all OpenMP parallel kernels: level-synchronous BFS, multi-source batch audit, parallel choke-point ranking, and zero-copy bitmask remediation. |
| `src/openmp/main_omp.c` & `src/serial/main.c` | Command-line programs (`build/bfs_omp`, `build/bfs_serial`) for running fast terminal benchmarks without starting the web server. |
| `Makefile` | Compiles the C code with `-O3 -std=c11 -Wall -Wextra -march=native -fopenmp` into `bfs_serial`, `bfs_omp`, and `libattackgraph.so`. |
| `backend/c_bridge.py` | Connects Python to `build/libattackgraph.so` using `ctypes`. Manages graph caching and safe eviction. |
| `backend/dataset_importer.py` | Converts uploaded BloodHound `.json`/`.zip` files or `.edgelist` files into `nodes.tsv` + `edges.tsv`. |
| `backend/main.py`, `models.py`, `schemas.py`, `database.py` | The FastAPI web server, request/response schemas, and SQLite/PostgreSQL telemetry table (`telemetry_runs`). |
| `frontend/src/App.jsx` | Main React app with the Attack-Path Workbench (`/`) and navigation to `/benchmarks`. |
| `frontend/src/components/PathVisualizer.jsx` | Draws the shortest privilege-escalation chain as a clean horizontal SVG diagram. |
| `frontend/src/components/ChokePointPanel.jsx` | Displays the ranked choke-point edges, checkboxes to revoke them, and the live What-If Remediation collapse metrics. |
| `frontend/src/components/BenchmarksPage.jsx` & `ScalingCharts.jsx` | Displays the `/benchmarks` page: live `SEQ` vs. `OMP` runner, empirical scaling charts from `benchmarks/omp_scaling.csv`, and the SQL telemetry table. |
| `scripts/gen_ad_graph.py` | Generates the `small` (10K nodes), `medium` (100K nodes), and `large` (500K nodes / 5M edges) AD graphs from `external/TestEnvironment_AD`. |
| `scripts/run_omp_scaling.py` | Runs `bfs_omp` for `p = 1, 2, 4, 8, 16` threads across all 3 datasets and writes `benchmarks/omp_scaling.csv`. |

---

## 4. Every PDC (Parallel & Distributed Computing) Concept Used — Made Easy

### A. Why CSR (Compressed Sparse Row)?
If you store a 5-million-edge graph using linked lists or Python dicts, every node is scattered randomly in RAM. The CPU wastes most of its time waiting for RAM (**cache misses**).

**CSR** packs the entire graph into flat, side-by-side arrays:
- `col_idx[]`: All destination nodes packed in one giant contiguous array.
- `edge_type[]`: The AD permission type (`0=MemberOf`, `1=GenericAll`, `2=WriteDacl`, etc.) for each edge.
- `row_ptr[]`: Tells you where each node `u`'s neighbors start and end: `row_ptr[u]` to `row_ptr[u + 1]`.

**Why PDC cares:** Contiguous arrays fit neatly into CPU **L1/L2/L3 cache lines** (spatial locality), and because they are **read-only** during BFS, all OpenMP threads can read them simultaneously with **zero locks**!

**What is `.csrbin`?** Parsing 5 million text lines in `edges.tsv` took **~2.96 seconds**. We dump the raw CSR arrays straight to a binary file `graph.csrbin` (written atomically via a `.tmp` file + `rename()`), cutting load time down to **~25–55 milliseconds** (~50x faster!).

---

### B. Shared-Memory Parallelism with OpenMP
**OpenMP** lets one C program use multiple CPU cores that all share the same RAM. You tell the compiler where to parallelize using `#pragma omp ...`:
- `#pragma omp parallel num_threads(nthreads)`: Spawns a team of `nthreads` worker threads.
  - *Phase A Bug We Fixed:* Earlier code called `omp_set_num_threads()`, which mutates global state and can race when two FastAPI HTTP requests arrive at once. Using an explicit `num_threads(nthreads)` clause on every region makes it 100% thread-safe.
- `#pragma omp for schedule(dynamic, chunk)`: Splits a `for` loop across threads dynamically.
  - **Why `dynamic` instead of `static`?** AD graphs are **scale-free (power-law)**—some hub groups like `Domain Users` have thousands of edges while normal users have 2. With `static` scheduling, one unlucky thread gets all the hubs while other threads sit idle (**load imbalance**). `schedule(dynamic, 64)` (or `4` for batch) hands out small chunks on demand so all cores stay busy!
- `reduction(+:edges_inspected)`: Each thread counts in its own private variable and OpenMP safely adds them together at the end—preventing race conditions and **false sharing**.

---

### C. Intra-Query Parallelism (Level-Synchronous Parallel BFS)
Used in `omp_bfs_reachability` and `omp_bfs_shortest_hvt` to speed up a **single** huge BFS search:
1. BFS explores the graph wave by wave (each wave is called a **frontier**).
2. All nodes in the current wave can be explored in parallel by different threads.
3. **The Race Condition Problem:** What if Thread 1 and Thread 2 both discover Node `42` at the exact same nanosecond? If both add Node `42` to the next wave, we do duplicate work or corrupt memory.
4. **Our Solution — Atomic CAS (`__atomic_compare_exchange_n`):**
   - Instead of a slow global mutex lock, we use a hardware CPU instruction called **Compare-And-Swap (CAS)**: *"If `visited[42]` is still `0`, atomically set it to `1` and tell me I won."* Only **one** thread can ever win!
5. **Thread-Local Buffers + Prefix Sums:**
   - Instead of all threads fighting to append to one shared `next_frontier[]` array, each thread writes its newly discovered nodes into its own private buffer `lbufs[tid]`.
   - At the end of the level, a quick **prefix sum** calculates each thread's starting offset, and every thread `memcpy`s its private buffer into `next_frontier[]` in parallel without overlapping!
6. **Sequential Fast-Path Threshold (`curr_size < 512` or `V < 25,000`):**
   - Waking up OpenMP threads has a small overhead (microseconds to milliseconds). If a graph is tiny (`small`, 10K nodes) or a BFS wave only has 5 nodes, running it on 1 core is faster than waking up 16 threads. This fix eliminated a **56x slowdown** we caught on `small` at `p=16`!

---

### D. Inter-Query Parallelism (Multi-Source Batch Auditing) & The `memset` Memory-Bandwidth Trap
Used in `omp_multi_source_hvt` when auditing `K = 2,000` different footholds:
- Instead of parallelizing *inside* one BFS, each thread runs **its own complete BFS** for a different foothold `q` (`#pragma omp for schedule(dynamic, 4)`).
- **Zero atomic CAS, zero level barriers!** This is called **embarrassingly parallel / coarse-grained parallelism**, which is why Batch Auditing scales much better (**3.25x on 4 vCPUs, 81.1% efficiency**) than single-source BFS (**1.36x–1.67x**).

**The Biggest PDC Bottleneck We Fixed (`memset` vs. `visited_gen[]`):**
- Originally, before each of the `2,000` queries, every thread ran `memset(visited, 0, 500000)` to clear its visited array.
- `2,000 queries × 500 KB = 1 GB` of RAM writes! Even though each query only touched ~100 nodes before finding an HVT, it was wiping 500,000 bytes every time!
- When 8–16 threads all ran `memset` at once, they **saturated DRAM memory bandwidth** (the highway to RAM jammed completely!).
- **Our Fix — Generation Stamping (`uint16_t visited_gen[]`):**
  - Instead of wiping the array with `0`, we keep a counter `gen = 1, 2, 3, ...`.
  - A node `v` is visited in query #5 if `visited_gen[v] == 5`.
  - To start query #6, we just do `gen++`! **Zero `memset`!** We only wipe the array once every 65,535 queries when `uint16_t` wraps around.

---

### E. Our Research-Gap Innovation (Phase B) Explained Simply

**What was missing in past research?**
- **BloodHound (Neo4j):** Knows AD permissions, but runs on a slow JVM database, has no parallel multi-source choke-point engine, and requires mutating the DB to test fixes.
- **Beamer et al. (SC '12):** Super-fast OpenMP BFS, but completely ignores edge labels (doesn't know `WriteDacl` vs `MemberOf`), doesn't reconstruct attack paths, and doesn't model remediation.
- **MulVAL (ACM CCS '06):** Sequential Datalog logic rules, not built for parallel 5M-edge identity graphs.
- **Bader & Madduri (ICPP '06):** Parallel all-pairs betweenness centrality takes $O(V \cdot E)$ time (~2.5 trillion operations on our Large graph!) and wastes time on non-HVT pairs.

**How Our Two Phase B Kernels Solve This:**
1. **Parallel Choke-Point Criticality (`omp_chokepoint_audit`):**
   - Runs `K` foothold-to-HVT shortest paths in parallel, recording the exact CSR edge index (`parent_edge_idx[v]`) of every hop.
   - *Smart PDC Memory Trick:* Instead of giving each thread a 5-million-entry counter array (`160 MB` for 8 threads!), each thread pushes only the edges it actually used (~3 per query) into a tiny local `EdgeHit` list (~100 KB total!). After the parallel region, we sort and count hits deterministically so `SEQ` and `OMP` always match 100%.
2. **Zero-Copy CSR Bitmask What-If Remediation (`omp_remediate_simulate`):**
   - Instead of copying the 5M-edge CSR graph to delete 3 edges, we create a tiny **bitset** (`1 bit per edge` = **625 KB** for 5M edges!).
   - If bit `e` is `1`, BFS simply skips edge `e`.
   - *Smart Algorithmic Proof (Fast-Path):* If a foothold's original shortest path did **not** use any of the revoked edges, deleting those edges cannot break or shorten that path—so we **skip running the second BFS** for that foothold! Only affected footholds re-run masked BFS. This gave us **2.82x speedup on `medium`** and **2.28x on `large`** on 4 vCPUs!

---

### F. Key PDC Metrics (For Your Report & Viva)
- **Speedup ($S_p$):** How many times faster `p` threads are than 1 thread:
  $$S_p = \frac{T_1}{T_p}$$
  *(Example: `medium` batch took `180.68 ms` sequential and `55.67 ms` with 4 threads $\rightarrow S_4 = 3.25\text{x}$.)*
- **Parallel Efficiency ($E_p$):** How well each CPU core is utilized:
  $$E_p = \frac{S_p}{p} \times 100\%$$
  *(Example: `3.25 / 4 = 81.1%` efficiency!)*
- **Strong Scaling:** Keeping the dataset size fixed (e.g., `large` = 500K nodes) while increasing threads `p = 1, 2, 4, 8, 16`.
- **Amdahl's Law:** If even 15% of a program is serial (or bottlenecked by RAM bandwidth), you can never get infinite speedup no matter how many threads you add.
- **Oversubscription:** On a 4-core machine, running `p = 8` or `p = 16` threads means multiple threads fight for the same 4 physical cores, causing OS context-switching overhead—which is why speedup peaks at `p = 4` on our 4-vCPU VM!

---

## 5. Quick Viva Q&A Cheat Sheet

**Q1: Why didn't you just write the parallel BFS in Python?**  
*A:* Python has the Global Interpreter Lock (GIL), which prevents multiple threads from executing Python bytecode simultaneously. By writing the engine in C11 + OpenMP and calling it via `ctypes` (which releases the GIL), we get true bare-metal multicore parallelism and cache-friendly CSR memory layout.

**Q2: Why does Multi-Source Batch scale better than Single-Source Reachability?**  
*A:* Single-source BFS requires atomic Compare-And-Swap (`CAS`) on `visited[]` and a synchronization barrier after every BFS level. Multi-source batch runs independent queries per thread with zero locks, zero atomics, and zero barriers during traversal.

**Q3: Why did you use `schedule(dynamic)` instead of `schedule(static)`?**  
*A:* Active Directory graphs follow a power-law degree distribution—hub groups like `Domain Users` have thousands of edges while normal users have very few. Dynamic scheduling prevents load imbalance where one thread gets stuck processing all the hubs.

**Q4: How did you fix the DRAM bandwidth bottleneck in batch auditing?**  
*A:* Originally, calling `memset(visited, 0, V)` on every query wrote 1 GB of RAM across 2,000 queries on the 500K-node graph. Replacing it with a `uint16_t visited_gen[]` generation counter eliminated per-query `memset` completely.

**Q5: What is the difference between your project and BloodHound?**  
*A:* BloodHound uses Neo4j/Cypher (JVM graph database) primarily for single-path discovery and requires mutating the database to test remediations. Our engine replaces traversal with bare-metal C11 + OpenMP CSR, ranks parallel multi-source choke-point edges, and simulates revocations non-destructively via a zero-copy CSR bitmask.

**Q6: How do you prove your parallel code gives the exact same answer as the sequential code?**  
*A:* Every OpenMP kernel has a matching sequential baseline (`bfs_seq.c`), and both `bfs_omp --mode both` and our automated `TestClient` suite assert exact equality on reachable nodes, hop counts, ranked choke-point edges, and remediation collapse counts.
