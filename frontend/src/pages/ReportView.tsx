import { useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { reportsApi, runsApi } from '../api/client'
import ReactMarkdown from 'react-markdown'
import {
  FileText, Download, Copy, Check, Plus, Trash2,
  ArrowRight, Loader, BookOpen, Users, Code, Briefcase
} from 'lucide-react'
import { motion, AnimatePresence } from 'framer-motion'
import clsx from 'clsx'

const TEMPLATE_ICONS: Record<string, any> = {
  'board-memo': Users,
  'prd': BookOpen,
  'decision-brief': Briefcase,
  'system-design': Code,
}

export default function ReportView() {
  const { runId } = useParams<{ runId: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  
  const [selectedTemplate, setSelectedTemplate] = useState<string | null>(null)
  const [selectedReport, setSelectedReport] = useState<string | null>(null)
  const [customTitle, setCustomTitle] = useState('')
  const [copied, setCopied] = useState(false)
  
  // Fetch run info
  const { data: run } = useQuery({
    queryKey: ['run', runId],
    queryFn: () => runsApi.get(runId!),
    enabled: !!runId,
  })
  
  // Fetch templates
  const { data: templatesData } = useQuery({
    queryKey: ['report-templates'],
    queryFn: () => reportsApi.listTemplates(),
  })
  
  // Fetch existing reports for this run
  const { data: reportsData, isLoading: reportsLoading } = useQuery({
    queryKey: ['run-reports', runId],
    queryFn: () => reportsApi.listRunReports(runId!),
    enabled: !!runId,
  })
  
  // Fetch selected report content
  const { data: reportContent, isLoading: contentLoading } = useQuery({
    queryKey: ['report', selectedReport],
    queryFn: () => reportsApi.getReport(selectedReport!),
    enabled: !!selectedReport,
  })
  
  // Generate report mutation
  const generateMutation = useMutation({
    mutationFn: () => reportsApi.generateReport(
      runId!,
      selectedTemplate!,
      customTitle || undefined
    ),
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ['run-reports', runId] })
      setSelectedReport(data.report_id)
      setSelectedTemplate(null)
      setCustomTitle('')
    },
  })
  
  // Delete report mutation
  const deleteMutation = useMutation({
    mutationFn: (reportId: string) => reportsApi.deleteReport(reportId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['run-reports', runId] })
      setSelectedReport(null)
    },
  })
  
  const handleCopyMarkdown = () => {
    if (reportContent?.content) {
      navigator.clipboard.writeText(reportContent.content)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    }
  }
  
  const handleDownload = () => {
    if (reportContent?.content) {
      const blob = new Blob([reportContent.content], { type: 'text/markdown' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `${reportContent.title || 'report'}.md`
      a.click()
      URL.revokeObjectURL(url)
    }
  }
  
  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="font-display text-2xl font-bold text-white">
            Reports: {run?.title}
          </h1>
          <p className="text-cognitive-400 text-sm">
            Generate stakeholder-ready documents from your pipeline
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => navigate(`/ledger/${runId}`)}
            className="btn-secondary text-sm"
          >
            Ledger View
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
      
      <div className="grid grid-cols-12 gap-6">
        {/* Left Sidebar - Templates & Reports */}
        <div className="col-span-4 space-y-6">
          {/* Templates */}
          <div className="card">
            <h3 className="font-display font-semibold text-white mb-4 flex items-center gap-2">
              <Plus className="w-4 h-4" />
              Generate New Report
            </h3>
            
            <div className="space-y-2">
              {templatesData?.templates?.map((template: any) => {
                const Icon = TEMPLATE_ICONS[template.template_id] || FileText
                return (
                  <button
                    key={template.template_id}
                    onClick={() => setSelectedTemplate(template.template_id)}
                    className={clsx(
                      'w-full p-3 rounded-lg border text-left transition-colors',
                      selectedTemplate === template.template_id
                        ? 'bg-accent-500/20 border-accent-500'
                        : 'bg-cognitive-800 border-cognitive-700 hover:border-cognitive-600'
                    )}
                  >
                    <div className="flex items-center gap-3">
                      <Icon className="w-5 h-5 text-accent-400" />
                      <div>
                        <div className="font-medium text-white">{template.name}</div>
                        <div className="text-xs text-cognitive-400">
                          {template.section_count} sections
                        </div>
                      </div>
                    </div>
                  </button>
                )
              })}
            </div>
            
            {/* Generate form */}
            <AnimatePresence>
              {selectedTemplate && (
                <motion.div
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: 'auto' }}
                  exit={{ opacity: 0, height: 0 }}
                  className="mt-4 pt-4 border-t border-cognitive-700"
                >
                  <label className="block text-sm text-cognitive-400 mb-2">
                    Custom Title (optional)
                  </label>
                  <input
                    type="text"
                    value={customTitle}
                    onChange={(e) => setCustomTitle(e.target.value)}
                    placeholder="Leave empty for auto-generated title"
                    className="input-field w-full mb-3"
                  />
                  <button
                    onClick={() => generateMutation.mutate()}
                    disabled={generateMutation.isPending}
                    className="btn-primary w-full flex items-center justify-center gap-2"
                  >
                    {generateMutation.isPending ? (
                      <>
                        <Loader className="w-4 h-4 animate-spin" />
                        Generating...
                      </>
                    ) : (
                      <>
                        <FileText className="w-4 h-4" />
                        Generate Report
                      </>
                    )}
                  </button>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
          
          {/* Existing Reports */}
          <div className="card">
            <h3 className="font-display font-semibold text-white mb-4 flex items-center gap-2">
              <FileText className="w-4 h-4" />
              Generated Reports ({reportsData?.count || 0})
            </h3>
            
            {reportsLoading ? (
              <div className="flex items-center justify-center py-4">
                <Loader className="w-5 h-5 animate-spin text-cognitive-400" />
              </div>
            ) : reportsData?.reports?.length === 0 ? (
              <p className="text-cognitive-500 text-sm">
                No reports generated yet. Select a template above to create one.
              </p>
            ) : (
              <div className="space-y-2">
                {reportsData?.reports?.map((report: any) => (
                  <div
                    key={report.report_id}
                    className={clsx(
                      'p-3 rounded-lg border cursor-pointer transition-colors group',
                      selectedReport === report.report_id
                        ? 'bg-accent-500/20 border-accent-500'
                        : 'bg-cognitive-800 border-cognitive-700 hover:border-cognitive-600'
                    )}
                    onClick={() => setSelectedReport(report.report_id)}
                  >
                    <div className="flex items-center justify-between">
                      <div>
                        <div className="font-medium text-white text-sm">{report.title}</div>
                        <div className="text-xs text-cognitive-400">
                          {new Date(report.created_at).toLocaleDateString()}
                        </div>
                      </div>
                      <button
                        onClick={(e) => {
                          e.stopPropagation()
                          if (confirm('Delete this report?')) {
                            deleteMutation.mutate(report.report_id)
                          }
                        }}
                        className="p-1 opacity-0 group-hover:opacity-100 hover:bg-cognitive-700 rounded transition-opacity"
                      >
                        <Trash2 className="w-4 h-4 text-red-400" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
        
        {/* Right Side - Report Content */}
        <div className="col-span-8">
          <div className="card min-h-[600px]">
            {contentLoading ? (
              <div className="flex items-center justify-center h-64">
                <Loader className="w-8 h-8 animate-spin text-accent-400" />
              </div>
            ) : reportContent ? (
              <>
                {/* Report Header */}
                <div className="flex items-center justify-between mb-4 pb-4 border-b border-cognitive-700">
                  <div>
                    <h2 className="font-display font-semibold text-xl text-white">
                      {reportContent.title}
                    </h2>
                    <p className="text-sm text-cognitive-400">
                      {reportContent.insight_ids?.length || 0} insights • 
                      {reportContent.artifact_ids?.length || 0} artifacts
                    </p>
                  </div>
                  
                  <div className="flex items-center gap-2">
                    <button
                      onClick={handleCopyMarkdown}
                      className="btn-secondary text-sm flex items-center gap-2"
                    >
                      {copied ? (
                        <>
                          <Check className="w-4 h-4 text-green-400" />
                          Copied!
                        </>
                      ) : (
                        <>
                          <Copy className="w-4 h-4" />
                          Copy Markdown
                        </>
                      )}
                    </button>
                    <button
                      onClick={handleDownload}
                      className="btn-secondary text-sm flex items-center gap-2"
                    >
                      <Download className="w-4 h-4" />
                      Download
                    </button>
                  </div>
                </div>
                
                {/* Report Content */}
                <div className="prose prose-invert prose-sm max-w-none">
                  <ReactMarkdown>{reportContent.content}</ReactMarkdown>
                </div>
              </>
            ) : (
              <div className="flex flex-col items-center justify-center h-64 text-cognitive-400">
                <FileText className="w-12 h-12 mb-4 opacity-50" />
                <p className="text-center">
                  Select a report from the sidebar or generate a new one
                </p>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}



