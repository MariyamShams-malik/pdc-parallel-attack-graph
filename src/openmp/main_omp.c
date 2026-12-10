#include "graph.h"
#include <omp.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int find_default_source(const CSRGraph *g) {
    for (int i = 0; i < g->num_nodes; i++) {
        if (!g->nodes[i].is_hvt && strcmp(g->nodes[i].type, "User") == 0 &&
            g->row_ptr[i + 1] > g->row_ptr[i]) {
            return i;
        }
    }
    return 0;
}

static int select_batch_sources(const CSRGraph *g, int *out_sources, int max_queries) {
    if (!g || !out_sources || max_queries <= 0 || g->num_nodes <= 0) return 0;
    uint8_t *picked = (uint8_t *)calloc((size_t)g->num_nodes, sizeof(uint8_t));
    if (!picked) return 0;

    int count = 0;
    int step = g->num_nodes / max_queries;
    if (step < 1) step = 1;

    for (int i = 0; i < g->num_nodes && count < max_queries; i += step) {
        if (!g->nodes[i].is_hvt && !picked[i]) {
            picked[i] = 1;
            out_sources[count++] = i;
        }
    }
    for (int i = 0; i < g->num_nodes && count < max_queries; i++) {
        if (!g->nodes[i].is_hvt && !picked[i]) {
            picked[i] = 1;
            out_sources[count++] = i;
        }
    }
    free(picked);
    return count;
}

static void print_usage(const char *prog) {
    fprintf(stderr, "Usage: %s <dataset_dir> [--threads p] [--queries K] [--mode seq|omp|both] [--source id]\n", prog);
}

