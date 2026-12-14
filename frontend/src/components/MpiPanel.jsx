import React from 'react'
import HelpTip from './HelpTip.jsx'

const fmt = (v, d = 2) => (v == null ? '—' : Number(v).toFixed(d))

function Bar({ value, max }) {
  const pct = Math.max(2, Math.min(100, (value / max) * 100))
  return (
    <div style={{ background: '#DBD6CA', height: '8px', minWidth: '90px' }}>
      <div style={{ width: `${pct}%`, height: '100%', background: '#2B4C59' }} />
    </div>
  )
}

export default function MpiPanel({ mpiResult, mpiScaling, weakScaling, dataset }) {
  const strong = (mpiScaling || []).filter((r) => r.dataset === dataset)
  const weak = (weakScaling || []).filter((r) => r.dataset === dataset)
  const maxSp = Math.max(1, ...strong.map((r) => r.batch_speedup || 0))
  const r = mpiResult

  return (
    <>
      {r && (
        <section className="zone">
          <div className="zone-head">
            <h2>
              Live MPI / Hybrid Run
              <HelpTip text="One real mpirun launch of build/bfs_mpi, timed against the single-threaded baseline on the same dataset and batch size. Comm = time spent in MPI collectives." />
            </h2>
            <span className="zone-sub">
              {r.dataset} · K = {r.queries} · {r.ranks} ranks × {r.omp_threads} threads = {r.workers} workers
            </span>
          </div>
          <div className="paper-frame">
            <div className="metric-strip" style={{ marginTop: 0, paddingTop: 0, borderTop: 'none' }}>
              <div className="metric-cell">
                <div className="m-label">Paradigm</div>
                <div className="m-val">{r.paradigm}</div>
              </div>
              <div className="metric-cell">
                <div className="m-label">Batch Serial</div>
                <div className="m-val">{fmt(r.seq_batch_ms, 3)} ms</div>
              </div>
              <div className="metric-cell">
                <div className="m-label">Batch MPI</div>
                <div className="m-val val-accent">{fmt(r.mpi_batch_ms, 3)} ms</div>
              </div>
              <div className="metric-cell">
                <div className="m-label">Batch Speedup</div>
                <div className="m-val val-accent">{r.batch_speedup != null ? `${fmt(r.batch_speedup)}x` : '—'}</div>
              </div>
              <div className="metric-cell">
                <div className="m-label">Efficiency</div>
                <div className="m-val">{r.batch_efficiency_pct != null ? `${fmt(r.batch_efficiency_pct, 1)}%` : '—'}</div>
              </div>
              <div className="metric-cell">
                <div className="m-label">Reach Speedup</div>
                <div className="m-val val-ok">{r.reach_speedup != null ? `${fmt(r.reach_speedup)}x` : '—'}</div>
              </div>
              <div className="metric-cell">
                <div className="m-label">Comm (reach / batch)</div>
                <div className="m-val">
                  {fmt(r.reach_comm_ms, 2)} / {fmt(r.batch_comm_ms, 2)} ms
                </div>
              </div>
              <div className="metric-cell">
                <div className="m-label">Correctness</div>
                <div className={`m-val ${r.verified ? 'val-ok' : ''}`}>
                  {r.verified == null ? '—' : r.verified ? 'PASS (exact match)' : 'MISMATCH'}
                </div>
              </div>
            </div>
            <div style={{ fontSize: '12px', color: 'var(--ink-muted)', marginTop: '10px' }}>
              {r.paths_found}/{r.queries} foothold queries reached a high-value target.
              {r.num_edges < 10000 && ' Graph is tiny, so launch/communication overhead dominates and speedup below 1x is expected.'}
            </div>
          </div>
        </section>
      )}

      <section className="zone">
        <div className="zone-head">
          <h2>
            Strong Scaling: Serial vs OpenMP vs MPI vs Hybrid
            <HelpTip text="Fixed workload, increasing workers. Speedup = serial time / paradigm time; efficiency = speedup / workers. Recorded by scripts/run_mpi_scaling.py." />
          </h2>
          <span className="zone-sub">benchmarks/mpi_scaling.csv · {dataset}</span>
        </div>
        {strong.length === 0 ? (
          <div className="paper-frame" style={{ fontSize: '12px', color: 'var(--ink-muted)' }}>
            No strong-scaling rows for this dataset. Run scripts/run_mpi_scaling.py to populate.
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Paradigm</th>
                  <th>Ranks</th>
                  <th>OMP</th>
                  <th>Workers</th>
                  <th>Reach (ms)</th>
                  <th>Reach Sp</th>
                  <th>Comm (ms)</th>
                  <th>Batch (ms)</th>
                  <th>Batch Speedup</th>
                  <th></th>
                  <th>Eff</th>
                </tr>
              </thead>
              <tbody>
                {strong.map((row, i) => (
                  <tr key={i}>
                    <td>{row.paradigm}</td>
                    <td className="mono">{row.ranks}</td>
                    <td className="mono">{row.omp_threads}</td>
                    <td className="mono">{row.workers}</td>
                    <td className="mono">{fmt(row.reach_ms)}</td>
                    <td className="mono">{fmt(row.reach_speedup)}x</td>
                    <td className="mono">{fmt(row.reach_comm_ms + row.batch_comm_ms)}</td>
                    <td className="mono">{fmt(row.batch_ms)}</td>
                    <td className="mono">{fmt(row.batch_speedup)}x</td>
                    <td><Bar value={row.batch_speedup} max={maxSp} /></td>
                    <td className="mono">{fmt(row.batch_efficiency_pct, 1)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="zone">
        <div className="zone-head">
          <h2>
            Weak Scaling
            <HelpTip text="Work per worker is held constant (K grows with workers). Weak efficiency = T1 / Tn; 100% means perfect scaling." />
          </h2>
          <span className="zone-sub">benchmarks/weak_scaling.csv · {dataset}</span>
        </div>
        {weak.length === 0 ? (
          <div className="paper-frame" style={{ fontSize: '12px', color: 'var(--ink-muted)' }}>
            No weak-scaling rows for this dataset.
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Paradigm</th>
                  <th>Ranks</th>
                  <th>OMP</th>
                  <th>Workers</th>
                  <th>K</th>
                  <th>T1 (ms)</th>
                  <th>Tn (ms)</th>
                  <th>Weak Eff</th>
                </tr>
              </thead>
              <tbody>
                {weak.map((row, i) => (
                  <tr key={i}>
                    <td>{row.paradigm}</td>
                    <td className="mono">{row.ranks}</td>
                    <td className="mono">{row.omp_threads}</td>
                    <td className="mono">{row.workers}</td>
                    <td className="mono">{row.K}</td>
                    <td className="mono">{fmt(row.base_t1_ms)}</td>
                    <td className="mono">{fmt(row.batch_ms)}</td>
                    <td className="mono">{fmt(row.weak_efficiency_pct, 1)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  )
}
