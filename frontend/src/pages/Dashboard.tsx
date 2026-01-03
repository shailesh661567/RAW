import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { runsApi, Run } from '../api/client'
import { 
  Play, CheckCircle, XCircle, Clock, ChevronRight,
  TrendingUp, Layers, Lightbulb 
} from 'lucide-react'
import clsx from 'clsx'
import { motion } from 'framer-motion'

const statusConfig = {
  pending: { icon: Clock, color: 'text-yellow-400', bg: 'bg-yellow-400/10' },
  running: { icon: Play, color: 'text-blue-400', bg: 'bg-blue-400/10' },
  completed: { icon: CheckCircle, color: 'text-green-400', bg: 'bg-green-400/10' },
  failed: { icon: XCircle, color: 'text-red-400', bg: 'bg-red-400/10' },
}

function RunCard({ run, index }: { run: Run; index: number }) {
  const status = statusConfig[run.status as keyof typeof statusConfig] || statusConfig.pending
  const StatusIcon = status.icon

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.05 }}
    >
      <Link
        to={`/run/${run.run_id}`}
        className="card block hover:border-accent-500/50 transition-all duration-300 group"
      >
        <div className="flex items-start justify-between">
          <div className="flex-1">
            <div className="flex items-center gap-3 mb-2">
              <div className={clsx('p-2 rounded-lg', status.bg)}>
                <StatusIcon className={clsx('w-4 h-4', status.color)} />
              </div>
              <h3 className="font-display font-semibold text-lg text-white group-hover:text-accent-300 transition-colors">
                {run.title}
              </h3>
            </div>
            
            <div className="flex flex-wrap gap-2 mb-3">
              {run.objective.map((obj, i) => (
                <span 
                  key={i} 
                  className="mode-badge bg-cognitive-800 text-cognitive-300"
                >
                  {obj}
                </span>
              ))}
            </div>

            <div className="flex items-center gap-4 text-sm text-cognitive-400">
              <span className="flex items-center gap-1">
                <Layers className="w-4 h-4" />
                Stage {run.current_stage}/5
              </span>
              <span className="flex items-center gap-1">
                <Lightbulb className="w-4 h-4" />
                {run.step_count} steps
              </span>
              <span>
                {new Date(run.created_at).toLocaleDateString()}
              </span>
            </div>
          </div>

          <ChevronRight className="w-5 h-5 text-cognitive-500 group-hover:text-accent-400 group-hover:translate-x-1 transition-all" />
        </div>

        {run.locked_constraints.length > 0 && (
          <div className="mt-4 pt-4 border-t border-cognitive-800">
            <p className="text-xs text-cognitive-500 mb-2">Locked Constraints:</p>
            <div className="flex flex-wrap gap-1">
              {run.locked_constraints.slice(0, 3).map((c, i) => (
                <span key={i} className="text-xs text-accent-400 bg-accent-400/10 px-2 py-0.5 rounded">
                  {c.length > 40 ? c.slice(0, 40) + '...' : c}
                </span>
              ))}
              {run.locked_constraints.length > 3 && (
                <span className="text-xs text-cognitive-500">
                  +{run.locked_constraints.length - 3} more
                </span>
              )}
            </div>
          </div>
        )}
      </Link>
    </motion.div>
  )
}

export default function Dashboard() {
  const { data: runs, isLoading, error } = useQuery({
    queryKey: ['runs'],
    queryFn: runsApi.list,
  })

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin w-8 h-8 border-2 border-accent-500 border-t-transparent rounded-full" />
      </div>
    )
  }

  if (error) {
    return (
      <div className="card border-red-500/50 bg-red-500/10">
        <p className="text-red-400">Failed to load runs. Make sure the backend is running.</p>
      </div>
    )
  }

  const stats = {
    total: runs?.length || 0,
    completed: runs?.filter(r => r.status === 'completed').length || 0,
    running: runs?.filter(r => r.status === 'running').length || 0,
    totalConstraints: runs?.reduce((acc, r) => acc + (r.locked_constraints?.length || 0), 0) || 0,
  }

  return (
    <div>
      {/* Header */}
      <div className="mb-8">
        <h1 className="font-display text-3xl font-bold text-white mb-2">
          Pipeline Dashboard
        </h1>
        <p className="text-cognitive-400">
          Orchestrate your thinking with 12 specialized cognitive modes
        </p>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-4 gap-4 mb-8">
        {[
          { label: 'Total Runs', value: stats.total, icon: Layers, color: 'text-accent-400' },
          { label: 'Completed', value: stats.completed, icon: CheckCircle, color: 'text-green-400' },
          { label: 'Running', value: stats.running, icon: Play, color: 'text-blue-400' },
          { label: 'Constraints Locked', value: stats.totalConstraints, icon: TrendingUp, color: 'text-purple-400' },
        ].map((stat, i) => (
          <motion.div
            key={stat.label}
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.1 }}
            className="card"
          >
            <div className="flex items-center gap-3">
              <stat.icon className={clsx('w-8 h-8', stat.color)} />
              <div>
                <p className="text-2xl font-bold text-white">{stat.value}</p>
                <p className="text-sm text-cognitive-400">{stat.label}</p>
              </div>
            </div>
          </motion.div>
        ))}
      </div>

      {/* Quick Actions */}
      <div className="flex gap-4 mb-8">
        <Link to="/new" className="btn-primary flex items-center gap-2">
          <Play className="w-4 h-4" />
          New Pipeline Run
        </Link>
        <Link to="/knowledge" className="btn-secondary flex items-center gap-2">
          <Lightbulb className="w-4 h-4" />
          Query Knowledge
        </Link>
      </div>

      {/* Runs List */}
      <div>
        <h2 className="font-display text-xl font-semibold text-white mb-4">
          Recent Runs
        </h2>
        
        {runs && runs.length > 0 ? (
          <div className="grid gap-4">
            {runs.map((run, i) => (
              <RunCard key={run.run_id} run={run} index={i} />
            ))}
          </div>
        ) : (
          <div className="card text-center py-12">
            <Lightbulb className="w-12 h-12 text-cognitive-600 mx-auto mb-4" />
            <h3 className="text-lg font-semibold text-white mb-2">No pipelines yet</h3>
            <p className="text-cognitive-400 mb-4">
              Start your first cognitive pipeline to begin orchestrating your thinking.
            </p>
            <Link to="/new" className="btn-primary inline-flex items-center gap-2">
              <Play className="w-4 h-4" />
              Create Your First Pipeline
            </Link>
          </div>
        )}
      </div>
    </div>
  )
}



