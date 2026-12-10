import React from 'react'

const DS_COLORS = {
  small: '#3B624C',
  medium: '#2B4C59',
  large: '#9E3B33',
}

export default function ScalingCharts({ scalingRows }) {
  if (!scalingRows || scalingRows.length === 0) {
    return (
      <div style={{ color: '#5C615D', fontFamily: "'IBM Plex Mono', monospace", fontSize: '12px' }}>
        No scaling benchmark CSV found. Run scripts/run_omp_scaling.py to populate.
      </div>
    )
  }

  const datasets = ['small', 'medium', 'large'].filter((ds) =>
    scalingRows.some((r) => r.dataset === ds)
  )
  const threadsList = [1, 2, 4, 8, 16]
  const w = 500
  const h = 230
  const padL = 44
  const padR = 18
  const padT = 18
  const padB = 34
  const plotW = w - padL - padR
  const plotH = h - padT - padB

  const xPos = (idx) => padL + (idx / (threadsList.length - 1)) * plotW
  const yVal = (val, maxY) => padT + plotH - (Math.min(val, maxY) / maxY) * plotH
  const rawMaxBatch = Math.max(...scalingRows.map((r) => r.batch_speedup || 0), 8)
  const maxBatch = Math.max(10, Math.ceil(rawMaxBatch / 2) * 2)
  const batchTicks = Array.from({ length: 6 }, (_, i) => Math.round((maxBatch * i) / 5))
  const batchK = scalingRows[0]?.K ?? 2000

  const largeRows = scalingRows.filter((r) => r.dataset === 'large')
  const rawMaxReach = Math.max(...largeRows.map((r) => r.reach_speedup || 0), 5)
  const maxReach = Math.max(6, Math.ceil(rawMaxReach))
  const reachTicks = Array.from({ length: maxReach + 1 }, (_, i) => i)
  const peakLarge = largeRows.reduce(
    (best, r) => (!best || r.reach_speedup > best.reach_speedup ? r : best),
    null
  )

  return (
    <div className="split-2">
      <div className="paper-frame">
        <div className="section-label" style={{ marginBottom: '8px' }}>
          Multi-Source Batch Speedup (K = {batchK.toLocaleString()})
        </div>
        <svg viewBox={`0 0 ${w} ${h}`} style={{ width: '100%', height: 'auto' }}>
          {batchTicks.map((tick) => (
            <g key={tick}>
              <line
                x1={padL}
                y1={yVal(tick, maxBatch)}
                x2={w - padR}
                y2={yVal(tick, maxBatch)}
                stroke="#DBD6CA"
                strokeWidth="1"
              />
              <text
                x={padL - 8}
                y={yVal(tick, maxBatch) + 4}
                textAnchor="end"
                fill="#5C615D"
                fontSize="10.5"
                fontFamily="'IBM Plex Mono', monospace"
              >
                {tick}x
              </text>
            </g>
          ))}

          {threadsList.map((t, i) => (
            <text
              key={t}
              x={xPos(i)}
              y={h - 10}
              textAnchor="middle"
              fill="#5C615D"
              fontSize="10.5"
              fontFamily="'IBM Plex Mono', monospace"
            >
              p={t}
            </text>
          ))}

          <line
            x1={xPos(0)}
            y1={yVal(1, maxBatch)}
            x2={xPos(3)}
            y2={yVal(8, maxBatch)}
            stroke="#9CA098"
            strokeDasharray="4,4"
          />

          {datasets.map((ds) => {
            const pts = threadsList
              .map((t, idx) => {
                const row = scalingRows.find((r) => r.dataset === ds && r.threads === t)
                return row ? `${xPos(idx)},${yVal(row.batch_speedup, maxBatch)}` : null
              })
              .filter(Boolean)
            return (
              <g key={ds}>
                <polyline
                  fill="none"
                  stroke={DS_COLORS[ds]}
                  strokeWidth="2"
                  points={pts.join(' ')}
                />
                {threadsList.map((t, idx) => {
                  const row = scalingRows.find((r) => r.dataset === ds && r.threads === t)
                  if (!row) return null
                  return (
                    <circle
                      key={t}
                      cx={xPos(idx)}
                      cy={yVal(row.batch_speedup, maxBatch)}
                      r="3.5"
                      fill={DS_COLORS[ds]}
                    />
                  )
                })}
              </g>
            )
          })}
        </svg>
        <div
          style={{
            display: 'flex',
            gap: '16px',
            marginTop: '8px',
            fontSize: '11px',
            fontFamily: "'IBM Plex Mono', monospace",
          }}
        >
          {datasets.map((ds) => (
            <span key={ds} style={{ color: DS_COLORS[ds], fontWeight: 600 }}>
              {ds.toUpperCase()}
            </span>
          ))}
          <span style={{ color: '#5C615D' }}>-- IDEAL LINEAR</span>
        </div>
      </div>

      <div className="paper-frame">
        <div className="section-label" style={{ marginBottom: '8px' }}>
          Reachability BFS Speedup (Large · 5M Edges)
        </div>
        <svg viewBox={`0 0 ${w} ${h}`} style={{ width: '100%', height: 'auto' }}>
          {reachTicks.map((tick) => (
            <g key={tick}>
              <line
                x1={padL}
                y1={yVal(tick, maxReach)}
                x2={w - padR}
                y2={yVal(tick, maxReach)}
                stroke="#DBD6CA"
                strokeWidth="1"
              />
              <text
                x={padL - 8}
                y={yVal(tick, maxReach) + 4}
                textAnchor="end"
                fill="#5C615D"
                fontSize="10.5"
                fontFamily="'IBM Plex Mono', monospace"
              >
                {tick}x
              </text>
            </g>
          ))}

          {threadsList.map((t, i) => (
            <text
              key={t}
              x={xPos(i)}
              y={h - 10}
              textAnchor="middle"
              fill="#5C615D"
              fontSize="10.5"
              fontFamily="'IBM Plex Mono', monospace"
            >
              p={t}
            </text>
          ))}

          {(() => {
            const pts = threadsList
              .map((t, idx) => {
                const row = scalingRows.find((r) => r.dataset === 'large' && r.threads === t)
                return row ? `${xPos(idx)},${yVal(row.reach_speedup, maxReach)}` : null
              })
              .filter(Boolean)
            return (
              <g>
                <polyline
                  fill="none"
                  stroke="#2B4C59"
                  strokeWidth="2"
                  points={pts.join(' ')}
                />
                {threadsList.map((t, idx) => {
                  const row = scalingRows.find((r) => r.dataset === 'large' && r.threads === t)
                  if (!row) return null
                  return (
                    <g key={t}>
                      <circle
                        cx={xPos(idx)}
                        cy={yVal(row.reach_speedup, maxReach)}
                        r="4"
                        fill="#2B4C59"
                      />
                      <text
                        x={xPos(idx)}
                        y={yVal(row.reach_speedup, maxReach) - 9}
                        textAnchor="middle"
                        fill="#1C201E"
                        fontSize="10.5"
                        fontFamily="'IBM Plex Mono', monospace"
                      >
                        {row.reach_speedup.toFixed(2)}x
                      </text>
                    </g>
                  )
                })}
              </g>
            )
          })()}
        </svg>
        <div
          style={{
            fontSize: '11px',
            color: '#5C615D',
            marginTop: '8px',
            fontFamily: "'IBM Plex Mono', monospace",
          }}
        >
          {peakLarge
            ? `Peak at p=${peakLarge.threads} (${peakLarge.reach_speedup.toFixed(2)}x speedup; ${peakLarge.omp_reach_ms.toFixed(2)} ms vs ${peakLarge.seq_reach_ms.toFixed(2)} ms SEQ).`
            : 'Run scripts/run_omp_scaling.py to record Large dataset scaling.'}
        </div>
      </div>
    </div>
  )
}
