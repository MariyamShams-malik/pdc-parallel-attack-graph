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
