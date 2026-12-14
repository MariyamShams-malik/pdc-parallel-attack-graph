import React, { useEffect, useState } from 'react'
import PathVisualizer from './components/PathVisualizer.jsx'
import BenchmarksPage from './components/BenchmarksPage.jsx'
import ChokePointPanel from './components/ChokePointPanel.jsx'
import HelpTip from './components/HelpTip.jsx'

export default function App() {
  const [route, setRoute] = useState(() =>
    window.location.pathname === '/benchmarks' ? '/benchmarks' : '/'
  )

  const [datasets, setDatasets] = useState([])
  const [selectedDs, setSelectedDs] = useState('large')
  const [threads, setThreads] = useState(8)
  const [mode, setMode] = useState('both')
  const [batchQueries, setBatchQueries] = useState(1000)

  const [showImport, setShowImport] = useState(false)
  const [customName, setCustomName] = useState('')
  const [uploadFiles, setUploadFiles] = useState([])
  const [fileInputKey, setFileInputKey] = useState(0)
  const [importing, setImporting] = useState(false)
  const [importMsg, setImportMsg] = useState('')

  const [searchQuery, setSearchQuery] = useState('')
  const [searchResults, setSearchResults] = useState([])
  const [sourceId, setSourceId] = useState('')
  const [targetId, setTargetId] = useState('')

  const [pathResult, setPathResult] = useState(null)
  const [batchResult, setBatchResult] = useState(null)
  const [chokeResult, setChokeResult] = useState(null)
  const [selectedEdges, setSelectedEdges] = useState([])
  const [remediationResult, setRemediationResult] = useState(null)
  const [telemetry, setTelemetry] = useState([])
  const [scaling, setScaling] = useState([])
  const [mpiScaling, setMpiScaling] = useState([])
  const [weakScaling, setWeakScaling] = useState([])
  const [mpiRanks, setMpiRanks] = useState(4)
  const [mpiOmpThreads, setMpiOmpThreads] = useState(1)
  const [mpiResult, setMpiResult] = useState(null)
  const [hostInfo, setHostInfo] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const navigate = (path) => {
    window.history.pushState({}, '', path)
    setRoute(path)
  }

  useEffect(() => {
    const onPop = () => {
      setRoute(window.location.pathname === '/benchmarks' ? '/benchmarks' : '/')
    }
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  const fetchDatasets = async () => {
    const res = await fetch('/api/datasets')
    if (res.ok) {
      const dsData = await res.json()
      setDatasets(dsData)
      return dsData
    }
    return []
  }

  const fetchTelemetry = async () => {
    const res = await fetch('/api/telemetry?limit=25')
    if (res.ok) setTelemetry(await res.json())
  }

  useEffect(() => {
    ;(async () => {
      try {
        const [dsData, scRes, healthRes, mpiRes, weakRes] = await Promise.all([
          fetchDatasets(),
          fetch('/api/scaling'),
          fetch('/api/health'),
          fetch('/api/scaling/mpi'),
          fetch('/api/scaling/weak'),
        ])
        if (dsData.length > 0 && !dsData.some((d) => d.name === 'large')) {
          setSelectedDs(dsData[0].name)
        }
        if (scRes.ok) setScaling(await scRes.json())
        if (healthRes.ok) setHostInfo(await healthRes.json())
        if (mpiRes.ok) setMpiScaling(await mpiRes.json())
        if (weakRes.ok) setWeakScaling(await weakRes.json())
        await fetchTelemetry()
      } catch (e) {
        setError('Backend unreachable. Start FastAPI on port 8000.')
      }
    })()
  }, [])

  const parseErrorResponse = async (res, fallback) => {
    try {
      const body = await res.json()
      if (typeof body?.detail === 'string') return body.detail
      if (Array.isArray(body?.detail)) {
        return body.detail.map((d) => d.msg || JSON.stringify(d)).join('; ')
      }
      return fallback
    } catch {
      return (await res.text().catch(() => '')) || fallback
    }
  }

  const handleUploadDataset = async (e) => {
    e.preventDefault()
    if (!customName.trim() || uploadFiles.length === 0) {
      setError('Provide a dataset name and select BloodHound .json, .zip, or .edgelist files.')
      return
    }
    setImporting(true)
    setError('')
    setImportMsg('')
    try {
      const form = new FormData()
      form.append('name', customName.trim())
      for (const file of uploadFiles) {
        form.append('files', file)
      }
      const res = await fetch('/api/datasets/upload', {
        method: 'POST',
        body: form,
      })
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}))
        throw new Error(errBody.detail || 'Upload failed')
      }
      const created = await res.json()
      await fetchDatasets()
      setSelectedDs(created.name)
      setSourceId('')
      setTargetId('')
      setSearchResults([])
      setPathResult(null)
      setBatchResult(null)
      setChokeResult(null)
      setSelectedEdges([])
      setRemediationResult(null)
      setImportMsg(
        `Imported "${created.name}" (${created.num_nodes.toLocaleString()} nodes, ${created.num_edges.toLocaleString()} edges).`
      )
      setCustomName('')
      setUploadFiles([])
      setFileInputKey((k) => k + 1)
    } catch (err) {
      setError(err.message)
    } finally {
      setImporting(false)
    }
  }

  const handleSearchNodes = async () => {
    setError('')
    try {
      const res = await fetch(
        `/api/nodes?dataset=${encodeURIComponent(selectedDs)}&q=${encodeURIComponent(searchQuery)}&limit=20`
      )
      if (!res.ok) {
        throw new Error(await parseErrorResponse(res, 'Node lookup failed'))
      }
      setSearchResults(await res.json())
    } catch (e) {
      setError(e.message)
    }
  }

  const runPathAnalysis = async () => {
    const srcTrim = sourceId.trim()
    const tgtTrim = targetId.trim()
    if (srcTrim !== '' && !/^\d+$/.test(srcTrim)) {
      setError('Source ID must be a non-negative integer (or leave blank for Auto).')
      return
    }
    if (tgtTrim !== '' && !/^\d+$/.test(tgtTrim)) {
      setError('Target ID must be a non-negative integer (or leave blank for Nearest HVT).')
      return
    }

    setLoading(true)
    setError('')
    try {
      const payload = {
        dataset: selectedDs,
        source_id: srcTrim !== '' ? Number(srcTrim) : null,
        target_id: tgtTrim !== '' ? Number(tgtTrim) : null,
        mode,
        threads: Number(threads),
      }
      const res = await fetch('/api/analyze/path', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      })
      if (!res.ok) throw new Error(await parseErrorResponse(res, 'Path analysis failed'))
      setPathResult(await res.json())
      await fetchTelemetry()
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  const runBatchAnalysis = async (forceBoth = false) => {
    setLoading(true)
    setError('')
    try {
      const res = await fetch('/api/analyze/batch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          dataset: selectedDs,
          queries: Number(batchQueries),
          threads: Number(threads),
          mode: forceBoth ? 'both' : mode,
        }),
      })
      if (!res.ok) throw new Error(await parseErrorResponse(res, 'Batch analysis failed'))
      setBatchResult(await res.json())
      await fetchTelemetry()
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  const runMpiAnalysis = async () => {
    setLoading(true)
    setError('')
    try {
      const res = await fetch('/api/analyze/mpi', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          dataset: selectedDs,
          ranks: Number(mpiRanks),
          omp_threads: Number(mpiOmpThreads),
          queries: Number(batchQueries),
          verify: true,
        }),
      })
      if (!res.ok) throw new Error(await parseErrorResponse(res, 'MPI analysis failed'))
      setMpiResult(await res.json())
      await fetchTelemetry()
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  const runChokepointAnalysis = async () => {
    setLoading(true)
    setError('')
    try {
      const res = await fetch('/api/analyze/chokepoints', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          dataset: selectedDs,
          queries: Number(batchQueries),
          top_k: 12,
          threads: Number(threads),
          mode,
        }),
      })
      if (!res.ok) throw new Error(await parseErrorResponse(res, 'Choke-point analysis failed'))
      const data = await res.json()
      setChokeResult(data)
      setSelectedEdges([])
      setRemediationResult(null)
      await fetchTelemetry()
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  const runRemediationSimulation = async () => {
    if (selectedEdges.length === 0) return
    setLoading(true)
    setError('')
    try {
      const res = await fetch('/api/analyze/remediate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          dataset: selectedDs,
          queries: chokeResult?.queries ?? Number(batchQueries),
          blocked_edge_ids: selectedEdges,
          threads: Number(threads),
          mode,
        }),
      })
      if (!res.ok) throw new Error(await parseErrorResponse(res, 'Remediation simulation failed'))
      setRemediationResult(await res.json())
      await fetchTelemetry()
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  const toggleBlockedEdge = (edgeIdx) => {
    setSelectedEdges((prev) =>
      prev.includes(edgeIdx) ? prev.filter((id) => id !== edgeIdx) : [...prev, edgeIdx]
    )
  }

  const selectTopChokepoints = (n) => {
    if (!chokeResult?.top_edges) return
    setSelectedEdges(chokeResult.top_edges.slice(0, n).map((e) => e.edge_idx))
  }

  const activeDs = datasets.find((d) => d.name === selectedDs)

  return (
    <div className="shell">
      <header className="masthead">
        <div>
          <h1>AD Attack-Path Analyzer</h1>
          <nav className="nav-tabs">
            <button
              type="button"
              className={`nav-tab ${route === '/' ? 'active' : ''}`}
              onClick={() => navigate('/')}
            >
              Attack-Path Workbench
            </button>
            <button
              type="button"
              className={`nav-tab ${route === '/benchmarks' ? 'active' : ''}`}
              onClick={() => navigate('/benchmarks')}
            >
              Evaluation
            </button>
          </nav>
        </div>
        {activeDs && (
          <div className="masthead-meta">
            <span className="pill">
              {activeDs.name}: {activeDs.num_nodes.toLocaleString()} nodes ·{' '}
              {activeDs.num_edges.toLocaleString()} edges
            </span>
            <span className="pill pill-hvt">{activeDs.num_hvts} HVTs</span>
            {activeDs.cached_bin && <span className="pill pill-ok">.csrbin cached</span>}
          </div>
        )}
      </header>

      {error && (
        <div className="notice-err" style={{ marginTop: '20px' }}>
          {error}
        </div>
      )}

      {route === '/benchmarks' ? (
        <BenchmarksPage
          datasets={datasets}
          selectedDs={selectedDs}
          setSelectedDs={(nextDs) => {
            setSelectedDs(nextDs)
            setPathResult(null)
            setBatchResult(null)
            setMpiResult(null)
          }}
          threads={threads}
          setThreads={setThreads}
          batchQueries={batchQueries}
          setBatchQueries={setBatchQueries}
          batchResult={batchResult}
          runBatchCompare={() => runBatchAnalysis(true)}
          loading={loading}
          scaling={scaling}
          mpiScaling={mpiScaling}
          weakScaling={weakScaling}
          mpiRanks={mpiRanks}
          setMpiRanks={setMpiRanks}
          mpiOmpThreads={mpiOmpThreads}
          setMpiOmpThreads={setMpiOmpThreads}
          mpiResult={mpiResult}
          runMpi={runMpiAnalysis}
          telemetry={telemetry}
          hostInfo={hostInfo}
        />
      ) : (
        <div className="workspace">
          <aside className="rail">
            <div className="rail-section">
              <div className="section-label">
                Active Directory Dataset
                <HelpTip text="Choose a built-in synthetic AD graph (small/medium/large) or import your own BloodHound JSON/ZIP/edgelist dataset." />
              </div>
              <div className="field">
                <label>Graph Source</label>
                <select
                  value={selectedDs}
                  onChange={(e) => {
                    setSelectedDs(e.target.value)
                    setSourceId('')
                    setTargetId('')
                    setSearchResults([])
                    setPathResult(null)
                    setBatchResult(null)
                  }}
                >
                  {datasets.map((d) => (
                    <option key={d.name} value={d.name}>
                      {d.name} ({d.num_nodes.toLocaleString()} nodes)
                    </option>
                  ))}
                </select>
              </div>

              <button
                type="button"
                className="btn-outline btn-sm"
                style={{ width: '100%' }}
                onClick={() => setShowImport((v) => !v)}
              >
                {showImport ? 'Close Import' : '+ Import Custom Dataset'}
              </button>

              {showImport && (
                <form className="import-box" onSubmit={handleUploadDataset}>
                  <p className="import-hint">
                    BloodHound .json files, .zip dump (HTB / SharpHound), or .edgelist / .tsv
                  </p>
                  <div className="field">
                    <label>Dataset Name</label>
                    <input
                      type="text"
                      placeholder="e.g. htb_forest"
                      value={customName}
                      onChange={(e) => setCustomName(e.target.value)}
                    />
                  </div>
                  <div className="field">
                    <input
                      key={fileInputKey}
                      type="file"
                      multiple
                      accept=".json,.zip,.tsv,.edgelist,.csv,.txt"
                      onChange={(e) => setUploadFiles(Array.from(e.target.files || []))}
                    />
                  </div>
                  <button type="submit" className="btn-sm" style={{ width: '100%' }} disabled={importing}>
                    {importing ? 'Importing...' : 'Build CSR & Load'}
                  </button>
                  {importMsg && <div className="notice-ok">{importMsg}</div>}
                </form>
              )}
            </div>

            <div className="rail-section">
              <div className="section-label">
                Analysis Controls
                <HelpTip text="Configure whether traversal runs sequentially (1 thread), in parallel with OpenMP, or both side-by-side for speedup." />
              </div>
              <div className="field">
                <label>
                  Execution Engine
                  <HelpTip text="Sequential Baseline locks execution to 1 thread. OpenMP Parallel uses multi-threading. Compare SEQ vs OMP runs both to measure speedup." />
                </label>
                <select
                  value={mode}
                  onChange={(e) => {
                    const nextMode = e.target.value
                    setMode(nextMode)
                    if (nextMode === 'seq') {
                      setThreads(1)
                    } else if (threads === 1) {
                      setThreads(8)
                    }
                  }}
                >
                  <option value="omp">OpenMP Parallel ({threads}T)</option>
                  <option value="both">Compare SEQ vs OMP</option>
                  <option value="seq">Sequential Baseline (1T)</option>
                </select>
              </div>

              <div className="field">
                <label>
                  <span>
                    Threads
                    <HelpTip text="Number of OpenMP worker threads. Locked to 1T when Sequential Baseline is selected." />
                  </span>
                  <span>{mode === 'seq' ? '1T (locked)' : `${threads}T`}</span>
                </label>
                <input
                  type="range"
                  min="1"
                  max="16"
                  value={mode === 'seq' ? 1 : threads}
                  disabled={mode === 'seq'}
                  onChange={(e) => setThreads(Number(e.target.value))}
                />
              </div>

              <div className="field">
                <label>
                  <span>
                    Batch Footholds (K)
                    <HelpTip text="Number of non-admin starting accounts sampled across the domain for Batch Audit and Choke-Point ranking." />
                  </span>
                </label>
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
                <button onClick={runPathAnalysis} disabled={loading}>
                  {loading ? 'Running...' : 'Find Shortest Attack Path'}
                </button>
                <button className="btn-outline" onClick={() => runBatchAnalysis(false)} disabled={loading}>
                  Run Batch Foothold Audit (K={batchQueries})
                </button>
                <button className="btn-outline" onClick={runChokepointAnalysis} disabled={loading}>
                  Rank Choke-Points (K={batchQueries})
                </button>
              </div>
            </div>

            <div className="rail-section">
              <div className="section-label">
                Principal Selection
                <HelpTip text="Leave Source/Target blank to auto-pick a compromised user and nearest High-Value Target, or search and click any node below." />
              </div>
              <div className="inline-pair">
                <div className="field">
                  <label>Source ID</label>
                  <input
                    type="text"
                    placeholder="Auto"
                    value={sourceId}
                    onChange={(e) => setSourceId(e.target.value)}
                  />
                </div>
                <div className="field">
                  <label>Target ID</label>
                  <input
                    type="text"
                    placeholder="Nearest HVT"
                    value={targetId}
                    onChange={(e) => setTargetId(e.target.value)}
                  />
                </div>
              </div>

              <div className="field">
                <label>Lookup Node</label>
                <div style={{ display: 'flex', gap: '6px' }}>
                  <input
                    type="text"
                    placeholder="Name or SID..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault()
                        handleSearchNodes()
                      }
                    }}
                  />
                  <button type="button" className="btn-outline btn-sm" onClick={handleSearchNodes}>
                    Find
                  </button>
                </div>
              </div>

              {searchResults.length > 0 && (
                <div className="search-list">
                  {searchResults.map((n) => (
                    <button
                      key={n.id}
                      type="button"
                      className="node-item"
                      onClick={() => (n.is_hvt ? setTargetId(String(n.id)) : setSourceId(String(n.id)))}
                      title="Click to assign Source (or Target if HVT)"
                    >
                      <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {n.name}
                      </span>
                      <span className="node-item-meta">
                        #{n.id} · {n.is_hvt ? 'HVT' : n.type}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </aside>

          <main className="canvas">
            <section className="zone">
              <div className="zone-head">
                <h2>
                  Attack-Path Traversal
                  <HelpTip text="Runs level-synchronous Breadth-First Search (BFS) to find the shortest sequence of AD permissions from a starting account to a High-Value Target." />
                </h2>
                <span className="zone-sub">
                  {pathResult
                    ? `Source #${pathResult.source_id} -> Target #${pathResult.target_id}`
                    : 'Privilege escalation chain'}
                </span>
              </div>

              <div className="paper-frame">
                <PathVisualizer steps={pathResult?.steps} />

                {pathResult && (
                  <div className="metric-strip">
                    <div className="metric-cell">
                      <div className="m-label">Result</div>
                      <div className={`m-val ${pathResult.found ? 'val-ok' : 'val-hvt'}`}>
                        {pathResult.found ? `${pathResult.hop_count} Hops` : 'No Path'}
                      </div>
                    </div>
                    <div className="metric-cell">
                      <div className="m-label">Nodes Visited</div>
                      <div className="m-val">{pathResult.nodes_visited.toLocaleString()}</div>
                    </div>
                    <div className="metric-cell">
                      <div className="m-label">Edges Inspected</div>
                      <div className="m-val">{pathResult.edges_inspected.toLocaleString()}</div>
                    </div>
                    <div className="metric-cell">
                      <div className="m-label">Kernel Time</div>
                      <div className="m-val val-accent">
                        {pathResult.omp_ms != null
                          ? `${pathResult.omp_ms} ms`
                          : `${pathResult.seq_ms} ms`}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </section>

            <section className="zone">
              <div className="zone-head">
                <h2>
                  Batch Foothold Audit
                  <HelpTip text="Evaluates K starting accounts concurrently across OpenMP threads to measure how many users can escalate to Domain Admin / HVTs and at what average hop depth." />
                </h2>
                <span className="zone-sub">
                  {batchResult
                    ? `K = ${batchResult.queries} entry points sampled`
                    : `Sample K = ${batchQueries} entry points`}
                </span>
              </div>
              <div className="paper-frame">
                {batchResult ? (
                  <div className="metric-strip" style={{ marginTop: 0, paddingTop: 0, borderTop: 'none' }}>
                    <div className="metric-cell">
                      <div className="m-label">Reachable HVTs</div>
                      <div className="m-val val-hvt">
                        {batchResult.paths_found} / {batchResult.queries}
                      </div>
                    </div>
                    <div className="metric-cell">
                      <div className="m-label">Avg Escalation Depth</div>
                      <div className="m-val">{batchResult.avg_hops} hops</div>
                    </div>
                    <div className="metric-cell">
                      <div className="m-label">Edges Inspected</div>
                      <div className="m-val">{batchResult.total_edges_inspected.toLocaleString()}</div>
                    </div>
                    <div className="metric-cell">
                      <div className="m-label">Kernel Time</div>
                      <div className="m-val val-accent">
                        {batchResult.omp_ms != null
                          ? `${batchResult.omp_ms} ms`
                          : `${batchResult.seq_ms} ms`}
                      </div>
                    </div>
                  </div>
                ) : (
                  <div
                    style={{
                      padding: '16px 8px',
                      color: '#5C615D',
                      fontFamily: "'IBM Plex Mono', monospace",
                      fontSize: '12px',
                    }}
                  >
                    Click &ldquo;Run Batch Foothold Audit&rdquo; in the workbench rail to evaluate
                    how many accounts in the active domain can escalate to High-Value Targets.
                  </div>
                )}
              </div>
            </section>

            <ChokePointPanel
              chokeResult={chokeResult}
              remediationResult={remediationResult}
              selectedEdges={selectedEdges}
              onToggleEdge={toggleBlockedEdge}
              onSelectTopN={selectTopChokepoints}
              onClearSelection={() => setSelectedEdges([])}
              onRunChokepoints={runChokepointAnalysis}
              onRunRemediation={runRemediationSimulation}
              batchQueries={batchQueries}
              loading={loading}
            />
          </main>
        </div>
      )}
    </div>
  )
}
