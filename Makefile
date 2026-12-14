CC = gcc
MPICC = mpicc
CFLAGS_BASE = -O3 -std=c11 -Wall -Wextra -march=native -Isrc/common
CFLAGS_OMP = $(CFLAGS_BASE) -fopenmp

BUILD_DIR = build
SERIAL_BIN = $(BUILD_DIR)/bfs_serial
OMP_BIN = $(BUILD_DIR)/bfs_omp
MPI_BIN = $(BUILD_DIR)/bfs_mpi
SHARED_LIB = $(BUILD_DIR)/libattackgraph.so

COMMON_SRCS = src/common/graph.c
SERIAL_SRCS = src/serial/bfs_seq.c src/serial/main.c
OMP_SRCS = src/openmp/bfs_omp.c src/openmp/main_omp.c src/serial/bfs_seq.c
MPI_SRCS = src/mpi/bfs_mpi.c src/serial/bfs_seq.c

all: $(SERIAL_BIN) $(OMP_BIN) $(MPI_BIN) $(SHARED_LIB)

$(SERIAL_BIN): $(COMMON_SRCS) $(SERIAL_SRCS) src/common/graph.h
	@mkdir -p $(BUILD_DIR)
	$(CC) $(CFLAGS_BASE) $(COMMON_SRCS) $(SERIAL_SRCS) -o $(SERIAL_BIN)

$(OMP_BIN): $(COMMON_SRCS) $(OMP_SRCS) src/common/graph.h
	@mkdir -p $(BUILD_DIR)
	$(CC) $(CFLAGS_OMP) $(COMMON_SRCS) $(OMP_SRCS) -o $(OMP_BIN)

$(MPI_BIN): $(COMMON_SRCS) $(MPI_SRCS) src/common/graph.h
	@mkdir -p $(BUILD_DIR)
	$(MPICC) $(CFLAGS_OMP) $(COMMON_SRCS) $(MPI_SRCS) -o $(MPI_BIN)

$(SHARED_LIB): $(COMMON_SRCS) src/serial/bfs_seq.c src/openmp/bfs_omp.c src/common/graph.h
	@mkdir -p $(BUILD_DIR)
	$(CC) $(CFLAGS_OMP) -fPIC -shared $(COMMON_SRCS) src/serial/bfs_seq.c src/openmp/bfs_omp.c -o $(SHARED_LIB)

datasets:
	python3 scripts/gen_ad_graph.py --scale small
	python3 scripts/gen_ad_graph.py --scale medium
	python3 scripts/gen_ad_graph.py --scale large

clean:
	rm -rf $(BUILD_DIR)

.PHONY: all datasets clean
