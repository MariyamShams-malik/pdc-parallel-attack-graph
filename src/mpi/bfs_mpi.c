#include "graph.h"
#include <limits.h>
#include <mpi.h>
#ifdef _OPENMP
#include <omp.h>
#else
static inline int omp_get_thread_num(void) { return 0; }
static inline int omp_get_num_threads(void) { return 1; }
#endif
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

static int grow_int_buf(int **buf_ptr, int *cap_ptr, int min_needed) {
    int cap = *cap_ptr;
    if (cap >= min_needed) return 0;
    int new_cap = (cap > 0) ? cap : 4096;
    while (new_cap < min_needed) {
        if (new_cap > INT_MAX / 2) {
            new_cap = min_needed;
            break;
        }
        new_cap *= 2;
    }
    int *tmp = (int *)realloc(*buf_ptr, (size_t)new_cap * sizeof(int));
    if (!tmp) return -1;
    *buf_ptr = tmp;
    *cap_ptr = new_cap;
    return 0;
}

/*
 * Distributed Level-Synchronous BFS using MPI_Allgatherv for frontier exchange.
 * Uses a 3-state visited[] array (0 = unvisited, 1 = locally claimed this level,
 * 2 = globally committed) so cross-rank duplicate discoveries are deduplicated
 * deterministically without overflowing next_frontier[n].
 * When omp_threads > 1, each MPI rank expands its frontier slice using OpenMP
 * (Hybrid MPI + OpenMP).
 */
