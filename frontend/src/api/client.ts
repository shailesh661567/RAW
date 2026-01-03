import axios from 'axios'

const API_BASE = '/api/v1'

export const api = axios.create({
  baseURL: API_BASE,
  headers: {
    'Content-Type': 'application/json',
  },
})

// Types
export interface Run {
  run_id: string
  title: string
  status: string
  current_stage: number
  objective: string[]
  locked_constraints: string[]
  step_count: number
  created_at: string
}

export interface RunDetail extends Run {
  context_dump: string
  risk_profile: {
    stakes: string[]
    failure_definition: string
  }
  steps: Step[]
}

export interface Step {
  step_id: string
  mode_name: string
  stage_number: number
  status: string
  constraints_locked: string[]
  started_at: string
  ended_at?: string
}

export interface Mode {
  name: string
  description: string
  identity: string
  use_when: string[]
  stages: number[]
  output_sections: string[]
  tone: string
  harshness: string
}

export interface Insight {
  insight_id: string
  step_id: string
  kind: string
  statement: string
  confidence: number
  tags: string[]
  source_section?: string
  created_at: string
}

export interface CreateRunRequest {
  title: string
  context_dump: string
  objective: string[]
  risk_profile: {
    stakes: string[]
    failure_definition: string
  }
}

// Intake response types
export interface IntakeResponse {
  run_id: string
  extracted: {
    problem_statement: string
    objectives: string[]
    constraints: string[]
    stakes: string
    explicit_asks: string[]
    ambiguities: string[]
    suggested_modes: string[]
  }
  questions: ClarifyingQuestion[]
}

export interface ClarifyingQuestion {
  id: string
  question: string
  priority: 'critical' | 'important' | 'nice_to_have'
  options?: string[]
  unlocks_modes: string[]
}

export interface ClarifyResponse {
  run_id: string
  status: string
  updated_state: any
}

// API functions
export const runsApi = {
  list: () => api.get<Run[]>('/runs/').then(r => r.data),
  
  get: (runId: string) => api.get<RunDetail>(`/runs/${runId}`).then(r => r.data),
  
  create: (data: CreateRunRequest) => api.post<Run>('/runs/', data).then(r => r.data),
  
  // New intake-based flow
  intake: (contextDump: string) => 
    api.post<IntakeResponse>('/runs/intake', { context_dump: contextDump }).then(r => r.data),
  
  submitClarifications: (runId: string, answers: Record<string, string>) =>
    api.post<ClarifyResponse>(`/runs/${runId}/clarify`, { answers }).then(r => r.data),
  
  execute: (runId: string, maxSteps = 10) =>
    api.post(`/runs/${runId}/execute-pipeline`, null, { params: { max_steps: maxSteps } })
      .then(r => r.data),
  
  // Stream execution with SSE
  streamExecution: (runId: string, maxSteps = 10) => {
    const eventSource = new EventSource(`${API_BASE}/runs/${runId}/stream?max_steps=${maxSteps}`)
    return eventSource
  },
  
  selectMode: (runId: string, userQuery?: string) => 
    api.post(`/runs/${runId}/select-mode`, null, { params: { user_query: userQuery } })
      .then(r => r.data),
  
  executeStep: (runId: string, modeName?: string, userQuery?: string) =>
    api.post<Step>(`/runs/${runId}/execute`, { mode_name: modeName, user_query: userQuery })
      .then(r => r.data),
  
  runFull: (runId: string, maxSteps = 10) =>
    api.post(`/runs/${runId}/run-full`, null, { params: { max_steps: maxSteps } })
      .then(r => r.data),
  
  getStepDetail: (runId: string, stepId: string) =>
    api.get(`/runs/${runId}/steps/${stepId}`).then(r => r.data),
  
  getArtifacts: (runId: string) =>
    api.get(`/runs/${runId}/artifacts`).then(r => r.data),
  
  getArtifactContent: (runId: string, artifactId: string) =>
    api.get(`/runs/${runId}/artifacts/${artifactId}/content`).then(r => r.data),
}

