import { useState, useEffect } from 'react'
import { useParams, Link } from 'react-router-dom'
import { stateApi, modesApi, RunState, ModeRanking, Mode } from '../api/client'
import ReactMarkdown from 'react-markdown'

export default function StateDashboard() {
  const { runId } = useParams<{ runId: string }>()
  const [state, setState] = useState<RunState | null>(null)
  const [modeRankings, setModeRankings] = useState<ModeRanking[]>([])
  const [modes, setModes] = useState<Mode[]>([])
  const [selectedMode, setSelectedMode] = useState<string>('')
  const [contextTightness, setContextTightness] = useState<'short' | 'normal' | 'exhaustive'>('normal')
  const [contextPack, setContextPack] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [showContextPack, setShowContextPack] = useState(false)

  useEffect(() => {
    if (runId) {
      loadData()
    }
  }, [runId])

  const loadData = async () => {
    if (!runId) return
    setLoading(true)
    try {
      const [stateRes, rankingsRes, modesRes] = await Promise.all([
        stateApi.getState(runId),
        stateApi.getModeRankings(runId),
        modesApi.list(),
      ])
      setState(stateRes)
      setModeRankings(rankingsRes.rankings || [])
      setModes(modesRes.modes || [])
      if (rankingsRes.recommended_mode) {
        setSelectedMode(rankingsRes.recommended_mode)
      }
    } catch (error) {
      console.error('Failed to load state:', error)
    } finally {
      setLoading(false)
    }
  }

  const handleGenerateContextPack = async () => {
    if (!runId || !selectedMode) return
    try {
      const pack = await stateApi.generateContextPack(runId, selectedMode, contextTightness)
      setContextPack(pack)
      setShowContextPack(true)
    } catch (error) {
      console.error('Failed to generate context pack:', error)
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-amber-500"></div>
      </div>
    )
  }

  if (!state) {
    return (
      <div className="text-center py-12">
        <p className="text-stone-400">Failed to load run state</p>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-stone-950 text-stone-100">
      {/* Header */}
      <div className="border-b border-stone-800 bg-stone-900/50 backdrop-blur-sm sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-6 py-4">
          <div className="flex items-center justify-between">
            <div>
              <Link to={`/run/${runId}`} className="text-stone-400 hover:text-stone-300 text-sm">
                ← Back to Run
              </Link>
              <h1 className="text-2xl font-bold text-amber-400 mt-1">Insight OS State</h1>
              <p className="text-stone-400 text-sm mt-1">
                Live view of run understanding, VOI rankings, and context control
              </p>
            </div>
            
            {/* Clarity Gauge */}
            <div className="text-center">
              <div className="text-sm text-stone-400 mb-1">Problem Clarity</div>
              <div className="relative w-32 h-4 bg-stone-800 rounded-full overflow-hidden">
                <div
                  className="absolute inset-y-0 left-0 bg-gradient-to-r from-red-500 via-yellow-500 to-green-500 rounded-full transition-all"
                  style={{ width: `${state.problem.clarity_score * 100}%` }}
                />
              </div>
              <div className="text-lg font-bold text-amber-400 mt-1">
                {(state.problem.clarity_score * 100).toFixed(0)}%
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-6 py-8">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left Column - State Overview */}
          <div className="lg:col-span-2 space-y-6">
            {/* Problem Statement */}
            <div className="bg-stone-900/50 rounded-xl border border-stone-800 p-6">
              <h2 className="text-lg font-semibold text-amber-400 mb-3">Problem Statement</h2>
              <div className="text-stone-300 leading-relaxed prose prose-sm prose-invert max-w-none">
                <ReactMarkdown>{state.problem.statement}</ReactMarkdown>
              </div>
            </div>

            {/* Open Questions */}
            <div className="bg-stone-900/50 rounded-xl border border-stone-800 p-6">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-lg font-semibold text-amber-400">
                  Open Questions ({state.open_questions_count})
                </h2>
                <span className="text-xs text-stone-500">Ranked by VOI</span>
              </div>
              
              {state.open_questions.length === 0 ? (
                <p className="text-stone-500 italic">No open questions</p>
              ) : (
                <div className="space-y-3">
                  {state.open_questions.slice(0, 5).map((q, i) => (
                    <div
                      key={i}
                      className="p-4 bg-stone-800/50 rounded-lg border border-stone-700"
                    >
                      <div className="flex items-start gap-3">
                        <div className="flex-shrink-0 w-8 h-8 flex items-center justify-center bg-amber-500/20 text-amber-400 rounded-full text-sm font-bold">
                          {i + 1}
                        </div>
                        <div className="flex-1">
                          <p className="text-stone-200">{q.question}</p>
                          <div className="mt-2 flex items-center gap-3 text-xs">
                            <span className="px-2 py-0.5 bg-stone-700 rounded text-stone-400">
                              {q.kind}
                            </span>
                            <span className="text-amber-400">
                              VOI: {(q.voi_score * 100).toFixed(0)}%
                            </span>
                            {q.blocking_decisions.length > 0 && (
                              <span className="text-red-400">
                                Blocks {q.blocking_decisions.length} decision(s)
                              </span>
                            )}
                          </div>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Binding Constraints */}
            <div className="bg-stone-900/50 rounded-xl border border-stone-800 p-6">
              <h2 className="text-lg font-semibold text-green-400 mb-4">
                Binding Constraints ({state.binding_constraints_count})
              </h2>
              
              {state.binding_constraints.length === 0 ? (
                <p className="text-stone-500 italic">No constraints locked yet</p>
              ) : (
                <div className="space-y-2">
                  {state.binding_constraints.map((c, i) => (
                    <div
                      key={i}
                      className="p-3 bg-green-950/30 border border-green-500/30 rounded-lg flex items-start gap-3"
                    >
                      <span className="text-green-500 mt-1">✓</span>
                      <div className="text-stone-200 text-sm flex-1 prose prose-sm prose-invert max-w-none">
                        <ReactMarkdown>{c.statement}</ReactMarkdown>
                      </div>
                      <span className="text-xs text-stone-500">
                        {(c.confidence * 100).toFixed(0)}%
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Key Findings */}
            <div className="bg-stone-900/50 rounded-xl border border-stone-800 p-6">
              <h2 className="text-lg font-semibold text-blue-400 mb-4">
                Key Findings ({state.key_findings_count})
              </h2>
              
              {state.key_findings.length === 0 ? (
                <p className="text-stone-500 italic">No key findings yet</p>
              ) : (
                <div className="space-y-2">
                  {state.key_findings.slice(0, 8).map((f, i) => (
                    <div
                      key={i}
                      className="p-3 bg-stone-800/50 border border-stone-700 rounded-lg"
                    >
                      <p className="text-stone-300 text-sm">{f.finding}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Unknown Unknowns */}
            {state.unknown_unknowns.length > 0 && (
              <div className="bg-stone-900/50 rounded-xl border border-red-500/30 p-6">
                <h2 className="text-lg font-semibold text-red-400 mb-4">
                  Unknown Unknowns ({state.unaddressed_unknowns_count} unaddressed)
                </h2>
                <div className="space-y-2">
                  {state.unknown_unknowns.map((u, i) => (
                    <div
                      key={i}
                      className={`p-3 rounded-lg border ${
                        u.addressed
                          ? 'bg-stone-800/30 border-stone-700 opacity-60'
                          : 'bg-red-950/30 border-red-500/30'
                      }`}
                    >
                      <p className="text-stone-300 text-sm">{u.description}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Right Column - VOI & Context */}
          <div className="space-y-6">
            {/* Termination Status */}
            <div className={`rounded-xl border p-4 ${
              state.termination_ready
                ? 'bg-green-950/30 border-green-500'
                : 'bg-stone-900/50 border-stone-800'
            }`}>
              <h3 className="text-sm font-medium text-stone-400 mb-2">Termination Status</h3>
              {state.termination_ready ? (
                <>
                  <p className="text-green-400 font-medium">Ready to Terminate</p>
                  <p className="text-stone-400 text-sm mt-1">{state.termination_reason}</p>
                </>
              ) : (
                <p className="text-yellow-400">In Progress</p>
              )}
            </div>

            {/* VOI Mode Rankings */}
            <div className="bg-stone-900/50 rounded-xl border border-stone-800 p-4">
              <h3 className="text-lg font-semibold text-amber-400 mb-4">Mode Rankings</h3>
              <p className="text-xs text-stone-500 mb-3">VOI-based selection</p>
              
              <div className="space-y-2">
                {modeRankings.slice(0, 6).map((r, i) => (
                  <button
                    key={r.mode_name}
                    onClick={() => setSelectedMode(r.mode_name)}
                    className={`w-full text-left p-3 rounded-lg border transition-all ${
                      selectedMode === r.mode_name
                        ? 'border-amber-500 bg-amber-950/30'
                        : 'border-stone-700 bg-stone-800/30 hover:border-stone-600'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className={`w-6 h-6 flex items-center justify-center rounded-full text-xs font-bold ${
                          i === 0 ? 'bg-amber-500 text-stone-900' : 'bg-stone-700 text-stone-400'
                        }`}>
                          {r.rank}
                        </span>
                        <span className="text-sm text-stone-200 truncate">{r.mode_name.replace(' Mode', '')}</span>
                      </div>
                      <span className="text-xs text-amber-400 font-mono">
                        {r.final_score.toFixed(2)}
                      </span>
                    </div>
                    <div className="mt-2 flex items-center gap-2 text-xs text-stone-500">
                      <span className="text-green-400">VOI: {r.voi.toFixed(2)}</span>
                      <span>•</span>
                      <span className="text-yellow-400">Cost: {r.cost.toFixed(2)}</span>
                      <span>•</span>
                      <span className="text-red-400">Risk: {r.risk.toFixed(2)}</span>
                    </div>
                  </button>
                ))}
              </div>
            </div>

            {/* Context Pack Builder */}
            <div className="bg-stone-900/50 rounded-xl border border-stone-800 p-4">
              <h3 className="text-lg font-semibold text-purple-400 mb-4">Context Pack Builder</h3>
              <p className="text-xs text-stone-500 mb-4">Generate focused context for mode execution</p>
              
              {/* Mode Selector */}
              <div className="mb-4">
                <label className="block text-sm text-stone-400 mb-1">Target Mode</label>
                <select
                  value={selectedMode}
                  onChange={e => setSelectedMode(e.target.value)}
                  className="w-full bg-stone-800 border border-stone-700 rounded-lg px-3 py-2 text-stone-100 text-sm"
                >
                  <option value="">Select mode...</option>
                  {modes.map(m => (
                    <option key={m.name} value={m.name}>{m.name}</option>
                  ))}
                </select>
              </div>

              {/* Tightness Slider */}
              <div className="mb-4">
                <label className="block text-sm text-stone-400 mb-2">Context Tightness</label>
                <div className="flex items-center gap-2">
                  {(['short', 'normal', 'exhaustive'] as const).map(t => (
                    <button
                      key={t}
                      onClick={() => setContextTightness(t)}
                      className={`flex-1 py-2 rounded-lg text-sm transition-all ${
                        contextTightness === t
                          ? 'bg-purple-500/30 text-purple-400 border border-purple-500'
                          : 'bg-stone-800 text-stone-400 border border-stone-700 hover:border-stone-600'
                      }`}
                    >
                      {t}
                    </button>
                  ))}
                </div>
                <p className="text-xs text-stone-500 mt-1">
                  {contextTightness === 'short' && '~500 tokens - absolute minimum'}
                  {contextTightness === 'normal' && '~1000 tokens - balanced'}
                  {contextTightness === 'exhaustive' && '~3000 tokens - full context'}
                </p>
              </div>

              <button
                onClick={handleGenerateContextPack}
                disabled={!selectedMode}
                className="w-full py-2 bg-purple-500/20 text-purple-400 rounded-lg hover:bg-purple-500/30 disabled:opacity-50 transition-colors"
              >
                Generate Context Pack
              </button>
            </div>

            {/* Quick Links */}
            <div className="space-y-2">
              <Link
                to={`/decisions/${runId}`}
                className="block p-4 bg-stone-900/50 border border-stone-800 rounded-xl hover:border-amber-500/50 transition-colors"
              >
                <div className="flex items-center gap-3">
                  <span className="text-2xl">⚖️</span>
                  <div>
                    <h4 className="text-stone-200 font-medium">Decision Room</h4>
                    <p className="text-xs text-stone-500">
                      {state.decision_queue_count} pending decisions
                    </p>
                  </div>
                </div>
              </Link>
              
              <Link
                to={`/map/${runId}`}
                className="block p-4 bg-stone-900/50 border border-stone-800 rounded-xl hover:border-amber-500/50 transition-colors"
              >
                <div className="flex items-center gap-3">
                  <span className="text-2xl">🗺️</span>
                  <div>
                    <h4 className="text-stone-200 font-medium">Map View</h4>
                    <p className="text-xs text-stone-500">Pipeline DAG visualization</p>
                  </div>
                </div>
              </Link>
              
              <Link
                to={`/ledger/${runId}`}
                className="block p-4 bg-stone-900/50 border border-stone-800 rounded-xl hover:border-amber-500/50 transition-colors"
              >
                <div className="flex items-center gap-3">
                  <span className="text-2xl">📒</span>
                  <div>
                    <h4 className="text-stone-200 font-medium">Insight Ledger</h4>
                    <p className="text-xs text-stone-500">Atomic insights table</p>
                  </div>
                </div>
              </Link>
            </div>
          </div>
        </div>
      </div>

      {/* Context Pack Modal */}
      {showContextPack && contextPack && (
        <div className="fixed inset-0 bg-black/80 flex items-center justify-center z-50 p-4">
          <div className="bg-stone-900 rounded-xl border border-stone-700 max-w-4xl w-full max-h-[90vh] overflow-hidden flex flex-col">
            <div className="p-4 border-b border-stone-700 flex items-center justify-between">
              <div>
                <h3 className="text-lg font-semibold text-purple-400">Context Pack</h3>
                <p className="text-sm text-stone-400">
                  {contextPack.mode_name} • {contextPack.tightness} • ~{contextPack.estimated_tokens} tokens
                </p>
              </div>
              <button
                onClick={() => setShowContextPack(false)}
                className="text-stone-400 hover:text-stone-200"
              >
                ✕
              </button>
            </div>
            
            <div className="flex-1 overflow-auto p-4">
              {/* Brief Summary */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
                <div className="bg-stone-800/50 rounded-lg p-3">
                  <div className="text-xs text-stone-500">Constraints</div>
                  <div className="text-xl font-bold text-green-400">
                    {contextPack.brief.binding_constraints.length}
                  </div>
                </div>
                <div className="bg-stone-800/50 rounded-lg p-3">
                  <div className="text-xs text-stone-500">Findings</div>
                  <div className="text-xl font-bold text-blue-400">
                    {contextPack.brief.relevant_findings.length}
                  </div>
                </div>
                <div className="bg-stone-800/50 rounded-lg p-3">
                  <div className="text-xs text-stone-500">Questions</div>
                  <div className="text-xl font-bold text-amber-400">
                    {contextPack.brief.open_questions.length}
                  </div>
                </div>
                <div className="bg-stone-800/50 rounded-lg p-3">
                  <div className="text-xs text-stone-500">Forbidden</div>
                  <div className="text-xl font-bold text-red-400">
                    {contextPack.brief.forbidden_moves.length}
                  </div>
                </div>
              </div>

              {/* Formatted Prompt */}
              <div className="bg-stone-950 rounded-lg p-4 font-mono text-sm">
                <pre className="text-stone-300 whitespace-pre-wrap">
                  {contextPack.formatted_prompt}
                </pre>
              </div>
            </div>

            <div className="p-4 border-t border-stone-700 flex justify-end gap-3">
              <button
                onClick={() => {
                  navigator.clipboard.writeText(contextPack.formatted_prompt)
                }}
                className="px-4 py-2 bg-stone-700 text-stone-300 rounded-lg hover:bg-stone-600"
              >
                Copy to Clipboard
              </button>
              <button
                onClick={() => setShowContextPack(false)}
                className="px-4 py-2 bg-purple-500/20 text-purple-400 rounded-lg hover:bg-purple-500/30"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}



