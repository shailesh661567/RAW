import { useState, useEffect, useRef } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { 
  Loader2, 
  CheckCircle2, 
  XCircle, 
  AlertTriangle,
  Sparkles,
  Brain,
  ChevronDown,
  ChevronUp,
} from 'lucide-react'
import clsx from 'clsx'

interface StreamEvent {
  type: string
  mode?: string
  step?: number
  step_id?: string
  status?: string
  error?: string
  output_summary?: {
    key_findings?: string[]
    constraints?: string[]
    insights_count?: number
  }
  voi?: any
  run_id?: string
  steps_executed?: number
  final_stage?: number
  reason?: string
  message?: string
}

interface PipelineStreamProps {
  runId: string
  maxSteps?: number
  onComplete?: (result: any) => void
  onError?: (error: string) => void
}

const MODE_COLORS: Record<string, string> = {
  'Critical MET Mode': 'bg-blue-500',
  'Strategic Operator Mode': 'bg-purple-500',
  'Frontier Research Mode': 'bg-cyan-500',
  'Founder Hard-Truth Mode': 'bg-red-500',
  'Brutally Honest Performance Mode': 'bg-orange-500',
  'Anti-Self-Sabotage Mode': 'bg-pink-500',
  'Systems Architect Mode': 'bg-indigo-500',
  'High-Rigor Writing Mode': 'bg-emerald-500',
  'High-Rigor Technical Mode': 'bg-teal-500',
  'Decision Clarity Mode': 'bg-amber-500',
  'Behavioral Economist Mode': 'bg-lime-500',
  'Product Strategy Mode': 'bg-violet-500',
}

