#!/usr/bin/env python3
"""
Phase 3 Systematic Experimental Campaign:
  1. Strong Scaling (Serial vs OpenMP vs Pure MPI vs Hybrid MPI+OpenMP) -> benchmarks/mpi_scaling.csv
  2. Weak Scaling   (K = 500 * W queries per worker, W = 1, 2, 4)        -> benchmarks/weak_scaling.csv
"""
import csv
import os
import statistics
import subprocess

DATASETS = ["small", "medium", "large"]
STRONG_K = 2000
TRIALS = 2


def parse_summary(output, prefix):
    for line in output.splitlines():
        if line.startswith(prefix):
            res = {}
            for p in line.split(",")[1:]:
                k, v = p.split("=", 1)
                if k == "mode":
                    res[k] = v
                elif "." in v:
                    res[k] = float(v)
                else:
                    res[k] = int(v)
            return res
    raise RuntimeError(f"Missing {prefix} in output:\n{output}")


def run_omp(ds, threads, queries, mode="omp"):
    proc = subprocess.run(
        ["./build/bfs_omp", f"data/{ds}", "--threads", str(threads), "--queries", str(queries), "--mode", mode],
        capture_output=True, text=True, check=True,
    )
    return parse_summary(proc.stdout, "OMP_SUMMARY,")


def run_mpi(ds, ranks, omp_threads, queries, verify=False):
    cmd = [
        "mpirun", "--oversubscribe", "-np", str(ranks),
        "./build/bfs_mpi", f"data/{ds}",
        "--omp-threads", str(omp_threads),
        "--queries", str(queries),
    ]
    if verify:
        cmd.append("--verify")
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    if verify and "Verification  : PASS" not in proc.stdout:
        raise RuntimeError(f"MPI Verification failed on {ds}:\n{proc.stdout}\n{proc.stderr}")
    return parse_summary(proc.stdout, "MPI_SUMMARY,")


