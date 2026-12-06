#include "graph.h"
#include <omp.h>
#include <stdlib.h>
#include <string.h>

static void configure_threads(int num_threads) {
    if (num_threads > 0) {
        omp_set_num_threads(num_threads);
    }
}

int omp_bfs_reachability(const CSRGraph *g, int source_id, int num_threads, long long *out_edges_inspected) {
    if (!g || source_id < 0 || source_id >= g->num_nodes) {
        if (out_edges_inspected) *out_edges_inspected = 0;
        return 0;
    }

    configure_threads(num_threads);

    int n = g->num_nodes;
    uint8_t *visited = (uint8_t *)calloc((size_t)n, sizeof(uint8_t));
    int *curr_frontier = (int *)malloc((size_t)n * sizeof(int));
    int *next_frontier = (int *)malloc((size_t)n * sizeof(int));

    int max_t = omp_get_max_threads();
    int **lbufs = (int **)calloc((size_t)max_t, sizeof(int *));
    int *lcaps = (int *)calloc((size_t)max_t, sizeof(int));
    int *lcounts = (int *)calloc((size_t)max_t, sizeof(int));
    int *offsets = (int *)calloc((size_t)(max_t + 1), sizeof(int));

    if (!visited || !curr_frontier || !next_frontier || !lbufs || !lcaps || !lcounts || !offsets) {
        free(visited);
        free(curr_frontier);
        free(next_frontier);
        free(lbufs);
        free(lcaps);
        free(lcounts);
        free(offsets);
        if (out_edges_inspected) *out_edges_inspected = 0;
        return 0;
    }

    for (int t = 0; t < max_t; t++) {
        lcaps[t] = 4096;
        lbufs[t] = (int *)malloc((size_t)lcaps[t] * sizeof(int));
    }

    visited[source_id] = 1;
    curr_frontier[0] = source_id;
    int curr_size = 1;
    int reachable = 1;
    long long edges_inspected = 0;

    while (curr_size > 0) {
        int next_size = 0;

        if (curr_size < 64 || max_t == 1) {
            for (int i = 0; i < curr_size; i++) {
                int u = curr_frontier[i];
                long long start = g->row_ptr[u];
                long long end = g->row_ptr[u + 1];
                for (long long e = start; e < end; e++) {
                    edges_inspected++;
                    int v = g->col_idx[e];
                    if (!visited[v]) {
                        visited[v] = 1;
                        next_frontier[next_size++] = v;
                    }
                }
            }
        } else {
            int active_nt = 1;
            #pragma omp parallel reduction(+:edges_inspected)
            {
                int tid = omp_get_thread_num();
                #pragma omp single
                active_nt = omp_get_num_threads();

                int *lbuf = lbufs[tid];
                int lcap = lcaps[tid];
                int lsize = 0;

                #pragma omp for schedule(dynamic, 64)
                for (int i = 0; i < curr_size; i++) {
                    int u = curr_frontier[i];
                    long long start = g->row_ptr[u];
                    long long end = g->row_ptr[u + 1];
                    for (long long e = start; e < end; e++) {
                        edges_inspected++;
                        int v = g->col_idx[e];
                        if (__atomic_load_n(&visited[v], __ATOMIC_RELAXED) == 0) {
                            uint8_t expected = 0;
                            if (__atomic_compare_exchange_n(&visited[v], &expected, 1, 0,
                                                            __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {
                                if (lsize == lcap) {
                                    lcap *= 2;
                                    lbuf = (int *)realloc(lbuf, (size_t)lcap * sizeof(int));
                                    lbufs[tid] = lbuf;
                                    lcaps[tid] = lcap;
                                }
                                lbuf[lsize++] = v;
                            }
                        }
                    }
                }
                lcounts[tid] = lsize;
            }

            offsets[0] = 0;
            for (int t = 0; t < active_nt; t++) {
                offsets[t + 1] = offsets[t] + lcounts[t];
            }
            next_size = offsets[active_nt];

            #pragma omp parallel for schedule(static) if (next_size > 1024)
            for (int t = 0; t < active_nt; t++) {
                if (lcounts[t] > 0) {
                    memcpy(next_frontier + offsets[t], lbufs[t], (size_t)lcounts[t] * sizeof(int));
                }
            }
        }

        int *tmp = curr_frontier;
        curr_frontier = next_frontier;
        next_frontier = tmp;
        curr_size = next_size;
        reachable += next_size;
    }

    if (out_edges_inspected) *out_edges_inspected = edges_inspected;

    for (int t = 0; t < max_t; t++) free(lbufs[t]);
    free(lbufs);
    free(lcaps);
    free(lcounts);
    free(offsets);
    free(visited);
    free(curr_frontier);
    free(next_frontier);
    return reachable;
}

static PathResult omp_bfs_shortest_impl(const CSRGraph *g, int source_id, int target_id, int num_threads) {
    PathResult res;
    memset(&res, 0, sizeof(PathResult));
    res.target_id = -1;

    if (!g || source_id < 0 || source_id >= g->num_nodes || target_id >= g->num_nodes) {
        return res;
    }

    if (target_id >= 0 && source_id == target_id) {
        res.found = 1;
        res.hop_count = 0;
        res.target_id = source_id;
        res.nodes_visited = 1;
        res.path_nodes = (int *)malloc(sizeof(int));
        res.path_edges = (uint8_t *)malloc(sizeof(uint8_t));
        res.path_nodes[0] = source_id;
        return res;
    }

    configure_threads(num_threads);

    int n = g->num_nodes;
    uint8_t *visited = (uint8_t *)calloc((size_t)n, sizeof(uint8_t));
    int *parent = (int *)malloc((size_t)n * sizeof(int));
    uint8_t *parent_edge = (uint8_t *)malloc((size_t)n * sizeof(uint8_t));
    int *curr_frontier = (int *)malloc((size_t)n * sizeof(int));
    int *next_frontier = (int *)malloc((size_t)n * sizeof(int));

    int max_t = omp_get_max_threads();
    int **lbufs = (int **)calloc((size_t)max_t, sizeof(int *));
    int *lcaps = (int *)calloc((size_t)max_t, sizeof(int));
    int *lcounts = (int *)calloc((size_t)max_t, sizeof(int));
    int *offsets = (int *)calloc((size_t)(max_t + 1), sizeof(int));

    if (!visited || !parent || !parent_edge || !curr_frontier || !next_frontier ||
        !lbufs || !lcaps || !lcounts || !offsets) {
        free(visited);
        free(parent);
        free(parent_edge);
        free(curr_frontier);
        free(next_frontier);
        free(lbufs);
        free(lcaps);
        free(lcounts);
        free(offsets);
        return res;
    }

    for (int i = 0; i < n; i++) parent[i] = -1;
    for (int t = 0; t < max_t; t++) {
        lcaps[t] = 4096;
        lbufs[t] = (int *)malloc((size_t)lcaps[t] * sizeof(int));
    }

    visited[source_id] = 1;
    curr_frontier[0] = source_id;
    int curr_size = 1;
    int found_target = -1;
    int nodes_visited = 1;
    long long edges_inspected = 0;

    while (curr_size > 0 && found_target == -1) {
        int next_size = 0;

        if (curr_size < 64 || max_t == 1) {
            for (int i = 0; i < curr_size && found_target == -1; i++) {
                int u = curr_frontier[i];
                long long start = g->row_ptr[u];
                long long end = g->row_ptr[u + 1];
                for (long long e = start; e < end; e++) {
                    edges_inspected++;
                    int v = g->col_idx[e];
                    if (!visited[v]) {
                        visited[v] = 1;
                        parent[v] = u;
                        parent_edge[v] = g->edge_type[e];
                        if ((target_id >= 0 && v == target_id) ||
                            (target_id < 0 && v != source_id && g->nodes[v].is_hvt)) {
                            found_target = v;
                            break;
                        }
                        next_frontier[next_size++] = v;
                    }
                }
            }
        } else {
            int active_nt = 1;
            #pragma omp parallel reduction(+:edges_inspected)
            {
                int tid = omp_get_thread_num();
                #pragma omp single
                active_nt = omp_get_num_threads();

                int *lbuf = lbufs[tid];
                int lcap = lcaps[tid];
                int lsize = 0;

                #pragma omp for schedule(dynamic, 64)
                for (int i = 0; i < curr_size; i++) {
                    if (__atomic_load_n(&found_target, __ATOMIC_RELAXED) != -1) {
                        continue;
                    }
                    int u = curr_frontier[i];
                    long long start = g->row_ptr[u];
                    long long end = g->row_ptr[u + 1];
                    for (long long e = start; e < end; e++) {
                        edges_inspected++;
                        int v = g->col_idx[e];
                        if (__atomic_load_n(&visited[v], __ATOMIC_RELAXED) == 0) {
                            uint8_t expected = 0;
                            if (__atomic_compare_exchange_n(&visited[v], &expected, 1, 0,
                                                            __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {
                                parent[v] = u;
                                parent_edge[v] = g->edge_type[e];

                                if ((target_id >= 0 && v == target_id) ||
                                    (target_id < 0 && v != source_id && g->nodes[v].is_hvt)) {
                                    int exp_t = -1;
                                    __atomic_compare_exchange_n(&found_target, &exp_t, v, 0,
                                                                  __ATOMIC_RELAXED, __ATOMIC_RELAXED);
                                }

                                if (lsize == lcap) {
                                    lcap *= 2;
                                    lbuf = (int *)realloc(lbuf, (size_t)lcap * sizeof(int));
                                    lbufs[tid] = lbuf;
                                    lcaps[tid] = lcap;
                                }
                                lbuf[lsize++] = v;
                            }
                        }
                    }
                }
                lcounts[tid] = lsize;
            }

            if (found_target == -1) {
                offsets[0] = 0;
                for (int t = 0; t < active_nt; t++) {
                    offsets[t + 1] = offsets[t] + lcounts[t];
                }
                next_size = offsets[active_nt];

                #pragma omp parallel for schedule(static) if (next_size > 1024)
                for (int t = 0; t < active_nt; t++) {
                    if (lcounts[t] > 0) {
                        memcpy(next_frontier + offsets[t], lbufs[t], (size_t)lcounts[t] * sizeof(int));
                    }
                }
            }
        }

        int *tmp = curr_frontier;
        curr_frontier = next_frontier;
        next_frontier = tmp;
        curr_size = next_size;
        nodes_visited += next_size;
    }

    res.nodes_visited = nodes_visited;
    res.edges_inspected = edges_inspected;

    if (found_target != -1) {
        res.found = 1;
        res.target_id = found_target;

        int hops = 0;
        int curr = found_target;
        while (curr != source_id) {
            hops++;
            curr = parent[curr];
        }
        res.hop_count = hops;
        res.path_nodes = (int *)malloc((size_t)(hops + 1) * sizeof(int));
        res.path_edges = (uint8_t *)malloc((size_t)(hops > 0 ? hops : 1) * sizeof(uint8_t));

        curr = found_target;
        for (int i = hops; i >= 1; i--) {
            res.path_nodes[i] = curr;
            res.path_edges[i - 1] = parent_edge[curr];
            curr = parent[curr];
        }
        res.path_nodes[0] = source_id;
    }

    for (int t = 0; t < max_t; t++) free(lbufs[t]);
    free(lbufs);
    free(lcaps);
    free(lcounts);
    free(offsets);
    free(visited);
    free(parent);
    free(parent_edge);
    free(curr_frontier);
    free(next_frontier);
    return res;
}

PathResult omp_bfs_shortest_hvt(const CSRGraph *g, int source_id, int num_threads) {
    return omp_bfs_shortest_impl(g, source_id, -1, num_threads);
}

PathResult omp_bfs_shortest_pair(const CSRGraph *g, int source_id, int target_id, int num_threads) {
    if (target_id < 0) {
        PathResult empty;
        memset(&empty, 0, sizeof(PathResult));
        empty.target_id = -1;
        return empty;
    }
    return omp_bfs_shortest_impl(g, source_id, target_id, num_threads);
}

BatchResult omp_multi_source_hvt(const CSRGraph *g, const int *sources, int num_sources, int num_threads) {
    BatchResult batch;
    memset(&batch, 0, sizeof(BatchResult));
    batch.num_queries = num_sources;

    if (!g || !sources || num_sources <= 0) {
        return batch;
    }

    configure_threads(num_threads);

    int n = g->num_nodes;
    int paths_found = 0;
    long long total_nodes_visited = 0;
    long long total_edges_inspected = 0;
    long long sum_hops = 0;

    #pragma omp parallel reduction(+:paths_found,total_nodes_visited,total_edges_inspected,sum_hops)
    {
        uint8_t *visited = (uint8_t *)malloc((size_t)n * sizeof(uint8_t));
        int *queue = (int *)malloc((size_t)n * sizeof(int));
        int *dist = (int *)malloc((size_t)n * sizeof(int));

        #pragma omp for schedule(dynamic, 4)
        for (int q = 0; q < num_sources; q++) {
            int src = sources[q];
            if (src < 0 || src >= n || !visited || !queue || !dist) continue;

            memset(visited, 0, (size_t)n * sizeof(uint8_t));
            int head = 0, tail = 0;
            visited[src] = 1;
            dist[src] = 0;
            queue[tail++] = src;

            int found_hops = -1;

            while (head < tail) {
                int u = queue[head++];
                total_nodes_visited++;

                if (u != src && g->nodes[u].is_hvt) {
                    found_hops = dist[u];
                    break;
                }

                long long start = g->row_ptr[u];
                long long end = g->row_ptr[u + 1];
                for (long long e = start; e < end; e++) {
                    total_edges_inspected++;
                    int v = g->col_idx[e];
                    if (!visited[v]) {
                        visited[v] = 1;
                        dist[v] = dist[u] + 1;
                        queue[tail++] = v;
                    }
                }
            }

            if (found_hops >= 0) {
                paths_found++;
                sum_hops += found_hops;
            }
        }

        free(visited);
        free(queue);
        free(dist);
    }

    batch.paths_found = paths_found;
    batch.total_nodes_visited = total_nodes_visited;
    batch.total_edges_inspected = total_edges_inspected;
    if (paths_found > 0) {
        batch.avg_hops = (double)sum_hops / (double)paths_found;
    }

    return batch;
}
