#include "graph.h"
#include <limits.h>
#include <omp.h>
#include <stdlib.h>
#include <string.h>

#define OMP_PARALLEL_FRONTIER_THRESHOLD 512
#define OMP_SMALL_GRAPH_THRESHOLD 25000

static int resolve_threads(int num_threads) {
    int nt = (num_threads > 0) ? num_threads : omp_get_max_threads();
    return (nt > 0) ? nt : 1;
}

static int grow_local_buf(int **buf_ptr, int *cap_ptr) {
    int old_cap = *cap_ptr;
    if (old_cap > INT_MAX / 2) {
        return -1;
    }
    int new_cap = (old_cap > 0) ? (old_cap * 2) : 4096;
    int *new_buf = (int *)realloc(*buf_ptr, (size_t)new_cap * sizeof(int));
    if (!new_buf) {
        return -1;
    }
    *buf_ptr = new_buf;
    *cap_ptr = new_cap;
    return 0;
}

static void atomic_update_min_target(int *found_target, int candidate) {
    int cur = __atomic_load_n(found_target, __ATOMIC_RELAXED);
    while (cur == -1 || candidate < cur) {
        if (__atomic_compare_exchange_n(found_target, &cur, candidate, 1,
                                        __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {
            break;
        }
    }
}

int omp_bfs_reachability(const CSRGraph *g, int source_id, int num_threads, long long *out_edges_inspected) {
    if (!g || source_id < 0 || source_id >= g->num_nodes) {
        if (out_edges_inspected) *out_edges_inspected = 0;
        return 0;
    }

    int n = g->num_nodes;
    int nthreads = resolve_threads(num_threads);

    if (nthreads == 1 || n < OMP_SMALL_GRAPH_THRESHOLD) {
        return seq_bfs_reachability(g, source_id, out_edges_inspected);
    }

    uint8_t *visited = (uint8_t *)calloc((size_t)n, sizeof(uint8_t));
    int *curr_frontier = (int *)malloc((size_t)n * sizeof(int));
    int *next_frontier = (int *)malloc((size_t)n * sizeof(int));

    int **lbufs = (int **)calloc((size_t)nthreads, sizeof(int *));
    int *lcaps = (int *)calloc((size_t)nthreads, sizeof(int));
    int *lcounts = (int *)calloc((size_t)nthreads, sizeof(int));
    int *offsets = (int *)calloc((size_t)(nthreads + 1), sizeof(int));

    int init_ok = (visited && curr_frontier && next_frontier && lbufs && lcaps && lcounts && offsets);
    if (init_ok) {
        for (int t = 0; t < nthreads; t++) {
            lcaps[t] = 4096;
            lbufs[t] = (int *)malloc((size_t)lcaps[t] * sizeof(int));
            if (!lbufs[t]) {
                init_ok = 0;
                break;
            }
        }
    }

    if (!init_ok) {
        if (lbufs) {
            for (int t = 0; t < nthreads; t++) free(lbufs[t]);
        }
        free(lbufs);
        free(lcaps);
        free(lcounts);
        free(offsets);
        free(visited);
        free(curr_frontier);
        free(next_frontier);
        if (out_edges_inspected) *out_edges_inspected = 0;
        return 0;
    }

    visited[source_id] = 1;
    curr_frontier[0] = source_id;
    int curr_size = 1;
    int reachable = 1;
    int oom_flag = 0;
    long long edges_inspected = 0;

    while (curr_size > 0 && !oom_flag) {
        int next_size = 0;

        if (curr_size < OMP_PARALLEL_FRONTIER_THRESHOLD) {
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
            #pragma omp parallel num_threads(nthreads) reduction(+:edges_inspected)
            {
                int tid = omp_get_thread_num();
                #pragma omp single
                active_nt = omp_get_num_threads();

                int *lbuf = lbufs[tid];
                int lcap = lcaps[tid];
                int lsize = 0;

                #pragma omp for schedule(dynamic, 64)
                for (int i = 0; i < curr_size; i++) {
                    if (__atomic_load_n(&oom_flag, __ATOMIC_RELAXED)) {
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
                                if (lsize == lcap) {
                                    if (grow_local_buf(&lbuf, &lcap) != 0) {
                                        __atomic_store_n(&oom_flag, 1, __ATOMIC_RELAXED);
                                        break;
                                    }
                                    lbufs[tid] = lbuf;
                                    lcaps[tid] = lcap;
                                }
                                lbuf[lsize++] = v;
                            }
                        }
                    }
                }
                lcounts[tid] = lsize;

                #pragma omp barrier

                #pragma omp single
                {
                    offsets[0] = 0;
                    for (int t = 0; t < active_nt; t++) {
                        offsets[t + 1] = offsets[t] + lcounts[t];
                    }
                    next_size = offsets[active_nt];
                }

                if (lcounts[tid] > 0) {
                    memcpy(next_frontier + offsets[tid], lbufs[tid], (size_t)lcounts[tid] * sizeof(int));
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

    for (int t = 0; t < nthreads; t++) free(lbufs[t]);
    free(lbufs);
    free(lcaps);
    free(lcounts);
    free(offsets);
    free(visited);
    free(curr_frontier);
    free(next_frontier);
    return oom_flag ? 0 : reachable;
}

static PathResult omp_bfs_shortest_impl(const CSRGraph *g, int source_id, int target_id, int num_threads) {
    PathResult res;
    memset(&res, 0, sizeof(PathResult));
    res.target_id = -1;

    if (!g || source_id < 0 || source_id >= g->num_nodes || target_id >= g->num_nodes) {
        return res;
    }

    if (target_id >= 0 && source_id == target_id) {
        res.path_nodes = (int *)malloc(sizeof(int));
        res.path_edges = (uint8_t *)calloc(1, sizeof(uint8_t));
        if (!res.path_nodes || !res.path_edges) {
            free(res.path_nodes);
            free(res.path_edges);
            res.path_nodes = NULL;
            res.path_edges = NULL;
            return res;
        }
        res.found = 1;
        res.hop_count = 0;
        res.target_id = source_id;
        res.nodes_visited = 1;
        res.path_nodes[0] = source_id;
        return res;
    }

    int n = g->num_nodes;
    int nthreads = resolve_threads(num_threads);

    if (nthreads == 1 || n < OMP_SMALL_GRAPH_THRESHOLD) {
        return (target_id >= 0) ? seq_bfs_shortest_pair(g, source_id, target_id)
                                : seq_bfs_shortest_hvt(g, source_id);
    }

    uint8_t *visited = (uint8_t *)calloc((size_t)n, sizeof(uint8_t));
    int *parent = (int *)malloc((size_t)n * sizeof(int));
    uint8_t *parent_edge = (uint8_t *)malloc((size_t)n * sizeof(uint8_t));
    int *curr_frontier = (int *)malloc((size_t)n * sizeof(int));
    int *next_frontier = (int *)malloc((size_t)n * sizeof(int));

    int **lbufs = (int **)calloc((size_t)nthreads, sizeof(int *));
    int *lcaps = (int *)calloc((size_t)nthreads, sizeof(int));
    int *lcounts = (int *)calloc((size_t)nthreads, sizeof(int));
    int *offsets = (int *)calloc((size_t)(nthreads + 1), sizeof(int));

    int init_ok = (visited && parent && parent_edge && curr_frontier && next_frontier &&
                   lbufs && lcaps && lcounts && offsets);
    if (init_ok) {
        for (int t = 0; t < nthreads; t++) {
            lcaps[t] = 4096;
            lbufs[t] = (int *)malloc((size_t)lcaps[t] * sizeof(int));
            if (!lbufs[t]) {
                init_ok = 0;
                break;
            }
        }
    }

    if (!init_ok) {
        if (lbufs) {
            for (int t = 0; t < nthreads; t++) free(lbufs[t]);
        }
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

    for (int i = 0; i < n; i++) parent[i] = -1;

    visited[source_id] = 1;
    curr_frontier[0] = source_id;
    int curr_size = 1;
    int found_target = -1;
    int nodes_visited = 1;
    int oom_flag = 0;
    long long edges_inspected = 0;

    while (curr_size > 0 && found_target == -1 && !oom_flag) {
        int next_size = 0;

        if (curr_size < OMP_PARALLEL_FRONTIER_THRESHOLD) {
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
                        next_frontier[next_size++] = v;
                        if ((target_id >= 0 && v == target_id) ||
                            (target_id < 0 && v != source_id && g->nodes[v].is_hvt)) {
                            found_target = v;
                            break;
                        }
                    }
                }
            }
        } else {
            int active_nt = 1;
            #pragma omp parallel num_threads(nthreads) reduction(+:edges_inspected)
            {
                int tid = omp_get_thread_num();
                #pragma omp single
                active_nt = omp_get_num_threads();

                int *lbuf = lbufs[tid];
                int lcap = lcaps[tid];
                int lsize = 0;

                #pragma omp for schedule(dynamic, 64)
                for (int i = 0; i < curr_size; i++) {
                    if (__atomic_load_n(&oom_flag, __ATOMIC_RELAXED)) {
                        continue;
                    }
                    if (target_id >= 0 && __atomic_load_n(&found_target, __ATOMIC_RELAXED) != -1) {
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
                                    atomic_update_min_target(&found_target, v);
                                }

                                if (lsize == lcap) {
                                    if (grow_local_buf(&lbuf, &lcap) != 0) {
                                        __atomic_store_n(&oom_flag, 1, __ATOMIC_RELAXED);
                                        break;
                                    }
                                    lbufs[tid] = lbuf;
                                    lcaps[tid] = lcap;
                                }
                                lbuf[lsize++] = v;
                            }
                        }
                    }
                }
                lcounts[tid] = lsize;

                #pragma omp barrier

                #pragma omp single
                {
                    offsets[0] = 0;
                    for (int t = 0; t < active_nt; t++) {
                        offsets[t + 1] = offsets[t] + lcounts[t];
                    }
                    next_size = offsets[active_nt];
                }

                if (found_target == -1 && lcounts[tid] > 0) {
                    memcpy(next_frontier + offsets[tid], lbufs[tid], (size_t)lcounts[tid] * sizeof(int));
                }
            }
        }

        int *tmp = curr_frontier;
        curr_frontier = next_frontier;
        next_frontier = tmp;
        curr_size = (found_target == -1) ? next_size : 0;
        nodes_visited += next_size;
    }

    res.nodes_visited = nodes_visited;
    res.edges_inspected = edges_inspected;

    if (!oom_flag && found_target != -1) {
        int hops = 0;
        int curr = found_target;
        while (curr != source_id && curr != -1 && hops <= n) {
            hops++;
            curr = parent[curr];
        }
        if (curr == source_id) {
            res.path_nodes = (int *)malloc((size_t)(hops + 1) * sizeof(int));
            res.path_edges = (uint8_t *)malloc((size_t)(hops > 0 ? hops : 1) * sizeof(uint8_t));
            if (res.path_nodes && res.path_edges) {
                res.found = 1;
                res.target_id = found_target;
                res.hop_count = hops;
                curr = found_target;
                for (int i = hops; i >= 1; i--) {
                    res.path_nodes[i] = curr;
                    res.path_edges[i - 1] = parent_edge[curr];
                    curr = parent[curr];
                }
                res.path_nodes[0] = source_id;
            } else {
                free(res.path_nodes);
                free(res.path_edges);
                res.path_nodes = NULL;
                res.path_edges = NULL;
            }
        }
    }

    for (int t = 0; t < nthreads; t++) free(lbufs[t]);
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

    int n = g->num_nodes;
    int nthreads = resolve_threads(num_threads);
    int paths_found = 0;
    long long total_nodes_visited = 0;
    long long total_edges_inspected = 0;
    long long sum_hops = 0;

    #pragma omp parallel num_threads(nthreads) reduction(+:paths_found,total_nodes_visited,total_edges_inspected,sum_hops)
    {
        /* Generation-stamped visited array eliminates O(V) memset per query. */
        uint16_t *visited_gen = (uint16_t *)calloc((size_t)n, sizeof(uint16_t));
        int *queue = (int *)malloc((size_t)n * sizeof(int));
        int *dist = (int *)malloc((size_t)n * sizeof(int));
        uint16_t gen = 0;

        #pragma omp for schedule(dynamic, 4)
        for (int q = 0; q < num_sources; q++) {
            int src = sources[q];
            if (src < 0 || src >= n || !visited_gen || !queue || !dist) continue;

            if (++gen == 0) {
                memset(visited_gen, 0, (size_t)n * sizeof(uint16_t));
                gen = 1;
            }

            int head = 0, tail = 0;
            visited_gen[src] = gen;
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
                    if (visited_gen[v] != gen) {
                        visited_gen[v] = gen;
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

        free(visited_gen);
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
