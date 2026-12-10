#!/usr/bin/env python3
import statistics
import subprocess
import sys

DATASETS = ["small", "medium", "large"]
RUNS = 5
BATCH_QUERIES = 500


def parse_summary(output):
    for line in output.splitlines():
        if line.startswith("BENCH_SUMMARY,"):
            parts = line.split(",")[1:]
            return {k: float(v) if "." in v else int(v) for k, v in (p.split("=") for p in parts)}
    raise RuntimeError("Missing BENCH_SUMMARY in output")


def main():
    print(f"Running {RUNS} trials per dataset (Batch Queries K={BATCH_QUERIES})...\n")
    rows = []
    for ds in DATASETS:
        metrics = []
        for r in range(RUNS):
            proc = subprocess.run(
                ["./build/bfs_serial", f"data/{ds}", str(BATCH_QUERIES)],
                capture_output=True,
                text=True,
                check=True,
            )
            if r == 0:
                print(proc.stdout.split("BENCH_SUMMARY")[0].strip())
                print()
            metrics.append(parse_summary(proc.stdout))

        V = metrics[0]["V"]
        E = metrics[0]["E"]
        avg_load = statistics.mean(m["load_ms"] for m in metrics)
        avg_reach = statistics.mean(m["reach_ms"] for m in metrics)
        avg_spath = statistics.mean(m["spath_ms"] for m in metrics)
        avg_batch = statistics.mean(m["batch_ms"] for m in metrics)
        avg_total = statistics.mean(m["total_ms"] for m in metrics)
        rows.append((ds, V, E, avg_load, avg_reach, avg_spath, avg_batch, avg_total))

    print("| Dataset | Nodes (V) | Edges (E) | CSR Load (ms) | Reachability BFS (ms) | Shortest Path (ms) | Multi-Source Batch K=500 (ms) | Total Wall-Clock (ms) |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|")
    for ds, V, E, load, reach, spath, batch, total in rows:
        print(f"| {ds.capitalize()} | {V:,} | {E:,} | {load:.3f} | {reach:.3f} | {spath:.3f} | {batch:.3f} | {total:.3f} |")


if __name__ == "__main__":
    main()
