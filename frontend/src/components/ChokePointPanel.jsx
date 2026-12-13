import React from 'react'
import HelpTip from './HelpTip.jsx'

export default function ChokePointPanel({
  chokeResult,
  remediationResult,
  selectedEdges,
  onToggleEdge,
  onSelectTopN,
  onClearSelection,
  onRunChokepoints,
  onRunRemediation,
  batchQueries,
  loading,
}) {
  const selectedSet = new Set(selectedEdges)

  return (
    <section className="zone">
      <div className="zone-head">
        <h2>
          Choke-Point Criticality &amp; What-If Remediation
          <HelpTip text="Ranks AD permission edges by how many shortest attack paths rely on them, then lets you mask selected edges in-place via a zero-copy bitmask to see how many paths collapse." />
        </h2>
        <span className="zone-sub">
          {chokeResult
            ? `Top ${chokeResult.top_edges.length} critical AD edges across K = ${chokeResult.queries} footholds`
            : 'Parallel edge-betweenness + zero-copy CSR bitmask simulation'}
        </span>
      </div>

      <div className="paper-frame">
        {!chokeResult ? (
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: '16px',
              flexWrap: 'wrap',
              padding: '8px 4px',
            }}
          >
            <div
              style={{
                color: '#5C615D',
                fontFamily: "'IBM Plex Mono', monospace",
                fontSize: '12px',
                maxWidth: '640px',
              }}
            >
              Rank which specific AD permission edges sit on the highest fraction of shortest
              attack paths, then simulate revoking them in-place without rebuilding the CSR graph.
            </div>
            <button type="button" onClick={onRunChokepoints} disabled={loading}>
              {loading ? 'Running...' : `Analyze Choke-Points (K=${batchQueries})`}
            </button>
          </div>
        ) : (
          <>
            <div className="metric-strip" style={{ marginTop: 0, paddingTop: 0, borderTop: 'none' }}>
              <div className="metric-cell">
                <div className="m-label">Paths Analyzed</div>
                <div className="m-val">
                  {chokeResult.paths_found.toLocaleString()} / {chokeResult.queries.toLocaleString()}
                </div>
              </div>
              <div className="metric-cell">
                <div className="m-label">Top Edge Coverage</div>
                <div className="m-val val-hvt">
                  {chokeResult.top_edges.length > 0
                    ? `${chokeResult.top_edges[0].coverage_pct}%`
                    : '0%'}
                </div>
              </div>
              <div className="metric-cell">
                <div className="m-label">Kernel Time</div>
                <div className="m-val val-accent">
                  {chokeResult.omp_ms != null
                    ? `${chokeResult.omp_ms} ms`
                    : `${chokeResult.seq_ms} ms`}
                </div>
              </div>
              <div className="metric-cell">
                <div className="m-label">OpenMP Speedup</div>
                <div className="m-val val-ok">
                  {chokeResult.speedup != null
                    ? `${chokeResult.speedup}x (${chokeResult.threads}T)`
                    : `${chokeResult.threads}T`}
                </div>
              </div>
            </div>

            {chokeResult.top_edges.length === 0 ? (
              <div
                style={{
                  marginTop: '14px',
                  color: '#5C615D',
                  fontFamily: "'IBM Plex Mono', monospace",
                  fontSize: '12px',
                }}
              >
                No attack-path edges found in the sampled footholds.
              </div>
            ) : (
              <>
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    flexWrap: 'wrap',
                    gap: '10px',
                    marginTop: '18px',
                    marginBottom: '10px',
                  }}
                >
                  <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                    <button
                      type="button"
                      className="btn-outline btn-sm"
                      onClick={() => onSelectTopN(3)}
                      disabled={loading}
                    >
                      Select Top 3
                    </button>
                    <button
                      type="button"
                      className="btn-outline btn-sm"
                      onClick={onClearSelection}
                      disabled={loading || selectedEdges.length === 0}
                    >
                      Clear ({selectedEdges.length})
                    </button>
                  </div>

                  <button
                    type="button"
                    className="btn-sm"
                    onClick={onRunRemediation}
                    disabled={loading || selectedEdges.length === 0}
                  >
                    {loading
                      ? 'Simulating...'
                      : `Simulate Revoking ${selectedEdges.length} Edge${selectedEdges.length === 1 ? '' : 's'}`}
                  </button>
                </div>

                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th style={{ width: '36px' }}>Revoke</th>
                        <th>#</th>
                        <th>Source Principal</th>
                        <th>Permission</th>
                        <th>Target Principal</th>
                        <th>Path Hits</th>
                        <th>Coverage</th>
                      </tr>
                    </thead>
                    <tbody>
                      {chokeResult.top_edges.map((edge, idx) => {
                        const checked = selectedSet.has(edge.edge_idx)
                        return (
                          <tr
                            key={edge.edge_idx}
                            style={
                              checked
                                ? { backgroundColor: 'rgba(158, 59, 51, 0.05)' }
                                : undefined
                            }
                          >
                            <td>
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={() => onToggleEdge(edge.edge_idx)}
                                aria-label={`Revoke edge ${edge.edge_idx}`}
                                style={{ accentColor: '#9E3B33', cursor: 'pointer' }}
                              />
                            </td>
                            <td className="mono">{idx + 1}</td>
                            <td>
                              <div style={{ fontWeight: 500 }}>{edge.src_name}</div>
                              <div className="node-item-meta">
                                #{edge.src_id} · {edge.src_type}
                              </div>
                            </td>
                            <td>
                              <span className="pill pill-hvt">{edge.edge_type}</span>
                            </td>
                            <td>
                              <div style={{ fontWeight: 500 }}>
                                {edge.dst_name}
                                {edge.dst_is_hvt ? ' [HVT]' : ''}
                              </div>
                              <div className="node-item-meta">
                                #{edge.dst_id} · {edge.dst_type}
                              </div>
                            </td>
                            <td className="mono">{edge.path_hits.toLocaleString()}</td>
                            <td style={{ minWidth: '120px' }}>
                              <div className="mono" style={{ fontSize: '12px' }}>
                                {edge.coverage_pct.toFixed(1)}%
                              </div>
                              <div
                                style={{
                                  height: '5px',
                                  background: '#DBD6CA',
                                  borderRadius: '2px',
                                  marginTop: '4px',
                                  overflow: 'hidden',
                                }}
                              >
                                <div
                                  style={{
                                    width: `${Math.min(100, edge.coverage_pct)}%`,
                                    height: '100%',
                                    background: '#9E3B33',
                                  }}
                                />
                              </div>
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              </>
            )}

            {remediationResult && (
              <div
                style={{
                  marginTop: '18px',
                  padding: '14px 16px',
                  background: '#EFECE4',
                  border: '1px solid #DBD6CA',
                  borderRadius: '4px',
                }}
              >
                <div className="section-label" style={{ marginBottom: '10px', color: '#2B4C59' }}>
                  Zero-Copy CSR What-If Remediation Impact ({remediationResult.blocked_count} edge
                  {remediationResult.blocked_count === 1 ? '' : 's'} masked)
                </div>
                <div
                  className="metric-strip"
                  style={{ marginTop: 0, paddingTop: 0, borderTop: 'none' }}
                >
                  <div className="metric-cell">
                    <div className="m-label">Paths Collapsed</div>
                    <div
                      className={`m-val ${
                        remediationResult.paths_collapsed > 0 ? 'val-ok' : ''
                      }`}
                    >
                      {remediationResult.paths_collapsed.toLocaleString()} /{' '}
                      {remediationResult.baseline_paths_found.toLocaleString()}
                    </div>
                  </div>
                  <div className="metric-cell">
                    <div className="m-label">Collapse Rate</div>
                    <div
                      className={`m-val ${
                        remediationResult.collapse_pct > 0 ? 'val-ok' : 'val-hvt'
                      }`}
                    >
                      {remediationResult.collapse_pct.toFixed(2)}%
                    </div>
                  </div>
                  <div className="metric-cell">
                    <div className="m-label">Avg Depth Shift</div>
                    <div className="m-val">
                      {remediationResult.baseline_avg_hops} -&gt;{' '}
                      {remediationResult.remaining_paths_found > 0
                        ? remediationResult.remaining_avg_hops
                        : '∞'}
                    </div>
                  </div>
                  <div className="metric-cell">
                    <div className="m-label">Kernel Time</div>
                    <div className="m-val val-accent">
                      {remediationResult.omp_ms != null
                        ? `${remediationResult.omp_ms} ms`
                        : `${remediationResult.seq_ms} ms`}
                    </div>
                  </div>
                  <div className="metric-cell">
                    <div className="m-label">Speedup</div>
                    <div className="m-val val-ok">
                      {remediationResult.speedup != null
                        ? `${remediationResult.speedup}x (${remediationResult.threads}T)`
                        : `${remediationResult.threads}T`}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </section>
  )
}