static int mpi_bfs_reachability(const CSRGraph *g, int source_id, int rank, int size,
                                int omp_threads, long long *out_edges, double *out_comm_ms) {
    int n = g->num_nodes;
    if (source_id < 0 || source_id >= n) {
        if (out_edges) *out_edges = 0;
        if (out_comm_ms) *out_comm_ms = 0.0;
        return 0;
    }

    int nt = (omp_threads > 0) ? omp_threads : 1;

    uint8_t *visited = (uint8_t *)calloc((size_t)n, sizeof(uint8_t));
    int *curr_frontier = (int *)malloc((size_t)n * sizeof(int));
    int *next_frontier = (int *)malloc((size_t)n * sizeof(int));
    int *local_buf = (int *)malloc((size_t)n * sizeof(int));
    int *recv_counts = (int *)malloc((size_t)size * sizeof(int));
    int *displs = (int *)malloc((size_t)size * sizeof(int));

    int recv_cap = (n > 4096) ? n : 4096;
    int *recv_buf = (int *)malloc((size_t)recv_cap * sizeof(int));

    int **t_bufs = (int **)calloc((size_t)nt, sizeof(int *));
    int *t_caps = (int *)calloc((size_t)nt, sizeof(int));
    int *t_counts = (int *)calloc((size_t)nt, sizeof(int));
    int *t_offsets = (int *)calloc((size_t)(nt + 1), sizeof(int));

    int init_ok = (visited && curr_frontier && next_frontier && local_buf &&
                   recv_counts && displs && recv_buf && t_bufs && t_caps && t_counts && t_offsets);
    if (init_ok && nt > 1) {
        for (int t = 0; t < nt; t++) {
            t_caps[t] = 4096;
            t_bufs[t] = (int *)malloc((size_t)t_caps[t] * sizeof(int));
            if (!t_bufs[t]) {
                init_ok = 0;
                break;
            }
        }
    }

    if (!init_ok) {
        if (t_bufs) {
            for (int t = 0; t < nt; t++) free(t_bufs[t]);
        }
        free(t_bufs);
        free(t_caps);
        free(t_counts);
        free(t_offsets);
        free(visited);
        free(curr_frontier);
        free(next_frontier);
        free(local_buf);
        free(recv_counts);
        free(displs);
        free(recv_buf);
        if (out_edges) *out_edges = 0;
        if (out_comm_ms) *out_comm_ms = 0.0;
        return 0;
    }

    visited[source_id] = 2;
    curr_frontier[0] = source_id;
    int curr_size = 1;
    int reachable = 1;
    long long local_edges = 0;
    double comm_sec = 0.0;

    while (curr_size > 0) {
        int chunk = (curr_size + size - 1) / size;
        int start_i = rank * chunk;
        int end_i = start_i + chunk;
        if (start_i > curr_size) start_i = curr_size;
        if (end_i > curr_size) end_i = curr_size;

        int local_count = 0;
        int slice_len = end_i - start_i;

        if (nt > 1 && slice_len >= 256) {
            int active_nt = 1;
            #pragma omp parallel num_threads(nt) reduction(+:local_edges)
            {
                int tid = omp_get_thread_num();
                #pragma omp single
                active_nt = omp_get_num_threads();

                int *lbuf = t_bufs[tid];
                int lcap = t_caps[tid];
                int lsize = 0;

                #pragma omp for schedule(dynamic, 64)
                for (int i = start_i; i < end_i; i++) {
                    int u = curr_frontier[i];
                    long long s = g->row_ptr[u];
                    long long e_end = g->row_ptr[u + 1];
                    for (long long e = s; e < e_end; e++) {
                        local_edges++;
                        int v = g->col_idx[e];
                        if (__atomic_load_n(&visited[v], __ATOMIC_RELAXED) == 0) {
                            uint8_t expected = 0;
                            if (__atomic_compare_exchange_n(&visited[v], &expected, 1, 0,
                                                            __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {
                                if (lsize == lcap) {
                                    if (grow_int_buf(&lbuf, &lcap, lsize + 1) != 0) {
                                        break;
                                    }
                                    t_bufs[tid] = lbuf;
                                    t_caps[tid] = lcap;
                                }
                                lbuf[lsize++] = v;
                            }
                        }
                    }
                }
                t_counts[tid] = lsize;

                #pragma omp barrier
                #pragma omp single
                {
                    t_offsets[0] = 0;
                    for (int t = 0; t < active_nt; t++) {
                        t_offsets[t + 1] = t_offsets[t] + t_counts[t];
                    }
                    local_count = t_offsets[active_nt];
                }

                if (t_counts[tid] > 0) {
                    memcpy(local_buf + t_offsets[tid], t_bufs[tid], (size_t)t_counts[tid] * sizeof(int));
                }
            }
        } else {
            for (int i = start_i; i < end_i; i++) {
                int u = curr_frontier[i];
                long long s = g->row_ptr[u];
                long long e_end = g->row_ptr[u + 1];
                for (long long e = s; e < e_end; e++) {
                    local_edges++;
                    int v = g->col_idx[e];
                    if (visited[v] == 0) {
                        visited[v] = 1;
                        local_buf[local_count++] = v;
                    }
                }
            }
        }

        int next_size = 0;
        if (size == 1) {
            for (int k = 0; k < local_count; k++) {
                int v = local_buf[k];
                if (visited[v] != 2) {
                    visited[v] = 2;
                    next_frontier[next_size++] = v;
                }
            }
        } else {
            double tc0 = MPI_Wtime();
            MPI_Allgather(&local_count, 1, MPI_INT, recv_counts, 1, MPI_INT, MPI_COMM_WORLD);

            int total_recv = 0;
            for (int r = 0; r < size; r++) {
                displs[r] = total_recv;
                total_recv += recv_counts[r];
            }

            if (total_recv > recv_cap) {
                if (grow_int_buf(&recv_buf, &recv_cap, total_recv) != 0) {
                    MPI_Abort(MPI_COMM_WORLD, 1);
                }
            }

            MPI_Allgatherv(local_buf, local_count, MPI_INT,
                           recv_buf, recv_counts, displs, MPI_INT, MPI_COMM_WORLD);
            comm_sec += (MPI_Wtime() - tc0);

            for (int k = 0; k < total_recv; k++) {
                int v = recv_buf[k];
                if (visited[v] != 2) {
                    visited[v] = 2;
                    next_frontier[next_size++] = v;
                }
            }
        }

        int *tmp = curr_frontier;
        curr_frontier = next_frontier;
        next_frontier = tmp;
        curr_size = next_size;
        reachable += next_size;
    }

    long long global_edges = 0;
    double tc0 = MPI_Wtime();
    MPI_Allreduce(&local_edges, &global_edges, 1, MPI_LONG_LONG, MPI_SUM, MPI_COMM_WORLD);
    comm_sec += (MPI_Wtime() - tc0);

    if (out_edges) *out_edges = global_edges;
    if (out_comm_ms) *out_comm_ms = comm_sec * 1000.0;

    for (int t = 0; t < nt; t++) free(t_bufs[t]);
    free(t_bufs);
    free(t_caps);
    free(t_counts);
    free(t_offsets);
    free(visited);
    free(curr_frontier);
    free(next_frontier);
    free(local_buf);
    free(recv_counts);
    free(displs);
    free(recv_buf);
    return reachable;
}

/*
 * Distributed Multi-Source Batch HVT Solver (Pure MPI or Hybrid MPI + OpenMP).
 * Distributes K foothold queries cyclically across MPI ranks for natural load balancing;
 * within each rank, OpenMP threads execute assigned queries using generation-stamped
 * uint16_t visited_gen[] arrays (eliminating per-query memset).
 */
static BatchResult mpi_multi_source_hvt(const CSRGraph *g, const int *sources, int num_sources,
                                        int rank, int size, int omp_threads, double *out_comm_ms) {
    BatchResult batch;
    memset(&batch, 0, sizeof(BatchResult));
    batch.num_queries = num_sources;

    if (!g || !sources || num_sources <= 0) {
        if (out_comm_ms) *out_comm_ms = 0.0;
        return batch;
    }

    int n = g->num_nodes;
    int nt = (omp_threads > 0) ? omp_threads : 1;

    /* Count queries owned by this rank via cyclic partitioning */
    int my_q_count = 0;
    for (int q = rank; q < num_sources; q += size) {
        my_q_count++;
    }

    int *my_sources = (int *)malloc((size_t)(my_q_count > 0 ? my_q_count : 1) * sizeof(int));
    if (!my_sources) {
        if (out_comm_ms) *out_comm_ms = 0.0;
        return batch;
    }
    int idx = 0;
    for (int q = rank; q < num_sources; q += size) {
        my_sources[idx++] = sources[q];
    }

    int local_paths = 0;
    long long local_nodes = 0;
    long long local_edges = 0;
    long long local_sum_hops = 0;

    #pragma omp parallel num_threads(nt) reduction(+:local_paths,local_nodes,local_edges,local_sum_hops)
    {
        uint16_t *visited_gen = (uint16_t *)calloc((size_t)n, sizeof(uint16_t));
        int *queue = (int *)malloc((size_t)n * sizeof(int));
        int *dist = (int *)malloc((size_t)n * sizeof(int));
        uint16_t gen = 0;

        #pragma omp for schedule(dynamic, 4)
        for (int i = 0; i < my_q_count; i++) {
            int src = my_sources[i];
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
                local_nodes++;

                if (u != src && g->nodes[u].is_hvt) {
                    found_hops = dist[u];
                    break;
                }

                long long s = g->row_ptr[u];
                long long e_end = g->row_ptr[u + 1];
                for (long long e = s; e < e_end; e++) {
                    local_edges++;
                    int v = g->col_idx[e];
                    if (visited_gen[v] != gen) {
                        visited_gen[v] = gen;
                        dist[v] = dist[u] + 1;
                        queue[tail++] = v;
                    }
                }
            }

            if (found_hops >= 0) {
                local_paths++;
                local_sum_hops += found_hops;
            }
        }

        free(visited_gen);
        free(queue);
        free(dist);
    }

    free(my_sources);

    double tc0 = MPI_Wtime();
    long long local_stats[4] = {
        (long long)local_paths,
        local_nodes,
        local_edges,
        local_sum_hops
    };
    long long global_stats[4] = {0, 0, 0, 0};
    MPI_Allreduce(local_stats, global_stats, 4, MPI_LONG_LONG, MPI_SUM, MPI_COMM_WORLD);
    double comm_ms = (MPI_Wtime() - tc0) * 1000.0;

    if (out_comm_ms) *out_comm_ms = comm_ms;

    batch.paths_found = (int)global_stats[0];
    batch.total_nodes_visited = global_stats[1];
    batch.total_edges_inspected = global_stats[2];
    if (batch.paths_found > 0) {
        batch.avg_hops = (double)global_stats[3] / (double)batch.paths_found;
    }
    return batch;
}

int main(int argc, char *argv[]) {
    int provided = 0;
    MPI_Init_thread(&argc, &argv, MPI_THREAD_FUNNELED, &provided);

    int rank = 0, size = 1;
    MPI_Comm_rank(MPI_COMM_WORLD, &rank);
    MPI_Comm_size(MPI_COMM_WORLD, &size);

    if (argc < 2) {
        if (rank == 0) {
            fprintf(stderr, "Usage: mpirun -np P %s <dataset_dir> [--omp-threads T] [--queries K] [--verify]\n", argv[0]);
        }
        MPI_Finalize();
        return 1;
    }

    const char *dataset_dir = argv[1];
    int omp_threads = 1;
    int batch_queries = 2000;
    int verify = 0;

    for (int i = 2; i < argc; i++) {
        if (strcmp(argv[i], "--omp-threads") == 0 && i + 1 < argc) {
            omp_threads = atoi(argv[++i]);
            if (omp_threads < 1) omp_threads = 1;
        } else if (strcmp(argv[i], "--queries") == 0 && i + 1 < argc) {
            batch_queries = atoi(argv[++i]);
        } else if (strcmp(argv[i], "--verify") == 0) {
            verify = 1;
        }
    }

    MPI_Barrier(MPI_COMM_WORLD);
    double t0 = MPI_Wtime();
    CSRGraph g;
    if (graph_load_auto(dataset_dir, &g) != 0) {
        if (rank == 0) fprintf(stderr, "Error: failed to load dataset %s\n", dataset_dir);
        MPI_Abort(MPI_COMM_WORLD, 1);
    }
    MPI_Barrier(MPI_COMM_WORLD);
    double load_ms = (MPI_Wtime() - t0) * 1000.0;

    int src_id = find_default_source(&g);
    int *sources = (int *)malloc((size_t)(batch_queries > 0 ? batch_queries : 1) * sizeof(int));
    if (!sources) {
        graph_free(&g);
        MPI_Abort(MPI_COMM_WORLD, 1);
    }
    int actual_queries = select_batch_sources(&g, sources, batch_queries);

    /* 1. Distributed Reachability BFS */
    long long mpi_reach_edges = 0;
    double reach_comm_ms = 0.0;
    MPI_Barrier(MPI_COMM_WORLD);
    t0 = MPI_Wtime();
    int mpi_reach = mpi_bfs_reachability(&g, src_id, rank, size, omp_threads, &mpi_reach_edges, &reach_comm_ms);
    MPI_Barrier(MPI_COMM_WORLD);
    double mpi_reach_ms = (MPI_Wtime() - t0) * 1000.0;

    /* 2. Distributed Multi-Source Batch HVT Audit */
    double batch_comm_ms = 0.0;
    MPI_Barrier(MPI_COMM_WORLD);
    t0 = MPI_Wtime();
    BatchResult mpi_batch = mpi_multi_source_hvt(&g, sources, actual_queries, rank, size, omp_threads, &batch_comm_ms);
    MPI_Barrier(MPI_COMM_WORLD);
    double mpi_batch_ms = (MPI_Wtime() - t0) * 1000.0;

    if (rank == 0) {
        const char *paradigm = (omp_threads > 1) ? "Hybrid MPI+OpenMP" : "Pure MPI";
        printf("============================================================\n");
        printf("%s Attack Graph Engine (Ranks=%d, OMP=%d, Workers=%d, K=%d)\n",
               paradigm, size, omp_threads, size * omp_threads, actual_queries);
        printf("============================================================\n");
        printf("Dataset       : %s (V=%d, E=%lld, Load=%.3f ms)\n",
               dataset_dir, g.num_nodes, g.num_edges, load_ms);
        printf("Source        : [%d] %s (%s)\n", src_id, g.nodes[src_id].name, g.nodes[src_id].type);
        printf("[MPI] Reach   : %d nodes, %lld edges (%.3f ms, comm=%.3f ms)\n",
               mpi_reach, mpi_reach_edges, mpi_reach_ms, reach_comm_ms);
        printf("[MPI] Batch   : %d/%d paths, avg %.2f hops (%.3f ms, comm=%.3f ms)\n",
               mpi_batch.paths_found, actual_queries, mpi_batch.avg_hops, mpi_batch_ms, batch_comm_ms);

        if (verify) {
            long long seq_edges = 0;
            int seq_reach = seq_bfs_reachability(&g, src_id, &seq_edges);
            BatchResult seq_batch = seq_multi_source_hvt(&g, sources, actual_queries);
            int ok = (seq_reach == mpi_reach) &&
                     (seq_edges == mpi_reach_edges) &&
                     (seq_batch.paths_found == mpi_batch.paths_found) &&
                     (seq_batch.total_nodes_visited == mpi_batch.total_nodes_visited) &&
                     (seq_batch.total_edges_inspected == mpi_batch.total_edges_inspected);
            printf("Verification  : %s\n", ok ? "PASS (exact match)" : "MISMATCH");
            if (!ok) {
                fprintf(stderr, "SEQ reach=%d/%lld batch=%d vs MPI reach=%d/%lld batch=%d\n",
                        seq_reach, seq_edges, seq_batch.paths_found,
                        mpi_reach, mpi_reach_edges, mpi_batch.paths_found);
            }
        }

        printf("MPI_SUMMARY,ranks=%d,omp_threads=%d,workers=%d,V=%d,E=%lld,K=%d,load_ms=%.3f,mpi_reach_ms=%.3f,reach_comm_ms=%.3f,mpi_batch_ms=%.3f,batch_comm_ms=%.3f,paths_found=%d\n",
               size, omp_threads, size * omp_threads, g.num_nodes, g.num_edges, actual_queries,
               load_ms, mpi_reach_ms, reach_comm_ms, mpi_batch_ms, batch_comm_ms, mpi_batch.paths_found);
    }

    free(sources);
    graph_free(&g);
    MPI_Finalize();
    return 0;
}
