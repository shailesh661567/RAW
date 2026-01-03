import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { provenanceApi } from '../api/client'
import {
  ChevronRight, ChevronDown, AlertTriangle, CheckCircle,
  Link, FileText, Layers, HelpCircle, X
} from 'lucide-react'
import { motion, AnimatePresence } from 'framer-motion'
import clsx from 'clsx'

interface ProvenancePanelProps {
  insightId: string
  onClose?: () => void
}

interface ChainNode {
  insight_id: string
  kind: string
  statement: string
  confidence: number
  status: string
  step: {
    step_id: string
    mode_name: string
    stage_number: number
  } | null
  evidence: any[]
  upstream: {
    relation: string
    chain: ChainNode
  }[]
  depth: number
}

function ChainNodeView({ node, isRoot = false }: { node: ChainNode; isRoot?: boolean }) {
  const [expanded, setExpanded] = useState(isRoot)
  const hasUpstream = node.upstream && node.upstream.length > 0
  
  return (
    <div className={clsx('relative', !isRoot && 'ml-6 mt-2')}>
      {/* Connection line */}
      {!isRoot && (
        <div className="absolute left-[-12px] top-0 bottom-0 w-px bg-cognitive-700" />
      )}
      
      <div className={clsx(
        'p-3 rounded-lg border transition-colors',
        isRoot ? 'bg-accent-500/10 border-accent-500' : 'bg-cognitive-800 border-cognitive-700'
      )}>
        {/* Header */}
        <div className="flex items-start gap-2">
          {hasUpstream && (
            <button
              onClick={() => setExpanded(!expanded)}
              className="p-0.5 hover:bg-cognitive-700 rounded"
            >
              {expanded ? (
                <ChevronDown className="w-4 h-4 text-cognitive-400" />
              ) : (
                <ChevronRight className="w-4 h-4 text-cognitive-400" />
              )}
            </button>
          )}
          
          <div className="flex-1 min-w-0">
            {/* Kind and Status */}
            <div className="flex items-center gap-2 mb-1">
              <span className={clsx(
                'px-2 py-0.5 rounded text-xs font-medium',
                node.kind === 'decision' ? 'bg-purple-500/20 text-purple-300' :
                node.kind === 'constraint' ? 'bg-red-500/20 text-red-300' :
                node.kind === 'hypothesis' ? 'bg-blue-500/20 text-blue-300' :
                node.kind === 'risk' ? 'bg-orange-500/20 text-orange-300' :
                'bg-gray-500/20 text-gray-300'
              )}>
                {node.kind}
              </span>
              
              {node.status === 'accepted' && (
                <CheckCircle className="w-3 h-3 text-green-400" />
              )}
              {node.status === 'superseded' && (
                <AlertTriangle className="w-3 h-3 text-yellow-400" />
              )}
              
              <span className="text-xs text-cognitive-500">
                {(node.confidence * 100).toFixed(0)}% confidence
              </span>
            </div>
            
            {/* Statement */}
            <p className="text-sm text-white">{node.statement}</p>
            
            {/* Source */}
            {node.step && (
              <div className="flex items-center gap-2 mt-2 text-xs text-cognitive-400">
                <Layers className="w-3 h-3" />
                <span>{node.step.mode_name.replace(' Mode', '')}</span>
                <span>•</span>
                <span>Stage {node.step.stage_number}</span>
              </div>
            )}
            
            {/* Evidence */}
            {node.evidence && node.evidence.length > 0 && (
              <div className="mt-2 space-y-1">
                <div className="flex items-center gap-1 text-xs text-cognitive-400">
                  <FileText className="w-3 h-3" />
                  <span>{node.evidence.length} evidence items</span>
                </div>
                {node.evidence.slice(0, 2).map((ev, i) => (
                  <div key={i} className="text-xs text-cognitive-500 pl-4 truncate">
                    "{ev.excerpt?.slice(0, 100)}..."
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
      
      {/* Upstream nodes */}
      <AnimatePresence>
        {expanded && hasUpstream && (
          <motion.div
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className="overflow-hidden"
          >
            {node.upstream.map((up, i) => (
              <div key={i} className="mt-2">
                <div className="text-xs text-cognitive-500 ml-6 mb-1 flex items-center gap-1">
                  <Link className="w-3 h-3" />
                  {up.relation.replace('_', ' ')}
                </div>
                <ChainNodeView node={up.chain} />
              </div>
            ))}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

export default function ProvenancePanel({ insightId, onClose }: ProvenancePanelProps) {
  // Fetch provenance chain
  const { data: chainData, isLoading: chainLoading } = useQuery({
    queryKey: ['provenance-chain', insightId],
    queryFn: () => provenanceApi.getChain(insightId),
    enabled: !!insightId,
  })
  
  // Fetch strength analysis
  const { data: strengthData, isLoading: strengthLoading } = useQuery({
    queryKey: ['provenance-strength', insightId],
    queryFn: () => provenanceApi.getStrength(insightId),
    enabled: !!insightId,
  })
  
  // Fetch impact analysis
  const { data: impactData } = useQuery({
    queryKey: ['provenance-impact', insightId],
    queryFn: () => provenanceApi.getImpact(insightId),
    enabled: !!insightId,
  })
  
  const isLoading = chainLoading || strengthLoading
  
  return (
    <div className="bg-cognitive-900 border border-cognitive-700 rounded-xl overflow-hidden">
      {/* Header */}
      <div className="p-4 border-b border-cognitive-700 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <HelpCircle className="w-5 h-5 text-accent-400" />
          <h3 className="font-display font-semibold text-white">Show Me Why</h3>
        </div>
        {onClose && (
          <button onClick={onClose} className="p-1 hover:bg-cognitive-800 rounded">
            <X className="w-4 h-4 text-cognitive-400" />
          </button>
        )}
      </div>
      
      <div className="p-4 space-y-4">
        {isLoading ? (
          <div className="flex items-center justify-center py-8">
            <div className="animate-spin w-6 h-6 border-2 border-accent-500 border-t-transparent rounded-full" />
          </div>
        ) : (
          <>
            {/* Strength Analysis */}
            {strengthData && (
              <div className="space-y-3">
                <h4 className="text-sm font-medium text-cognitive-300">Chain Strength</h4>
                
                <div className="flex items-center gap-4">
                  <div className={clsx(
                    'px-3 py-2 rounded-lg text-center',
                    strengthData.overall_strength === 'strong' ? 'bg-green-500/20 border border-green-500' :
                    strengthData.overall_strength === 'moderate' ? 'bg-yellow-500/20 border border-yellow-500' :
                    'bg-red-500/20 border border-red-500'
                  )}>
                    <div className={clsx(
                      'text-lg font-bold uppercase',
                      strengthData.overall_strength === 'strong' ? 'text-green-400' :
                      strengthData.overall_strength === 'moderate' ? 'text-yellow-400' :
                      'text-red-400'
                    )}>
                      {strengthData.overall_strength}
                    </div>
                    <div className="text-xs text-cognitive-400">Overall</div>
                  </div>
                  
                  <div className="flex-1 grid grid-cols-3 gap-2">
                    <div className="text-center">
                      <div className="text-lg font-medium text-white">{strengthData.evidence_count}</div>
                      <div className="text-xs text-cognitive-400">Evidence</div>
                    </div>
                    <div className="text-center">
                      <div className="text-lg font-medium text-white">{strengthData.dependency_depth}</div>
                      <div className="text-xs text-cognitive-400">Depth</div>
                    </div>
                    <div className="text-center">
                      <div className="text-lg font-medium text-white">
                        {(strengthData.chain_confidence * 100).toFixed(0)}%
                      </div>
                      <div className="text-xs text-cognitive-400">Confidence</div>
                    </div>
                  </div>
                </div>
                
                {/* Issues */}
                {strengthData.issues && strengthData.issues.length > 0 && (
                  <div className="space-y-2">
                    <h5 className="text-xs font-medium text-cognitive-400">Issues Found</h5>
                    {strengthData.issues.map((issue: any, i: number) => (
                      <div
                        key={i}
                        className={clsx(
                          'p-2 rounded text-sm flex items-start gap-2',
                          issue.severity === 'high' ? 'bg-red-500/10 text-red-300' :
                          'bg-yellow-500/10 text-yellow-300'
                        )}
                      >
                        <AlertTriangle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                        <span>{issue.message}</span>
                      </div>
                    ))}
                  </div>
                )}
                
                {/* Recommendations */}
                {strengthData.recommendations && strengthData.recommendations.length > 0 && (
                  <div className="space-y-1">
                    <h5 className="text-xs font-medium text-cognitive-400">Recommendations</h5>
                    {strengthData.recommendations.map((rec: string, i: number) => (
                      <div key={i} className="text-sm text-cognitive-300 flex items-start gap-2">
                        <CheckCircle className="w-4 h-4 text-green-400 flex-shrink-0 mt-0.5" />
                        <span>{rec}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
            
            {/* Impact Analysis */}
            {impactData && (
              <div className="space-y-2 pt-4 border-t border-cognitive-700">
                <h4 className="text-sm font-medium text-cognitive-300">Impact if Changed</h4>
                <p className="text-sm text-cognitive-400">{impactData.summary}</p>
                
                <div className="flex items-center gap-4 text-sm">
                  <div className="flex items-center gap-1">
                    <span className="text-cognitive-400">Cascade risk:</span>
                    <span className={clsx(
                      'px-2 py-0.5 rounded text-xs font-medium',
                      impactData.cascade_risk === 'high' ? 'bg-red-500/20 text-red-400' :
                      impactData.cascade_risk === 'medium' ? 'bg-yellow-500/20 text-yellow-400' :
                      'bg-green-500/20 text-green-400'
                    )}>
                      {impactData.cascade_risk}
                    </span>
                  </div>
                </div>
              </div>
            )}
            
            {/* Provenance Chain */}
            {chainData?.chain && (
              <div className="pt-4 border-t border-cognitive-700">
                <h4 className="text-sm font-medium text-cognitive-300 mb-3">Reasoning Chain</h4>
                <div className="max-h-96 overflow-y-auto">
                  <ChainNodeView node={chainData.chain} isRoot />
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  )
}