export default function PipelineStream({
  runId,
  maxSteps = 10,
  onComplete,
  onError,
}: PipelineStreamProps) {
  const [events, setEvents] = useState<StreamEvent[]>([])
  const [status, setStatus] = useState<'idle' | 'running' | 'complete' | 'error'>('idle')
  const [expandedSteps, setExpandedSteps] = useState<Set<number>>(new Set())
  const eventSourceRef = useRef<EventSource | null>(null)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!runId) return

    setStatus('running')
    setEvents([])

    // Connect to SSE stream
    const eventSource = new EventSource(
      `/api/v1/runs/${runId}/stream?max_steps=${maxSteps}`
    )
    eventSourceRef.current = eventSource

    eventSource.onmessage = (event) => {
      try {
        const data: StreamEvent = JSON.parse(event.data)
        setEvents((prev) => [...prev, data])

        // Handle specific event types
        if (data.type === 'pipeline_complete') {
          setStatus('complete')
          eventSource.close()
          onComplete?.(data)
        } else if (data.type === 'error') {
          setStatus('error')
          eventSource.close()
          onError?.(data.message || 'Unknown error')
        }

        // Auto-scroll to bottom
        if (containerRef.current) {
          containerRef.current.scrollTop = containerRef.current.scrollHeight
        }
      } catch (e) {
        console.error('Failed to parse SSE event:', e)
      }
    }

    eventSource.onerror = () => {
      setStatus('error')
      eventSource.close()
      onError?.('Connection lost')
    }

    return () => {
      eventSource.close()
    }
  }, [runId, maxSteps, onComplete, onError])

  const toggleStep = (step: number) => {
    setExpandedSteps((prev) => {
      const next = new Set(prev)
      if (next.has(step)) {
        next.delete(step)
      } else {
        next.add(step)
      }
      return next
    })
  }

  // Group events by step
  const stepEvents = events.reduce<Record<number, StreamEvent[]>>((acc, event) => {
    const step = event.step || 0
    if (!acc[step]) acc[step] = []
    acc[step].push(event)
    return acc
  }, {})

  const currentStep = Math.max(...Object.keys(stepEvents).map(Number), 0)
  const completedSteps = events.filter((e) => e.type === 'mode_complete').length

  return (
    <div className="w-full">
      {/* Progress Header */}
      <div className="flex items-center justify-between mb-4 p-4 rounded-xl bg-cognitive-800/50 border border-cognitive-700">
        <div className="flex items-center gap-3">
          {status === 'running' && (
            <div className="w-8 h-8 rounded-lg bg-accent-500/20 flex items-center justify-center">
              <Loader2 className="w-4 h-4 text-accent-400 animate-spin" />
            </div>
          )}
          {status === 'complete' && (
            <div className="w-8 h-8 rounded-lg bg-green-500/20 flex items-center justify-center">
              <CheckCircle2 className="w-4 h-4 text-green-400" />
            </div>
          )}
          {status === 'error' && (
            <div className="w-8 h-8 rounded-lg bg-red-500/20 flex items-center justify-center">
              <XCircle className="w-4 h-4 text-red-400" />
            </div>
          )}
          
          <div>
            <div className="text-white font-medium">
              {status === 'running' && 'Pipeline Running...'}
              {status === 'complete' && 'Pipeline Complete'}
              {status === 'error' && 'Pipeline Error'}
              {status === 'idle' && 'Ready to Start'}
            </div>
            <div className="text-sm text-cognitive-400">
              {completedSteps} of {maxSteps} steps completed
            </div>
          </div>
        </div>

        {/* Progress bar */}
        <div className="w-32 h-2 bg-cognitive-700 rounded-full overflow-hidden">
          <motion.div
            className={clsx(
              'h-full rounded-full',
              status === 'complete' ? 'bg-green-500' :
              status === 'error' ? 'bg-red-500' : 'bg-accent-500'
            )}
            initial={{ width: 0 }}
            animate={{ width: `${(completedSteps / maxSteps) * 100}%` }}
            transition={{ duration: 0.3 }}
          />
        </div>
      </div>

      {/* Event Stream */}
      <div
        ref={containerRef}
        className="space-y-3 max-h-[500px] overflow-y-auto pr-2"
      >
        <AnimatePresence>
          {Object.entries(stepEvents).map(([stepNum, stepEventList]) => {
            const step = parseInt(stepNum)
            const modeStarted = stepEventList.find((e) => e.type === 'mode_started')
            const modeComplete = stepEventList.find((e) => e.type === 'mode_complete')
            const modeError = stepEventList.find((e) => e.type === 'mode_error')
            const isExpanded = expandedSteps.has(step)

            if (!modeStarted) return null

            const modeName = modeStarted.mode || 'Unknown'
            const modeColor = MODE_COLORS[modeName] || 'bg-cognitive-500'

            return (
              <motion.div
                key={step}
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                className={clsx(
                  'rounded-xl border overflow-hidden',
                  modeComplete ? 'border-green-500/30 bg-green-500/5' :
                  modeError ? 'border-red-500/30 bg-red-500/5' :
                  'border-cognitive-700 bg-cognitive-800/50'
                )}
              >
                {/* Header */}
                <button
                  onClick={() => toggleStep(step)}
                  className="w-full flex items-center justify-between p-4 hover:bg-cognitive-800/50 transition-colors"
                >
                  <div className="flex items-center gap-3">
                    <div className={clsx('w-2 h-2 rounded-full', modeColor)} />
                    <div className="flex items-center gap-2">
                      <Brain className="w-4 h-4 text-cognitive-400" />
                      <span className="font-medium text-white">{modeName}</span>
                    </div>
                    <span className="text-sm text-cognitive-500">Step {step}</span>
                  </div>

                  <div className="flex items-center gap-3">
                    {modeComplete && (
                      <span className="text-xs text-green-400 flex items-center gap-1">
                        <CheckCircle2 className="w-3 h-3" />
                        Complete
                      </span>
                    )}
                    {modeError && (
                      <span className="text-xs text-red-400 flex items-center gap-1">
                        <AlertTriangle className="w-3 h-3" />
                        Error
                      </span>
                    )}
                    {!modeComplete && !modeError && (
                      <Loader2 className="w-4 h-4 text-accent-400 animate-spin" />
                    )}
                    {isExpanded ? (
                      <ChevronUp className="w-4 h-4 text-cognitive-400" />
                    ) : (
                      <ChevronDown className="w-4 h-4 text-cognitive-400" />
                    )}
                  </div>
                </button>

                {/* Expanded content */}
                <AnimatePresence>
                  {isExpanded && (
                    <motion.div
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: 'auto', opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                      className="border-t border-cognitive-700"
                    >
                      <div className="p-4 space-y-3">
                        {/* VOI Details */}
                        {modeStarted.voi && (
                          <div className="text-sm">
                            <span className="text-cognitive-500">VOI Score: </span>
                            <span className="text-accent-400">
                              {typeof modeStarted.voi === 'object' 
                                ? modeStarted.voi.final_score?.toFixed(2) 
                                : modeStarted.voi}
                            </span>
                          </div>
                        )}

                        {/* Output Summary */}
                        {modeComplete?.output_summary && (
                          <div className="space-y-2">
                            {modeComplete.output_summary.key_findings?.length > 0 && (
                              <div>
                                <div className="text-xs text-cognitive-500 mb-1">Key Findings:</div>
                                {modeComplete.output_summary.key_findings.map((f, i) => (
                                  <div key={i} className="text-sm text-cognitive-300 flex items-start gap-2">
                                    <Sparkles className="w-3 h-3 text-accent-400 mt-1 flex-shrink-0" />
                                    {f}
                                  </div>
                                ))}
                              </div>
                            )}
                            
                            {modeComplete.output_summary.insights_count > 0 && (
                              <div className="text-sm text-cognitive-400">
                                {modeComplete.output_summary.insights_count} insights extracted
                              </div>
                            )}
                          </div>
                        )}

                        {/* Error */}
                        {modeError && (
                          <div className="text-sm text-red-400">
                            {modeError.error}
                          </div>
                        )}
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </motion.div>
            )
          })}
        </AnimatePresence>

        {/* Completion message */}
        {status === 'complete' && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="p-4 rounded-xl bg-green-500/10 border border-green-500/30 text-center"
          >
            <CheckCircle2 className="w-8 h-8 text-green-400 mx-auto mb-2" />
            <div className="text-white font-medium">Analysis Complete</div>
            <div className="text-sm text-cognitive-400">
              {completedSteps} modes executed successfully
            </div>
          </motion.div>
        )}

        {/* Error message */}
        {status === 'error' && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-center"
          >
            <XCircle className="w-8 h-8 text-red-400 mx-auto mb-2" />
            <div className="text-white font-medium">Pipeline Error</div>
            <div className="text-sm text-red-400">
              {events.find((e) => e.type === 'error')?.message || 'An error occurred'}
            </div>
          </motion.div>
        )}
      </div>
    </div>
  )
}



