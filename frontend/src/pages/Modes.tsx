import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { modesApi, Mode } from '../api/client'
import { Brain, ChevronDown, ChevronUp, Target, Layers } from 'lucide-react'
import { motion, AnimatePresence } from 'framer-motion'
import clsx from 'clsx'

const MODE_COLORS: Record<string, { bg: string; text: string; border: string }> = {
  'Critical MET Mode': { bg: 'bg-mode-met/20', text: 'text-mode-met', border: 'border-mode-met/50' },
  'Strategic Operator Mode': { bg: 'bg-mode-strategic/20', text: 'text-mode-strategic', border: 'border-mode-strategic/50' },
  'Frontier Research Mode': { bg: 'bg-mode-research/20', text: 'text-mode-research', border: 'border-mode-research/50' },
  'Founder Hard-Truth Mode': { bg: 'bg-mode-truth/20', text: 'text-mode-truth', border: 'border-mode-truth/50' },
  'Brutally Honest Performance Mode': { bg: 'bg-mode-performance/20', text: 'text-mode-performance', border: 'border-mode-performance/50' },
  'Anti-Self-Sabotage Mode': { bg: 'bg-mode-sabotage/20', text: 'text-mode-sabotage', border: 'border-mode-sabotage/50' },
  'Systems Architect Mode': { bg: 'bg-mode-architect/20', text: 'text-mode-architect', border: 'border-mode-architect/50' },
  'High-Rigor Writing Mode': { bg: 'bg-mode-writing/20', text: 'text-mode-writing', border: 'border-mode-writing/50' },
  'High-Rigor Technical Mode': { bg: 'bg-mode-technical/20', text: 'text-mode-technical', border: 'border-mode-technical/50' },
  'Decision Clarity Mode': { bg: 'bg-mode-decision/20', text: 'text-mode-decision', border: 'border-mode-decision/50' },
  'Behavioral Economist Mode': { bg: 'bg-mode-behavior/20', text: 'text-mode-behavior', border: 'border-mode-behavior/50' },
  'Product Strategy Mode': { bg: 'bg-mode-product/20', text: 'text-mode-product', border: 'border-mode-product/50' },
}

const STAGE_NAMES: Record<number, string> = {
  1: 'Understand the Problem',
  2: 'Generate Strategy',
  3: 'Remove Obstacles',
  4: 'Build Systems + Implementation',
  5: 'Communicate',
}

function ModeCard({ mode, index }: { mode: Mode; index: number }) {
  const [expanded, setExpanded] = useState(false)
  const colors = MODE_COLORS[mode.name] || { bg: 'bg-cognitive-700/20', text: 'text-cognitive-400', border: 'border-cognitive-600/50' }

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.05 }}
      className={clsx('card border', colors.border)}
    >
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full text-left"
      >
        <div className="flex items-start justify-between">
          <div className="flex items-start gap-4">
            <div className={clsx('w-12 h-12 rounded-xl flex items-center justify-center', colors.bg)}>
              <Brain className={clsx('w-6 h-6', colors.text)} />
            </div>
            <div className="flex-1">
              <h3 className="font-display font-semibold text-lg text-white mb-1">
                {mode.name}
              </h3>
              <p className="text-sm text-cognitive-400 mb-2">
                {mode.description}
              </p>
              <div className="flex flex-wrap gap-2">
                {mode.stages.map((stage) => (
                  <span key={stage} className="mode-badge bg-cognitive-800 text-cognitive-300">
                    Stage {stage}
                  </span>
                ))}
              </div>
            </div>
          </div>
          {expanded ? (
            <ChevronUp className="w-5 h-5 text-cognitive-400" />
          ) : (
            <ChevronDown className="w-5 h-5 text-cognitive-400" />
          )}
        </div>
      </button>

      <AnimatePresence>
        {expanded && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            className="overflow-hidden"
          >
            <div className="pt-4 mt-4 border-t border-cognitive-800 space-y-4">
              {/* Identity */}
              <div>
                <h4 className="text-sm font-medium text-cognitive-300 mb-2">Identity</h4>
                <p className="text-sm text-cognitive-400 italic">"{mode.identity}"</p>
              </div>

              {/* Style */}
              <div className="grid grid-cols-3 gap-4">
                <div>
                  <h4 className="text-xs font-medium text-cognitive-500 mb-1">Tone</h4>
                  <p className="text-sm text-cognitive-300">{mode.tone}</p>
                </div>
                <div>
                  <h4 className="text-xs font-medium text-cognitive-500 mb-1">Harshness</h4>
                  <p className="text-sm text-cognitive-300">{mode.harshness}</p>
                </div>
                <div>
                  <h4 className="text-xs font-medium text-cognitive-500 mb-1">Stages</h4>
                  <p className="text-sm text-cognitive-300">{mode.stages.join(', ')}</p>
                </div>
              </div>

              {/* Use When */}
              <div>
                <h4 className="text-sm font-medium text-cognitive-300 mb-2 flex items-center gap-2">
                  <Target className="w-4 h-4 text-accent-400" />
                  Use When
                </h4>
                <ul className="space-y-1">
                  {mode.use_when.map((trigger, i) => (
                    <li key={i} className="text-sm text-cognitive-400 pl-4 border-l-2 border-cognitive-700">
                      {trigger}
                    </li>
                  ))}
                </ul>
              </div>

              {/* Output Sections */}
              <div>
                <h4 className="text-sm font-medium text-cognitive-300 mb-2 flex items-center gap-2">
                  <Layers className="w-4 h-4 text-purple-400" />
                  Output Sections
                </h4>
                <div className="flex flex-wrap gap-2">
                  {mode.output_sections.map((section, i) => (
                    <span key={i} className="text-xs bg-cognitive-800 text-cognitive-300 px-2 py-1 rounded">
                      {i + 1}. {section}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  )
}

export default function Modes() {
  const { data, isLoading } = useQuery({
    queryKey: ['modes'],
    queryFn: modesApi.list,
  })

  const { data: stages } = useQuery({
    queryKey: ['stages'],
    queryFn: modesApi.getStages,
  })

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin w-8 h-8 border-2 border-accent-500 border-t-transparent rounded-full" />
      </div>
    )
  }

  return (
    <div>
      {/* Header */}
      <div className="mb-8">
        <h1 className="font-display text-3xl font-bold text-white mb-2">
          The 12 Modes
        </h1>
        <p className="text-cognitive-400">
          Specialized cognitive modes for different types of thinking and problems
        </p>
      </div>

      {/* Stage Overview */}
      <div className="card mb-8">
        <h2 className="font-display font-semibold text-lg text-white mb-4">Pipeline Stages</h2>
        <div className="grid grid-cols-5 gap-4">
          {[1, 2, 3, 4, 5].map((stage) => (
            <div key={stage} className="text-center">
              <div className="w-10 h-10 rounded-full bg-accent-500/20 text-accent-400 flex items-center justify-center mx-auto mb-2 font-semibold">
                {stage}
              </div>
              <p className="text-sm text-white font-medium">{STAGE_NAMES[stage]}</p>
              <p className="text-xs text-cognitive-500 mt-1">
                {stages?.stages?.find((s: any) => s.stage_number === stage)?.available_modes?.length || 0} modes
              </p>
            </div>
          ))}
        </div>
      </div>

      {/* Modes Grid */}
      <div className="grid gap-4">
        {data?.modes?.map((mode, i) => (
          <ModeCard key={mode.name} mode={mode} index={i} />
        ))}
      </div>
    </div>
  )
}



