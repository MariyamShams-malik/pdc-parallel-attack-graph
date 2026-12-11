#include "graph.h"
#include <stdlib.h>
#include <string.h>

int seq_bfs_reachability(const CSRGraph *g, int source_id, long long *out_edges_inspected) {
    if (!g || source_id < 0 || source_id >= g->num_nodes) {
        if (out_edges_inspected) *out_edges_inspected = 0;
        return 0;
    }

    int n = g->num_nodes;
    uint8_t *visited = (uint8_t *)calloc((size_t)n, sizeof(uint8_t));
    int *queue = (int *)malloc((size_t)n * sizeof(int));

    if (!visited || !queue) {
        free(visited);
        free(queue);
        return 0;
    }

    int head = 0, tail = 0;
    visited[source_id] = 1;
    queue[tail++] = source_id;

    long long edges_inspected = 0;
    int reachable = 0;

    while (head < tail) {
        int u = queue[head++];
        reachable++;

        long long start = g->row_ptr[u];
        long long end = g->row_ptr[u + 1];
        for (long long e = start; e < end; e++) {
            edges_inspected++;
            int v = g->col_idx[e];
            if (!visited[v]) {
                visited[v] = 1;
                queue[tail++] = v;
            }
        }
    }

    if (out_edges_inspected) *out_edges_inspected = edges_inspected;

    free(visited);
    free(queue);
    return reachable;
}

static PathResult seq_bfs_shortest_impl(const CSRGraph *g, int source_id, int target_id) {
    PathResult res;
    memset(&res, 0, sizeof(PathResult));
    res.target_id = -1;

    if (!g || source_id < 0 || source_id >= g->num_nodes) {
        return res;
    }
    if (target_id >= g->num_nodes) {
        return res;
    }

    int n = g->num_nodes;
    uint8_t *visited = (uint8_t *)calloc((size_t)n, sizeof(uint8_t));
    int *parent = (int *)malloc((size_t)n * sizeof(int));
    uint8_t *parent_edge = (uint8_t *)malloc((size_t)n * sizeof(uint8_t));
    int *queue = (int *)malloc((size_t)n * sizeof(int));

    if (!visited || !parent || !parent_edge || !queue) {
        free(visited);
        free(parent);
        free(parent_edge);
        free(queue);
        return res;
    }

    for (int i = 0; i < n; i++) parent[i] = -1;

    int head = 0, tail = 0;
    visited[source_id] = 1;
    queue[tail++] = source_id;

    int found_target = -1;

    while (head < tail) {
        int u = queue[head++];
        res.nodes_visited++;

        if ((target_id >= 0 && u == target_id) ||
            (target_id < 0 && u != source_id && g->nodes[u].is_hvt)) {
            found_target = u;
            break;
        }

        long long start = g->row_ptr[u];
        long long end = g->row_ptr[u + 1];
        for (long long e = start; e < end; e++) {
            res.edges_inspected++;
            int v = g->col_idx[e];
            if (!visited[v]) {
                visited[v] = 1;
                parent[v] = u;
                parent_edge[v] = g->edge_type[e];
                queue[tail++] = v;
            }
        }
    }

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
        if (!res.path_nodes || !res.path_edges) {
            free(res.path_nodes);
            free(res.path_edges);
            res.path_nodes = NULL;
            res.path_edges = NULL;
            res.found = 0;
            res.hop_count = 0;
            res.target_id = -1;
        } else {
            curr = found_target;
            for (int i = hops; i >= 1; i--) {
                res.path_nodes[i] = curr;
                res.path_edges[i - 1] = parent_edge[curr];
                curr = parent[curr];
            }
            res.path_nodes[0] = source_id;
        }
    }

    free(visited);
    free(parent);
    free(parent_edge);
    free(queue);
    return res;
}

PathResult seq_bfs_shortest_hvt(const CSRGraph *g, int source_id) {
    return seq_bfs_shortest_impl(g, source_id, -1);
}

PathResult seq_bfs_shortest_pair(const CSRGraph *g, int source_id, int target_id) {
    if (target_id < 0) {
        PathResult empty;
        memset(&empty, 0, sizeof(PathResult));
        empty.target_id = -1;
        return empty;
    }
    return seq_bfs_shortest_impl(g, source_id, target_id);
}

