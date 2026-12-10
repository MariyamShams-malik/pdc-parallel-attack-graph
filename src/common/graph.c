#include "graph.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

const char *edge_type_str(uint8_t etype) {
    switch (etype) {
        case 0: return "MemberOf";
        case 1: return "GenericAll";
        case 2: return "WriteDacl";
        case 3: return "ForceChangePassword";
        case 4: return "HasSession";
        case 5: return "AllowedToDelegate";
        default: return "Unknown";
    }
}

static int count_data_lines(FILE *fp) {
    int count = 0;
    char buf[1024];
    if (!fgets(buf, sizeof(buf), fp)) return 0;
    while (fgets(buf, sizeof(buf), fp)) {
        if (buf[0] != '\n' && buf[0] != '\r') {
            count++;
        }
    }
    rewind(fp);
    return count;
}

static long long count_data_lines_ll(FILE *fp) {
    long long count = 0;
    char buf[256];
    if (!fgets(buf, sizeof(buf), fp)) return 0;
    while (fgets(buf, sizeof(buf), fp)) {
        if (buf[0] != '\n' && buf[0] != '\r') {
            count++;
        }
    }
    rewind(fp);
    return count;
}

int graph_load(const char *dir_path, CSRGraph *g) {
    memset(g, 0, sizeof(CSRGraph));

    char nodes_path[1024];
    char edges_path[1024];
    int n_len = snprintf(nodes_path, sizeof(nodes_path), "%s/nodes.tsv", dir_path);
    int e_len = snprintf(edges_path, sizeof(edges_path), "%s/edges.tsv", dir_path);
    if (n_len < 0 || (size_t)n_len >= sizeof(nodes_path) ||
        e_len < 0 || (size_t)e_len >= sizeof(edges_path)) {
        fprintf(stderr, "Error: dataset path too long\n");
        return -1;
    }

    FILE *fn = fopen(nodes_path, "r");
    if (!fn) {
        fprintf(stderr, "Error: cannot open %s\n", nodes_path);
        return -1;
    }

    FILE *fe = fopen(edges_path, "r");
    if (!fe) {
        fprintf(stderr, "Error: cannot open %s\n", edges_path);
        fclose(fn);
        return -1;
    }

    g->num_nodes = count_data_lines(fn);
    g->num_edges = count_data_lines_ll(fe);

    if (g->num_nodes <= 0) {
        fprintf(stderr, "Error: empty nodes file\n");
        fclose(fn);
        fclose(fe);
        return -1;
    }

    size_t edge_alloc = (size_t)(g->num_edges > 0 ? g->num_edges : 1);
    g->nodes = (NodeMeta *)calloc((size_t)g->num_nodes, sizeof(NodeMeta));
    g->row_ptr = (long long *)calloc((size_t)(g->num_nodes + 1), sizeof(long long));
    g->col_idx = (int *)calloc(edge_alloc, sizeof(int));
    g->edge_type = (uint8_t *)calloc(edge_alloc, sizeof(uint8_t));

    if (!g->nodes || !g->row_ptr || !g->col_idx || !g->edge_type) {
        fprintf(stderr, "Error: memory allocation failed\n");
        fclose(fn);
        fclose(fe);
        graph_free(g);
        return -1;
    }

    /* Load node metadata */
    char line[1024];
    if (!fgets(line, sizeof(line), fn)) {
        fclose(fn);
        fclose(fe);
        graph_free(g);
        return -1;
    }
    while (fgets(line, sizeof(line), fn)) {
        int id = 0;
        int is_hvt = 0;

        char *p1 = strchr(line, '\t');
        if (!p1) continue;
        *p1 = '\0';
        id = atoi(line);

        char *p2 = strchr(p1 + 1, '\t');
        if (!p2) continue;
        *p2 = '\0';

        char *p3 = strchr(p2 + 1, '\t');
        if (!p3) continue;
        *p3 = '\0';

        is_hvt = atoi(p3 + 1);

        if (id >= 0 && id < g->num_nodes) {
            strncpy(g->nodes[id].name, p1 + 1, MAX_NAME_LEN - 1);
            strncpy(g->nodes[id].type, p2 + 1, MAX_TYPE_LEN - 1);
            g->nodes[id].is_hvt = (uint8_t)(is_hvt ? 1 : 0);
        }
    }
    fclose(fn);

    if (!fgets(line, sizeof(line), fe)) {
        /* Header missing or empty edges file; treat as 0 edges */
        fclose(fe);
        g->num_edges = 0;
        return 0;
    }
    while (fgets(line, sizeof(line), fe)) {
        int src = 0, dst = 0, et = 0;
        if (sscanf(line, "%d\t%d\t%d", &src, &dst, &et) == 3) {
            if (src >= 0 && src < g->num_nodes && dst >= 0 && dst < g->num_nodes) {
                g->row_ptr[src + 1]++;
            }
        }
    }

    for (int i = 0; i < g->num_nodes; i++) {
        g->row_ptr[i + 1] += g->row_ptr[i];
    }
    g->num_edges = g->row_ptr[g->num_nodes];

    long long *cursor = (long long *)malloc((size_t)g->num_nodes * sizeof(long long));
    if (!cursor) {
        fclose(fe);
        graph_free(g);
        return -1;
    }
    memcpy(cursor, g->row_ptr, (size_t)g->num_nodes * sizeof(long long));

    rewind(fe);
    if (fgets(line, sizeof(line), fe)) {
        while (fgets(line, sizeof(line), fe)) {
            int src = 0, dst = 0, et = 0;
            if (sscanf(line, "%d\t%d\t%d", &src, &dst, &et) == 3) {
                if (src >= 0 && src < g->num_nodes && dst >= 0 && dst < g->num_nodes) {
                    long long pos = cursor[src]++;
                    g->col_idx[pos] = dst;
                    g->edge_type[pos] = (uint8_t)((et >= 0 && et <= 255) ? et : 0);
                }
            }
        }
    }

    free(cursor);
    fclose(fe);
    return 0;
}