export const modesApi = {
  list: () => api.get<{ modes: Mode[], count: number }>('/modes/').then(r => r.data),
  
  get: (modeName: string) => api.get<Mode>(`/modes/${modeName}`).then(r => r.data),
  
  getStages: () => api.get('/modes/stages').then(r => r.data),
  
  getByStage: (stageNumber: number) => api.get(`/modes/by-stage/${stageNumber}`).then(r => r.data),
}

export const insightsApi = {
  getRunInsights: (runId: string, kind?: string) =>
    api.get(`/insights/run/${runId}`, { params: { kind } }).then(r => r.data),
  
  getByKind: (runId: string) =>
    api.get(`/insights/run/${runId}/by-kind`).then(r => r.data),
  
  getConstraints: (runId: string) =>
    api.get(`/insights/run/${runId}/constraints`).then(r => r.data),
  
  getDecisions: (runId: string) =>
    api.get(`/insights/run/${runId}/decisions`).then(r => r.data),
  
  getGraph: (runId: string) =>
    api.get(`/insights/run/${runId}/graph`).then(r => r.data),
  
  getDetail: (insightId: string) =>
    api.get(`/insights/${insightId}`).then(r => r.data),
}

export const queryApi = {
  search: (query: string, runId?: string, limit = 20) =>
    api.post('/query/search', { query, run_id: runId, limit }).then(r => r.data),
  
  ask: (query: string, runId?: string) =>
    api.post('/query/ask', { query, run_id: runId }).then(r => r.data),
  
  getRunSummary: (runId: string) =>
    api.get(`/query/runs/${runId}/summary`).then(r => r.data),
  
  getAllConstraints: (limit = 100) =>
    api.get('/query/cross-run/constraints', { params: { limit } }).then(r => r.data),
  
  getAllDecisions: (limit = 100) =>
    api.get('/query/cross-run/decisions', { params: { limit } }).then(r => r.data),
  
  // Enhanced query methods
  vectorSearch: (query: string, runId?: string, kind?: string, limit = 20) =>
    api.post('/query/vector', { query, run_id: runId, kind, limit }).then(r => r.data),
  
  structuredQuery: (filters: {
    run_id?: string
    kinds?: string[]
    min_confidence?: number
    max_confidence?: number
    status?: string
    stage?: number
    has_evidence?: boolean
    tags?: string[]
    limit?: number
  }) =>
    api.post('/query/structured', filters).then(r => r.data),
  
  graphQuery: (startNodeId: string, direction = 'both', relationTypes?: string[], maxDepth = 3) =>
    api.post('/query/graph', {
      start_node_id: startNodeId,
      direction,
      relation_types: relationTypes,
      max_depth: maxDepth,
    }).then(r => r.data),
  
  hybridSearch: (query: string, runId?: string, kinds?: string[], minConfidence?: number, limit = 20) =>
    api.post('/query/hybrid', {
      query,
      run_id: runId,
      kinds,
      min_confidence: minConfidence,
      limit,
    }).then(r => r.data),
}

// Graph API for Map View
export const graphApi = {
  getRunGraph: (runId: string, includeArtifacts = true, includeInsights = true, includeDecisions = true) =>
    api.get(`/graph/${runId}`, {
      params: { include_artifacts: includeArtifacts, include_insights: includeInsights, include_decisions: includeDecisions }
    }).then(r => r.data),
  
  getNodeDetail: (runId: string, nodeId: string) =>
    api.get(`/graph/${runId}/node/${nodeId}`).then(r => r.data),
  
  forkFromNode: (runId: string, nodeId: string, newTitle?: string, modifiedConstraints?: string[]) =>
    api.post(`/graph/${runId}/fork/${nodeId}`, {
      new_title: newTitle,
      modified_constraints: modifiedConstraints,
    }).then(r => r.data),
  
  getSuggestedLayout: (runId: string) =>
    api.get(`/graph/${runId}/layout`).then(r => r.data),
}

