#!/usr/bin/env python3
import csv
import os
import statistics
import subprocess

DATASETS = ["small", "medium", "large"]
THREADS = [1, 2, 4, 8, 16]
TRIALS = 3
BATCH_K = 2000


def parse_omp_summary(output):
    for line in output.splitlines():
        if line.startswith("OMP_SUMMARY,"):
            parts = line.split(",")[1:]
            res = {}
            for p in parts:
                k, v = p.split("=", 1)
                if k == "mode":
                    res[k] = v
                elif "." in v:
                    res[k] = float(v)
                else:
                    res[k] = int(v)
            return res
    raise RuntimeError("Missing OMP_SUMMARY in output")


def main():
    os.makedirs("benchmarks", exist_ok=True)
    csv_path = os.path.join("benchmarks", "omp_scaling.csv")
    rows = []

    for ds in DATASETS:
        # Warm up binary CSR cache & verify exactness
        verify_proc = subprocess.run(
            ["./build/bfs_omp", f"data/{ds}", "--threads", "8", "--queries", str(BATCH_K), "--mode", "both"],
            capture_output=True,
            text=True,
            check=True,
        )
        if "Verification       : PASS" not in verify_proc.stdout:
            raise RuntimeError(f"Verification failed on {ds}:\n{verify_proc.stdout}")

        # Sequential baseline
        seq_reach_runs = []
        seq_batch_runs = []
        V = E = 0
        for _ in range(TRIALS):
            p = subprocess.run(
                ["./build/bfs_omp", f"data/{ds}", "--queries", str(BATCH_K), "--mode", "seq"],
                capture_output=True,
                text=True,
                check=True,
            )
            m = parse_omp_summary(p.stdout)
            V, E = m["V"], m["E"]
            seq_reach_runs.append(m["seq_reach_ms"])
            seq_batch_runs.append(m["seq_batch_ms"])

        t1_reach = statistics.mean(seq_reach_runs)
        t1_batch = statistics.mean(seq_batch_runs)

        print(f"\n### Dataset: {ds.capitalize()} (V={V:,}, E={E:,}, K={BATCH_K})")
        print(f"Sequential Baseline: Reach={t1_reach:.3f} ms | Batch={t1_batch:.3f} ms\n")
        print("| Threads (p) | OMP Reach (ms) | Reach Speedup | OMP Batch (ms) | Batch Speedup | Batch Eff (%) |")
        print("|---:|---:|---:|---:|---:|---:|")

        for t in THREADS:
            omp_reach_runs = []
            omp_batch_runs = []
            load_runs = []
            for _ in range(TRIALS):
                p = subprocess.run(
                    ["./build/bfs_omp", f"data/{ds}", "--threads", str(t), "--queries", str(BATCH_K), "--mode", "omp"],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                m = parse_omp_summary(p.stdout)
                load_runs.append(m["load_ms"])
                omp_reach_runs.append(m["omp_reach_ms"])
                omp_batch_runs.append(m["omp_batch_ms"])

            tp_reach = statistics.mean(omp_reach_runs)
            tp_batch = statistics.mean(omp_batch_runs)
            avg_load = statistics.mean(load_runs)

            sp_reach = t1_reach / tp_reach if tp_reach > 0 else 0.0
            sp_batch = t1_batch / tp_batch if tp_batch > 0 else 0.0
            eff_batch = (sp_batch / t) * 100.0

            print(f"| {t} | {tp_reach:.3f} | {sp_reach:.2f}x | {tp_batch:.3f} | {sp_batch:.2f}x | {eff_batch:.1f}% |")

            rows.append({
                "dataset": ds,
                "V": V,
                "E": E,
                "K": BATCH_K,
                "threads": t,
                "load_ms": round(avg_load, 3),
                "seq_reach_ms": round(t1_reach, 3),
                "omp_reach_ms": round(tp_reach, 3),
                "reach_speedup": round(sp_reach, 3),
                "seq_batch_ms": round(t1_batch, 3),
                "omp_batch_ms": round(tp_batch, 3),
                "batch_speedup": round(sp_batch, 3),
                "batch_efficiency_pct": round(eff_batch, 2),
            })

    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nSaved scaling results to {csv_path}")


if __name__ == "__main__":
    main()