int main(int argc, char *argv[]) {
    if (argc < 2) {
        print_usage(argv[0]);
        return 1;
    }

    const char *dataset_dir = argv[1];
    int num_threads = omp_get_max_threads();
    int batch_queries = 1000;
    const char *mode = "both";
    int explicit_source = -1;

    for (int i = 2; i < argc; i++) {
        if (strcmp(argv[i], "--threads") == 0 && i + 1 < argc) {
            num_threads = atoi(argv[++i]);
        } else if (strcmp(argv[i], "--queries") == 0 && i + 1 < argc) {
            batch_queries = atoi(argv[++i]);
        } else if (strcmp(argv[i], "--mode") == 0 && i + 1 < argc) {
            mode = argv[++i];
        } else if (strcmp(argv[i], "--source") == 0 && i + 1 < argc) {
            explicit_source = atoi(argv[++i]);
        }
    }

    double t0 = omp_get_wtime();
    CSRGraph g;
    if (graph_load_auto(dataset_dir, &g) != 0) {
        return 1;
    }
    double load_ms = (omp_get_wtime() - t0) * 1000.0;

    int src_id = (explicit_source >= 0 && explicit_source < g.num_nodes)
                     ? explicit_source
                     : find_default_source(&g);

    int *sources = (int *)malloc((size_t)(batch_queries > 0 ? batch_queries : 1) * sizeof(int));
    if (!sources) {
        fprintf(stderr, "Error: failed to allocate sources array\n");
        graph_free(&g);
        return 1;
    }
    int actual_queries = select_batch_sources(&g, sources, batch_queries);

    int run_seq = (strcmp(mode, "seq") == 0 || strcmp(mode, "both") == 0);
    int run_omp = (strcmp(mode, "omp") == 0 || strcmp(mode, "both") == 0);

    int seq_reach = 0, omp_reach = 0;
    long long seq_reach_edges = 0, omp_reach_edges = 0;
    double seq_reach_ms = 0.0, omp_reach_ms = 0.0;

    PathResult seq_sp = {0}, omp_sp = {0};
    double seq_sp_ms = 0.0, omp_sp_ms = 0.0;

    BatchResult seq_batch = {0}, omp_batch = {0};
    double seq_batch_ms = 0.0, omp_batch_ms = 0.0;

    if (run_seq) {
        t0 = omp_get_wtime();
        seq_reach = seq_bfs_reachability(&g, src_id, &seq_reach_edges);
        seq_reach_ms = (omp_get_wtime() - t0) * 1000.0;

        t0 = omp_get_wtime();
        seq_sp = seq_bfs_shortest_hvt(&g, src_id);
        seq_sp_ms = (omp_get_wtime() - t0) * 1000.0;

        t0 = omp_get_wtime();
        seq_batch = seq_multi_source_hvt(&g, sources, actual_queries);
        seq_batch_ms = (omp_get_wtime() - t0) * 1000.0;
    }

    if (run_omp) {
        t0 = omp_get_wtime();
        omp_reach = omp_bfs_reachability(&g, src_id, num_threads, &omp_reach_edges);
        omp_reach_ms = (omp_get_wtime() - t0) * 1000.0;

        t0 = omp_get_wtime();
        omp_sp = omp_bfs_shortest_hvt(&g, src_id, num_threads);
        omp_sp_ms = (omp_get_wtime() - t0) * 1000.0;

        t0 = omp_get_wtime();
        omp_batch = omp_multi_source_hvt(&g, sources, actual_queries, num_threads);
        omp_batch_ms = (omp_get_wtime() - t0) * 1000.0;
    }

    printf("============================================================\n");
    printf("OpenMP Attack Graph Engine (Threads=%d, K=%d)\n", num_threads, actual_queries);
    printf("============================================================\n");
    printf("Dataset : %s (V=%d, E=%lld, Load=%.3f ms)\n",
           dataset_dir, g.num_nodes, g.num_edges, load_ms);
    printf("Source  : [%d] %s (%s)\n", src_id, g.nodes[src_id].name, g.nodes[src_id].type);
    printf("------------------------------------------------------------\n");

    if (run_seq) {
        printf("[SEQ] Reachability : %d nodes, %lld edges (%.3f ms)\n",
               seq_reach, seq_reach_edges, seq_reach_ms);
        printf("[SEQ] Shortest HVT : %s (%d hops, %.3f ms)\n",
               seq_sp.found ? "FOUND" : "NONE", seq_sp.hop_count, seq_sp_ms);
        printf("[SEQ] Batch K=%-4d : %d/%d paths, avg %.2f hops (%.3f ms)\n",
               actual_queries, seq_batch.paths_found, actual_queries, seq_batch.avg_hops, seq_batch_ms);
    }

    if (run_omp) {
        printf("[OMP] Reachability : %d nodes, %lld edges (%.3f ms)\n",
               omp_reach, omp_reach_edges, omp_reach_ms);
        printf("[OMP] Shortest HVT : %s (%d hops, %.3f ms)\n",
               omp_sp.found ? "FOUND" : "NONE", omp_sp.hop_count, omp_sp_ms);
        printf("[OMP] Batch K=%-4d : %d/%d paths, avg %.2f hops (%.3f ms)\n",
               actual_queries, omp_batch.paths_found, actual_queries, omp_batch.avg_hops, omp_batch_ms);
    }

    if (run_seq && run_omp) {
        int ok = (seq_reach == omp_reach) &&
                 (seq_sp.found == omp_sp.found) &&
                 (seq_sp.hop_count == omp_sp.hop_count) &&
                 (seq_batch.paths_found == omp_batch.paths_found);
        double sp_reach = (omp_reach_ms > 0.0) ? (seq_reach_ms / omp_reach_ms) : 0.0;
        double sp_batch = (omp_batch_ms > 0.0) ? (seq_batch_ms / omp_batch_ms) : 0.0;

        printf("------------------------------------------------------------\n");
        printf("Verification       : %s\n", ok ? "PASS (exact match)" : "MISMATCH");
        printf("Reachability Speed : %.2fx (Eff: %.1f%%)\n", sp_reach, (sp_reach / num_threads) * 100.0);
        printf("Batch K=%-4d Speed : %.2fx (Eff: %.1f%%)\n", actual_queries, sp_batch, (sp_batch / num_threads) * 100.0);
    }

    printf("OMP_SUMMARY,mode=%s,threads=%d,V=%d,E=%lld,K=%d,load_ms=%.3f,seq_reach_ms=%.3f,omp_reach_ms=%.3f,seq_batch_ms=%.3f,omp_batch_ms=%.3f\n",
           mode, num_threads, g.num_nodes, g.num_edges, actual_queries, load_ms,
           seq_reach_ms, omp_reach_ms, seq_batch_ms, omp_batch_ms);

    path_result_free(&seq_sp);
    path_result_free(&omp_sp);
    free(sources);
    graph_free(&g);
    return 0;
}