void graph_free(CSRGraph *g) {
    if (!g) return;
    free(g->row_ptr);
    free(g->col_idx);
    free(g->edge_type);
    free(g->nodes);
    memset(g, 0, sizeof(CSRGraph));
}

#define CSRBIN_MAGIC 0x43535231U

int graph_save_bin(const char *bin_path, const CSRGraph *g) {
    if (!g || g->num_nodes <= 0 || g->num_edges < 0) return -1;

    char tmp_path[1100];
    int t_len = snprintf(tmp_path, sizeof(tmp_path), "%s.tmp.%ld", bin_path, (long)getpid());
    if (t_len < 0 || (size_t)t_len >= sizeof(tmp_path)) return -1;

    FILE *fp = fopen(tmp_path, "wb");
    if (!fp) return -1;

    uint32_t magic = CSRBIN_MAGIC;
    if (fwrite(&magic, sizeof(uint32_t), 1, fp) != 1 ||
        fwrite(&g->num_nodes, sizeof(int), 1, fp) != 1 ||
        fwrite(&g->num_edges, sizeof(long long), 1, fp) != 1) {
        fclose(fp);
        remove(tmp_path);
        return -1;
    }

    size_t e_sz = (size_t)(g->num_edges > 0 ? g->num_edges : 1);
    if (fwrite(g->row_ptr, sizeof(long long), (size_t)(g->num_nodes + 1), fp) != (size_t)(g->num_nodes + 1) ||
        fwrite(g->col_idx, sizeof(int), e_sz, fp) != e_sz ||
        fwrite(g->edge_type, sizeof(uint8_t), e_sz, fp) != e_sz ||
        fwrite(g->nodes, sizeof(NodeMeta), (size_t)g->num_nodes, fp) != (size_t)g->num_nodes) {
        fclose(fp);
        remove(tmp_path);
        return -1;
    }

    if (fclose(fp) != 0) {
        remove(tmp_path);
        return -1;
    }
    if (rename(tmp_path, bin_path) != 0) {
        remove(tmp_path);
        return -1;
    }
    return 0;
}

int graph_load_bin(const char *bin_path, CSRGraph *g) {
    memset(g, 0, sizeof(CSRGraph));
    FILE *fp = fopen(bin_path, "rb");
    if (!fp) return -1;

    uint32_t magic = 0;
    if (fread(&magic, sizeof(uint32_t), 1, fp) != 1 || magic != CSRBIN_MAGIC) {
        fclose(fp);
        return -1;
    }
    if (fread(&g->num_nodes, sizeof(int), 1, fp) != 1 ||
        fread(&g->num_edges, sizeof(long long), 1, fp) != 1 ||
        g->num_nodes <= 0 || g->num_edges < 0) {
        fclose(fp);
        return -1;
    }

    size_t e_sz = (size_t)(g->num_edges > 0 ? g->num_edges : 1);
    g->row_ptr = (long long *)malloc((size_t)(g->num_nodes + 1) * sizeof(long long));
    g->col_idx = (int *)malloc(e_sz * sizeof(int));
    g->edge_type = (uint8_t *)malloc(e_sz * sizeof(uint8_t));
    g->nodes = (NodeMeta *)malloc((size_t)g->num_nodes * sizeof(NodeMeta));

    if (!g->row_ptr || !g->col_idx || !g->edge_type || !g->nodes) {
        fclose(fp);
        graph_free(g);
        return -1;
    }

    if (fread(g->row_ptr, sizeof(long long), (size_t)(g->num_nodes + 1), fp) != (size_t)(g->num_nodes + 1) ||
        fread(g->col_idx, sizeof(int), e_sz, fp) != e_sz ||
        fread(g->edge_type, sizeof(uint8_t), e_sz, fp) != e_sz ||
        fread(g->nodes, sizeof(NodeMeta), (size_t)g->num_nodes, fp) != (size_t)g->num_nodes) {
        fclose(fp);
        graph_free(g);
        return -1;
    }

    fclose(fp);
    return 0;
}

int graph_load_auto(const char *dir_path, CSRGraph *g) {
    char bin_path[1024];
    int b_len = snprintf(bin_path, sizeof(bin_path), "%s/graph.csrbin", dir_path);
    if (b_len < 0 || (size_t)b_len >= sizeof(bin_path)) {
        return -1;
    }

    if (graph_load_bin(bin_path, g) == 0) {
        return 0;
    }
    if (graph_load(dir_path, g) == 0) {
        graph_save_bin(bin_path, g);
        return 0;
    }
    return -1;
}

int graph_find_node_by_name(const CSRGraph *g, const char *name) {
    if (!g || !name) return -1;
    for (int i = 0; i < g->num_nodes; i++) {
        if (strcmp(g->nodes[i].name, name) == 0) {
            return i;
        }
    }
    return -1;
}