BatchResult seq_multi_source_hvt(const CSRGraph *g, const int *sources, int num_sources) {
    BatchResult batch;
    memset(&batch, 0, sizeof(BatchResult));
    batch.num_queries = num_sources;

    if (!g || !sources || num_sources <= 0) {
        return batch;
    }

    int n = g->num_nodes;
    uint16_t *visited_gen = (uint16_t *)calloc((size_t)n, sizeof(uint16_t));
    int *queue = (int *)malloc((size_t)n * sizeof(int));
    int *dist = (int *)malloc((size_t)n * sizeof(int));

    if (!visited_gen || !queue || !dist) {
        free(visited_gen);
        free(queue);
        free(dist);
        return batch;
    }

    long long sum_hops = 0;
    uint16_t gen = 0;

    for (int q = 0; q < num_sources; q++) {
        int src = sources[q];
        if (src < 0 || src >= n) continue;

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
            batch.total_nodes_visited++;

            if (u != src && g->nodes[u].is_hvt) {
                found_hops = dist[u];
                break;
            }

            long long start = g->row_ptr[u];
            long long end = g->row_ptr[u + 1];
            for (long long e = start; e < end; e++) {
                batch.total_edges_inspected++;
                int v = g->col_idx[e];
                if (visited_gen[v] != gen) {
                    visited_gen[v] = gen;
                    dist[v] = dist[u] + 1;
                    queue[tail++] = v;
                }
            }
        }

        if (found_hops >= 0) {
            batch.paths_found++;
            sum_hops += found_hops;
        }
    }

    if (batch.paths_found > 0) {
        batch.avg_hops = (double)sum_hops / (double)batch.paths_found;
    }

    free(visited_gen);
    free(queue);
    free(dist);
    return batch;
}

void path_result_free(PathResult *res) {
    if (!res) return;
    free(res->path_nodes);
    free(res->path_edges);
    res->path_nodes = NULL;
    res->path_edges = NULL;
}

void chokepoint_result_free(ChokePointResult *res) {
    if (!res) return;
    free(res->top_edges);
    res->top_edges = NULL;
    res->num_top_edges = 0;
}

typedef struct {
    long long edge_idx;
    int src_id;
} EdgeHit;

static int cmp_edge_hit_asc(const void *a, const void *b) {
    const EdgeHit *ea = (const EdgeHit *)a;
    const EdgeHit *eb = (const EdgeHit *)b;
    if (ea->edge_idx < eb->edge_idx) return -1;
    if (ea->edge_idx > eb->edge_idx) return 1;
    return 0;
}

static int cmp_chokepoint_desc(const void *a, const void *b) {
    const ChokePointEdge *ca = (const ChokePointEdge *)a;
    const ChokePointEdge *cb = (const ChokePointEdge *)b;
    if (ca->path_hits > cb->path_hits) return -1;
    if (ca->path_hits < cb->path_hits) return 1;
    if (ca->edge_idx < cb->edge_idx) return -1;
    if (ca->edge_idx > cb->edge_idx) return 1;
    return 0;
}

static int push_edge_hit(EdgeHit **arr, size_t *len, size_t *cap, long long edge_idx, int src_id) {
    if (*len == *cap) {
        size_t new_cap = (*cap == 0) ? 1024 : (*cap * 2);
        if (new_cap < *cap) return -1;
        EdgeHit *tmp = (EdgeHit *)realloc(*arr, new_cap * sizeof(EdgeHit));
        if (!tmp) return -1;
        *arr = tmp;
        *cap = new_cap;
    }
    (*arr)[(*len)++] = (EdgeHit){edge_idx, src_id};
    return 0;
}

