import { useState, useMemo } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  getFilteredRowModel,
  useReactTable,
  SortingState,
  ColumnFiltersState,
} from '@tanstack/react-table'
import { ledgerApi, runsApi, provenanceApi } from '../api/client'
import {
  ArrowUpDown, CheckCircle, AlertCircle, Clock, 
  ChevronDown, ChevronRight, Filter, X, Link,
  GitBranch, Lightbulb, ArrowRight, Eye
} from 'lucide-react'
import { motion, AnimatePresence } from 'framer-motion'
import ReactMarkdown from 'react-markdown'
import clsx from 'clsx'

interface LedgerInsight {
  insight_id: string
  run_id: string
  step_id: string
  kind: string
  statement: string
  confidence: number
  user_confidence: number | null
  status: string
  impact: string | null
  tags: string[]
  source_section: string | null
  created_at: string
  updated_at: string
  step_mode: string
  step_stage: number
  evidence: any[]
  dependency_count: number
  dependents_count: number
}

const KIND_COLORS: Record<string, { bg: string; text: string }> = {
  decision: { bg: 'bg-purple-500/20', text: 'text-purple-300' },
  constraint: { bg: 'bg-red-500/20', text: 'text-red-300' },
  hypothesis: { bg: 'bg-blue-500/20', text: 'text-blue-300' },
  risk: { bg: 'bg-orange-500/20', text: 'text-orange-300' },
  unknown: { bg: 'bg-gray-500/20', text: 'text-gray-300' },
  action: { bg: 'bg-green-500/20', text: 'text-green-300' },
}

const STATUS_ICONS = {
  proposed: <Clock className="w-4 h-4 text-yellow-400" />,
  accepted: <CheckCircle className="w-4 h-4 text-green-400" />,
  superseded: <AlertCircle className="w-4 h-4 text-gray-400" />,
}

const columnHelper = createColumnHelper<LedgerInsight>()

