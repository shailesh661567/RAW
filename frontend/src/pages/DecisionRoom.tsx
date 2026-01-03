import { useState, useEffect } from 'react'
import { useParams, Link } from 'react-router-dom'
import { stateApi, insightsApi, Tripwire, RunState } from '../api/client'

interface Decision {
  decision_id: string
  title: string
  question: string
  chosen_option: string
  alternatives: string[]
  rationale: string
  linked_insight_ids: string[]
  ev_analysis?: {
    [option: string]: { probability: number; value: number; ev: number }
  }
  regret_analysis?: { [key: string]: string }
  status: string
  confidence: number
  locked: boolean
  locked_at?: string
  created_at: string
}

export default function DecisionRoom() {
  const { runId } = useParams<{ runId: string }>()
  const [decisions, setDecisions] = useState<Decision[]>([])
  const [tripwires, setTripwires] = useState<Tripwire[]>([])
  const [runState, setRunState] = useState<RunState | null>(null)
  const [selectedDecision, setSelectedDecision] = useState<Decision | null>(null)
  const [loading, setLoading] = useState(true)
  const [showTripwireModal, setShowTripwireModal] = useState(false)
  const [newTripwire, setNewTripwire] = useState({
    conditionType: 'insight_confidence_drops',
    description: '',
    threshold: {},
  })

  useEffect(() => {
    if (runId) {
      loadData()
    }
  }, [runId])

  const loadData = async () => {
    if (!runId) return
    setLoading(true)
    try {
      const [decisionsRes, tripwiresRes, stateRes] = await Promise.all([
        insightsApi.getDecisions(runId),
        stateApi.getTripwires(runId),
        stateApi.getState(runId),
      ])
      setDecisions(decisionsRes.decisions || [])
      setTripwires(tripwiresRes.tripwires || [])
      setRunState(stateRes)
    } catch (error) {
      console.error('Failed to load decision room data:', error)
    } finally {
      setLoading(false)
    }
  }

  const handleCreateTripwire = async () => {
    if (!runId || !selectedDecision) return
    try {
      await stateApi.createTripwire(
        runId,
        selectedDecision.decision_id,
        newTripwire.conditionType,
        newTripwire.description,
        newTripwire.threshold,
      )
      setShowTripwireModal(false)
      setNewTripwire({ conditionType: 'insight_confidence_drops', description: '', threshold: {} })
      loadData()
    } catch (error) {
      console.error('Failed to create tripwire:', error)
    }
  }

  const handleTriggerTripwire = async (tripwireId: string, reason: string) => {
    try {
      await stateApi.triggerTripwire(tripwireId, reason)
      loadData()
    } catch (error) {
      console.error('Failed to trigger tripwire:', error)
    }
  }

  const handleDismissTripwire = async (tripwireId: string) => {
    try {
      await stateApi.dismissTripwire(tripwireId)
      loadData()
    } catch (error) {
      console.error('Failed to dismiss tripwire:', error)
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-amber-500"></div>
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
              <Link to={`/runs/${runId}`} className="text-stone-400 hover:text-stone-300 text-sm">
                ← Back to Run
              </Link>
              <h1 className="text-2xl font-bold text-amber-400 mt-1">Decision Room</h1>
              <p className="text-stone-400 text-sm mt-1">
                Track decisions, analyze trade-offs, monitor tripwires
              </p>
            </div>
            <div className="flex items-center gap-4">
              <div className="text-right">
                <div className="text-sm text-stone-400">Active Decisions</div>
                <div className="text-2xl font-bold text-amber-400">
                  {decisions.filter(d => d.status === 'active').length}
                </div>
              </div>
              <div className="text-right">
                <div className="text-sm text-stone-400">Active Tripwires</div>
                <div className="text-2xl font-bold text-red-400">
                  {tripwires.filter(t => t.status === 'active').length}
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-6 py-8">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Decision Queue */}
          <div className="lg:col-span-1">
            <div className="bg-stone-900/50 rounded-xl border border-stone-800 p-4">
              <h2 className="text-lg font-semibold text-amber-400 mb-4">Decision Queue</h2>
              
              {/* Pending from RunState */}
              {runState?.decision_queue && runState.decision_queue.length > 0 && (
                <div className="mb-6">
                  <h3 className="text-sm font-medium text-stone-400 mb-2">Pending</h3>
                  <div className="space-y-2">
                    {runState.decision_queue.map((d, i) => (
                      <div
                        key={i}
                        className={`p-3 rounded-lg border ${
                          d.blocking
                            ? 'border-red-500/50 bg-red-950/20'
                            : 'border-stone-700 bg-stone-800/50'
                        }`}
                      >
                        <div className="flex items-start justify-between">
                          <p className="text-sm text-stone-200">{d.question}</p>
                          {d.blocking && (
                            <span className="px-2 py-0.5 text-xs bg-red-500/20 text-red-400 rounded">
                              BLOCKING
                            </span>
                          )}
                        </div>
                        <div className="mt-2 flex items-center gap-2 text-xs text-stone-500">
                          <span>Urgency: {(d.urgency * 100).toFixed(0)}%</span>
                          {d.options.length > 0 && (
                            <span>• {d.options.length} options</span>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Made Decisions */}
              <h3 className="text-sm font-medium text-stone-400 mb-2">Made Decisions</h3>
              <div className="space-y-2">
                {decisions.length === 0 ? (
                  <p className="text-stone-500 text-sm italic">No decisions made yet</p>
                ) : (
                  decisions.map(d => (
                    <button
                      key={d.decision_id}
                      onClick={() => setSelectedDecision(d)}
                      className={`w-full text-left p-3 rounded-lg border transition-all ${
                        selectedDecision?.decision_id === d.decision_id
                          ? 'border-amber-500 bg-amber-950/20'
                          : 'border-stone-700 bg-stone-800/50 hover:border-stone-600'
                      }`}
                    >
                      <div className="flex items-start justify-between">
                        <p className="text-sm font-medium text-stone-200">{d.title}</p>
                        <span className={`px-2 py-0.5 text-xs rounded ${
                          d.locked
                            ? 'bg-green-500/20 text-green-400'
                            : 'bg-yellow-500/20 text-yellow-400'
                        }`}>
                          {d.locked ? 'LOCKED' : d.status.toUpperCase()}
                        </span>
                      </div>
                      <p className="text-xs text-stone-500 mt-1 truncate">{d.chosen_option}</p>
                    </button>
                  ))
                )}
              </div>
            </div>
          </div>

          {/* Decision Detail */}
          <div className="lg:col-span-2">
            {selectedDecision ? (
              <div className="space-y-6">
                {/* Decision Header */}
                <div className="bg-stone-900/50 rounded-xl border border-stone-800 p-6">
                  <div className="flex items-start justify-between mb-4">
                    <div>
                      <h2 className="text-xl font-bold text-stone-100">{selectedDecision.title}</h2>
                      <p className="text-stone-400 mt-1">{selectedDecision.question}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className={`px-3 py-1 rounded-full text-sm ${
                        selectedDecision.locked
                          ? 'bg-green-500/20 text-green-400'
                          : 'bg-yellow-500/20 text-yellow-400'
                      }`}>
                        {selectedDecision.locked ? 'Locked' : selectedDecision.status}
                      </span>
                      <span className="px-3 py-1 bg-stone-800 rounded-full text-sm text-stone-300">
                        {(selectedDecision.confidence * 100).toFixed(0)}% confidence
                      </span>
                    </div>
                  </div>

                  {/* Chosen Option */}
                  <div className="p-4 bg-amber-950/30 border border-amber-500/30 rounded-lg mb-4">
                    <h3 className="text-sm font-medium text-amber-400 mb-1">Chosen Option</h3>
                    <p className="text-stone-100">{selectedDecision.chosen_option}</p>
                  </div>

                  {/* Rationale */}
                  <div>
                    <h3 className="text-sm font-medium text-stone-400 mb-2">Rationale</h3>
                    <p className="text-stone-300 text-sm leading-relaxed">{selectedDecision.rationale}</p>
                  </div>
                </div>

                {/* EV Analysis */}
                {selectedDecision.ev_analysis && Object.keys(selectedDecision.ev_analysis).length > 0 && (
                  <div className="bg-stone-900/50 rounded-xl border border-stone-800 p-6">
                    <h3 className="text-lg font-semibold text-amber-400 mb-4">Expected Value Analysis</h3>
                    <div className="overflow-x-auto">
                      <table className="w-full text-sm">
                        <thead>
                          <tr className="border-b border-stone-700">
                            <th className="text-left py-2 text-stone-400">Option</th>
                            <th className="text-right py-2 text-stone-400">Probability</th>
                            <th className="text-right py-2 text-stone-400">Value</th>
                            <th className="text-right py-2 text-stone-400 font-bold">EV</th>
                          </tr>
                        </thead>
                        <tbody>
                          {Object.entries(selectedDecision.ev_analysis).map(([option, data]) => (
                            <tr key={option} className="border-b border-stone-800">
                              <td className="py-2 text-stone-200">{option}</td>
                              <td className="py-2 text-right text-stone-300">
                                {(data.probability * 100).toFixed(0)}%
                              </td>
                              <td className="py-2 text-right text-stone-300">
                                ${data.value.toLocaleString()}
                              </td>
                              <td className="py-2 text-right font-bold text-amber-400">
                                ${data.ev.toLocaleString()}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {/* Alternatives */}
                {selectedDecision.alternatives.length > 0 && (
                  <div className="bg-stone-900/50 rounded-xl border border-stone-800 p-6">
                    <h3 className="text-lg font-semibold text-stone-300 mb-4">Alternatives Considered</h3>
                    <div className="space-y-2">
                      {selectedDecision.alternatives.map((alt, i) => (
                        <div key={i} className="p-3 bg-stone-800/50 rounded-lg border border-stone-700">
                          <p className="text-stone-300 text-sm">{alt}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Tripwires for this Decision */}
                <div className="bg-stone-900/50 rounded-xl border border-stone-800 p-6">
                  <div className="flex items-center justify-between mb-4">
                    <h3 className="text-lg font-semibold text-red-400">Tripwires</h3>
                    <button
                      onClick={() => setShowTripwireModal(true)}
                      className="px-3 py-1.5 bg-red-500/20 text-red-400 rounded-lg text-sm hover:bg-red-500/30 transition-colors"
                    >
                      + Add Tripwire
                    </button>
                  </div>
                  
                  <p className="text-stone-400 text-sm mb-4">
                    What would change this decision? Define conditions to monitor.
                  </p>

                  {tripwires.filter(t => t.decision_id === selectedDecision.decision_id).length === 0 ? (
                    <p className="text-stone-500 text-sm italic">No tripwires set</p>
                  ) : (
                    <div className="space-y-3">
                      {tripwires
                        .filter(t => t.decision_id === selectedDecision.decision_id)
                        .map(tw => (
                          <div
                            key={tw.tripwire_id}
                            className={`p-4 rounded-lg border ${
                              tw.status === 'triggered'
                                ? 'border-red-500 bg-red-950/30'
                                : tw.status === 'active'
                                ? 'border-yellow-500/50 bg-yellow-950/20'
                                : 'border-stone-700 bg-stone-800/30'
                            }`}
                          >
                            <div className="flex items-start justify-between">
                              <div>
                                <span className={`text-xs px-2 py-0.5 rounded ${
                                  tw.status === 'triggered'
                                    ? 'bg-red-500/30 text-red-400'
                                    : tw.status === 'active'
                                    ? 'bg-yellow-500/30 text-yellow-400'
                                    : 'bg-stone-600 text-stone-400'
                                }`}>
                                  {tw.condition_type.replace(/_/g, ' ')}
                                </span>
                                <p className="text-stone-200 mt-2">{tw.condition_description}</p>
                              </div>
                              <div className="flex gap-2">
                                {tw.status === 'active' && (
                                  <>
                                    <button
                                      onClick={() => handleTriggerTripwire(tw.tripwire_id, 'Manual trigger')}
                                      className="px-2 py-1 text-xs bg-red-500/20 text-red-400 rounded hover:bg-red-500/30"
                                    >
                                      Trigger
                                    </button>
                                    <button
                                      onClick={() => handleDismissTripwire(tw.tripwire_id)}
                                      className="px-2 py-1 text-xs bg-stone-600 text-stone-300 rounded hover:bg-stone-500"
                                    >
                                      Dismiss
                                    </button>
                                  </>
                                )}
                              </div>
                            </div>
                            {tw.triggered_at && (
                              <p className="text-red-400 text-xs mt-2">
                                Triggered: {new Date(tw.triggered_at).toLocaleString()}
                                {tw.triggered_reason && ` - ${tw.triggered_reason}`}
                              </p>
                            )}
                          </div>
                        ))}
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <div className="bg-stone-900/50 rounded-xl border border-stone-800 p-12 text-center">
                <p className="text-stone-400">Select a decision to view details</p>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Tripwire Modal */}
      {showTripwireModal && selectedDecision && (
        <div className="fixed inset-0 bg-black/70 flex items-center justify-center z-50">
          <div className="bg-stone-900 rounded-xl border border-stone-700 p-6 max-w-md w-full mx-4">
            <h3 className="text-lg font-semibold text-amber-400 mb-4">Add Tripwire</h3>
            <p className="text-stone-400 text-sm mb-4">
              Define a condition that should trigger re-evaluation of this decision.
            </p>

            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-stone-300 mb-1">
                  Condition Type
                </label>
                <select
                  value={newTripwire.conditionType}
                  onChange={e => setNewTripwire({ ...newTripwire, conditionType: e.target.value })}
                  className="w-full bg-stone-800 border border-stone-700 rounded-lg px-3 py-2 text-stone-100"
                >
                  <option value="insight_confidence_drops">Insight confidence drops</option>
                  <option value="assumption_invalidated">Assumption invalidated</option>
                  <option value="new_evidence">New contradicting evidence</option>
                  <option value="constraint_violated">Constraint violated</option>
                  <option value="deadline_passed">Deadline passed</option>
                  <option value="metric_threshold">Metric threshold crossed</option>
                </select>
              </div>

              <div>
                <label className="block text-sm font-medium text-stone-300 mb-1">
                  Description
                </label>
                <textarea
                  value={newTripwire.description}
                  onChange={e => setNewTripwire({ ...newTripwire, description: e.target.value })}
                  placeholder="e.g., If market size estimate drops below $10M..."
                  className="w-full bg-stone-800 border border-stone-700 rounded-lg px-3 py-2 text-stone-100 h-24 resize-none"
                />
              </div>

              <div className="flex gap-3">
                <button
                  onClick={() => setShowTripwireModal(false)}
                  className="flex-1 px-4 py-2 bg-stone-700 text-stone-300 rounded-lg hover:bg-stone-600"
                >
                  Cancel
                </button>
                <button
                  onClick={handleCreateTripwire}
                  disabled={!newTripwire.description}
                  className="flex-1 px-4 py-2 bg-red-500/20 text-red-400 rounded-lg hover:bg-red-500/30 disabled:opacity-50"
                >
                  Create Tripwire
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}



