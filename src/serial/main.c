#define _POSIX_C_SOURCE 200809L

#include "graph.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static double elapsed_ms(struct timespec start, struct timespec end) {
    double s = (double)(end.tv_sec - start.tv_sec);
    double ns = (double)(end.tv_nsec - start.tv_nsec);
    return (s * 1000.0) + (ns / 1e6);
}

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

int main(int argc, char *argv[]) {
    if (argc < 2) {
        fprintf(stderr, "Usage: %s <dataset_dir> [num_batch_queries] [source_id]\n", argv[0]);
        return 1;
    }

    const char *dataset_dir = argv[1];
    int batch_queries = (argc >= 3) ? atoi(argv[2]) : 200;
    int explicit_source = (argc >= 4) ? atoi(argv[3]) : -1;

    struct timespec t_total_start, t_total_end;
    struct timespec t0, t1;

    clock_gettime(CLOCK_MONOTONIC, &t_total_start);

    CSRGraph g;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    if (graph_load(dataset_dir, &g) != 0) {
        return 1;
    }
    clock_gettime(CLOCK_MONOTONIC, &t1);
    double load_ms = elapsed_ms(t0, t1);

    int hvt_count = 0;
    for (int i = 0; i < g.num_nodes; i++) {
        if (g.nodes[i].is_hvt) hvt_count++;
    }

    int src_id = (explicit_source >= 0 && explicit_source < g.num_nodes)
                     ? explicit_source
                     : find_default_source(&g);

    printf("============================================================\n");
    printf("Sequential Baseline\n");
    printf("============================================================\n");
    printf("Dataset      : %s\n", dataset_dir);
    printf("Nodes (V)    : %d (HVTs: %d)\n", g.num_nodes, hvt_count);
    printf("Edges (E)    : %lld\n", g.num_edges);
    printf("CSR Build    : %.3f ms\n", load_ms);
    printf("Source Node  : [%d] %s (%s)\n", src_id, g.nodes[src_id].name, g.nodes[src_id].type);
    printf("------------------------------------------------------------\n");

    long long reach_edges = 0;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    int reachable = seq_bfs_reachability(&g, src_id, &reach_edges);
    clock_gettime(CLOCK_MONOTONIC, &t1);
    double reach_ms = elapsed_ms(t0, t1);

    printf("[1] Reachability BFS    : %d reachable nodes, %lld edges inspected (%.3f ms)\n",
           reachable, reach_edges, reach_ms);

    clock_gettime(CLOCK_MONOTONIC, &t0);
    PathResult sp = seq_bfs_shortest_hvt(&g, src_id);
    clock_gettime(CLOCK_MONOTONIC, &t1);
    double spath_ms = elapsed_ms(t0, t1);

    if (sp.found) {
        printf("[2] Shortest Path (HVT) : Found in %d hops (%.3f ms)\n", sp.hop_count, spath_ms);
        for (int i = 0; i <= sp.hop_count; i++) {
            int nid = sp.path_nodes[i];
            printf("    %d. [%s] %s%s\n", i + 1, g.nodes[nid].type, g.nodes[nid].name,
                   g.nodes[nid].is_hvt ? " [HVT]" : "");
            if (i < sp.hop_count) {
                printf("       |--(%s)-->\n", edge_type_str(sp.path_edges[i]));
            }
        }
    } else {
        printf("[2] Shortest Path (HVT) : No path found (%.3f ms)\n", spath_ms);
    }
    path_result_free(&sp);

    int *sources = (int *)malloc((size_t)(batch_queries > 0 ? batch_queries : 1) * sizeof(int));
    if (!sources) {
        fprintf(stderr, "Error: failed to allocate sources array\n");
        graph_free(&g);
        return 1;
    }
    int actual_queries = select_batch_sources(&g, sources, batch_queries);

    clock_gettime(CLOCK_MONOTONIC, &t0);
    BatchResult batch = seq_multi_source_hvt(&g, sources, actual_queries);
    clock_gettime(CLOCK_MONOTONIC, &t1);
    double batch_ms = elapsed_ms(t0, t1);

    printf("[3] Multi-Source Batch  : %d queries, %d paths found, avg %.2f hops\n",
           batch.num_queries, batch.paths_found, batch.avg_hops);
    printf("    Visited: %lld nodes, %lld edges inspected (%.3f ms)\n",
           batch.total_nodes_visited, batch.total_edges_inspected, batch_ms);

    int V = g.num_nodes;
    long long E = g.num_edges;
    free(sources);
    graph_free(&g);

    clock_gettime(CLOCK_MONOTONIC, &t_total_end);
    double total_ms = elapsed_ms(t_total_start, t_total_end);

    printf("------------------------------------------------------------\n");
    printf("Total Wall-Clock Time   : %.3f ms\n", total_ms);
    printf("BENCH_SUMMARY,V=%d,E=%lld,load_ms=%.3f,reach_ms=%.3f,spath_ms=%.3f,batch_ms=%.3f,total_ms=%.3f\n",
           V, E, load_ms, reach_ms, spath_ms, batch_ms, total_ms);

    return 0;
}
