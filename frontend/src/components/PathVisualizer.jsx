import React from 'react'

const TYPE_STROKE = {
  User: '#2B4C59',
  Computer: '#5C615D',
  Group: '#8A6332',
  ServiceAccount: '#3B624C',
  Principal: '#2B4C59',
}

export default function PathVisualizer({ steps }) {
  if (!steps || steps.length === 0) {
    return (
      <div
        style={{
          padding: '28px 16px',
          color: '#5C615D',
          fontFamily: "'IBM Plex Mono', monospace",
          fontSize: '12px',
        }}
      >
        Select a dataset and execute an attack-path query to render the privilege chain.
      </div>
    )
  }

  const nodeW = 204
  const nodeH = 74
  const gap = 88
  const padX = 16
  const totalW = steps.length * nodeW + (steps.length - 1) * gap + padX * 2
  const svgH = 128

  return (
    <div style={{ overflowX: 'auto', padding: '4px 0' }}>
      <svg width={totalW} height={svgH} style={{ display: 'block' }}>
        <defs>
          <marker
            id="nordic-arrow"
            markerWidth="8"
            markerHeight="8"
            refX="7"
            refY="3"
            orient="auto"
          >
            <path d="M0,0 L0,6 L8,3 z" fill="#9E3B33" />
          </marker>
        </defs>

        {steps.map((step, idx) => {
          const x = padX + idx * (nodeW + gap)
          const y = 26
          const strokeColor = step.is_hvt
            ? '#9E3B33'
            : TYPE_STROKE[step.type] || '#2B4C59'

          return (
            <g key={step.id + '-' + idx}>
              {idx < steps.length - 1 && (
                <g>
                  <line
                    x1={x + nodeW}
                    y1={y + nodeH / 2}
                    x2={x + nodeW + gap - 5}
                    y2={y + nodeH / 2}
                    stroke="#9E3B33"
                    strokeWidth="1.5"
                    markerEnd="url(#nordic-arrow)"
                  />
                  <text
                    x={x + nodeW + gap / 2}
                    y={y + nodeH / 2 - 9}
                    textAnchor="middle"
                    fill="#9E3B33"
                    fontSize="10.5"
                    fontFamily="'IBM Plex Mono', monospace"
                    fontWeight="500"
                  >
                    {step.edge_to_next}
                  </text>
                </g>
              )}

              <rect
                x={x}
                y={y}
                width={nodeW}
                height={nodeH}
                rx="3"
                fill={step.is_hvt ? 'rgba(158, 59, 51, 0.06)' : '#F6F4EF'}
                stroke={strokeColor}
                strokeWidth="1.5"
              />
              <text
                x={x + 12}
                y={y + 21}
                fill={strokeColor}
                fontSize="10"
                fontFamily="'IBM Plex Mono', monospace"
                fontWeight="600"
              >
                {step.type.toUpperCase()}
                {step.is_hvt ? ' / HVT' : ''}
              </text>
              <text
                x={x + 12}
                y={y + 42}
                fill="#1C201E"
                fontSize="12.5"
                fontFamily="'Plus Jakarta Sans', sans-serif"
                fontWeight="600"
              >
                {step.name.length > 22 ? step.name.slice(0, 21) + '…' : step.name}
              </text>
              <text
                x={x + 12}
                y={y + 60}
                fill="#5C615D"
                fontSize="10.5"
                fontFamily="'IBM Plex Mono', monospace"
              >
                ID #{step.id}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}
