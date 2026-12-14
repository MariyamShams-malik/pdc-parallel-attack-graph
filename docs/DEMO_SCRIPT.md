# Live Demo Script: Parallel AD Attack-Path Analyzer

**Course:** CS-426 PDC · **Length:** about 10 to 12 minutes · **Two parts:** CLI (engines) then GUI (dashboard)

Numbers below are from a 16-core dev machine. Yours will differ, so describe the *shape* (speedup, correctness, communication cost) rather than reading numbers aloud.

---

## 0. Pre-flight (do this before the audience arrives)

```bash
cd ~/Projects/pdc-parallel-attack-graph
make                      # builds bfs_serial, bfs_omp, bfs_mpi, libattackgraph.so
ls data/                  # expect: htb_bloodhound_sample  large  medium  small
                          # if empty: make datasets
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # first time only
(cd frontend && npm install)                                          # first time only
```

Open **three terminals**: `T1` for CLI, `T2` for the API, `T3` for the UI.

---

# PART 1: CLI Demo

## 1.1 The problem in one sentence

> "An Active Directory is a directed graph. If an attacker owns one user (a *foothold*), can permissions chain to a Domain Admin? We check thousands of footholds at once, so the search must be parallel."

Show the data size:

```bash
cat data/large/meta.txt     # 500,000 nodes, ~5,000,000 edges
```

## 1.2 Serial baseline (`T1`)

```bash
./build/bfs_serial data/small 50
```

**Point out**
- `Shortest Path (HVT)` prints a readable chain, e.g. `Dan Jump --HasSession--> OU0007_Test Server Operators --MemberOf--> Test Enterprise Admins [HVT]`.
- `Multi-Source Batch: 50 queries` is the workload we will parallelize.
- This is `T1`, the number every speedup is measured against.

## 1.3 OpenMP: shared memory (`T1`)

```bash
./build/bfs_omp data/large --threads 8 --queries 1000 --mode both
```

**Point out**
- `[SEQ]` and `[OMP]` lines run on the same graph and the same sources.
- **`Verification: PASS (exact match)`**: the parallel result equals the serial result, not just roughly.
- Two kinds of parallelism:
  - *Intra-query*: one BFS, frontier split across threads (atomic CAS on `visited[]`). Speedup is moderate because BFS is memory-bound.
  - *Inter-query*: K independent footholds spread across threads, with no locks. Speedup is higher.

Optional: show scaling by changing threads.

```bash
for t in 1 2 4 8 16; do ./build/bfs_omp data/large --threads $t --queries 1000 --mode omp | grep "OMP_SUMMARY"; done
```

## 1.4 MPI: distributed memory (`T1`)

```bash
mpirun --oversubscribe -np 4 ./build/bfs_mpi data/large --verify
```

**Point out**
- `Pure MPI Attack Graph Engine (Ranks=4 ...)`.
- `comm=` is time spent in MPI collectives. This is the cost shared memory does not pay.
- Reachability: vertex-partitioned BFS, frontier exchanged each level.
- Batch: footholds split by rank, results reduced.
- `Verification: PASS (exact match)` against the serial engine.

## 1.5 Hybrid MPI + OpenMP (`T1`)

```bash
mpirun --oversubscribe -np 2 ./build/bfs_mpi data/large --omp-threads 4 --verify
```

**Point out**
- Header now says **Hybrid MPI+OpenMP**, with 2 ranks x 4 threads = 8 workers.
- Fewer ranks means less communication. Threads handle the node-local work.

## 1.6 Scaling experiments (do not run live, show the files)

```bash
column -s, -t benchmarks/mpi_scaling.csv | head -14
column -s, -t benchmarks/weak_scaling.csv
```

> "These are produced by `scripts/run_omp_scaling.py` and `scripts/run_mpi_scaling.py`. They overwrite the CSVs, so do not run them during the demo."

