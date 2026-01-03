import { useState, useRef, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { useMutation } from '@tanstack/react-query'
import { runsApi } from '../api/client'
import { Sparkles, Send, Loader2, FileText, X } from 'lucide-react'
import { motion, AnimatePresence } from 'framer-motion'
import clsx from 'clsx'

const EXAMPLE_PROMPTS = [
  "I'm building a SaaS product for small businesses but struggling with pricing strategy. We have 3 months runway and need to hit $10K MRR...",
  "My team is stuck deciding between two technical architectures. We need to scale to 10M users but our current stack won't handle it...",
  "I'm preparing for a board meeting next week. Need to present our Q1 results which were below expectations and propose a pivot...",
  "We're negotiating a partnership deal but I'm not sure if the terms favor us. The other party wants exclusivity...",
]

export default function NewRun() {
  const navigate = useNavigate()
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const [contextDump, setContextDump] = useState('')
  const [isDragging, setIsDragging] = useState(false)
  const [attachedFiles, setAttachedFiles] = useState<File[]>([])

  // Auto-resize textarea
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
      textareaRef.current.style.height = `${Math.min(textareaRef.current.scrollHeight, 400)}px`
    }
  }, [contextDump])

  const intakeMutation = useMutation({
    mutationFn: async (dump: string) => {
      // Send to intake endpoint which will parse and create run
      const response = await runsApi.intake(dump)
      return response
    },
    onSuccess: (response) => {
      // Navigate to clarification page if questions exist, otherwise to orchestrator
      if (response.questions && response.questions.length > 0 && !response.should_skip_clarification) {
        navigate(`/run/${response.run_id}/clarify`, { state: response })
      } else {
        // Skip clarification, go directly to orchestrator for auto-execute
        navigate(`/orchestrator/${response.run_id}`)
      }
    },
  })

  const handleSubmit = () => {
    if (contextDump.trim().length < 20) return
    intakeMutation.mutate(contextDump)
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
      e.preventDefault()
      handleSubmit()
    }
  }

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(true)
  }

  const handleDragLeave = () => {
    setIsDragging(false)
  }

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault()
    setIsDragging(false)
    const files = Array.from(e.dataTransfer.files)
    setAttachedFiles(prev => [...prev, ...files])
    
    // Read text files and append to context
    files.forEach(file => {
      if (file.type.startsWith('text/') || file.name.endsWith('.md') || file.name.endsWith('.txt')) {
        const reader = new FileReader()
        reader.onload = (e) => {
          const content = e.target?.result as string
          setContextDump(prev => prev + `\n\n--- From ${file.name} ---\n${content}`)
        }
        reader.readAsText(file)
      }
    })
  }

  const removeFile = (index: number) => {
    setAttachedFiles(prev => prev.filter((_, i) => i !== index))
  }

  const useExample = (example: string) => {
    setContextDump(example)
    textareaRef.current?.focus()
  }

  return (
    <div className="min-h-[calc(100vh-8rem)] flex flex-col items-center justify-center px-4">
      {/* Hero */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        className="text-center mb-8"
      >
        <div className="inline-flex items-center justify-center w-16 h-16 rounded-2xl bg-gradient-to-br from-accent-500/20 to-purple-500/20 border border-accent-500/30 mb-6">
          <Sparkles className="w-8 h-8 text-accent-400" />
        </div>
        <h1 className="font-display text-4xl font-bold text-white mb-3">
          What are you thinking through?
        </h1>
        <p className="text-cognitive-400 text-lg max-w-xl mx-auto">
          Dump your context, problem, or question. The system will figure out what you need.
        </p>
      </motion.div>

      {/* Main Input */}
      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.1 }}
        className="w-full max-w-3xl"
      >
        <div
          className={clsx(
            'relative rounded-2xl border-2 transition-all duration-300',
            isDragging
              ? 'border-accent-500 bg-accent-500/10'
              : 'border-cognitive-700 bg-cognitive-900/50 hover:border-cognitive-600 focus-within:border-accent-500/50'
          )}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
        >
          {/* Drag overlay */}
          <AnimatePresence>
            {isDragging && (
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="absolute inset-0 flex items-center justify-center bg-accent-500/10 rounded-2xl z-10"
              >
                <div className="text-accent-400 font-medium">
                  Drop files here...
                </div>
              </motion.div>
            )}
          </AnimatePresence>

          {/* Textarea */}
          <textarea
            ref={textareaRef}
            value={contextDump}
            onChange={(e) => setContextDump(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Describe your situation, problem, or question in as much detail as you want. Include context, constraints, what you've tried, what's at stake...

The more you share, the better the analysis."
            className="w-full min-h-[200px] max-h-[400px] p-6 bg-transparent text-white placeholder-cognitive-500 resize-none focus:outline-none text-lg leading-relaxed"
            disabled={intakeMutation.isPending}
          />

          {/* Attached files */}
          {attachedFiles.length > 0 && (
            <div className="px-6 pb-4 flex flex-wrap gap-2">
              {attachedFiles.map((file, i) => (
                <div
                  key={i}
                  className="inline-flex items-center gap-2 px-3 py-1.5 bg-cognitive-800 rounded-lg text-sm text-cognitive-300"
                >
                  <FileText className="w-4 h-4" />
                  {file.name}
                  <button
                    onClick={() => removeFile(i)}
                    className="text-cognitive-500 hover:text-white"
                  >
                    <X className="w-3 h-3" />
                  </button>
                </div>
              ))}
            </div>
          )}

          {/* Footer */}
          <div className="flex items-center justify-between px-6 py-4 border-t border-cognitive-800">
            <div className="text-sm text-cognitive-500">
              {contextDump.length > 0 ? (
                <span>{contextDump.length} characters</span>
              ) : (
                <span>⌘+Enter to submit • Drop files to attach</span>
              )}
            </div>
            <button
              onClick={handleSubmit}
              disabled={contextDump.trim().length < 20 || intakeMutation.isPending}
              className={clsx(
                'inline-flex items-center gap-2 px-5 py-2.5 rounded-xl font-medium transition-all duration-200',
                contextDump.trim().length >= 20 && !intakeMutation.isPending
                  ? 'bg-accent-500 text-white hover:bg-accent-400 shadow-lg shadow-accent-500/25'
                  : 'bg-cognitive-800 text-cognitive-500 cursor-not-allowed'
              )}
            >
              {intakeMutation.isPending ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Analyzing...
                </>
              ) : (
                <>
                  <Send className="w-4 h-4" />
                  Start Thinking
                </>
              )}
            </button>
          </div>
        </div>

        {/* Error */}
        {intakeMutation.error && (
          <motion.div
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            className="mt-4 p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-red-400"
          >
            {(intakeMutation.error as Error).message || 'Something went wrong. Please try again.'}
          </motion.div>
        )}
      </motion.div>

      {/* Example prompts */}
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: 0.3 }}
        className="mt-12 w-full max-w-3xl"
      >
        <p className="text-sm text-cognitive-500 mb-4 text-center">
          Or try an example:
        </p>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {EXAMPLE_PROMPTS.map((prompt, i) => (
            <button
              key={i}
              onClick={() => useExample(prompt)}
              className="p-4 text-left rounded-xl border border-cognitive-800 bg-cognitive-900/30 hover:bg-cognitive-800/50 hover:border-cognitive-700 transition-all duration-200 group"
            >
              <p className="text-sm text-cognitive-400 line-clamp-2 group-hover:text-cognitive-300">
                {prompt}
              </p>
            </button>
          ))}
        </div>
      </motion.div>
    </div>
  )
}