export default function LedgerView() {
  const { runId } = useParams<{ runId: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  
  const [sorting, setSorting] = useState<SortingState>([])
  const [columnFilters, setColumnFilters] = useState<ColumnFiltersState>([])
  const [selectedInsight, setSelectedInsight] = useState<string | null>(null)
  const [showFilters, setShowFilters] = useState(false)
  const [kindFilter, setKindFilter] = useState<string>('')
  const [statusFilter, setStatusFilter] = useState<string>('')
  const [minConfidenceFilter, setMinConfidenceFilter] = useState<number | null>(null)
  
  // Fetch ledger data
  const { data: ledgerData, isLoading } = useQuery({
    queryKey: ['ledger', runId, kindFilter, statusFilter, minConfidenceFilter],
    queryFn: () => ledgerApi.getLedger(runId!, kindFilter || undefined, statusFilter || undefined, minConfidenceFilter || undefined),
    enabled: !!runId,
  })
  
  // Fetch run info
  const { data: run } = useQuery({
    queryKey: ['run', runId],
    queryFn: () => runsApi.get(runId!),
    enabled: !!runId,
  })
  
  // Fetch dependencies for selected insight
  const { data: dependencies } = useQuery({
    queryKey: ['dependencies', selectedInsight],
    queryFn: () => ledgerApi.getInsightDependencies(selectedInsight!),
    enabled: !!selectedInsight,
  })
  
  // Fetch provenance strength for selected insight
  const { data: strength } = useQuery({
    queryKey: ['strength', selectedInsight],
    queryFn: () => provenanceApi.getStrength(selectedInsight!),
    enabled: !!selectedInsight,
  })
  
  // Update insight mutation
  const updateMutation = useMutation({
    mutationFn: ({ insightId, update }: { insightId: string; update: any }) =>
      ledgerApi.updateInsight(insightId, update),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['ledger', runId] })
    },
  })
  
  const columns = useMemo(() => [
    columnHelper.accessor('kind', {
      header: 'Kind',
      cell: (info) => {
        const kind = info.getValue()
        const colors = KIND_COLORS[kind] || KIND_COLORS.unknown
        return (
          <span className={clsx('px-2 py-1 rounded text-xs font-medium', colors.bg, colors.text)}>
            {kind}
          </span>
        )
      },
    }),
    columnHelper.accessor('statement', {
      header: 'Insight',
      cell: (info) => (
        <div className="max-w-md">
          <p className="text-white text-sm truncate">{info.getValue()}</p>
        </div>
      ),
    }),
    columnHelper.accessor('confidence', {
      header: ({ column }) => (
        <button
          className="flex items-center gap-1 text-cognitive-400 hover:text-white"
          onClick={() => column.toggleSorting()}
        >
          Confidence
          <ArrowUpDown className="w-3 h-3" />
        </button>
      ),
      cell: (info) => {
        const conf = info.getValue()
        const userConf = info.row.original.user_confidence
        const displayConf = userConf ?? conf
        return (
          <div className="flex items-center gap-2">
            <div className="w-16 h-2 bg-cognitive-800 rounded-full overflow-hidden">
              <div
                className={clsx(
                  'h-full rounded-full',
                  displayConf >= 0.7 ? 'bg-green-500' :
                  displayConf >= 0.4 ? 'bg-yellow-500' : 'bg-red-500'
                )}
                style={{ width: `${displayConf * 100}%` }}
              />
            </div>
            <span className="text-xs text-cognitive-400">
              {(displayConf * 100).toFixed(0)}%
              {userConf !== null && <span className="text-purple-400"> (override)</span>}
            </span>
          </div>
        )
      },
    }),
    columnHelper.accessor('status', {
      header: 'Status',
      cell: (info) => {
        const status = info.getValue()
        return (
          <div className="flex items-center gap-2">
            {STATUS_ICONS[status as keyof typeof STATUS_ICONS]}
            <span className="text-sm capitalize text-cognitive-300">{status}</span>
          </div>
        )
      },
    }),
    columnHelper.accessor('evidence', {
      header: 'Evidence',
      cell: (info) => {
        const evidence = info.getValue()
        return (
          <div className="flex items-center gap-1">
            <Link className="w-3 h-3 text-cognitive-500" />
            <span className="text-xs text-cognitive-400">{evidence.length}</span>
          </div>
        )
      },
    }),
    columnHelper.accessor('dependency_count', {
      header: 'Deps',
      cell: (info) => {
        const deps = info.getValue()
        const dependents = info.row.original.dependents_count
        return (
          <div className="flex items-center gap-2 text-xs text-cognitive-400">
            <span title="Depends on">↑{deps}</span>
            <span title="Dependents">↓{dependents}</span>
          </div>
        )
      },
    }),
    columnHelper.accessor('step_mode', {
      header: 'Source',
      cell: (info) => (
        <span className="text-xs text-cognitive-400">
          {info.getValue().replace(' Mode', '')}
        </span>
      ),
    }),
    columnHelper.display({
      id: 'actions',
      cell: (info) => (
        <button
          onClick={() => setSelectedInsight(info.row.original.insight_id)}
          className="p-1 hover:bg-cognitive-800 rounded"
        >
          <Eye className="w-4 h-4 text-cognitive-400" />
        </button>
      ),
    }),
  ], [])
  
  const table = useReactTable({
    data: ledgerData?.insights || [],
    columns,
    state: {
      sorting,
      columnFilters,
    },
    onSortingChange: setSorting,
    onColumnFiltersChange: setColumnFilters,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  })
  
  const handleStatusChange = (insightId: string, newStatus: string) => {
    updateMutation.mutate({ insightId, update: { status: newStatus } })
  }
  
  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin w-8 h-8 border-2 border-accent-500 border-t-transparent rounded-full" />
      </div>
    )
  }
  
  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="font-display text-2xl font-bold text-white">
            Ledger: {run?.title}
          </h1>
          <p className="text-cognitive-400 text-sm">
            {ledgerData?.total_insights} insights • Track claims, evidence, and dependencies
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => navigate(`/map/${runId}`)}
            className="btn-secondary text-sm"
          >
            <GitBranch className="w-4 h-4 mr-1" />
            Map View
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
      
      {/* Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-3">
        {ledgerData?.summary_by_kind && Object.entries(ledgerData.summary_by_kind).map(([kind, stats]: [string, any]) => {
          const colors = KIND_COLORS[kind] || KIND_COLORS.unknown
          return (
            <div key={kind} className={clsx('p-3 rounded-lg border', colors.bg, 'border-cognitive-700')}>
              <div className={clsx('text-xs font-medium uppercase', colors.text)}>{kind}</div>
              <div className="text-2xl font-bold text-white mt-1">{stats.count}</div>
              <div className="text-xs text-cognitive-400 mt-1">
                {stats.accepted || 0} accepted
              </div>
            </div>
          )
        })}
      </div>
      
      {/* Filters */}
      <div className="flex items-center gap-4">
        <button
          onClick={() => setShowFilters(!showFilters)}
          className={clsx(
            'flex items-center gap-2 px-3 py-2 rounded-lg border transition-colors',
            showFilters ? 'bg-accent-500/20 border-accent-500 text-accent-400' : 'bg-cognitive-800 border-cognitive-700 text-cognitive-400'
          )}
        >
          <Filter className="w-4 h-4" />
          Filters
          {(kindFilter || statusFilter || minConfidenceFilter) && (
            <span className="w-2 h-2 rounded-full bg-accent-500" />
          )}
        </button>
        
        <AnimatePresence>
          {showFilters && (
            <motion.div
              initial={{ opacity: 0, x: -10 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -10 }}
              className="flex items-center gap-3"
            >
              <select
                value={kindFilter}
                onChange={(e) => setKindFilter(e.target.value)}
                className="input-field text-sm"
              >
                <option value="">All kinds</option>
                {Object.keys(KIND_COLORS).map((kind) => (
                  <option key={kind} value={kind}>{kind}</option>
                ))}
              </select>
              
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="input-field text-sm"
              >
                <option value="">All statuses</option>
                <option value="proposed">Proposed</option>
                <option value="accepted">Accepted</option>
                <option value="superseded">Superseded</option>
              </select>
              
              <div className="flex items-center gap-2">
                <label className="text-xs text-cognitive-400">Min confidence:</label>
                <input
                  type="range"
                  min="0"
                  max="100"
                  value={(minConfidenceFilter || 0) * 100}
                  onChange={(e) => setMinConfidenceFilter(parseInt(e.target.value) / 100 || null)}
                  className="w-24"
                />
                <span className="text-xs text-cognitive-400 w-10">
                  {minConfidenceFilter ? `${(minConfidenceFilter * 100).toFixed(0)}%` : 'Any'}
                </span>
              </div>
              
              <button
                onClick={() => {
                  setKindFilter('')
                  setStatusFilter('')
                  setMinConfidenceFilter(null)
                }}
                className="text-cognitive-400 hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
      
      {/* Table */}
      <div className="bg-cognitive-900 rounded-xl border border-cognitive-800 overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead className="bg-cognitive-800 border-b border-cognitive-700">
              {table.getHeaderGroups().map((headerGroup) => (
                <tr key={headerGroup.id}>
                  {headerGroup.headers.map((header) => (
                    <th key={header.id} className="px-4 py-3 text-left text-xs font-medium text-cognitive-400 uppercase">
                      {header.isPlaceholder ? null : flexRender(header.column.columnDef.header, header.getContext())}
                    </th>
                  ))}
                </tr>
              ))}
            </thead>
            <tbody className="divide-y divide-cognitive-800">
              {table.getRowModel().rows.map((row) => (
                <tr
                  key={row.id}
                  className={clsx(
                    'hover:bg-cognitive-800/50 cursor-pointer transition-colors',
                    selectedInsight === row.original.insight_id && 'bg-accent-500/10'
                  )}
                  onClick={() => setSelectedInsight(row.original.insight_id)}
                >
                  {row.getVisibleCells().map((cell) => (
                    <td key={cell.id} className="px-4 py-3">
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        
        {table.getRowModel().rows.length === 0 && (
          <div className="p-8 text-center text-cognitive-400">
            No insights found matching your filters
          </div>
        )}
      </div>
      
      {/* Detail Panel */}
      <AnimatePresence>
        {selectedInsight && (
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 20 }}
            className="fixed bottom-0 left-0 right-0 bg-cognitive-900 border-t border-cognitive-700 shadow-2xl p-4"
          >
            <div className="max-w-7xl mx-auto">
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1">
                  {ledgerData?.insights.find((i: LedgerInsight) => i.insight_id === selectedInsight) && (
                    <div>
                      <div className="flex items-start gap-2 mb-2">
                        <Lightbulb className="w-5 h-5 text-yellow-400 mt-1 flex-shrink-0" />
                        <div className="font-medium text-white prose prose-sm prose-invert max-w-none">
                          <ReactMarkdown>{ledgerData.insights.find((i: LedgerInsight) => i.insight_id === selectedInsight)?.statement || ''}</ReactMarkdown>
                        </div>
                      </div>
                      
                      <div className="flex items-center gap-4 text-sm">
                        {/* Status buttons */}
                        <div className="flex items-center gap-1">
                          {['proposed', 'accepted', 'superseded'].map((status) => (
                            <button
                              key={status}
                              onClick={() => handleStatusChange(selectedInsight, status)}
                              className={clsx(
                                'px-3 py-1 rounded text-xs capitalize transition-colors',
                                ledgerData.insights.find((i: LedgerInsight) => i.insight_id === selectedInsight)?.status === status
                                  ? 'bg-accent-500 text-white'
                                  : 'bg-cognitive-800 text-cognitive-400 hover:bg-cognitive-700'
                              )}
                            >
                              {status}
                            </button>
                          ))}
                        </div>
                        
                        {/* Strength indicator */}
                        {strength && (
                          <div className="flex items-center gap-2">
                            <span className="text-cognitive-400">Strength:</span>
                            <span className={clsx(
                              'px-2 py-0.5 rounded text-xs font-medium',
                              strength.overall_strength === 'strong' ? 'bg-green-500/20 text-green-400' :
                              strength.overall_strength === 'moderate' ? 'bg-yellow-500/20 text-yellow-400' :
                              'bg-red-500/20 text-red-400'
                            )}>
                              {strength.overall_strength}
                            </span>
                          </div>
                        )}
                        
                        {/* Dependencies */}
                        {dependencies && (
                          <div className="flex items-center gap-4 text-cognitive-400">
                            <span>Depends on: {dependencies.depends_on_count}</span>
                            <span>Dependents: {dependencies.dependents_count}</span>
                            <span>Decisions: {dependencies.decisions_count}</span>
                          </div>
                        )}
                      </div>
                    </div>
                  )}
                </div>
                
                <button
                  onClick={() => setSelectedInsight(null)}
                  className="p-1 hover:bg-cognitive-800 rounded"
                >
                  <X className="w-5 h-5 text-cognitive-400" />
                </button>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}



