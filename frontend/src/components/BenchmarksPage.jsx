import React from 'react'
import ScalingCharts from './ScalingCharts.jsx'
import HelpTip from './HelpTip.jsx'
import MpiPanel from './MpiPanel.jsx'

export default function BenchmarksPage({
  datasets,
  selectedDs,
  setSelectedDs,
  threads,
  setThreads,
  batchQueries,
  setBatchQueries,
  batchResult,
  runBatchCompare,
  loading,
  scaling,
  mpiScaling,
  weakScaling,
  mpiRanks,
  setMpiRanks,
  mpiOmpThreads,
  setMpiOmpThreads,
  mpiResult,
  runMpi,
  telemetry,
  hostInfo,
}) {
  return (
    <div className="workspace">
      <aside className="rail">
        <div className="rail-section">
          <div className="section-label">Benchmark Configuration</div>

          <div className="field">
            <label>Dataset</label>
            <select value={selectedDs} onChange={(e) => setSelectedDs(e.target.value)}>
              {datasets.map((d) => (
                <option key={d.name} value={d.name}>
                  {d.name} ({d.num_nodes.toLocaleString()} nodes)
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label>
              OpenMP Threads <span>{threads}T</span>
            </label>
            <input
              type="range"
              min="1"
              max="16"
              value={threads}
              onChange={(e) => setThreads(Number(e.target.value))}
            />
          </div>

          <div className="field">
            <label>Batch Size (K)</label>
            <input
              type="number"
              min="10"
              max="10000"
              step="50"
              value={batchQueries}
              onChange={(e) => setBatchQueries(e.target.value)}
            />
          </div>

          <div className="btn-row">
            <button onClick={runBatchCompare} disabled={loading}>
              {loading ? 'Benchmarking...' : `Run SEQ vs OMP (K=${batchQueries})`}
            </button>
          </div>
        </div>

        <div className="rail-section">
          <div className="section-label">
            MPI / Hybrid Configuration
            <HelpTip text="Launches build/bfs_mpi through mpirun. Ranks = MPI processes; OMP threads per rank > 1 makes it hybrid MPI + OpenMP. Every run is cross-checked against the serial engine." />
          </div>

          <div className="field">
            <label>
              MPI Ranks <span>{mpiRanks}</span>
            </label>
            <input
              type="range"
              min="1"
              max="16"
              value={mpiRanks}
              onChange={(e) => setMpiRanks(Number(e.target.value))}
            />
          </div>

          <div className="field">
            <label>
              OMP Threads / Rank <span>{mpiOmpThreads}T</span>
            </label>
            <input
              type="range"
              min="1"
              max="8"
              value={mpiOmpThreads}
              onChange={(e) => setMpiOmpThreads(Number(e.target.value))}
            />
          </div>

          <div className="btn-row">
            <button onClick={runMpi} disabled={loading || hostInfo?.mpi_available === false}>
              {loading ? 'Running...' : `Run MPI ${mpiRanks}R x ${mpiOmpThreads}T (K=${batchQueries})`}
            </button>
          </div>
          {hostInfo?.mpi_available === false && (
            <div style={{ fontSize: '12px', color: 'var(--ink-muted)', marginTop: '6px' }}>
              mpirun or build/bfs_mpi not found. Run <code>make</code> with an MPI toolchain installed.
            </div>
          )}
        </div>

        <div className="rail-section">
          <div className="section-label">Host Runtime</div>
          <div style={{ fontSize: '12.5px', color: 'var(--ink-muted)', lineHeight: 1.6 }}>
            <div>
              <strong style={{ color: 'var(--ink)' }}>Logical CPUs:</strong>{' '}
              {hostInfo?.cpu_count ?? '—'}
            </div>
            <div>
              <strong style={{ color: 'var(--ink)' }}>Arch:</strong>{' '}
              {hostInfo?.platform ?? '—'}
            </div>
            <div>
              <strong style={{ color: 'var(--ink)' }}>Engine:</strong> C11 + OpenMP + MPI (-O3)
            </div>
            <div>
              <strong style={{ color: 'var(--ink)' }}>Bridge:</strong> ctypes -&gt; libattackgraph.so
            </div>
          </div>
        </div>
      </aside>

      <main className="canvas">
        <section className="zone">
          <div className="zone-head">
            <h2>
              Parallel &amp; Distributed Architecture
              <HelpTip text="Summary of the C11 CSR memory layout, shared-memory OpenMP kernels, and zero-copy remediation modules." />
            </h2>
            <span className="zone-sub">C11 Backbone Implementation Status</span>
          </div>

          <div className="impl-grid">
            <div className="impl-item">
              <div className="section-label" style={{ color: 'var(--ok)', marginBottom: '4px' }}>
                Implemented · Memory
              </div>
              <h3>CSR &amp; Binary Cache</h3>
              <p>
                Contiguous <code>row_ptr</code>, <code>col_idx</code>, and <code>edge_type</code>{' '}
                arrays with <code>.csrbin</code> snapshots reducing 5M-edge load time from 2.96s to
                28.7ms.
              </p>
            </div>

            <div className="impl-item">
              <div className="section-label" style={{ color: 'var(--ok)', marginBottom: '4px' }}>
                Implemented · Intra-Query
              </div>
              <h3>Level-Sync OpenMP BFS</h3>
              <p>
                Frontier decomposition using <code>__atomic_compare_exchange_n</code>, thread-local
                buffers merged via prefix sums, and <code>schedule(dynamic, 64)</code> for hub skew.
              </p>
            </div>

            <div className="impl-item">
              <div className="section-label" style={{ color: 'var(--ok)', marginBottom: '4px' }}>
                Implemented · Inter-Query
              </div>
              <h3>Multi-Source Batch</h3>
              <p>
                Distributes K independent foothold queries across threads with{' '}
                <code>schedule(dynamic, 4)</code> and lock-free reads over shared CSR arrays.
              </p>
            </div>

            <div className="impl-item">
              <div className="section-label" style={{ color: 'var(--ok)', marginBottom: '4px' }}>
                Implemented · Remediation
              </div>
              <h3>Choke-Point &amp; What-If CSR</h3>
              <p>
                Parallel multi-source edge criticality ranking with zero-copy CSR bitmask
                remediation simulation to measure attack-path collapse in milliseconds.
              </p>
            </div>
          </div>
        </section>

        {batchResult && (
          <section className="zone">
            <div className="zone-head">
              <h2>
                Live SEQ vs. OMP Comparison
                <HelpTip text="Side-by-side timing of the single-threaded C baseline against multi-threaded OpenMP on the same dataset and batch size." />
              </h2>
              <span className="zone-sub">
                {batchResult.dataset} · K = {batchResult.queries} · {batchResult.threads ?? threads} Threads
              </span>
            </div>
            <div className="paper-frame">
              <div className="metric-strip" style={{ marginTop: 0, paddingTop: 0, borderTop: 'none' }}>
                <div className="metric-cell">
                  <div className="m-label">Batch Sequential</div>
                  <div className="m-val">
                    {batchResult.seq_ms != null ? `${batchResult.seq_ms} ms` : '—'}
                  </div>
                </div>
                <div className="metric-cell">
                  <div className="m-label">Batch OpenMP ({batchResult.threads ?? threads}T)</div>
                  <div className="m-val val-accent">
                    {batchResult.omp_ms != null ? `${batchResult.omp_ms} ms` : '—'}
                  </div>
                </div>
                <div className="metric-cell">
                  <div className="m-label">Batch Speedup</div>
                  <div className="m-val val-accent">
                    {batchResult.speedup != null ? `${batchResult.speedup}x` : '—'}
                  </div>
                </div>
                <div className="metric-cell">
                  <div className="m-label">Batch Efficiency</div>
                  <div className="m-val">
                    {batchResult.efficiency_pct != null ? `${batchResult.efficiency_pct}%` : '—'}
                  </div>
                </div>
                <div className="metric-cell">
                  <div className="m-label">Reachability Speedup</div>
                  <div className="m-val val-ok">
                    {batchResult.reach_speedup != null ? `${batchResult.reach_speedup}x` : '—'}
                  </div>
                </div>
              </div>
            </div>
          </section>
        )}

        <section className="zone">
          <div className="zone-head">
            <h2>
              Empirical Scaling Curves (p = 1..16)
              <HelpTip text="Multi-trial Speedup (T_seq / T_omp) across 1 to 16 OpenMP threads compared against ideal linear scaling." />
            </h2>
            <span className="zone-sub">benchmarks/omp_scaling.csv</span>
          </div>
          <ScalingCharts scalingRows={scaling} />
        </section>

        <MpiPanel
          mpiResult={mpiResult}
          mpiScaling={mpiScaling}
          weakScaling={weakScaling}
          dataset={selectedDs}
        />

        <section className="zone">
          <div className="zone-head">
            <h2>
              SQL Telemetry Ledger
              <HelpTip text="Persistent log of every path, batch, choke-point, and remediation run stored in SQLite/PostgreSQL." />
            </h2>
            <span className="zone-sub">{telemetry.length} recent runs</span>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Run</th>
                  <th>Dataset</th>
                  <th>Operation</th>
                  <th>Mode</th>
                  <th>Threads</th>
                  <th>Elapsed (ms)</th>
                  <th>Baseline (ms)</th>
                  <th>Speedup</th>
                  <th>Summary</th>
                </tr>
              </thead>
              <tbody>
                {telemetry.map((t) => (
                  <tr key={t.id}>
                    <td className="mono">#{t.id}</td>
                    <td>{t.dataset}</td>
                    <td>{t.operation}</td>
                    <td className="mono">{t.mode}</td>
                    <td className="mono">{t.threads}T</td>
                    <td className="mono">{t.elapsed_ms.toFixed(3)}</td>
                    <td className="mono">
                      {t.baseline_ms != null ? t.baseline_ms.toFixed(3) : '—'}
                    </td>
                    <td className="mono">
                      {t.speedup != null ? `${t.speedup.toFixed(2)}x` : '—'}
                    </td>
                    <td>{t.summary_text}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </main>
    </div>
  )
}
