import { useState, useCallback, useMemo, useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
  ReactFlow,
  MiniMap,
  Controls,
  Background,
  useNodesState,
  useEdgesState,
  Node,
  Edge,
  MarkerType,
  Panel,
  useReactFlow,
  ReactFlowProvider,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import dagre from '@dagrejs/dagre'
import { graphApi, runsApi } from '../api/client'
import { 
  GitFork, X, Layers, FileText, Lightbulb, 
  CheckCircle, ArrowRight, LayoutGrid, Filter,
  Eye, EyeOff, RefreshCw, ZoomIn
} from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import { motion, AnimatePresence } from 'framer-motion'
import clsx from 'clsx'

// Custom node colors by type
const NODE_COLORS = {
  step: {
    bg: 'bg-blue-500/20',
    border: 'border-blue-500',
    text: 'text-blue-300',
    color: '#3b82f6',
  },
  artifact: {
    bg: 'bg-green-500/20',
    border: 'border-green-500',
    text: 'text-green-300',
    color: '#10b981',
  },
  insight: {
    bg: 'bg-yellow-500/20',
    border: 'border-yellow-500',
    text: 'text-yellow-300',
    color: '#eab308',
  },
  decision: {
    bg: 'bg-purple-500/20',
    border: 'border-purple-500',
    text: 'text-purple-300',
    color: '#a855f7',
  },
}

// Mode colors for step nodes
const MODE_COLORS: Record<string, string> = {
  'Critical MET': '#ef4444',
  'Strategic Operator': '#f59e0b',
  'Frontier Research': '#10b981',
  'Founder Hard-Truth': '#ec4899',
  'Brutally Honest Performance': '#8b5cf6',
  'Anti-Self-Sabotage': '#06b6d4',
  'Systems Architect': '#3b82f6',
  'High-Rigor Writing': '#84cc16',
  'High-Rigor Technical': '#6366f1',
  'Decision Clarity': '#f97316',
  'Behavioral Economist': '#14b8a6',
  'Product Strategy': '#a855f7',
}

// Edge colors by relation type
const EDGE_COLORS: Record<string, { stroke: string; label: string }> = {
  'followed_by': { stroke: '#6366f1', label: 'then' },
  'produced': { stroke: '#3b82f6', label: 'produced' },
  'extracted': { stroke: '#eab308', label: 'extracted' },
  'supports': { stroke: '#10b981', label: 'supports' },
  'contradicts': { stroke: '#ef4444', label: 'contradicts' },
  'depends_on': { stroke: '#f59e0b', label: 'depends on' },
  'derived_from': { stroke: '#f59e0b', label: 'derived from' },
  'blocks': { stroke: '#ef4444', label: 'blocks' },
  'enables': { stroke: '#10b981', label: 'enables' },
  'causes': { stroke: '#f97316', label: 'causes' },
  'mitigates': { stroke: '#06b6d4', label: 'mitigates' },
}

// Custom node component
function CustomNode({ data, selected }: { data: any; selected: boolean }) {
  const colors = NODE_COLORS[data.nodeType as keyof typeof NODE_COLORS] || NODE_COLORS.step
  const modeColor = data.mode_name ? MODE_COLORS[data.mode_name.replace(' Mode', '')] : undefined
  
  return (
    <div
      className={clsx(
        'px-3 py-2 rounded-lg border-2 min-w-[150px] max-w-[250px] transition-all cursor-pointer',
        colors.bg,
        colors.border,
        selected && 'ring-2 ring-white ring-offset-2 ring-offset-cognitive-900',
        'hover:shadow-lg hover:scale-105'
      )}
      style={modeColor ? { borderColor: modeColor } : undefined}
    >
      <div className="flex items-center gap-2 mb-1">
        {data.nodeType === 'step' && <Layers className="w-4 h-4" style={{ color: modeColor }} />}
        {data.nodeType === 'artifact' && <FileText className="w-4 h-4 text-green-400" />}
        {data.nodeType === 'insight' && <Lightbulb className="w-4 h-4 text-yellow-400" />}
        {data.nodeType === 'decision' && <CheckCircle className="w-4 h-4 text-purple-400" />}
        <span className={clsx('text-xs font-medium uppercase', colors.text)}>
          {data.nodeType}
        </span>
        {data.kind && (
          <span className="text-xs text-cognitive-400">({data.kind})</span>
        )}
      </div>
      <div className="text-sm text-white font-medium truncate">
        {data.label}
      </div>
      {data.stage_number && (
        <div className="text-xs text-cognitive-400 mt-1">
          Stage {data.stage_number}
        </div>
      )}
      {data.confidence !== undefined && (
        <div className="flex items-center gap-1 mt-1">
          <div 
            className="h-1 rounded-full bg-cognitive-700 flex-1"
            title={`${(data.confidence * 100).toFixed(0)}% confidence`}
          >
            <div 
              className={clsx(
                'h-full rounded-full',
                data.confidence >= 0.8 ? 'bg-green-500' :
                data.confidence >= 0.5 ? 'bg-yellow-500' : 'bg-red-500'
              )}
              style={{ width: `${data.confidence * 100}%` }}
            />
          </div>
          <span className="text-xs text-cognitive-400">
            {(data.confidence * 100).toFixed(0)}%
          </span>
        </div>
      )}
    </div>
  )
}

const nodeTypes = {
  custom: CustomNode,
}

// Layout direction type
type LayoutDirection = 'TB' | 'LR' | 'BT' | 'RL'

// Apply dagre layout to nodes and edges
function getLayoutedElements(
  nodes: Node[],
  edges: Edge[],
  direction: LayoutDirection = 'TB'
): { nodes: Node[]; edges: Edge[] } {
  const dagreGraph = new dagre.graphlib.Graph()
  dagreGraph.setDefaultEdgeLabel(() => ({}))

  const nodeWidth = 200
  const nodeHeight = 80

  dagreGraph.setGraph({ 
    rankdir: direction,
    nodesep: 60,
    ranksep: 100,
    edgesep: 30,
    marginx: 50,
    marginy: 50,
  })

  nodes.forEach((node) => {
    dagreGraph.setNode(node.id, { width: nodeWidth, height: nodeHeight })
  })

  edges.forEach((edge) => {
    dagreGraph.setEdge(edge.source, edge.target)
  })

  dagre.layout(dagreGraph)

  const layoutedNodes = nodes.map((node) => {
    const nodeWithPosition = dagreGraph.node(node.id)
    return {
      ...node,
      position: {
        x: nodeWithPosition.x - nodeWidth / 2,
        y: nodeWithPosition.y - nodeHeight / 2,
      },
    }
  })

  return { nodes: layoutedNodes, edges }
}

// Get edge style by relation type
function getEdgeStyle(relation: string) {
  const config = EDGE_COLORS[relation] || { stroke: '#64748b', label: relation }
  return {
    stroke: config.stroke,
    strokeWidth: relation === 'followed_by' ? 3 : 2,
    strokeDasharray: relation === 'supports' || relation === 'enables' ? '5,5' : undefined,
  }
}

function MapViewInner() {
  const { runId } = useParams<{ runId: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { fitView } = useReactFlow()
  
  const [selectedNode, setSelectedNode] = useState<string | null>(null)
  const [showDetail, setShowDetail] = useState(false)
  const [nodes, setNodes, onNodesChange] = useNodesState([])
  const [edges, setEdges, onEdgesChange] = useEdgesState([])
  
  // Layout and filter state
  const [layoutDirection, setLayoutDirection] = useState<LayoutDirection>('TB')
  const [showSteps, setShowSteps] = useState(true)
  const [showArtifacts, setShowArtifacts] = useState(false) // Start hidden for cleaner view
  const [showInsights, setShowInsights] = useState(true)
  const [showDecisions, setShowDecisions] = useState(true)
  const [showFilters, setShowFilters] = useState(false)
  
  // Fetch graph data
  const { data: graphData, isLoading, refetch } = useQuery({
    queryKey: ['graph', runId],
    queryFn: () => graphApi.getRunGraph(runId!, showArtifacts, showInsights, showDecisions),
    enabled: !!runId,
  })
  
  // Fetch run info
  const { data: run } = useQuery({
    queryKey: ['run', runId],
    queryFn: () => runsApi.get(runId!),
    enabled: !!runId,
  })
  
  // Fetch node detail
  const { data: nodeDetail } = useQuery({
    queryKey: ['nodeDetail', runId, selectedNode],
    queryFn: () => graphApi.getNodeDetail(runId!, selectedNode!),
    enabled: !!runId && !!selectedNode,
  })
  
  // Fork mutation
  const forkMutation = useMutation({
    mutationFn: ({ nodeId, title }: { nodeId: string; title: string }) =>
      graphApi.forkFromNode(runId!, nodeId, title),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ['runs'] })
      navigate(`/map/${data.forked_run_id}`)
    },
  })
  
  // Convert API data to React Flow format with dagre layout
  useEffect(() => {
    if (!graphData) return
    
    const flowNodes: Node[] = []
    const flowEdges: Edge[] = []
    
    // Filter nodes based on visibility settings
    const filteredNodes = graphData.nodes.filter((node: any) => {
      if (node.type === 'step') return showSteps
      if (node.type === 'artifact') return showArtifacts
      if (node.type === 'insight') return showInsights
      if (node.type === 'decision') return showDecisions
      return true
    })
    
    const visibleNodeIds = new Set(filteredNodes.map((n: any) => n.id))
    
    // Create React Flow nodes
    filteredNodes.forEach((node: any) => {
      flowNodes.push({
        id: node.id,
        type: 'custom',
        position: { x: 0, y: 0 }, // Will be set by dagre
        data: {
          ...node.data,
          label: node.label,
          nodeType: node.type,
          kind: node.data?.kind,
        },
      })
    })
    
    // Filter edges to only include visible nodes
    const filteredEdges = graphData.edges.filter((edge: any) => 
      visibleNodeIds.has(edge.source) && visibleNodeIds.has(edge.target)
    )
    
    // Create React Flow edges
    filteredEdges.forEach((edge: any, index: number) => {
      const style = getEdgeStyle(edge.relation_type)
      const edgeConfig = EDGE_COLORS[edge.relation_type] || { stroke: '#64748b', label: edge.relation_type }
      
      flowEdges.push({
        id: edge.id || `edge-${index}`,
        source: edge.source,
        target: edge.target,
        label: edgeConfig.label,
        type: 'smoothstep',
        animated: edge.relation_type === 'followed_by' || edge.relation_type === 'contradicts',
        markerEnd: { type: MarkerType.ArrowClosed, color: style.stroke },
        style,
        labelStyle: { fill: '#94a3b8', fontSize: 10, fontWeight: 500 },
        labelBgStyle: { fill: '#1e293b', fillOpacity: 0.9 },
        labelBgPadding: [4, 2] as [number, number],
      })
    })
    
    // Apply dagre layout
    if (flowNodes.length > 0) {
      const { nodes: layoutedNodes, edges: layoutedEdges } = getLayoutedElements(
        flowNodes,
        flowEdges,
        layoutDirection
      )
      setNodes(layoutedNodes)
      setEdges(layoutedEdges)
      
      // Fit view after layout
      setTimeout(() => fitView({ padding: 0.1 }), 100)
    } else {
      setNodes([])
      setEdges([])
    }
  }, [graphData, layoutDirection, showSteps, showArtifacts, showInsights, showDecisions, setNodes, setEdges, fitView])
  
  const onNodeClick = useCallback((_: any, node: Node) => {
    setSelectedNode(node.id)
    setShowDetail(true)
  }, [])
  
  const handleFork = () => {
    if (!selectedNode) return
    const title = prompt('Enter title for forked run:', `Fork from ${run?.title}`)
    if (title) {
      forkMutation.mutate({ nodeId: selectedNode, title })
    }
  }
  
  const cycleLayout = () => {
    const directions: LayoutDirection[] = ['TB', 'LR', 'BT', 'RL']
    const currentIndex = directions.indexOf(layoutDirection)
    setLayoutDirection(directions[(currentIndex + 1) % directions.length])
  }
  
  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-[calc(100vh-200px)]">
        <div className="animate-spin w-8 h-8 border-2 border-accent-500 border-t-transparent rounded-full" />
      </div>
    )
  }
  
  return (
    <div className="h-[calc(100vh-120px)]">
      {/* Header */}
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h1 className="font-display text-2xl font-bold text-white">
            Knowledge Graph: {run?.title}
          </h1>
          <p className="text-cognitive-400 text-sm">
            {nodes.length} nodes, {edges.length} relationships • Click nodes to explore
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => setShowFilters(!showFilters)}
            className={clsx(
              "btn-secondary text-sm",
              showFilters && "bg-accent-500/20 border-accent-500"
            )}
          >
            <Filter className="w-4 h-4 mr-1" />
            Filters
          </button>
          <button
            onClick={cycleLayout}
            className="btn-secondary text-sm"
            title={`Layout: ${layoutDirection}`}
          >
            <LayoutGrid className="w-4 h-4 mr-1" />
            {layoutDirection}
          </button>
          <button
            onClick={() => refetch()}
            className="btn-secondary text-sm"
          >
            <RefreshCw className="w-4 h-4" />
          </button>
          <button
            onClick={() => navigate(`/run/${runId}`)}
            className="btn-secondary text-sm"
          >
            <ArrowRight className="w-4 h-4 mr-1" />
            Run Detail
          </button>
        </div>
      </div>
      
      {/* Filter Panel */}
      <AnimatePresence>
        {showFilters && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            className="mb-4 overflow-hidden"
          >
            <div className="card flex items-center gap-6">
              <span className="text-sm text-cognitive-400">Show:</span>
              
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={showSteps}
                  onChange={(e) => setShowSteps(e.target.checked)}
                  className="w-4 h-4 rounded border-cognitive-600 bg-cognitive-800 text-blue-500"
                />
                <Layers className="w-4 h-4 text-blue-400" />
                <span className="text-sm text-cognitive-300">Steps</span>
              </label>
              
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={showArtifacts}
                  onChange={(e) => setShowArtifacts(e.target.checked)}
                  className="w-4 h-4 rounded border-cognitive-600 bg-cognitive-800 text-green-500"
                />
                <FileText className="w-4 h-4 text-green-400" />
                <span className="text-sm text-cognitive-300">Artifacts</span>
              </label>
              
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={showInsights}
                  onChange={(e) => setShowInsights(e.target.checked)}
                  className="w-4 h-4 rounded border-cognitive-600 bg-cognitive-800 text-yellow-500"
                />
                <Lightbulb className="w-4 h-4 text-yellow-400" />
                <span className="text-sm text-cognitive-300">Insights</span>
              </label>
              
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={showDecisions}
                  onChange={(e) => setShowDecisions(e.target.checked)}
                  className="w-4 h-4 rounded border-cognitive-600 bg-cognitive-800 text-purple-500"
                />
                <CheckCircle className="w-4 h-4 text-purple-400" />
                <span className="text-sm text-cognitive-300">Decisions</span>
              </label>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
      
      {/* Main Graph Area */}
      <div className="h-[calc(100%-80px)] rounded-xl overflow-hidden border border-cognitive-800 bg-cognitive-950">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onNodeClick={onNodeClick}
          nodeTypes={nodeTypes}
          fitView
          minZoom={0.1}
          maxZoom={2}
          defaultViewport={{ x: 0, y: 0, zoom: 0.8 }}
        >
          <Background color="#374151" gap={20} />
          <Controls className="bg-cognitive-800 border-cognitive-700" />
          <MiniMap 
            className="bg-cognitive-900 border-cognitive-700"
            nodeColor={(node) => {
              const colors = NODE_COLORS[node.data?.nodeType as keyof typeof NODE_COLORS]
              return colors?.color || '#64748b'
            }}
            maskColor="rgba(0,0,0,0.8)"
          />
          
          {/* Legend */}
          <Panel position="top-left" className="bg-cognitive-900/95 p-3 rounded-lg border border-cognitive-700">
            <div className="text-xs text-cognitive-400 mb-2 font-medium">Node Types</div>
            <div className="space-y-1.5">
              <div className="flex items-center gap-2">
                <div className="w-3 h-3 rounded bg-blue-500" />
                <span className="text-xs text-cognitive-300">Step</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="w-3 h-3 rounded bg-green-500" />
                <span className="text-xs text-cognitive-300">Artifact</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="w-3 h-3 rounded bg-yellow-500" />
                <span className="text-xs text-cognitive-300">Insight</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="w-3 h-3 rounded bg-purple-500" />
                <span className="text-xs text-cognitive-300">Decision</span>
              </div>
            </div>
            
            <div className="text-xs text-cognitive-400 mt-3 mb-2 font-medium">Edge Types</div>
            <div className="space-y-1.5">
              <div className="flex items-center gap-2">
                <div className="w-6 h-0.5 bg-green-500" />
                <span className="text-xs text-cognitive-300">supports</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="w-6 h-0.5 bg-red-500" />
                <span className="text-xs text-cognitive-300">contradicts</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="w-6 h-0.5 bg-indigo-500" />
                <span className="text-xs text-cognitive-300">flow</span>
              </div>
            </div>
          </Panel>
          
          {/* Stats Panel */}
          <Panel position="top-right" className="bg-cognitive-900/95 p-3 rounded-lg border border-cognitive-700">
            <div className="text-xs text-cognitive-400 mb-2 font-medium">Graph Stats</div>
            <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
              <span className="text-cognitive-400">Nodes:</span>
              <span className="text-white font-medium">{nodes.length}</span>
              <span className="text-cognitive-400">Edges:</span>
              <span className="text-white font-medium">{edges.length}</span>
              <span className="text-cognitive-400">Layout:</span>
              <span className="text-white font-medium">{layoutDirection}</span>
            </div>
          </Panel>
        </ReactFlow>
      </div>
      
      {/* Detail Panel */}
      <AnimatePresence>
        {showDetail && nodeDetail && (
          <motion.div
            initial={{ x: 400, opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: 400, opacity: 0 }}
            className="fixed right-0 top-0 h-full w-96 bg-cognitive-900 border-l border-cognitive-700 shadow-2xl z-50 overflow-y-auto"
          >
            <div className="p-4">
              {/* Header */}
              <div className="flex items-center justify-between mb-4">
                <h2 className="font-display font-semibold text-lg text-white">
                  Node Details
                </h2>
                <button
                  onClick={() => setShowDetail(false)}
                  className="p-1 hover:bg-cognitive-800 rounded"
                >
                  <X className="w-5 h-5 text-cognitive-400" />
                </button>
              </div>
              
              {/* Node Info */}
              <div className="space-y-4">
                <div>
                  <span className="text-xs text-cognitive-500 uppercase">Type</span>
                  <p className="text-white font-medium capitalize">{nodeDetail.type}</p>
                </div>
                
                <div>
                  <span className="text-xs text-cognitive-500 uppercase">Label</span>
                  <div className="text-white prose prose-sm prose-invert max-w-none">
                    <ReactMarkdown>{nodeDetail.label}</ReactMarkdown>
                  </div>
                </div>
                
                {/* Inputs */}
                {nodeDetail.inputs?.length > 0 && (
                  <div>
                    <span className="text-xs text-cognitive-500 uppercase mb-2 block">
                      Inputs ({nodeDetail.inputs.length})
                    </span>
                    <div className="space-y-2 max-h-40 overflow-y-auto">
                      {nodeDetail.inputs.map((input: any, i: number) => (
                        <div key={i} className="p-2 bg-cognitive-800 rounded text-sm">
                          <span className="text-cognitive-400">{input.type}:</span>{' '}
                          <span className="text-white">{input.name || input.excerpt || input.id}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                
                {/* Outputs */}
                {nodeDetail.outputs?.length > 0 && (
                  <div>
                    <span className="text-xs text-cognitive-500 uppercase mb-2 block">
                      Outputs ({nodeDetail.outputs.length})
                    </span>
                    <div className="space-y-2 max-h-40 overflow-y-auto">
                      {nodeDetail.outputs.map((output: any, i: number) => (
                        <div key={i} className="p-2 bg-cognitive-800 rounded text-sm">
                          <span className="text-cognitive-400">{output.type || 'item'}:</span>{' '}
                          <span className="text-white">{output.name || output.id}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                
                {/* Claims */}
                {nodeDetail.claims?.length > 0 && (
                  <div>
                    <span className="text-xs text-cognitive-500 uppercase mb-2 block">
                      Claims ({nodeDetail.claims.length})
                    </span>
                    <div className="space-y-2 max-h-60 overflow-y-auto">
                      {nodeDetail.claims.map((claim: any, i: number) => (
                        <div key={i} className="p-2 bg-yellow-500/10 border border-yellow-500/30 rounded text-sm">
                          <span className="text-yellow-300 text-xs">{claim.kind}</span>
                          <div className="text-white mt-1 prose prose-sm prose-invert max-w-none">
                            <ReactMarkdown>{claim.statement}</ReactMarkdown>
                          </div>
                          {claim.confidence && (
                            <span className="text-xs text-cognitive-400">
                              {(claim.confidence * 100).toFixed(0)}% confidence
                            </span>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                
                {/* Decisions */}
                {nodeDetail.decisions?.length > 0 && (
                  <div>
                    <span className="text-xs text-cognitive-500 uppercase mb-2 block">
                      Decisions ({nodeDetail.decisions.length})
                    </span>
                    <div className="space-y-2">
                      {nodeDetail.decisions.map((decision: any, i: number) => (
                        <div key={i} className="p-2 bg-purple-500/10 border border-purple-500/30 rounded text-sm">
                          <p className="text-purple-300 font-medium">{decision.title}</p>
                          <p className="text-white text-xs mt-1">{decision.chosen_option}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                
                {/* Unknowns */}
                {nodeDetail.unknowns?.length > 0 && (
                  <div>
                    <span className="text-xs text-cognitive-500 uppercase mb-2 block">
                      Open Questions ({nodeDetail.unknowns.length})
                    </span>
                    <div className="space-y-2">
                      {nodeDetail.unknowns.map((unknown: any, i: number) => (
                        <div key={i} className="p-2 bg-red-500/10 border border-red-500/30 rounded text-sm">
                          <div className="text-red-300 prose prose-sm prose-invert max-w-none">
                            <ReactMarkdown>{unknown.statement}</ReactMarkdown>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                
                {/* Metadata */}
                {nodeDetail.metadata && Object.keys(nodeDetail.metadata).length > 0 && (
                  <div>
                    <span className="text-xs text-cognitive-500 uppercase mb-2 block">Metadata</span>
                    <div className="bg-cognitive-800 rounded p-2">
                      <pre className="text-xs text-cognitive-300 overflow-x-auto">
                        {JSON.stringify(nodeDetail.metadata, null, 2)}
                      </pre>
                    </div>
                  </div>
                )}
                
                {/* Actions */}
                <div className="pt-4 border-t border-cognitive-700">
                  <button
                    onClick={handleFork}
                    disabled={nodeDetail.type !== 'step' || forkMutation.isPending}
                    className="btn-primary w-full flex items-center justify-center gap-2"
                  >
                    <GitFork className="w-4 h-4" />
                    {forkMutation.isPending ? 'Forking...' : 'Fork from this node'}
                  </button>
                  <p className="text-xs text-cognitive-500 mt-2 text-center">
                    Create a new run starting from this step
                  </p>
                </div>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

export default function MapView() {
  return (
    <ReactFlowProvider>
      <MapViewInner />
    </ReactFlowProvider>
  )
}