def main():
    os.makedirs("benchmarks", exist_ok=True)
    strong_rows = []
    weak_rows = []

    print("=== PART 1: STRONG SCALING CAMPAIGN (K = 2,000) ===")
    for ds in DATASETS:
        # Verify MPI + Hybrid exactness first
        run_mpi(ds, ranks=2, omp_threads=2, queries=500, verify=True)

        # Sequential baseline (T1)
        seq_r, seq_b = [], []
        V = E = 0
        for _ in range(TRIALS):
            m = run_omp(ds, 1, STRONG_K, mode="seq")
            V, E = m["V"], m["E"]
            seq_r.append(m["seq_reach_ms"])
            seq_b.append(m["seq_batch_ms"])
        t1_reach = statistics.mean(seq_r)
        t1_batch = statistics.mean(seq_b)

        configs = [
            ("Serial", "omp", 1, 1),
            ("OpenMP", "omp", 1, 2),
            ("OpenMP", "omp", 1, 4),
            ("Pure MPI", "mpi", 2, 1),
            ("Pure MPI", "mpi", 4, 1),
            ("Hybrid MPI+OMP", "mpi", 2, 2),
        ]

        print(f"\n### Strong Scaling: {ds.capitalize()} (V={V:,}, E={E:,}, K={STRONG_K})")
        print(f"| Paradigm | Ranks | OMP | Workers | Reach (ms) | Reach Sp | Comm (ms) | Batch (ms) | Batch Sp | Batch Eff |")
        print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")

        for label, kind, ranks, omp_t in configs:
            workers = ranks * omp_t
            r_list, b_list, rc_list, bc_list = [], [], [], []
            for _ in range(TRIALS):
                if label == "Serial":
                    r_list.append(t1_reach)
                    b_list.append(t1_batch)
                    rc_list.append(0.0)
                    bc_list.append(0.0)
                elif kind == "omp":
                    m = run_omp(ds, omp_t, STRONG_K, mode="omp")
                    r_list.append(m["omp_reach_ms"])
                    b_list.append(m["omp_batch_ms"])
                    rc_list.append(0.0)
                    bc_list.append(0.0)
                else:
                    m = run_mpi(ds, ranks, omp_t, STRONG_K, verify=False)
                    r_list.append(m["mpi_reach_ms"])
                    b_list.append(m["mpi_batch_ms"])
                    rc_list.append(m["reach_comm_ms"])
                    bc_list.append(m["batch_comm_ms"])

            reach_ms = statistics.mean(r_list)
            batch_ms = statistics.mean(b_list)
            r_comm = statistics.mean(rc_list)
            b_comm = statistics.mean(bc_list)
            sp_r = t1_reach / reach_ms if reach_ms > 0 else 0.0
            sp_b = t1_batch / batch_ms if batch_ms > 0 else 0.0
            eff_b = (sp_b / workers) * 100.0

            print(f"| {label} | {ranks} | {omp_t} | {workers} | {reach_ms:.2f} | {sp_r:.2f}x | {r_comm:.2f} | {batch_ms:.2f} | {sp_b:.2f}x | {eff_b:.1f}% |")
            strong_rows.append({
                "dataset": ds,
                "V": V,
                "E": E,
                "K": STRONG_K,
                "paradigm": label,
                "ranks": ranks,
                "omp_threads": omp_t,
                "workers": workers,
                "seq_reach_ms": round(t1_reach, 3),
                "reach_ms": round(reach_ms, 3),
                "reach_speedup": round(sp_r, 3),
                "reach_comm_ms": round(r_comm, 3),
                "seq_batch_ms": round(t1_batch, 3),
                "batch_ms": round(batch_ms, 3),
                "batch_speedup": round(sp_b, 3),
                "batch_efficiency_pct": round(eff_b, 2),
                "batch_comm_ms": round(b_comm, 3),
            })

    with open("benchmarks/mpi_scaling.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(strong_rows[0].keys()))
        w.writeheader()
        w.writerows(strong_rows)

    print("\n=== PART 2: WEAK SCALING CAMPAIGN (K = 500 * Workers) ===")
    for ds in ["medium", "large"]:
        base_k = 500
        t1_weak = statistics.mean(run_omp(ds, 1, base_k, mode="seq")["seq_batch_ms"] for _ in range(TRIALS))
        weak_cfgs = [
            ("OpenMP", "omp", 1, 1, 500),
            ("OpenMP", "omp", 1, 2, 1000),
            ("OpenMP", "omp", 1, 4, 2000),
            ("Pure MPI", "mpi", 2, 1, 1000),
            ("Pure MPI", "mpi", 4, 1, 2000),
            ("Hybrid MPI+OMP", "mpi", 2, 2, 2000),
        ]
        print(f"\n### Weak Scaling: {ds.capitalize()} (Base T(1, K=500) = {t1_weak:.2f} ms)")
        for label, kind, ranks, omp_t, qk in weak_cfgs:
            workers = ranks * omp_t
            if kind == "omp":
                b_ms = statistics.mean(run_omp(ds, omp_t, qk, mode="omp")["omp_batch_ms"] for _ in range(TRIALS))
            else:
                b_ms = statistics.mean(run_mpi(ds, ranks, omp_t, qk)["mpi_batch_ms"] for _ in range(TRIALS))
            weak_eff = (t1_weak / b_ms) * 100.0 if b_ms > 0 else 0.0
            print(f"  {label:15s} W={workers} (R={ranks},T={omp_t}) K={qk:4d} -> {b_ms:7.2f} ms | Weak Eff={weak_eff:5.1f}%")
            weak_rows.append({
                "dataset": ds,
                "paradigm": label,
                "ranks": ranks,
                "omp_threads": omp_t,
                "workers": workers,
                "K": qk,
                "base_t1_ms": round(t1_weak, 3),
                "batch_ms": round(b_ms, 3),
                "weak_efficiency_pct": round(weak_eff, 2),
            })

    with open("benchmarks/weak_scaling.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(weak_rows[0].keys()))
        w.writeheader()
        w.writerows(weak_rows)

    print("\nSaved benchmarks/mpi_scaling.csv and benchmarks/weak_scaling.csv")


if __name__ == "__main__":
    main()
