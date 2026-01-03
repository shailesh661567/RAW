import { useState, useEffect } from 'react'
import { useParams, useNavigate, useLocation } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import { runsApi, IntakeResponse } from '../api/client'
import { Loader2, Brain, AlertCircle } from 'lucide-react'
import { motion } from 'framer-motion'
import ClarifyingQuestions, { ClarifyingQuestion } from '../components/ClarifyingQuestions'

export default function Clarify() {
  const { runId } = useParams<{ runId: string }>()
  const navigate = useNavigate()
  const location = useLocation()
  
  // Get intake data from navigation state
  const intakeData = location.state as IntakeResponse | undefined
  const [questions, setQuestions] = useState<ClarifyingQuestion[]>([])
  const [extracted, setExtracted] = useState<IntakeResponse['extracted'] | null>(null)

  useEffect(() => {
    if (intakeData) {
      setQuestions(intakeData.questions.map(q => ({
        ...q,
        priority: q.priority as 'critical' | 'important' | 'nice_to_have'
      })))
      setExtracted(intakeData.extracted)
    } else {
      // No intake data - redirect to new run
      navigate('/new')
    }
  }, [intakeData, navigate])

  const clarifyMutation = useMutation({
    mutationFn: async (answers: Record<string, string>) => {
      if (!runId) throw new Error('No run ID')
      return runsApi.submitClarifications(runId, answers)
    },
    onSuccess: () => {
      // Navigate to orchestrator for auto-execute
      navigate(`/orchestrator/${runId}`)
    },
  })

  const skipMutation = useMutation({
    mutationFn: async () => {
      if (!runId) throw new Error('No run ID')
      // Submit empty answers to proceed
      return runsApi.submitClarifications(runId, {})
    },
    onSuccess: () => {
      navigate(`/orchestrator/${runId}`)
    },
  })

  const handleSubmit = (answers: Record<string, string>) => {
    clarifyMutation.mutate(answers)
  }

  const handleSkip = () => {
    skipMutation.mutate()
  }

  if (!extracted || !questions.length) {
    return (
      <div className="min-h-[60vh] flex items-center justify-center">
        <Loader2 className="w-8 h-8 text-accent-500 animate-spin" />
      </div>
    )
  }

  return (
    <div className="max-w-4xl mx-auto py-8 px-4">
      {/* Header */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        className="text-center mb-12"
      >
        <div className="inline-flex items-center justify-center w-14 h-14 rounded-2xl bg-accent-500/20 border border-accent-500/30 mb-4">
          <Brain className="w-7 h-7 text-accent-400" />
        </div>
        <h1 className="font-display text-3xl font-bold text-white mb-3">
          A few quick questions
        </h1>
        <p className="text-cognitive-400 max-w-lg mx-auto">
          These will help me understand your situation better and choose the right analysis approach.
        </p>
      </motion.div>

      {/* Extracted summary */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.1 }}
        className="mb-8 p-4 rounded-xl bg-cognitive-800/50 border border-cognitive-700"
      >
        <h3 className="text-sm font-medium text-cognitive-400 mb-2">I understood:</h3>
        <p className="text-white">{extracted.problem_statement}</p>
        
        <div className="mt-3 flex flex-wrap gap-2">
          {extracted.suggested_modes.slice(0, 3).map((mode) => (
            <span
              key={mode}
              className="px-2 py-1 text-xs rounded-full bg-accent-500/20 text-accent-300"
            >
              {mode}
            </span>
          ))}
        </div>
        
        {extracted.problem_clarity < 0.5 && (
          <div className="mt-3 flex items-start gap-2 text-sm text-amber-400">
            <AlertCircle className="w-4 h-4 mt-0.5 flex-shrink-0" />
            <span>The problem could use some clarification for better analysis.</span>
          </div>
        )}
      </motion.div>

      {/* Questions */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.2 }}
      >
        <ClarifyingQuestions
          questions={questions}
          onSubmit={handleSubmit}
          onSkip={handleSkip}
          isSubmitting={clarifyMutation.isPending || skipMutation.isPending}
        />
      </motion.div>

      {/* Error display */}
      {(clarifyMutation.error || skipMutation.error) && (
        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          className="mt-6 p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-red-400"
        >
          {(clarifyMutation.error as Error)?.message || (skipMutation.error as Error)?.message || 'Something went wrong'}
        </motion.div>
      )}
    </div>
  )
}