ChokePointResult seq_chokepoint_audit(const CSRGraph *g, const int *sources, int num_sources, int top_k) {
    ChokePointResult res;
    memset(&res, 0, sizeof(ChokePointResult));
    res.num_queries = num_sources;

    if (!g || !sources || num_sources <= 0 || g->num_nodes <= 0) {
        return res;
    }
    if (top_k < 0) top_k = 0;

    int n = g->num_nodes;
    uint16_t *visited_gen = (uint16_t *)calloc((size_t)n, sizeof(uint16_t));
    int *queue = (int *)malloc((size_t)n * sizeof(int));
    int *dist = (int *)malloc((size_t)n * sizeof(int));
    int *parent = (int *)malloc((size_t)n * sizeof(int));
    long long *parent_edge_idx = (long long *)malloc((size_t)n * sizeof(long long));

    if (!visited_gen || !queue || !dist || !parent || !parent_edge_idx) {
        free(visited_gen);
        free(queue);
        free(dist);
        free(parent);
        free(parent_edge_idx);
        return res;
    }

    EdgeHit *hits = NULL;
    size_t hits_len = 0, hits_cap = 0;
    long long sum_hops = 0;
    uint16_t gen = 0;

    for (int q = 0; q < num_sources; q++) {
        int src = sources[q];
        if (src < 0 || src >= n) continue;

        if (++gen == 0) {
            memset(visited_gen, 0, (size_t)n * sizeof(uint16_t));
            gen = 1;
        }

        int head = 0, tail = 0;
        visited_gen[src] = gen;
        dist[src] = 0;
        parent[src] = -1;
        parent_edge_idx[src] = -1;
        queue[tail++] = src;

        int found_target = -1;

        while (head < tail) {
            int u = queue[head++];
            res.total_nodes_visited++;

            if (u != src && g->nodes[u].is_hvt) {
                found_target = u;
                break;
            }

            long long start = g->row_ptr[u];
            long long end = g->row_ptr[u + 1];
            for (long long e = start; e < end; e++) {
                res.total_edges_inspected++;
                int v = g->col_idx[e];
                if (visited_gen[v] != gen) {
                    visited_gen[v] = gen;
                    dist[v] = dist[u] + 1;
                    parent[v] = u;
                    parent_edge_idx[v] = e;
                    queue[tail++] = v;
                }
            }
        }

        if (found_target != -1) {
            res.paths_found++;
            sum_hops += dist[found_target];
            int curr = found_target;
            while (curr != src && curr != -1) {
                int p = parent[curr];
                long long eidx = parent_edge_idx[curr];
                if (p != -1 && eidx >= 0) {
                    if (push_edge_hit(&hits, &hits_len, &hits_cap, eidx, p) != 0) {
                        break;
                    }
                }
                curr = p;
            }
        }
    }

    if (res.paths_found > 0) {
        res.avg_hops = (double)sum_hops / (double)res.paths_found;
    }

    if (hits_len > 0 && top_k > 0) {
        qsort(hits, hits_len, sizeof(EdgeHit), cmp_edge_hit_asc);

        size_t unique_count = 0;
        for (size_t i = 0; i < hits_len; i++) {
            if (i == 0 || hits[i].edge_idx != hits[i - 1].edge_idx) {
                unique_count++;
            }
        }

        ChokePointEdge *ranked = (ChokePointEdge *)malloc(unique_count * sizeof(ChokePointEdge));
        if (ranked) {
            size_t ridx = 0;
            size_t i = 0;
            while (i < hits_len) {
                long long eidx = hits[i].edge_idx;
                int src_id = hits[i].src_id;
                int count = 0;
                while (i < hits_len && hits[i].edge_idx == eidx) {
                    count++;
                    i++;
                }
                ranked[ridx].edge_idx = eidx;
                ranked[ridx].src_id = src_id;
                ranked[ridx].dst_id = g->col_idx[eidx];
                ranked[ridx].edge_type = g->edge_type[eidx];
                ranked[ridx].path_hits = count;
                ranked[ridx].coverage_pct =
                    (res.paths_found > 0) ? (100.0 * (double)count / (double)res.paths_found) : 0.0;
                ridx++;
            }

            qsort(ranked, unique_count, sizeof(ChokePointEdge), cmp_chokepoint_desc);

            int out_n = ((size_t)top_k < unique_count) ? top_k : (int)unique_count;
            res.top_edges = (ChokePointEdge *)malloc((size_t)out_n * sizeof(ChokePointEdge));
            if (res.top_edges) {
                memcpy(res.top_edges, ranked, (size_t)out_n * sizeof(ChokePointEdge));
                res.num_top_edges = out_n;
            }
            free(ranked);
        }
    }

    free(hits);
    free(visited_gen);
    free(queue);
    free(dist);
    free(parent);
    free(parent_edge_idx);
    return res;
}

static inline int is_edge_blocked(const uint8_t *blocked_bits, long long e) {
    return blocked_bits && (blocked_bits[e >> 3] & (uint8_t)(1u << (e & 7)));
}