// Ledger API for Ledger View
export const ledgerApi = {
  getLedger: (runId: string, kind?: string, status?: string, minConfidence?: number) =>
    api.get(`/ledger/${runId}`, {
      params: { kind, status, min_confidence: minConfidence }
    }).then(r => r.data),
  
  updateInsight: (insightId: string, update: { status?: string; user_confidence?: number; impact?: string }) =>
    api.patch(`/ledger/insight/${insightId}`, update).then(r => r.data),
  
  supersedeInsight: (insightId: string, newStatement: string, newConfidence: number, reason: string) =>
    api.post(`/ledger/insight/${insightId}/supersede`, {
      new_statement: newStatement,
      new_confidence: newConfidence,
      reason,
    }).then(r => r.data),
  
  getInsightDependencies: (insightId: string) =>
    api.get(`/ledger/insight/${insightId}/dependencies`).then(r => r.data),
  
  addEvidence: (insightId: string, artifactId: string, excerpt: string, startChar = 0, endChar = 0) =>
    api.post(`/ledger/insight/${insightId}/evidence`, {
      artifact_id: artifactId,
      excerpt,
      start_char: startChar,
      end_char: endChar,
    }).then(r => r.data),
  
  getEvidence: (insightId: string) =>
    api.get(`/ledger/insight/${insightId}/evidence`).then(r => r.data),
  
  getLedgerSummary: (runId: string) =>
    api.get(`/ledger/${runId}/summary`).then(r => r.data),
}

// Provenance API
export const provenanceApi = {
  getChain: (insightId: string, maxDepth = 10) =>
    api.get(`/insights/provenance/${insightId}/chain`, { params: { max_depth: maxDepth } }).then(r => r.data),
  
  getStrength: (insightId: string) =>
    api.get(`/insights/provenance/${insightId}/strength`).then(r => r.data),
  
  getImpact: (insightId: string) =>
    api.get(`/insights/provenance/${insightId}/impact`).then(r => r.data),
}

// Reports API
export const reportsApi = {
  listTemplates: () =>
    api.get('/reports/templates').then(r => r.data),
  
  getTemplate: (templateId: string) =>
    api.get(`/reports/templates/${templateId}`).then(r => r.data),
  
  createTemplate: (name: string, description: string, sections: any[], filters?: any) =>
    api.post('/reports/templates', { name, description, sections, filters }).then(r => r.data),
  
  generateReport: (runId: string, templateId: string, title?: string, artifactIds?: string[], insightIds?: string[]) =>
    api.post('/reports/generate', {
      run_id: runId,
      template_id: templateId,
      title,
      include_artifact_ids: artifactIds,
      include_insight_ids: insightIds,
    }).then(r => r.data),
  
  getReport: (reportId: string) =>
    api.get(`/reports/${reportId}`).then(r => r.data),
  
  listRunReports: (runId: string) =>
    api.get(`/reports/run/${runId}`).then(r => r.data),
  
  deleteReport: (reportId: string) =>
    api.delete(`/reports/${reportId}`).then(r => r.data),
}

