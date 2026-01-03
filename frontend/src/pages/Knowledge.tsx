import { useState, useEffect } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useQuery, useMutation } from '@tanstack/react-query'
import { queryApi, runsApi } from '../api/client'
import { 
  Search, Send, Lightbulb, FileText, MessageSquare,
  Sparkles, Filter, GitBranch, ChevronDown, ChevronRight,
  Info, Link, X
} from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import { motion, AnimatePresence } from 'framer-motion'
import clsx from 'clsx'
import ProvenancePanel from '../components/ProvenancePanel'

type QueryMode = 'semantic' | 'structured' | 'graph' | 'ask'

const KIND_OPTIONS = ['decision', 'constraint', 'hypothesis', 'risk', 'unknown', 'action']
const STATUS_OPTIONS = ['proposed', 'accepted', 'superseded']

export default function Knowledge() {
  const [searchParams] = useSearchParams()
  const [query, setQuery] = useState('')
  const [mode, setMode] = useState<QueryMode>('semantic')
  const [showAdvanced, setShowAdvanced] = useState(false)
  const [selectedInsightId, setSelectedInsightId] = useState<string | null>(null)
  
  // Structured query filters
  const [selectedKinds, setSelectedKinds] = useState<string[]>([])
  const [selectedStatus, setSelectedStatus] = useState<string>('')
  const [minConfidence, setMinConfidence] = useState<number>(0)
  const [hasEvidence, setHasEvidence] = useState<boolean | null>(null)
  const [selectedRunId, setSelectedRunId] = useState<string>('')
  
  // Set run from URL query param (e.g., /knowledge?run=R-xxx)
  useEffect(() => {
    const runFromUrl = searchParams.get('run')
    if (runFromUrl && !selectedRunId) {
      setSelectedRunId(runFromUrl)
    }
  }, [searchParams, selectedRunId])
  
  // Graph query params
  const [graphStartNode, setGraphStartNode] = useState('')
  const [graphDirection, setGraphDirection] = useState<'upstream' | 'downstream' | 'both'>('both')
  const [graphMaxDepth, setGraphMaxDepth] = useState(3)
  
  // Fetch runs for filtering
  const { data: runs } = useQuery({
    queryKey: ['runs'],
    queryFn: () => runsApi.list(),
  })
  
  // Semantic/Hybrid search
  const searchMutation = useMutation({
    mutationFn: (q: string) => {
      switch (mode) {
        case 'semantic':
          return queryApi.hybridSearch(q, selectedRunId || undefined, selectedKinds.length > 0 ? selectedKinds : undefined, minConfidence > 0 ? minConfidence : undefined)
        case 'ask':
          return queryApi.ask(q, selectedRunId || undefined)
        default:
          return queryApi.search(q, selectedRunId || undefined)
      }
    },
  })
  
  // Structured query
  const structuredMutation = useMutation({
    mutationFn: () => queryApi.structuredQuery({
      run_id: selectedRunId || undefined,
      kinds: selectedKinds.length > 0 ? selectedKinds : undefined,
      status: selectedStatus || undefined,
      min_confidence: minConfidence > 0 ? minConfidence : undefined,
      has_evidence: hasEvidence,
      limit: 50,
    }),
  })
  
  // Graph query
  const graphMutation = useMutation({
    mutationFn: () => queryApi.graphQuery(graphStartNode, graphDirection, undefined, graphMaxDepth),
  })

  const { data: allConstraints } = useQuery({
    queryKey: ['all-constraints'],
    queryFn: () => queryApi.getAllConstraints(50),
  })

  const { data: allDecisions } = useQuery({
    queryKey: ['all-decisions'],
    queryFn: () => queryApi.getAllDecisions(50),
  })

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    if (mode === 'semantic' || mode === 'ask') {
      if (query.trim()) {
        searchMutation.mutate(query)
      }
    } else if (mode === 'structured') {
      structuredMutation.mutate()
    } else if (mode === 'graph') {
      if (graphStartNode.trim()) {
        graphMutation.mutate()
      }
    }
  }
  
  const toggleKind = (kind: string) => {
    setSelectedKinds(prev => 
      prev.includes(kind) 
        ? prev.filter(k => k !== kind)
        : [...prev, kind]
    )
  }

  const currentData = mode === 'structured' 
    ? structuredMutation.data 
    : mode === 'graph'
    ? graphMutation.data
    : searchMutation.data
    
  const isLoading = mode === 'structured'
    ? structuredMutation.isPending
    : mode === 'graph'
    ? graphMutation.isPending
    : searchMutation.isPending

  return (
    <div className="grid grid-cols-12 gap-6">
      {/* Main Content */}
      <div className={clsx(
        'transition-all',
        selectedInsightId ? 'col-span-7' : 'col-span-12'
      )}>
        {/* Header */}
        <div className="mb-6">
          <h1 className="font-display text-3xl font-bold text-white mb-2">
            Knowledge Base
          </h1>
          <p className="text-cognitive-400">
            Query insights across all pipeline runs with semantic, structured, or graph search
          </p>
        </div>

        {/* Query Mode Tabs */}
        <div className="flex gap-2 mb-6 flex-wrap">
          <button
            onClick={() => setMode('semantic')}
            className={clsx(
              'px-4 py-2 rounded-lg font-medium transition-colors flex items-center gap-2',
              mode === 'semantic'
                ? 'bg-accent-500 text-white'
                : 'bg-cognitive-800 text-cognitive-400 hover:text-white'
            )}
          >
            <Sparkles className="w-4 h-4" />
            Semantic
          </button>
          <button
            onClick={() => setMode('structured')}
            className={clsx(
              'px-4 py-2 rounded-lg font-medium transition-colors flex items-center gap-2',
              mode === 'structured'
                ? 'bg-accent-500 text-white'
                : 'bg-cognitive-800 text-cognitive-400 hover:text-white'
            )}
          >
            <Filter className="w-4 h-4" />
            Structured
          </button>
          <button
            onClick={() => setMode('graph')}
            className={clsx(
              'px-4 py-2 rounded-lg font-medium transition-colors flex items-center gap-2',
              mode === 'graph'
                ? 'bg-accent-500 text-white'
                : 'bg-cognitive-800 text-cognitive-400 hover:text-white'
            )}
          >
            <GitBranch className="w-4 h-4" />
            Graph
          </button>
          <button
            onClick={() => setMode('ask')}
            className={clsx(
              'px-4 py-2 rounded-lg font-medium transition-colors flex items-center gap-2',
              mode === 'ask'
                ? 'bg-accent-500 text-white'
                : 'bg-cognitive-800 text-cognitive-400 hover:text-white'
            )}
          >
            <MessageSquare className="w-4 h-4" />
            Ask with Citations
          </button>
        </div>

        {/* Query Interface */}
        <form onSubmit={handleSubmit} className="card mb-6">
          {/* Mode-specific inputs */}
          {(mode === 'semantic' || mode === 'ask') && (
            <div className="space-y-4">
              <div className="flex gap-4">
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder={mode === 'ask' 
                    ? "Ask a question - answers will cite specific insights..." 
                    : "Find insights by meaning, not exact keywords..."
                  }
                  className="input-field flex-1"
                />
                <button
                  type="submit"
                  disabled={!query.trim() || isLoading}
                  className="btn-primary"
                >
                  {isLoading ? (
                    <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  ) : (
                    <Send className="w-5 h-5" />
                  )}
                </button>
              </div>
              
              {/* Advanced filters for semantic */}
              {mode === 'semantic' && (
                <div>
                  <button
                    type="button"
                    onClick={() => setShowAdvanced(!showAdvanced)}
                    className="flex items-center gap-1 text-sm text-cognitive-400 hover:text-white"
                  >
                    {showAdvanced ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}
                    Advanced filters
                  </button>
                  
                  <AnimatePresence>
                    {showAdvanced && (
                      <motion.div
                        initial={{ height: 0, opacity: 0 }}
                        animate={{ height: 'auto', opacity: 1 }}
                        exit={{ height: 0, opacity: 0 }}
                        className="overflow-hidden"
                      >
                        <div className="pt-4 space-y-3">
                          <div>
                            <label className="block text-xs text-cognitive-400 mb-1">Scope to Run</label>
                            <select
                              value={selectedRunId}
                              onChange={(e) => setSelectedRunId(e.target.value)}
                              className="input-field w-full"
                            >
                              <option value="">All runs</option>
                              {runs?.map((run: any) => (
                                <option key={run.run_id} value={run.run_id}>{run.title}</option>
                              ))}
                            </select>
                          </div>
                          
                          <div>
                            <label className="block text-xs text-cognitive-400 mb-1">Filter by Kind</label>
                            <div className="flex flex-wrap gap-2">
                              {KIND_OPTIONS.map(kind => (
                                <button
                                  key={kind}
                                  type="button"
                                  onClick={() => toggleKind(kind)}
                                  className={clsx(
                                    'px-2 py-1 rounded text-xs capitalize transition-colors',
                                    selectedKinds.includes(kind)
                                      ? 'bg-accent-500 text-white'
                                      : 'bg-cognitive-800 text-cognitive-400'
                                  )}
                                >
                                  {kind}
                                </button>
                              ))}
                            </div>
                          </div>
                          
                          <div>
                            <label className="block text-xs text-cognitive-400 mb-1">
                              Min Confidence: {(minConfidence * 100).toFixed(0)}%
                            </label>
                            <input
                              type="range"
                              min="0"
                              max="100"
                              value={minConfidence * 100}
                              onChange={(e) => setMinConfidence(parseInt(e.target.value) / 100)}
                              className="w-full"
                            />
                          </div>
                        </div>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </div>
              )}
            </div>
          )}
          
          {mode === 'structured' && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs text-cognitive-400 mb-1">Run</label>
                  <select
                    value={selectedRunId}
                    onChange={(e) => setSelectedRunId(e.target.value)}
                    className="input-field w-full"
                  >
                    <option value="">All runs</option>
                    {runs?.map((run: any) => (
                      <option key={run.run_id} value={run.run_id}>{run.title}</option>
                    ))}
                  </select>
                </div>
                
                <div>
                  <label className="block text-xs text-cognitive-400 mb-1">Status</label>
                  <select
                    value={selectedStatus}
                    onChange={(e) => setSelectedStatus(e.target.value)}
                    className="input-field w-full"
                  >
                    <option value="">Any status</option>
                    {STATUS_OPTIONS.map(status => (
                      <option key={status} value={status}>{status}</option>
                    ))}
                  </select>
                </div>
              </div>
              
              <div>
                <label className="block text-xs text-cognitive-400 mb-1">Kinds</label>
                <div className="flex flex-wrap gap-2">
                  {KIND_OPTIONS.map(kind => (
                    <button
                      key={kind}
                      type="button"
                      onClick={() => toggleKind(kind)}
                      className={clsx(
                        'px-2 py-1 rounded text-xs capitalize transition-colors',
                        selectedKinds.includes(kind)
                          ? 'bg-accent-500 text-white'
                          : 'bg-cognitive-800 text-cognitive-400'
                      )}
                    >
                      {kind}
                    </button>
                  ))}
                </div>
              </div>
              
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs text-cognitive-400 mb-1">
                    Min Confidence: {(minConfidence * 100).toFixed(0)}%
                  </label>
                  <input
                    type="range"
                    min="0"
                    max="100"
                    value={minConfidence * 100}
                    onChange={(e) => setMinConfidence(parseInt(e.target.value) / 100)}
                    className="w-full"
                  />
                </div>
                
                <div>
                  <label className="block text-xs text-cognitive-400 mb-1">Has Evidence</label>
                  <select
                    value={hasEvidence === null ? '' : hasEvidence.toString()}
                    onChange={(e) => setHasEvidence(e.target.value === '' ? null : e.target.value === 'true')}
                    className="input-field w-full"
                  >
                    <option value="">Any</option>
                    <option value="true">Yes</option>
                    <option value="false">No</option>
                  </select>
                </div>
              </div>
              
              <button
                type="submit"
                disabled={isLoading}
                className="btn-primary w-full flex items-center justify-center gap-2"
              >
                {isLoading ? (
                  <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                ) : (
                  <>
                    <Filter className="w-4 h-4" />
                    Run Query
                  </>
                )}
              </button>
            </div>
          )}
          
          {mode === 'graph' && (
            <div className="space-y-4">
              <div>
                <label className="block text-xs text-cognitive-400 mb-1">Start Node (Insight ID)</label>
                <input
                  type="text"
                  value={graphStartNode}
                  onChange={(e) => setGraphStartNode(e.target.value)}
                  placeholder="Enter insight ID to start traversal from..."
                  className="input-field w-full"
                />
              </div>
              
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs text-cognitive-400 mb-1">Direction</label>
                  <select
                    value={graphDirection}
                    onChange={(e) => setGraphDirection(e.target.value as any)}
                    className="input-field w-full"
                  >
                    <option value="both">Both (full graph)</option>
                    <option value="upstream">Upstream (dependencies)</option>
                    <option value="downstream">Downstream (dependents)</option>
                  </select>
                </div>
                
                <div>
                  <label className="block text-xs text-cognitive-400 mb-1">Max Depth: {graphMaxDepth}</label>
                  <input
                    type="range"
                    min="1"
                    max="10"
                    value={graphMaxDepth}
                    onChange={(e) => setGraphMaxDepth(parseInt(e.target.value))}
                    className="w-full"
                  />
                </div>
              </div>
              
              <button
                type="submit"
                disabled={!graphStartNode.trim() || isLoading}
                className="btn-primary w-full flex items-center justify-center gap-2"
              >
                {isLoading ? (
                  <div className="w-5 h-5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                ) : (
                  <>
                    <GitBranch className="w-4 h-4" />
                    Traverse Graph
                  </>
                )}
              </button>
            </div>
          )}
        </form>

        {/* Results */}
        {currentData && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="card mb-6"
          >
            <div className="flex items-center justify-between mb-4">
              <h2 className="font-display font-semibold text-lg text-white">
                {mode === 'ask' ? 'Answer' : 
                 mode === 'graph' ? `Graph Results (${currentData.node_count} nodes, ${currentData.edge_count} edges)` :
                 `Results (${currentData.result_count || currentData.results?.length || 0})`}
              </h2>
              
              {mode !== 'ask' && currentData.search_type && (
                <span className="text-xs text-cognitive-500">
                  Search type: {currentData.search_type}
                </span>
              )}
            </div>
            
            {mode === 'ask' && currentData.answer ? (
              <div className="space-y-4">
                {/* Confidence Summary */}
                {currentData.confidence_summary && (
                  <div className="flex items-center gap-4 p-3 bg-cognitive-800/50 rounded-lg">
                    <span className="text-xs text-cognitive-400">Source Confidence:</span>
                    <div className="flex items-center gap-3">
                      <div className="flex items-center gap-1">
                        <div className="w-2 h-2 rounded-full bg-green-500" />
                        <span className="text-xs text-green-400">
                          {currentData.confidence_summary.high} high
                        </span>
                      </div>
                      <div className="flex items-center gap-1">
                        <div className="w-2 h-2 rounded-full bg-yellow-500" />
                        <span className="text-xs text-yellow-400">
                          {currentData.confidence_summary.medium} medium
                        </span>
                      </div>
                      <div className="flex items-center gap-1">
                        <div className="w-2 h-2 rounded-full bg-red-500" />
                        <span className="text-xs text-red-400">
                          {currentData.confidence_summary.low} low
                        </span>
                      </div>
                    </div>
                    {currentData.source_count && (
                      <span className="text-xs text-cognitive-500 ml-auto">
                        {currentData.source_count} sources analyzed
                      </span>
                    )}
                  </div>
                )}
                
                {/* Answer */}
                <div className="prose prose-sm prose-invert max-w-none">
                  <ReactMarkdown>{currentData.answer}</ReactMarkdown>
                </div>
                
                {/* Conflicts Warning */}
                {currentData.conflicts?.length > 0 && (
                  <div className="p-3 bg-red-500/10 border border-red-500/30 rounded-lg">
                    <h3 className="text-sm font-medium text-red-300 mb-2 flex items-center gap-2">
                      <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
                      </svg>
                      Conflicting Information Detected
                    </h3>
                    <div className="space-y-2">
                      {currentData.conflicts.map((conflict: any, i: number) => (
                        <div key={i} className="text-sm text-red-200">
                          {conflict.description || (
                            <>
                              <span className="text-red-300">"{conflict.insight_a_statement}"</span>
                              <span className="text-red-400 mx-2">contradicts</span>
                              <span className="text-red-300">"{conflict.insight_b_statement}"</span>
                            </>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                
                {/* Follow-up Questions */}
                {currentData.follow_up_questions?.length > 0 && (
                  <div className="pt-4 border-t border-cognitive-800">
                    <h3 className="text-sm font-medium text-cognitive-300 mb-3">
                      Explore Further
                    </h3>
                    <div className="flex flex-wrap gap-2">
                      {currentData.follow_up_questions.map((q: string, i: number) => (
                        <button
                          key={i}
                          onClick={() => {
                            setQuery(q)
                            searchMutation.mutate(q)
                          }}
                          className="px-3 py-1.5 text-sm bg-accent-500/20 hover:bg-accent-500/30 text-accent-300 rounded-full transition-colors flex items-center gap-1"
                        >
                          <span>→</span>
                          <span>{q}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                
                {/* Citations */}
                {currentData.citations?.length > 0 && (
                  <div className="pt-4 border-t border-cognitive-800">
                    <h3 className="text-sm font-medium text-cognitive-300 mb-2">
                      Citations ({currentData.citations.length})
                    </h3>
                    <div className="space-y-2">
                      {currentData.citations.map((citation: any) => (
                        <div 
                          key={citation.index} 
                          className="text-sm p-3 bg-cognitive-800/50 rounded-lg cursor-pointer hover:bg-cognitive-800 transition-colors"
                          onClick={() => setSelectedInsightId(citation.id)}
                        >
                          <div className="flex items-center justify-between mb-1">
                            <div className="flex items-center gap-2">
                              <span className="text-accent-400 font-medium">[{citation.index}]</span>
                              <span className={clsx(
                                'px-1.5 py-0.5 rounded text-xs',
                                citation.kind === 'decision' ? 'bg-purple-500/20 text-purple-300' :
                                citation.kind === 'constraint' ? 'bg-red-500/20 text-red-300' :
                                citation.kind === 'risk' ? 'bg-orange-500/20 text-orange-300' :
                                citation.kind === 'hypothesis' ? 'bg-blue-500/20 text-blue-300' :
                                'bg-cognitive-700 text-cognitive-300'
                              )}>
                                {citation.kind || citation.type}
                              </span>
                            </div>
                            <div className="flex items-center gap-2">
                              {citation.confidence && (
                                <div className="flex items-center gap-1">
                                  <div 
                                    className={clsx(
                                      'w-1.5 h-1.5 rounded-full',
                                      citation.confidence >= 0.8 ? 'bg-green-500' :
                                      citation.confidence >= 0.5 ? 'bg-yellow-500' : 'bg-red-500'
                                    )}
                                  />
                                  <span className="text-xs text-cognitive-500">
                                    {(citation.confidence * 100).toFixed(0)}%
                                  </span>
                                </div>
                              )}
                              {citation.score && (
                                <span className="text-xs text-cognitive-500">
                                  relevance: {(citation.score * 100).toFixed(0)}%
                                </span>
                              )}
                            </div>
                          </div>
                          <div className="text-cognitive-300 prose prose-sm prose-invert max-w-none">
                            <ReactMarkdown>{citation.content}</ReactMarkdown>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : mode === 'graph' ? (
              <div className="space-y-4">
                {/* Graph nodes */}
                <div>
                  <h3 className="text-sm font-medium text-cognitive-300 mb-2">Nodes</h3>
                  <div className="space-y-2 max-h-96 overflow-y-auto">
                    {currentData.nodes?.map((node: any) => (
                      <div
                        key={node.id}
                        className={clsx(
                          'p-3 rounded-lg cursor-pointer transition-colors',
                          node.depth === 0 ? 'bg-accent-500/20 border border-accent-500' : 'bg-cognitive-800/50 hover:bg-cognitive-800'
                        )}
                        onClick={() => setSelectedInsightId(node.id)}
                      >
                        <div className="flex items-center gap-2 mb-1">
                          <span className={clsx(
                            'px-2 py-0.5 rounded text-xs font-medium',
                            node.kind === 'decision' ? 'bg-purple-500/20 text-purple-300' :
                            node.kind === 'constraint' ? 'bg-red-500/20 text-red-300' :
                            'bg-blue-500/20 text-blue-300'
                          )}>
                            {node.kind}
                          </span>
                          <span className="text-xs text-cognitive-500">depth: {node.depth}</span>
                          <span className="text-xs text-cognitive-500">{(node.confidence * 100).toFixed(0)}%</span>
                        </div>
                        <div className="text-sm text-cognitive-300 prose prose-sm prose-invert max-w-none">
                          <ReactMarkdown>{node.statement}</ReactMarkdown>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
                
                {/* Graph edges */}
                {currentData.edges?.length > 0 && (
                  <div>
                    <h3 className="text-sm font-medium text-cognitive-300 mb-2">Edges</h3>
                    <div className="space-y-1 max-h-48 overflow-y-auto">
                      {currentData.edges?.map((edge: any, i: number) => (
                        <div key={i} className="text-xs text-cognitive-400 flex items-center gap-2">
                          <code className="text-cognitive-500">{edge.from.slice(-8)}</code>
                          <span className="text-accent-400">→ {edge.relation} →</span>
                          <code className="text-cognitive-500">{edge.to.slice(-8)}</code>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <div className="space-y-3">
                {(currentData.results || []).map((result: any, i: number) => (
                  <motion.div
                    key={result.id}
                    initial={{ opacity: 0, x: -10 }}
                    animate={{ opacity: 1, x: 0 }}
                    transition={{ delay: i * 0.03 }}
                    className="p-3 bg-cognitive-800/50 rounded-lg cursor-pointer hover:bg-cognitive-800 transition-colors"
                    onClick={() => setSelectedInsightId(result.id)}
                  >
                    <div className="flex items-start justify-between mb-2">
                      <div className="flex items-center gap-2">
                        <span className={clsx(
                          'px-2 py-0.5 rounded text-xs font-medium',
                          result.type === 'insight' ? 'bg-yellow-500/20 text-yellow-300' : 'bg-blue-500/20 text-blue-300'
                        )}>
                          {result.type}
                        </span>
                        {result.metadata?.kind && (
                          <span className="text-xs text-cognitive-500 capitalize">{result.metadata.kind}</span>
                        )}
                        {result.metadata?.status && (
                          <span className={clsx(
                            'text-xs',
                            result.metadata.status === 'accepted' ? 'text-green-400' :
                            result.metadata.status === 'superseded' ? 'text-gray-400' : 'text-yellow-400'
                          )}>
                            {result.metadata.status}
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-2">
                        {result.component_scores && (
                          <div className="text-xs text-cognitive-500">
                            V:{(result.component_scores.vector * 100).toFixed(0)}
                            K:{(result.component_scores.keyword * 100).toFixed(0)}
                            S:{(result.component_scores.structured * 100).toFixed(0)}
                          </div>
                        )}
                        <span className="text-xs text-cognitive-500">
                          {(result.score * 100).toFixed(0)}%
                        </span>
                      </div>
                    </div>
                    <div className="text-sm text-cognitive-300 prose prose-sm prose-invert max-w-none">
                      <ReactMarkdown>{result.content}</ReactMarkdown>
                    </div>
                    <div className="flex items-center gap-2 mt-2">
                      <Link className="w-3 h-3 text-cognitive-500" />
                      <span className="text-xs text-cognitive-500">{result.id}</span>
                    </div>
                  </motion.div>
                ))}
                
                {(currentData.results || []).length === 0 && (
                  <p className="text-cognitive-400 text-center py-4">No results found</p>
                )}
              </div>
            )}
          </motion.div>
        )}

        {/* Cross-Run Insights */}
        <div className="grid grid-cols-2 gap-6">
          {/* Constraints */}
          <div className="card">
            <h2 className="font-display font-semibold text-lg text-white mb-4 flex items-center gap-2">
              <Lightbulb className="w-5 h-5 text-accent-400" />
              Recent Constraints
            </h2>
            
            {allConstraints?.constraints?.length > 0 ? (
              <div className="space-y-3 max-h-96 overflow-y-auto">
                {allConstraints.constraints.slice(0, 10).map((c: any) => (
                  <div 
                    key={c.insight_id} 
                    className="p-3 bg-cognitive-800/50 rounded-lg cursor-pointer hover:bg-cognitive-800"
                    onClick={() => setSelectedInsightId(c.insight_id)}
                  >
                    <div className="text-sm text-cognitive-300 prose prose-sm prose-invert max-w-none">
                      <ReactMarkdown>{c.statement}</ReactMarkdown>
                    </div>
                    <span className="text-xs text-cognitive-500 mt-1 inline-block">
                      {new Date(c.created_at).toLocaleDateString()}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-cognitive-500 text-sm">No constraints yet</p>
            )}
          </div>

          {/* Decisions */}
          <div className="card">
            <h2 className="font-display font-semibold text-lg text-white mb-4 flex items-center gap-2">
              <FileText className="w-5 h-5 text-purple-400" />
              Recent Decisions
            </h2>
            
            {allDecisions?.decisions?.length > 0 ? (
              <div className="space-y-3 max-h-96 overflow-y-auto">
                {allDecisions.decisions.slice(0, 10).map((d: any) => (
                  <div 
                    key={d.insight_id} 
                    className="p-3 bg-cognitive-800/50 rounded-lg cursor-pointer hover:bg-cognitive-800"
                    onClick={() => setSelectedInsightId(d.insight_id)}
                  >
                    <div className="text-sm text-cognitive-300 prose prose-sm prose-invert max-w-none">
                      <ReactMarkdown>{d.statement}</ReactMarkdown>
                    </div>
                    <div className="flex items-center justify-between mt-1">
                      <span className="text-xs text-cognitive-500">
                        {new Date(d.created_at).toLocaleDateString()}
                      </span>
                      <span className="text-xs text-green-400">
                        {(d.confidence * 100).toFixed(0)}% confidence
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-cognitive-500 text-sm">No decisions yet</p>
            )}
          </div>
        </div>
      </div>
      
      {/* Provenance Panel */}
      <AnimatePresence>
        {selectedInsightId && (
          <motion.div
            initial={{ opacity: 0, x: 20 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: 20 }}
            className="col-span-5"
          >
            <ProvenancePanel 
              insightId={selectedInsightId} 
              onClose={() => setSelectedInsightId(null)}
            />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
