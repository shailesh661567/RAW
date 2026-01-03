import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { runsApi, insightsApi } from '../api/client'
import { 
  Play, CheckCircle, Clock, ChevronDown, ChevronUp,
  Layers, Lightbulb, Lock, FileText, Brain, Zap,
  GitBranch, Search, BarChart3
} from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import { motion, AnimatePresence } from 'framer-motion'
import clsx from 'clsx'

const STAGE_NAMES = {
  1: 'Understand',
  2: 'Strategize',
  3: 'Remove Obstacles',
  4: 'Build Systems',
  5: 'Communicate',
}

const MODE_COLORS: Record<string, string> = {
  'Critical MET Mode': 'bg-mode-met',
  'Strategic Operator Mode': 'bg-mode-strategic',
  'Frontier Research Mode': 'bg-mode-research',
  'Founder Hard-Truth Mode': 'bg-mode-truth',
  'Brutally Honest Performance Mode': 'bg-mode-performance',
  'Anti-Self-Sabotage Mode': 'bg-mode-sabotage',
  'Systems Architect Mode': 'bg-mode-architect',
  'High-Rigor Writing Mode': 'bg-mode-writing',
  'High-Rigor Technical Mode': 'bg-mode-technical',
  'Decision Clarity Mode': 'bg-mode-decision',
  'Behavioral Economist Mode': 'bg-mode-behavior',
  'Product Strategy Mode': 'bg-mode-product',
}

function StageIndicator({ stage, currentStage }: { stage: number; currentStage: number }) {
  const isComplete = stage < currentStage
  const isCurrent = stage === currentStage
  
  return (
    <div className="flex flex-col items-center">
      <div
        className={clsx(
          'stage-indicator',
          isComplete && 'bg-green-500 text-white',
          isCurrent && 'bg-accent-500 text-white ring-4 ring-accent-500/30',
          !isComplete && !isCurrent && 'bg-cognitive-800 text-cognitive-500'
        )}
      >
        {isComplete ? <CheckCircle className="w-4 h-4" /> : stage}
      </div>
      <span className={clsx(
        'text-xs mt-1',
        isCurrent ? 'text-accent-400' : 'text-cognitive-500'
      )}>
        {STAGE_NAMES[stage as keyof typeof STAGE_NAMES]}
      </span>
    </div>
  )
}

