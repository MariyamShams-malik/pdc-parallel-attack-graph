#ifndef GRAPH_H
#define GRAPH_H

#include <stdint.h>
#include <stddef.h>

#define MAX_NAME_LEN 128
#define MAX_TYPE_LEN 32

typedef struct {
    char name[MAX_NAME_LEN];
    char type[MAX_TYPE_LEN];
    uint8_t is_hvt;
} NodeMeta;

typedef struct {
    int num_nodes;
    long long num_edges;
    long long *row_ptr;
    int *col_idx;
    uint8_t *edge_type;
    NodeMeta *nodes;
} CSRGraph;

typedef struct {
    int found;
    int hop_count;
    int target_id;
    int *path_nodes;
    uint8_t *path_edges;
    int nodes_visited;
    long long edges_inspected;
} PathResult;

typedef struct {
    int num_queries;
    int paths_found;
    long long total_nodes_visited;
    long long total_edges_inspected;
    double avg_hops;
} BatchResult;

int graph_load(const char *dir_path, CSRGraph *g);
int graph_save_bin(const char *bin_path, const CSRGraph *g);
int graph_load_bin(const char *bin_path, CSRGraph *g);
int graph_load_auto(const char *dir_path, CSRGraph *g);
void graph_free(CSRGraph *g);
int graph_find_node_by_name(const CSRGraph *g, const char *name);
const char *edge_type_str(uint8_t etype);

int seq_bfs_reachability(const CSRGraph *g, int source_id, long long *out_edges_inspected);
PathResult seq_bfs_shortest_hvt(const CSRGraph *g, int source_id);
PathResult seq_bfs_shortest_pair(const CSRGraph *g, int source_id, int target_id);
BatchResult seq_multi_source_hvt(const CSRGraph *g, const int *sources, int num_sources);

int omp_bfs_reachability(const CSRGraph *g, int source_id, int num_threads, long long *out_edges_inspected);
PathResult omp_bfs_shortest_hvt(const CSRGraph *g, int source_id, int num_threads);
PathResult omp_bfs_shortest_pair(const CSRGraph *g, int source_id, int target_id, int num_threads);
BatchResult omp_multi_source_hvt(const CSRGraph *g, const int *sources, int num_sources, int num_threads);

void path_result_free(PathResult *res);

#endif