RemediationResult seq_remediate_simulate(const CSRGraph *g, const int *sources, int num_sources,
                                         const long long *blocked_edge_ids, int num_blocked) {
    RemediationResult res;
    memset(&res, 0, sizeof(RemediationResult));
    res.num_queries = num_sources;

    if (!g || !sources || num_sources <= 0 || g->num_nodes <= 0) {
        return res;
    }

    int n = g->num_nodes;
    long long m = g->num_edges;
    uint8_t *blocked_bits = NULL;
    if (blocked_edge_ids && num_blocked > 0 && m > 0) {
        blocked_bits = (uint8_t *)calloc((size_t)((m + 7) / 8), sizeof(uint8_t));
        if (!blocked_bits) return res;
        for (int i = 0; i < num_blocked; i++) {
            long long eid = blocked_edge_ids[i];
            if (eid >= 0 && eid < m) {
                blocked_bits[eid >> 3] |= (uint8_t)(1u << (eid & 7));
            }
        }
    }

    uint16_t *visited_gen = (uint16_t *)calloc((size_t)n, sizeof(uint16_t));
    int *queue = (int *)malloc((size_t)n * sizeof(int));
    int *dist = (int *)malloc((size_t)n * sizeof(int));
    int *parent = (int *)malloc((size_t)n * sizeof(int));
    long long *parent_edge_idx = (long long *)malloc((size_t)n * sizeof(long long));

    if (!visited_gen || !queue || !dist || !parent || !parent_edge_idx) {
        free(blocked_bits);
        free(visited_gen);
        free(queue);
        free(dist);
        free(parent);
        free(parent_edge_idx);
        return res;
    }

    long long base_sum_hops = 0;
    long long rem_sum_hops = 0;
    uint16_t gen = 0;

    for (int q = 0; q < num_sources; q++) {
        int src = sources[q];
        if (src < 0 || src >= n) continue;

        /* 1. Unmasked baseline shortest HVT path */
        if (++gen == 0) {
            memset(visited_gen, 0, (size_t)n * sizeof(uint16_t));
            gen = 1;
        }
        int head = 0, tail = 0;
        visited_gen[src] = gen;
        dist[src] = 0;
        parent[src] = -1;
        parent_edge_idx[src] = -1;
        queue[tail++] = src;

        int found_target = -1;
        while (head < tail) {
            int u = queue[head++];
            res.total_nodes_visited++;
            if (u != src && g->nodes[u].is_hvt) {
                found_target = u;
                break;
            }
            long long start = g->row_ptr[u];
            long long end = g->row_ptr[u + 1];
            for (long long e = start; e < end; e++) {
                res.total_edges_inspected++;
                int v = g->col_idx[e];
                if (visited_gen[v] != gen) {
                    visited_gen[v] = gen;
                    dist[v] = dist[u] + 1;
                    parent[v] = u;
                    parent_edge_idx[v] = e;
                    queue[tail++] = v;
                }
            }
        }

        if (found_target == -1) {
            continue;
        }

        int base_hops = dist[found_target];
        res.baseline_paths_found++;
        base_sum_hops += base_hops;

        /* Fast-path proof: if the unmasked shortest path uses no blocked edge,
         * removing blocked edges cannot break or shorten it. */
        int touched_blocked = 0;
        if (blocked_bits) {
            int curr = found_target;
            while (curr != src && curr != -1) {
                long long eidx = parent_edge_idx[curr];
                if (eidx >= 0 && is_edge_blocked(blocked_bits, eidx)) {
                    touched_blocked = 1;
                    break;
                }
                curr = parent[curr];
            }
        }

        if (!touched_blocked) {
            res.remaining_paths_found++;
            rem_sum_hops += base_hops;
            continue;
        }

        /* 2. Zero-copy masked BFS skipping blocked CSR edges */
        if (++gen == 0) {
            memset(visited_gen, 0, (size_t)n * sizeof(uint16_t));
            gen = 1;
        }
        head = 0;
        tail = 0;
        visited_gen[src] = gen;
        dist[src] = 0;
        queue[tail++] = src;

        int rem_hops = -1;
        while (head < tail) {
            int u = queue[head++];
            res.total_nodes_visited++;
            if (u != src && g->nodes[u].is_hvt) {
                rem_hops = dist[u];
                break;
            }
            long long start = g->row_ptr[u];
            long long end = g->row_ptr[u + 1];
            for (long long e = start; e < end; e++) {
                if (is_edge_blocked(blocked_bits, e)) continue;
                res.total_edges_inspected++;
                int v = g->col_idx[e];
                if (visited_gen[v] != gen) {
                    visited_gen[v] = gen;
                    dist[v] = dist[u] + 1;
                    queue[tail++] = v;
                }
            }
        }

        if (rem_hops >= 0) {
            res.remaining_paths_found++;
            rem_sum_hops += rem_hops;
        }
    }

    res.paths_collapsed = res.baseline_paths_found - res.remaining_paths_found;
    if (res.baseline_paths_found > 0) {
        res.collapse_pct = 100.0 * (double)res.paths_collapsed / (double)res.baseline_paths_found;
        res.baseline_avg_hops = (double)base_sum_hops / (double)res.baseline_paths_found;
    }
    if (res.remaining_paths_found > 0) {
        res.remaining_avg_hops = (double)rem_sum_hops / (double)res.remaining_paths_found;
    }

    free(blocked_bits);
    free(visited_gen);
    free(queue);
    free(dist);
    free(parent);
    free(parent_edge_idx);
    return res;
}
