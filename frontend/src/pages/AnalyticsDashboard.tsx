import { useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'
import ReactMarkdown from 'react-markdown'
import { 
  BarChart, 
  Bar, 
  XAxis, 
  YAxis, 
  CartesianGrid, 
  Tooltip, 
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  LineChart,
  Line,
  AreaChart,
  Area,
  Legend,
} from 'recharts'
import { 
  TrendingDown, 
  BarChart3, 
  PieChartIcon, 
  Activity,
  ArrowLeft,
  Loader2,
  AlertCircle,
} from 'lucide-react'
import { motion } from 'framer-motion'
import clsx from 'clsx'

// Colors for charts
const COLORS = ['#06b6d4', '#8b5cf6', '#f59e0b', '#10b981', '#ef4444', '#ec4899', '#6366f1']
const CONFIDENCE_GRADIENT = ['#ef4444', '#f59e0b', '#10b981'] // red to green

export default function AnalyticsDashboard() {
  const { runId } = useParams<{ runId: string }>()
  const [activeTab, setActiveTab] = useState<'overview' | 'confidence' | 'timeline' | 'contributions'>('overview')

  // Fetch analytics data
  const { data: summary, isLoading: summaryLoading } = useQuery({
    queryKey: ['analytics-summary', runId],
    queryFn: () => api.get(`/analytics/${runId}/summary`).then(r => r.data),
    enabled: !!runId,
  })

  const { data: confidence } = useQuery({
    queryKey: ['analytics-confidence', runId],
    queryFn: () => api.get(`/analytics/${runId}/confidence-distribution`).then(r => r.data),
    enabled: !!runId && activeTab === 'confidence',
  })

  const { data: timeline } = useQuery({
    queryKey: ['analytics-timeline', runId],
    queryFn: () => api.get(`/analytics/${runId}/timeline`).then(r => r.data),
    enabled: !!runId && activeTab === 'timeline',
  })

  const { data: contributions } = useQuery({
    queryKey: ['analytics-contributions', runId],
    queryFn: () => api.get(`/analytics/${runId}/mode-contributions`).then(r => r.data),
    enabled: !!runId && (activeTab === 'contributions' || activeTab === 'overview'),
  })

  const { data: funnel } = useQuery({
    queryKey: ['analytics-funnel', runId],
    queryFn: () => api.get(`/analytics/${runId}/uncertainty-funnel`).then(r => r.data),
    enabled: !!runId,
  })

  if (summaryLoading) {
    return (
      <div className="min-h-[60vh] flex items-center justify-center">
        <Loader2 className="w-8 h-8 text-accent-500 animate-spin" />
      </div>
    )
  }

  if (!summary) {
    return (
      <div className="min-h-[60vh] flex flex-col items-center justify-center gap-4">
        <AlertCircle className="w-12 h-12 text-cognitive-500" />
        <p className="text-cognitive-400">Analytics not available for this run</p>
        <Link to={`/run/${runId}`} className="text-accent-400 hover:text-accent-300">
          ← Back to run
        </Link>
      </div>
    )
  }

  const tabs = [
    { id: 'overview', label: 'Overview', icon: BarChart3 },
    { id: 'confidence', label: 'Confidence', icon: Activity },
    { id: 'timeline', label: 'Timeline', icon: TrendingDown },
    { id: 'contributions', label: 'Contributions', icon: PieChartIcon },
  ]

  return (
    <div className="max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between mb-8">
        <div className="flex items-center gap-4">
          <Link
            to={`/run/${runId}`}
            className="p-2 rounded-lg bg-cognitive-800 hover:bg-cognitive-700 text-cognitive-400 hover:text-white transition-colors"
          >
            <ArrowLeft className="w-5 h-5" />
          </Link>
          <div>
            <h1 className="font-display text-2xl font-bold text-white">
              Analytics Dashboard
            </h1>
            <p className="text-cognitive-400 text-sm">
              Run {runId?.slice(0, 12)}... • {summary.total_insights} insights • {summary.total_steps} steps
            </p>
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-2 mb-8 border-b border-cognitive-800 pb-4">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id as any)}
            className={clsx(
              'flex items-center gap-2 px-4 py-2 rounded-lg transition-colors',
              activeTab === tab.id
                ? 'bg-accent-500/20 text-accent-400'
                : 'text-cognitive-400 hover:text-white hover:bg-cognitive-800'
            )}
          >
            <tab.icon className="w-4 h-4" />
            {tab.label}
          </button>
        ))}
      </div>

      {/* Overview Tab */}
      {activeTab === 'overview' && (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="space-y-6"
        >
          {/* Summary Cards */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="card">
              <div className="text-2xl font-bold text-white">{summary.total_insights}</div>
              <div className="text-sm text-cognitive-400">Total Insights</div>
            </div>
            <div className="card">
              <div className="text-2xl font-bold text-accent-400">{(summary.avg_confidence * 100).toFixed(0)}%</div>
              <div className="text-sm text-cognitive-400">Avg Confidence</div>
            </div>
            <div className="card">
              <div className="text-2xl font-bold text-green-400">{summary.constraints_locked}</div>
              <div className="text-sm text-cognitive-400">Constraints Locked</div>
            </div>
            <div className="card">
              <div className="text-2xl font-bold text-purple-400">{summary.decisions_made}</div>
              <div className="text-sm text-cognitive-400">Decisions Made</div>
            </div>
          </div>

          {/* Charts Row */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Insights by Kind */}
            <div className="card">
              <h3 className="text-lg font-medium text-white mb-4">Insights by Type</h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={Object.entries(summary.insights_by_kind || {}).map(([kind, count]) => ({
                        name: kind,
                        value: count,
                      }))}
                      cx="50%"
                      cy="50%"
                      innerRadius={60}
                      outerRadius={80}
                      paddingAngle={5}
                      dataKey="value"
                    >
                      {Object.entries(summary.insights_by_kind || {}).map((_, i) => (
                        <Cell key={`cell-${i}`} fill={COLORS[i % COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip 
                      contentStyle={{ backgroundColor: '#1f2937', border: 'none', borderRadius: '8px' }}
                      labelStyle={{ color: '#9ca3af' }}
                    />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Mode Contributions */}
            {contributions && (
              <div className="card">
                <h3 className="text-lg font-medium text-white mb-4">Mode Contributions</h3>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={contributions.contributions?.slice(0, 6) || []} layout="vertical">
                      <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
                      <XAxis type="number" stroke="#9ca3af" />
                      <YAxis 
                        type="category" 
                        dataKey="mode" 
                        stroke="#9ca3af" 
                        width={150}
                        tick={{ fontSize: 12 }}
                      />
                      <Tooltip 
                        contentStyle={{ backgroundColor: '#1f2937', border: 'none', borderRadius: '8px' }}
                      />
                      <Bar dataKey="insights" fill="#06b6d4" name="Insights" />
                      <Bar dataKey="constraints" fill="#10b981" name="Constraints" />
                      <Bar dataKey="decisions" fill="#8b5cf6" name="Decisions" />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}
          </div>

          {/* Uncertainty Funnel */}
          {funnel && funnel.funnel?.length > 0 && (
            <div className="card">
              <h3 className="text-lg font-medium text-white mb-4">
                Uncertainty Reduction
                <span className="ml-2 text-sm font-normal text-green-400">
                  {(funnel.reduction * 100).toFixed(0)}% reduced
                </span>
              </h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={funnel.funnel}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
                    <XAxis dataKey="mode" stroke="#9ca3af" tick={{ fontSize: 10 }} />
                    <YAxis stroke="#9ca3af" domain={[0, 1]} />
                    <Tooltip 
                      contentStyle={{ backgroundColor: '#1f2937', border: 'none', borderRadius: '8px' }}
                      formatter={(value: number) => `${(value * 100).toFixed(0)}%`}
                    />
                    <Area 
                      type="monotone" 
                      dataKey="uncertainty" 
                      stroke="#ef4444" 
                      fill="#ef444420" 
                      name="Uncertainty"
                    />
                    <Area 
                      type="monotone" 
                      dataKey="certainty" 
                      stroke="#10b981" 
                      fill="#10b98120" 
                      name="Certainty"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </motion.div>
      )}

      {/* Confidence Tab */}
      {activeTab === 'confidence' && confidence && (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="space-y-6"
        >
          {/* Stats */}
          <div className="grid grid-cols-3 gap-4">
            <div className="card text-center">
              <div className="text-3xl font-bold text-white">{(confidence.mean * 100).toFixed(0)}%</div>
              <div className="text-sm text-cognitive-400">Mean</div>
            </div>
            <div className="card text-center">
              <div className="text-3xl font-bold text-white">{(confidence.median * 100).toFixed(0)}%</div>
              <div className="text-sm text-cognitive-400">Median</div>
            </div>
            <div className="card text-center">
              <div className="text-3xl font-bold text-white">{confidence.total}</div>
              <div className="text-sm text-cognitive-400">Total Insights</div>
            </div>
          </div>

          {/* Histogram */}
          <div className="card">
            <h3 className="text-lg font-medium text-white mb-4">Confidence Distribution</h3>
            <div className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={confidence.bins?.map((bin: string, i: number) => ({
                  bin,
                  count: confidence.counts?.[i] || 0,
                })) || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
                  <XAxis dataKey="bin" stroke="#9ca3af" />
                  <YAxis stroke="#9ca3af" />
                  <Tooltip 
                    contentStyle={{ backgroundColor: '#1f2937', border: 'none', borderRadius: '8px' }}
                  />
                  <Bar dataKey="count" name="Insights">
                    {confidence.bins?.map((_: string, i: number) => {
                      const ratio = i / (confidence.bins?.length || 1)
                      const colorIndex = Math.floor(ratio * (CONFIDENCE_GRADIENT.length - 1))
                      return <Cell key={i} fill={CONFIDENCE_GRADIENT[colorIndex]} />
                    })}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </motion.div>
      )}

      {/* Timeline Tab */}
      {activeTab === 'timeline' && timeline && (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="space-y-6"
        >
          <div className="card">
            <h3 className="text-lg font-medium text-white mb-4">Insights Over Time</h3>
            <div className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart 
                  data={timeline.timeline?.filter((t: any) => t.type === 'insight') || []}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
                  <XAxis dataKey="timestamp" stroke="#9ca3af" tick={false} />
                  <YAxis stroke="#9ca3af" />
                  <Tooltip 
                    contentStyle={{ backgroundColor: '#1f2937', border: 'none', borderRadius: '8px' }}
                    formatter={(value: number, name: string) => {
                      if (name === 'confidence') return `${(value * 100).toFixed(0)}%`
                      if (name === 'avg_confidence') return `${(value * 100).toFixed(0)}%`
                      return value
                    }}
                  />
                  <Legend />
                  <Line 
                    type="stepAfter" 
                    dataKey="cumulative_insights" 
                    stroke="#06b6d4" 
                    name="Total Insights"
                    dot={false}
                  />
                  <Line 
                    type="monotone" 
                    dataKey="avg_confidence" 
                    stroke="#10b981" 
                    name="Avg Confidence"
                    dot={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Event List */}
          <div className="card">
            <h3 className="text-lg font-medium text-white mb-4">Event Log</h3>
            <div className="space-y-2 max-h-96 overflow-y-auto">
              {timeline.timeline?.map((event: any, i: number) => (
                <div 
                  key={i}
                  className={clsx(
                    'p-3 rounded-lg',
                    event.type === 'step' ? 'bg-purple-500/10 border-l-2 border-purple-500' : 'bg-cognitive-800'
                  )}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-medium text-white">
                      {event.type === 'step' ? event.mode : event.kind}
                    </span>
                    <span className="text-xs text-cognitive-500">
                      {new Date(event.timestamp).toLocaleTimeString()}
                    </span>
                  </div>
                  {event.statement && (
                    <div className="text-sm text-cognitive-400 mt-1 line-clamp-2 prose prose-sm prose-invert max-w-none">
                      <ReactMarkdown>{event.statement}</ReactMarkdown>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        </motion.div>
      )}

      {/* Contributions Tab */}
      {activeTab === 'contributions' && contributions && (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="space-y-6"
        >
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Pie Chart */}
            <div className="card">
              <h3 className="text-lg font-medium text-white mb-4">Share of Insights</h3>
              <div className="h-80">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={contributions.contributions || []}
                      cx="50%"
                      cy="50%"
                      innerRadius={80}
                      outerRadius={120}
                      paddingAngle={2}
                      dataKey="insights"
                      nameKey="mode"
                    >
                      {(contributions.contributions || []).map((_: any, i: number) => (
                        <Cell key={i} fill={COLORS[i % COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip 
                      contentStyle={{ backgroundColor: '#1f2937', border: 'none', borderRadius: '8px' }}
                    />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Detailed Table */}
            <div className="card">
              <h3 className="text-lg font-medium text-white mb-4">Mode Details</h3>
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr className="text-left text-sm text-cognitive-400 border-b border-cognitive-700">
                      <th className="pb-2">Mode</th>
                      <th className="pb-2 text-right">Insights</th>
                      <th className="pb-2 text-right">Confidence</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(contributions.contributions || []).map((c: any, i: number) => (
                      <tr key={i} className="border-b border-cognitive-800">
                        <td className="py-2 text-white text-sm">{c.mode}</td>
                        <td className="py-2 text-right text-cognitive-300">{c.insights}</td>
                        <td className="py-2 text-right">
                          <span className={clsx(
                            'text-sm',
                            c.avg_confidence >= 0.7 ? 'text-green-400' :
                            c.avg_confidence >= 0.4 ? 'text-amber-400' : 'text-red-400'
                          )}>
                            {(c.avg_confidence * 100).toFixed(0)}%
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </motion.div>
      )}
    </div>
  )
}