**Talking points**
- *Strong scaling*: fixed K, more workers. Speedup flattens (Amdahl's law, memory bandwidth, communication).
- *Weak scaling*: K grows with workers. Efficiency near 100% means the batch workload scales.

---

# PART 2: GUI Demo

## 2.1 Start the stack

`T2`: API
```bash
.venv/bin/uvicorn backend.main:app --port 8000
```

`T3`: UI
```bash
cd frontend && npm run dev
```

Open **http://127.0.0.1:5173**.

> "React talks to FastAPI. FastAPI calls the same C engine through `ctypes` (`libattackgraph.so`). For MPI it launches `mpirun` as a subprocess. Every run is logged to SQLite."

## 2.2 Tab 1: **Attack-Path Workbench**

1. **Left rail → Active Directory Dataset:** choose `small` (instant) or `large` (impressive).
2. **Analysis Controls:** set mode **both**, threads **8**.
3. **Lookup Node:** type `Dan Jump` → **Search** → click the result to set **Source ID**. Leave **Target ID** blank (nearest HVT).
4. Click **Find Shortest Attack Path**.
   - Show the drawn chain, the HVT highlighted, and the SEQ vs OMP timing strip.
5. Click **Run Batch Foothold Audit (K=…)**.
   - Show speedup and efficiency.
6. Click **Rank Choke-Points (K=…)**.
   - The table ranks permissions by how many attack paths use them.
7. Tick the top 1 to 3 rows under **Revoke** → click **Simulate Revoking N Edges**.
   - Show "paths collapsed" and the new average hop count.

> "That is the defender's value: fix these few permissions first. The what-if uses a bitmask over the same CSR arrays, so there is no graph copy or rebuild."

## 2.3 Tab 2: **Evaluation**

1. Click the **Evaluation** tab.
2. **Left rail → Benchmark Configuration:** dataset `large`, threads `8`, K `1000`.
3. Click **Run SEQ vs OMP** → the *Live SEQ vs. OMP Comparison* strip appears.
4. Scroll to **Empirical Scaling Curves (p = 1..16)**:
   - Batch speedup tracks the ideal line for a while, then bends.
   - Reachability BFS peaks early.

## 2.4 MPI in the GUI (Evaluation tab)

1. **Left rail → MPI / Hybrid Configuration:**
   - First run: **MPI Ranks = 4**, **OMP Threads / Rank = 1** → click **Run MPI 4R x 1T**.
   - Second run: **Ranks = 2**, **OMP Threads / Rank = 4** → click **Run MPI 2R x 4T**.
2. **Live MPI / Hybrid Run** panel appears. Compare the two runs:
   - **Paradigm** switches between *Pure MPI* and *Hybrid MPI+OpenMP*.
   - **Batch Speedup** and **Efficiency**.
   - **Comm (reach / batch)**: communication cost.
   - **Correctness: PASS (exact match)**: the MPI result was cross-checked against serial.
3. Scroll to **Strong Scaling: Serial vs OpenMP vs MPI vs Hybrid**: the recorded table with speedup bars.
4. Scroll to **Weak Scaling**: efficiency as work and workers grow together. Weak-scaling data exists for `medium` and `large` only.
5. Optional: select `htb_bloodhound_sample` (97 nodes) and rerun MPI.
   > "Speedup is below 1x here, and that is the point: on a tiny graph, launch and communication overhead exceed the work. Parallelism pays only with enough work."
6. Scroll to **SQL Telemetry Ledger**: every run, including `mpi_batch`, is stored with dataset, workers, elapsed time, and speedup.

---

# Closing (30 seconds)

- One C core (CSR + BFS), three parallel paradigms: **OpenMP**, **MPI**, **Hybrid**, all checked for exact equality with the serial baseline.
- Real result: threads win on batch throughput. MPI adds communication cost but scales beyond one node. Hybrid cuts that cost by using fewer ranks.
- Limits to admit honestly: BFS is memory-bound, so reachability scales worse than batch. Small graphs do not benefit from parallelism.

---

# Likely questions

| Question | Short answer |
| :-- | :-- |
| Why is reachability speedup lower than batch speedup? | One BFS has synchronization at every level and irregular memory access. Batch queries are independent, so no sync is needed. |
| How do you know parallel results are correct? | `--verify` and the built-in verification compare nodes visited, edges inspected, and paths found against the serial engine, with an exact match required. |
| Why is MPI sometimes slower than OpenMP on one machine? | MPI pays for message passing and per-rank graph loading. Its benefit is distribution across nodes. Here it runs on one machine. |
| What if `mpirun` is missing? | The Evaluation page disables the MPI button and shows a hint. Install OpenMPI and rerun `make`. |
| What dataset is it? | Synthetic AD graphs scaled from `fadwen/TestEnvironment`, plus a small BloodHound-style sample. No real networks are scanned. |

---

# Troubleshooting

| Symptom | Fix |
| :-- | :-- |
| UI says "Backend unreachable" | Start the API on port 8000 (`T2`). |
| `mpirun` refuses to start with N ranks | Use `--oversubscribe` (already in the commands above). |
| `data/` empty | `make datasets` (`large` takes the longest). |
| `ModuleNotFoundError: fastapi` | Use `.venv/bin/uvicorn`, or `pip install -r requirements.txt` in your venv. |
| MPI run takes long on `large` | Lower K in the rail. The API times out an engine run after 180 s. |