// State API - RunState, Events, Tripwires, Context Pack
export const stateApi = {
  // RunState
  getState: (runId: string) =>
    api.get(`/state/${runId}`).then(r => r.data),
  
  getStateSummary: (runId: string) =>
    api.get(`/state/${runId}/summary`).then(r => r.data),
  
  updateProblem: (runId: string, statement: string, clarityScore?: number) =>
    api.patch(`/state/${runId}/problem`, { statement, clarity_score: clarityScore }).then(r => r.data),
  
  addConstraint: (runId: string, statement: string, confidence = 1.0) =>
    api.post(`/state/${runId}/constraints`, { statement, confidence }).then(r => r.data),
  
  addQuestion: (runId: string, question: string, voiScore = 0.5, kind = 'unknown', blockingDecisions?: string[]) =>
    api.post(`/state/${runId}/questions`, {
      question,
      voi_score: voiScore,
      kind,
      blocking_decisions: blockingDecisions,
    }).then(r => r.data),
  
  resolveQuestion: (runId: string, questionIndex: number, resolution: string) =>
    api.post(`/state/${runId}/questions/${questionIndex}/resolve`, null, {
      params: { resolution }
    }).then(r => r.data),
  
  checkTermination: (runId: string) =>
    api.get(`/state/${runId}/termination-check`).then(r => r.data),
  
  // Events
  getEvents: (runId: string, eventType?: string, actorType?: string, limit = 100, offset = 0) =>
    api.get(`/state/${runId}/events`, {
      params: { event_type: eventType, actor_type: actorType, limit, offset }
    }).then(r => r.data),
  
  getEventTimeline: (runId: string) =>
    api.get(`/state/${runId}/events/timeline`).then(r => r.data),
  
  getEventTypes: (runId: string) =>
    api.get(`/state/${runId}/events/types`).then(r => r.data),
  
  // Tripwires
  getTripwires: (runId: string, decisionId?: string, status?: string) =>
    api.get(`/state/${runId}/tripwires`, {
      params: { decision_id: decisionId, status }
    }).then(r => r.data),
  
  createTripwire: (
    runId: string,
    decisionId: string,
    conditionType: string,
    conditionDescription: string,
    threshold: any,
    monitoredInsightIds?: string[]
  ) =>
    api.post(`/state/${runId}/tripwires`, {
      decision_id: decisionId,
      condition_type: conditionType,
      condition_description: conditionDescription,
      threshold,
      monitored_insight_ids: monitoredInsightIds,
    }).then(r => r.data),
  
  triggerTripwire: (tripwireId: string, reason: string) =>
    api.post(`/state/tripwires/${tripwireId}/trigger`, null, {
      params: { reason }
    }).then(r => r.data),
  
  dismissTripwire: (tripwireId: string) =>
    api.delete(`/state/tripwires/${tripwireId}`).then(r => r.data),
  
  // Context Pack Builder
  generateContextPack: (runId: string, modeName: string, tightness = 'normal') =>
    api.post(`/state/${runId}/context-pack`, {
      mode_name: modeName,
      tightness,
    }).then(r => r.data),
  
  previewContextPack: (runId: string, modeName: string, tightness = 'normal') =>
    api.get(`/state/${runId}/context-pack/preview`, {
      params: { mode_name: modeName, tightness }
    }).then(r => r.data),
  
  // VOI Mode Rankings
  getModeRankings: (runId: string) =>
    api.get(`/state/${runId}/mode-rankings`).then(r => r.data),
  
  getRecommendedMode: (runId: string) =>
    api.get(`/state/${runId}/next-mode`).then(r => r.data),
}

// Types for State API
export interface RunState {
  run_id: string
  state_id: string
  version: number
  problem: {
    statement: string
    clarity_score: number
  }
  binding_constraints: Array<{
    statement: string
    source_insight_id: string
    locked_at: string
    confidence: number
  }>
  open_questions: Array<{
    question: string
    voi_score: number
    blocking_decisions: string[]
    source_step_id?: string
    kind: string
  }>
  decision_queue: Array<{
    question: string
    urgency: number
    options: string[]
    dependencies: string[]
    blocking: boolean
  }>
  key_findings: Array<{
    finding: string
    source_step_id: string
    confidence: number
  }>
  unknown_unknowns: Array<{
    description: string
    source_step_id?: string
    addressed: boolean
  }>
  artifact_staleness: Record<string, { stale: boolean; reason?: string }>
  deliverables_status: Record<string, string>
  termination_ready: boolean
  termination_reason?: string
}

export interface Event {
  event_id: string
  timestamp: string
  event_type: string
  actor_type: string
  actor_id: string
  payload: any
  step_id?: string
  insight_id?: string
  decision_id?: string
}

export interface Tripwire {
  tripwire_id: string
  decision_id: string
  condition_type: string
  condition_description: string
  threshold: any
  monitored_insight_ids: string[]
  status: string
  triggered_at?: string
  triggered_reason?: string
}

export interface ModeRanking {
  rank: number
  mode_name: string
  voi: number
  cost: number
  risk: number
  final_score: number
  reasoning: string
}