function StepCard({ step, runId }: { step: any; runId: string }) {
  const [expanded, setExpanded] = useState(false)
  const queryClient = useQueryClient()
  
  const { data: stepDetail } = useQuery({
    queryKey: ['step', runId, step.step_id],
    queryFn: () => runsApi.getStepDetail(runId, step.step_id),
    enabled: expanded,
  })

  const modeColor = MODE_COLORS[step.mode_name] || 'bg-cognitive-600'

  return (
    <motion.div
      initial={{ opacity: 0, x: -20 }}
      animate={{ opacity: 1, x: 0 }}
      className="card"
    >
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full text-left"
      >
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className={clsx('w-3 h-3 rounded-full', modeColor)} />
            <div>
              <h3 className="font-medium text-white">{step.mode_name}</h3>
              <p className="text-sm text-cognitive-400">Stage {step.stage_number}</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <span className={clsx(
              'mode-badge',
              step.status === 'completed' ? 'bg-green-500/20 text-green-300' :
              step.status === 'running' ? 'bg-blue-500/20 text-blue-300' :
              'bg-cognitive-700 text-cognitive-400'
            )}>
              {step.status}
            </span>
            {expanded ? <ChevronUp className="w-4 h-4 text-cognitive-400" /> : <ChevronDown className="w-4 h-4 text-cognitive-400" />}
          </div>
        </div>
      </button>

      <AnimatePresence>
        {expanded && stepDetail && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            className="overflow-hidden"
          >
            <div className="pt-4 mt-4 border-t border-cognitive-800 space-y-4">
              {/* Constraints */}
              {stepDetail.constraints_locked?.length > 0 && (
                <div>
                  <h4 className="text-sm font-medium text-cognitive-300 mb-2 flex items-center gap-2">
                    <Lock className="w-4 h-4 text-accent-400" />
                    Constraints Locked
                  </h4>
                  <ul className="space-y-1">
                    {stepDetail.constraints_locked.map((c: string, i: number) => (
                      <li key={i} className="text-sm text-cognitive-400 pl-4 border-l-2 border-accent-500/30">
                        {c}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Output */}
              {stepDetail.output_data && (
                <div>
                  <h4 className="text-sm font-medium text-cognitive-300 mb-2 flex items-center gap-2">
                    <FileText className="w-4 h-4" />
                    Output
                  </h4>
                  <div className="bg-cognitive-950 rounded-lg p-4 text-sm text-cognitive-300 max-h-96 overflow-y-auto">
                    <pre className="whitespace-pre-wrap font-mono text-xs">
                      {JSON.stringify(stepDetail.output_data, null, 2)}
                    </pre>
                  </div>
                </div>
              )}

              {/* Raw Response */}
              {stepDetail.raw_response && (
                <div>
                  <h4 className="text-sm font-medium text-cognitive-300 mb-2">Raw Response</h4>
                  <div className="bg-cognitive-950 rounded-lg p-4 prose prose-sm prose-invert max-h-96 overflow-y-auto">
                    <ReactMarkdown>{stepDetail.raw_response}</ReactMarkdown>
                  </div>
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  )
}

export default function RunDetail() {
  const { runId } = useParams<{ runId: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [selectedMode, setSelectedMode] = useState<string | null>(null)

  const { data: run, isLoading } = useQuery({
    queryKey: ['run', runId],
    queryFn: () => runsApi.get(runId!),
    enabled: !!runId,
    refetchInterval: (data) => data?.status === 'running' ? 2000 : false,
  })

  const { data: insights } = useQuery({
    queryKey: ['insights', runId],
    queryFn: () => insightsApi.getByKind(runId!),
    enabled: !!runId,
  })

  const selectModeMutation = useMutation({
    mutationFn: () => runsApi.selectMode(runId!),
    onSuccess: (data) => setSelectedMode(data.selected_mode),
  })

  const executeStepMutation = useMutation({
    mutationFn: (modeName?: string) => runsApi.executeStep(runId!, modeName),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['run', runId] })
      queryClient.invalidateQueries({ queryKey: ['insights', runId] })
      setSelectedMode(null)
    },
  })

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin w-8 h-8 border-2 border-accent-500 border-t-transparent rounded-full" />
      </div>
    )
  }

  if (!run) {
    return <div className="card">Run not found</div>
  }

  return (
    <div>
      {/* Header */}
      <div className="mb-8">
        <div className="flex items-start justify-between">
          <div>
            <h1 className="font-display text-3xl font-bold text-white mb-2">
              {run.title}
            </h1>
            <div className="flex items-center gap-4 text-sm text-cognitive-400">
              <span className={clsx(
                'mode-badge',
                run.status === 'completed' ? 'bg-green-500/20 text-green-300' :
                run.status === 'running' ? 'bg-blue-500/20 text-blue-300' :
                run.status === 'failed' ? 'bg-red-500/20 text-red-300' :
                'bg-cognitive-700 text-cognitive-400'
              )}>
                {run.status}
              </span>
              <span>Created {new Date(run.created_at).toLocaleString()}</span>
            </div>
          </div>
          
          <div className="flex gap-2">
            {/* Quick access buttons - always visible */}
            <button
              onClick={() => navigate(`/map/${runId}`)}
              className="btn-secondary"
              title="View Knowledge Graph"
            >
              <GitBranch className="w-4 h-4 mr-2" />
              Graph
            </button>
            <button
              onClick={() => navigate(`/knowledge?run=${runId}`)}
              className="btn-secondary"
              title="Query Knowledge Base"
            >
              <Search className="w-4 h-4 mr-2" />
              Query
            </button>
            <button
              onClick={() => navigate(`/analytics/${runId}`)}
              className="btn-secondary"
              title="View Analytics"
            >
              <BarChart3 className="w-4 h-4 mr-2" />
              Analytics
            </button>
            
            {/* Execution buttons - only when not completed */}
            {run.status !== 'completed' && (
              <>
                <div className="w-px bg-cognitive-700 mx-1" />
                <button
                  onClick={() => selectModeMutation.mutate()}
                  disabled={selectModeMutation.isPending}
                  className="btn-secondary"
                >
                  <Brain className="w-4 h-4 mr-2" />
                  Select Mode
                </button>
                <button
                  onClick={() => executeStepMutation.mutate(selectedMode || undefined)}
                  disabled={executeStepMutation.isPending}
                  className="btn-primary"
                >
                  <Zap className="w-4 h-4 mr-2" />
                  {executeStepMutation.isPending ? 'Executing...' : 'Execute Step'}
                </button>
              </>
            )}
          </div>
        </div>

        {selectedMode && (
          <div className="mt-4 p-3 bg-accent-500/10 border border-accent-500/30 rounded-lg">
            <p className="text-sm text-accent-300">
              Selected mode: <strong>{selectedMode}</strong>
            </p>
          </div>
        )}
      </div>

      {/* Stage Progress */}
      <div className="card mb-8">
        <h2 className="font-display font-semibold text-lg text-white mb-4">Pipeline Progress</h2>
        <div className="flex justify-between items-center">
          {[1, 2, 3, 4, 5].map((stage, i) => (
            <div key={stage} className="flex items-center">
              <StageIndicator stage={stage} currentStage={run.current_stage} />
              {i < 4 && (
                <div className={clsx(
                  'w-12 h-0.5 mx-2',
                  stage < run.current_stage ? 'bg-green-500' : 'bg-cognitive-700'
                )} />
              )}
            </div>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-3 gap-6">
        {/* Steps */}
        <div className="col-span-2 space-y-4">
          <h2 className="font-display font-semibold text-lg text-white mb-4 flex items-center gap-2">
            <Layers className="w-5 h-5 text-accent-400" />
            Steps ({run.steps.length})
          </h2>
          
          {run.steps.length > 0 ? (
            run.steps.map((step) => (
              <StepCard key={step.step_id} step={step} runId={runId!} />
            ))
          ) : (
            <div className="card text-center py-8">
              <Play className="w-8 h-8 text-cognitive-600 mx-auto mb-2" />
              <p className="text-cognitive-400">No steps executed yet</p>
            </div>
          )}
        </div>

        {/* Sidebar */}
        <div className="space-y-6">
          {/* Context Summary */}
          <div className="card">
            <h3 className="font-medium text-white mb-3">Context</h3>
            <p className="text-sm text-cognitive-400 line-clamp-4">
              {run.context_dump}
            </p>
          </div>

          {/* Objectives */}
          <div className="card">
            <h3 className="font-medium text-white mb-3">Objectives</h3>
            <div className="flex flex-wrap gap-2">
              {run.objective.map((obj, i) => (
                <span key={i} className="mode-badge bg-purple-500/20 text-purple-300">
                  {obj}
                </span>
              ))}
            </div>
          </div>

          {/* Locked Constraints */}
          <div className="card">
            <h3 className="font-medium text-white mb-3 flex items-center gap-2">
              <Lock className="w-4 h-4 text-accent-400" />
              Locked Constraints
            </h3>
            {run.locked_constraints.length > 0 ? (
              <ul className="space-y-2">
                {run.locked_constraints.map((c, i) => (
                  <li key={i} className="text-sm text-cognitive-300 pl-3 border-l-2 border-accent-500/50">
                    {c}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-cognitive-500">No constraints locked yet</p>
            )}
          </div>

          {/* Insights Summary */}
          {insights && (
            <div className="card">
              <h3 className="font-medium text-white mb-3 flex items-center gap-2">
                <Lightbulb className="w-4 h-4 text-yellow-400" />
                Insights
              </h3>
              <div className="space-y-2">
                {Object.entries(insights.insights_by_kind || {}).map(([kind, items]) => (
                  <div key={kind} className="flex justify-between text-sm">
                    <span className="text-cognitive-400 capitalize">{kind}</span>
                    <span className="text-white font-medium">{(items as any[]).length}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}



