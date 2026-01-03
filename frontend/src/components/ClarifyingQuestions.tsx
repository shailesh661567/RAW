import { useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { ChevronRight, ChevronLeft, HelpCircle, Sparkles, CheckCircle2, SkipForward } from 'lucide-react'
import clsx from 'clsx'

export interface ClarifyingQuestion {
  id: string
  question: string
  priority: 'critical' | 'important' | 'nice_to_have'
  options?: string[]
  unlocks_modes: string[]
  why?: string
}

interface ClarifyingQuestionsProps {
  questions: ClarifyingQuestion[]
  onSubmit: (answers: Record<string, string>) => void
  onSkip: () => void
  isSubmitting?: boolean
}

const priorityColors = {
  critical: 'border-red-500/50 bg-red-500/5',
  important: 'border-amber-500/50 bg-amber-500/5',
  nice_to_have: 'border-cognitive-600 bg-cognitive-800/30',
}

const priorityBadges = {
  critical: 'bg-red-500/20 text-red-400',
  important: 'bg-amber-500/20 text-amber-400',
  nice_to_have: 'bg-cognitive-700 text-cognitive-400',
}

export default function ClarifyingQuestions({
  questions,
  onSubmit,
  onSkip,
  isSubmitting = false,
}: ClarifyingQuestionsProps) {
  const [currentIndex, setCurrentIndex] = useState(0)
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [customInput, setCustomInput] = useState('')

  const currentQuestion = questions[currentIndex]
  const progress = ((currentIndex + 1) / questions.length) * 100
  const criticalUnanswered = questions.filter(
    (q) => q.priority === 'critical' && !answers[q.id]
  ).length

  const handleOptionSelect = (option: string) => {
    setAnswers((prev) => ({ ...prev, [currentQuestion.id]: option }))
    setCustomInput('')
    
    // Auto-advance after selection
    if (currentIndex < questions.length - 1) {
      setTimeout(() => setCurrentIndex((i) => i + 1), 300)
    }
  }

  const handleCustomSubmit = () => {
    if (customInput.trim()) {
      setAnswers((prev) => ({ ...prev, [currentQuestion.id]: customInput.trim() }))
      setCustomInput('')
      
      if (currentIndex < questions.length - 1) {
        setTimeout(() => setCurrentIndex((i) => i + 1), 300)
      }
    }
  }

  const handleSkipQuestion = () => {
    if (currentIndex < questions.length - 1) {
      setCurrentIndex((i) => i + 1)
    }
  }

  const handleSubmit = () => {
    onSubmit(answers)
  }

  const canSubmit = criticalUnanswered === 0 && Object.keys(answers).length > 0

  return (
    <div className="max-w-2xl mx-auto">
      {/* Progress bar */}
      <div className="mb-8">
        <div className="flex items-center justify-between mb-2">
          <span className="text-sm text-cognitive-400">
            Question {currentIndex + 1} of {questions.length}
          </span>
          <span className="text-sm text-cognitive-400">
            {Object.keys(answers).length} answered
          </span>
        </div>
        <div className="h-1.5 bg-cognitive-800 rounded-full overflow-hidden">
          <motion.div
            className="h-full bg-accent-500"
            initial={{ width: 0 }}
            animate={{ width: `${progress}%` }}
            transition={{ duration: 0.3 }}
          />
        </div>
      </div>

      {/* Question card */}
      <AnimatePresence mode="wait">
        <motion.div
          key={currentQuestion.id}
          initial={{ opacity: 0, x: 20 }}
          animate={{ opacity: 1, x: 0 }}
          exit={{ opacity: 0, x: -20 }}
          transition={{ duration: 0.2 }}
          className={clsx(
            'rounded-2xl border-2 p-6 mb-6',
            priorityColors[currentQuestion.priority]
          )}
        >
          {/* Priority badge */}
          <div className="flex items-center gap-2 mb-4">
            <span
              className={clsx(
                'px-2 py-0.5 rounded-full text-xs font-medium capitalize',
                priorityBadges[currentQuestion.priority]
              )}
            >
              {currentQuestion.priority.replace('_', ' ')}
            </span>
            {currentQuestion.unlocks_modes.length > 0 && (
              <span className="text-xs text-cognitive-500">
                Helps: {currentQuestion.unlocks_modes.join(', ')}
              </span>
            )}
          </div>

          {/* Question */}
          <h2 className="text-xl font-medium text-white mb-2">
            {currentQuestion.question}
          </h2>

          {/* Why it matters */}
          {currentQuestion.why && (
            <div className="flex items-start gap-2 mb-6 text-sm text-cognitive-400">
              <HelpCircle className="w-4 h-4 mt-0.5 flex-shrink-0" />
              <p>{currentQuestion.why}</p>
            </div>
          )}

          {/* Options or text input */}
          {currentQuestion.options ? (
            <div className="space-y-2 mb-4">
              {currentQuestion.options.map((option) => (
                <button
                  key={option}
                  onClick={() => handleOptionSelect(option)}
                  className={clsx(
                    'w-full p-3 rounded-lg border text-left transition-all duration-200',
                    answers[currentQuestion.id] === option
                      ? 'border-accent-500 bg-accent-500/10 text-white'
                      : 'border-cognitive-700 bg-cognitive-800/50 text-cognitive-300 hover:border-cognitive-600 hover:bg-cognitive-800'
                  )}
                >
                  <div className="flex items-center gap-3">
                    <div
                      className={clsx(
                        'w-5 h-5 rounded-full border-2 flex items-center justify-center transition-colors',
                        answers[currentQuestion.id] === option
                          ? 'border-accent-500 bg-accent-500'
                          : 'border-cognitive-600'
                      )}
                    >
                      {answers[currentQuestion.id] === option && (
                        <CheckCircle2 className="w-3 h-3 text-white" />
                      )}
                    </div>
                    <span>{option}</span>
                  </div>
                </button>
              ))}
              
              {/* Custom option */}
              <div className="pt-2">
                <input
                  type="text"
                  value={customInput}
                  onChange={(e) => setCustomInput(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && handleCustomSubmit()}
                  placeholder="Or type your own answer..."
                  className="w-full p-3 rounded-lg border border-cognitive-700 bg-cognitive-800/50 text-white placeholder-cognitive-500 focus:outline-none focus:border-accent-500"
                />
              </div>
            </div>
          ) : (
            <div className="mb-4">
              <textarea
                value={answers[currentQuestion.id] || customInput}
                onChange={(e) => {
                  setCustomInput(e.target.value)
                  setAnswers((prev) => ({ ...prev, [currentQuestion.id]: e.target.value }))
                }}
                placeholder="Type your answer..."
                className="w-full p-4 rounded-lg border border-cognitive-700 bg-cognitive-800/50 text-white placeholder-cognitive-500 focus:outline-none focus:border-accent-500 min-h-[120px] resize-none"
              />
            </div>
          )}

          {/* Current answer indicator */}
          {answers[currentQuestion.id] && (
            <div className="flex items-center gap-2 text-sm text-green-400">
              <CheckCircle2 className="w-4 h-4" />
              <span>Answered</span>
            </div>
          )}
        </motion.div>
      </AnimatePresence>

      {/* Navigation */}
      <div className="flex items-center justify-between">
        <button
          onClick={() => setCurrentIndex((i) => Math.max(0, i - 1))}
          disabled={currentIndex === 0}
          className={clsx(
            'flex items-center gap-2 px-4 py-2 rounded-lg transition-colors',
            currentIndex === 0
              ? 'text-cognitive-600 cursor-not-allowed'
              : 'text-cognitive-300 hover:text-white hover:bg-cognitive-800'
          )}
        >
          <ChevronLeft className="w-4 h-4" />
          Previous
        </button>

        <div className="flex items-center gap-2">
          {/* Skip question */}
          {currentQuestion.priority !== 'critical' && (
            <button
              onClick={handleSkipQuestion}
              className="flex items-center gap-2 px-4 py-2 text-cognitive-400 hover:text-white transition-colors"
            >
              <SkipForward className="w-4 h-4" />
              Skip
            </button>
          )}

          {currentIndex < questions.length - 1 ? (
            <button
              onClick={() => setCurrentIndex((i) => i + 1)}
              className="flex items-center gap-2 px-4 py-2 rounded-lg bg-cognitive-800 text-white hover:bg-cognitive-700 transition-colors"
            >
              Next
              <ChevronRight className="w-4 h-4" />
            </button>
          ) : (
            <button
              onClick={handleSubmit}
              disabled={!canSubmit || isSubmitting}
              className={clsx(
                'flex items-center gap-2 px-6 py-2.5 rounded-lg font-medium transition-all duration-200',
                canSubmit && !isSubmitting
                  ? 'bg-accent-500 text-white hover:bg-accent-400'
                  : 'bg-cognitive-800 text-cognitive-500 cursor-not-allowed'
              )}
            >
              {isSubmitting ? (
                <>
                  <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  Processing...
                </>
              ) : (
                <>
                  <Sparkles className="w-4 h-4" />
                  Start Analysis
                </>
              )}
            </button>
          )}
        </div>
      </div>

      {/* Skip all option */}
      <div className="mt-8 pt-6 border-t border-cognitive-800 text-center">
        <button
          onClick={onSkip}
          className="text-sm text-cognitive-500 hover:text-cognitive-300 transition-colors"
        >
          Skip all questions and start analysis with current info →
        </button>
      </div>

      {/* Answered summary */}
      {Object.keys(answers).length > 0 && (
        <div className="mt-6 p-4 rounded-lg bg-cognitive-800/50 border border-cognitive-700">
          <h3 className="text-sm font-medium text-cognitive-300 mb-2">Your answers:</h3>
          <div className="space-y-1">
            {Object.entries(answers).map(([qId, answer]) => {
              const q = questions.find((q) => q.id === qId)
              return (
                <div key={qId} className="text-sm">
                  <span className="text-cognitive-500">{q?.question.slice(0, 50)}...</span>
                  <span className="text-cognitive-300 ml-2">→ {answer.slice(0, 50)}{answer.length > 50 ? '...' : ''}</span>
                </div>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}



