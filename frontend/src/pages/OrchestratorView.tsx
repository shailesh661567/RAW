/**
 * OrchestratorView - Live visualization of the orchestrator's decision-making process.
 * 
 * Shows:
 * - Mode selection with VOI scores
 * - Context packs being passed to each mode
 * - Insights being extracted and synthesized
 * - Real-time state updates
 */

import { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import ReactMarkdown from 'react-markdown';

// Types for SSE events
interface ModeCandidate {
  mode: string;
  voi: number;
  cost: number;
  risk: number;
  final_score: number;
  reasoning: string;
}

interface OrchestratorEvent {
  type: string;
  step?: number;
  mode?: string;
  message?: string;
  candidates?: ModeCandidate[];
  selection_details?: {
    mode_name: string;
    voi: number;
    cost: number;
    risk: number;
    final_score: number;
    reasoning: string;
  };
  context?: {
    mission?: string;
    binding_constraints_count?: number;
    binding_constraints?: string[];
    key_findings_count?: number;
    key_findings?: string[];
    open_questions_count?: number;
    open_questions?: string[];
    forbidden_moves?: string[];
  };
  output?: {
    status?: string;
    summary?: string;
    key_findings?: string[];
    constraints_to_lock?: string[];
    decisions_made?: string[];
    open_questions?: string[];
    recommended_next_mode?: string;
  };
  new_insights?: Array<{
    id: string;
    content: string;
    kind: string;
    confidence: number;
  }>;
  total_insights?: number;
  synthesis?: {
    total_findings: number;
    by_mode: Record<string, number>;
    locked_constraints: string[];
  };
  state?: {
    problem_clarity: number;
    open_questions_count: number;
    key_findings_count: number;
    decisions_pending: number;
    constraints_locked: number;
    unknown_unknowns_count: number;
  };
  from_stage?: number;
  to_stage?: number;
  new_stage_name?: string;
  available_modes?: string[];
  error?: string;
  traceback?: string;
  status?: string;
  steps_executed?: number;
  modes_used?: string[];
  locked_constraints?: string[];
  reflection?: {
    key_learnings: string[];
    questions_answered: Array<{question: string; answer: string; status: string}>;
    new_questions: string[];
    goal_progress: number;
    should_continue: boolean;
    recommended_focus: string;
    reasoning: string;
  };
}

interface StepLog {
  step: number;
  events: OrchestratorEvent[];
  eventIds: Set<string>;  // Track seen events to prevent duplicates
  mode?: string;
  status: 'thinking' | 'selecting' | 'executing' | 'complete' | 'error';
}

const STAGE_NAMES: Record<number, string> = {
  1: 'Understand',
  2: 'Strategy',
  3: 'Obstacles',
  4: 'Build',
  5: 'Communicate',
};

export default function OrchestratorView() {
  const { runId } = useParams<{ runId: string }>();
  const navigate = useNavigate();
  
  const [isRunning, setIsRunning] = useState(false);
  const [isPaused, setIsPaused] = useState(false);
  const [stepLogs, setStepLogs] = useState<StepLog[]>([]);
  const [currentStep, setCurrentStep] = useState(0);
  const [selectedStep, setSelectedStep] = useState<number | null>(null);
  const [pipelineStatus, setPipelineStatus] = useState<'idle' | 'running' | 'completed' | 'error'>('idle');
  const [finalSummary, setFinalSummary] = useState<OrchestratorEvent | null>(null);
  const [allInsights, setAllInsights] = useState<Array<{id: string; content: string; kind: string; confidence: number}>>([]);
  const [currentState, setCurrentState] = useState<OrchestratorEvent['state'] | null>(null);
  
  const eventSourceRef = useRef<EventSource | null>(null);
  const logsEndRef = useRef<HTMLDivElement>(null);
  const seenEventsRef = useRef<Set<string>>(new Set());  // Track seen events for deduplication
  
  // Auto-scroll to bottom
  useEffect(() => {
    if (logsEndRef.current && !selectedStep) {
      logsEndRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [stepLogs, selectedStep]);
  
  const startExecution = () => {
    if (!runId || isRunning) return;
    
    setIsRunning(true);
    setPipelineStatus('running');
    setStepLogs([]);
    setCurrentStep(0);
    setAllInsights([]);
    seenEventsRef.current.clear();  // Reset seen events for new execution
    
    const es = new EventSource(`http://localhost:8000/api/v1/runs/${runId}/auto-execute?max_steps=15`);
    eventSourceRef.current = es;
    
    es.onmessage = (event) => {
      try {
        const data: OrchestratorEvent = JSON.parse(event.data);
        handleEvent(data);
      } catch (e) {
        console.error('Failed to parse event:', e);
      }
    };
    
    es.onerror = () => {
      es.close();
      setIsRunning(false);
      if (pipelineStatus === 'running') {
        setPipelineStatus('error');
      }
    };
  };
  
  const handleEvent = (event: OrchestratorEvent) => {
    const step = event.step || currentStep;
    
    // For certain event types, use a stable ID to prevent duplicates
    // This handles React StrictMode's double-invocation of state updaters
    const dedupeTypes = ['orchestrator_thinking', 'mode_candidates', 'mode_selected', 'context_pack', 'mode_executing', 'mode_output'];
    const stableEventId = `${step}-${event.type}-${event.mode || ''}`;
    
    if (dedupeTypes.includes(event.type)) {
      if (seenEventsRef.current.has(stableEventId)) {
        // Skip duplicate event
        return;
      }
      seenEventsRef.current.add(stableEventId);
    }
    
    setStepLogs(prev => {
      const updated = [...prev];
      let stepLog = updated.find(s => s.step === step);
      
      if (!stepLog && step > 0) {
        stepLog = { step, events: [], eventIds: new Set(), status: 'thinking' };
        updated.push(stepLog);
      }
      
      if (stepLog) {
        stepLog.events.push(event);
        
        // Update step status based on event type
        if (event.type === 'orchestrator_thinking') {
          stepLog.status = 'thinking';
        } else if (event.type === 'mode_candidates' || event.type === 'mode_selected') {
          stepLog.status = 'selecting';
          if (event.mode) stepLog.mode = event.mode;
        } else if (event.type === 'mode_executing') {
          stepLog.status = 'executing';
        } else if (event.type === 'mode_output' || event.type === 'insights_extracted') {
          stepLog.status = 'complete';
        } else if (event.type === 'mode_error') {
          stepLog.status = 'error';
        }
      }
      
      return updated;
    });
    
    // Handle specific event types
    if (event.type === 'orchestrator_thinking' && event.step) {
      setCurrentStep(event.step);
    }
    
    if (event.type === 'insights_extracted' && event.new_insights) {
      setAllInsights(prev => [...prev, ...event.new_insights!]);
    }
    
    if (event.type === 'state_update' && event.state) {
      setCurrentState(event.state);
    }
    
    if (event.type === 'pipeline_complete') {
      setFinalSummary(event);
      setPipelineStatus('completed');
      setIsRunning(false);
      eventSourceRef.current?.close();
    }
    
    if (event.type === 'fatal_error') {
      setPipelineStatus('error');
      setIsRunning(false);
      eventSourceRef.current?.close();
    }
  };
  
  const stopExecution = () => {
    eventSourceRef.current?.close();
    setIsRunning(false);
  };
  
  // Get events for selected step or current step
  const displayStep = selectedStep !== null ? selectedStep : currentStep;
  const displayEvents = stepLogs.find(s => s.step === displayStep)?.events || [];
  
  return (
    <div className="min-h-screen bg-[#0a0a0f] text-gray-100">
      {/* Header */}
      <header className="bg-[#12121a] border-b border-purple-900/30 px-6 py-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-4">
            <button 
              onClick={() => navigate('/')}
              className="text-gray-400 hover:text-white transition"
            >
              ← Back
            </button>
            <div>
              <h1 className="text-xl font-bold bg-gradient-to-r from-purple-400 to-pink-500 bg-clip-text text-transparent">
                Orchestrator View
              </h1>
              <p className="text-sm text-gray-500">Run: {runId}</p>
            </div>
          </div>
          
          <div className="flex items-center gap-4">
            {/* Status Badge */}
            <div className={`px-3 py-1 rounded-full text-sm font-medium ${
              pipelineStatus === 'idle' ? 'bg-gray-800 text-gray-400' :
              pipelineStatus === 'running' ? 'bg-purple-900/50 text-purple-300 animate-pulse' :
              pipelineStatus === 'completed' ? 'bg-green-900/50 text-green-300' :
              'bg-red-900/50 text-red-300'
            }`}>
              {pipelineStatus === 'idle' && '⏸ Idle'}
              {pipelineStatus === 'running' && '🔄 Running'}
              {pipelineStatus === 'completed' && '✓ Complete'}
              {pipelineStatus === 'error' && '✗ Error'}
            </div>
            
            {/* Control Buttons */}
            {!isRunning ? (
              <button
                onClick={startExecution}
                disabled={pipelineStatus === 'completed'}
                className="px-4 py-2 bg-gradient-to-r from-purple-600 to-pink-600 hover:from-purple-500 hover:to-pink-500 disabled:opacity-50 disabled:cursor-not-allowed rounded-lg font-medium transition"
              >
                {pipelineStatus === 'completed' ? 'Completed' : '▶ Start Auto-Execute'}
              </button>
            ) : (
              <button
                onClick={stopExecution}
                className="px-4 py-2 bg-red-600 hover:bg-red-500 rounded-lg font-medium transition"
              >
                ⏹ Stop
              </button>
            )}
          </div>
        </div>
      </header>
      
      <div className="flex h-[calc(100vh-73px)]">
        {/* Left Panel: Step Timeline */}
        <div className="w-64 bg-[#0d0d14] border-r border-purple-900/20 overflow-y-auto">
          <div className="p-4">
            <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-4">
              Pipeline Steps
            </h2>
            
            {stepLogs.length === 0 ? (
              <div className="text-gray-500 text-sm text-center py-8">
                Click "Start Auto-Execute" to begin
              </div>
            ) : (
              <div className="space-y-2">
                {stepLogs.map((log) => (
                  <button
                    key={log.step}
                    onClick={() => setSelectedStep(selectedStep === log.step ? null : log.step)}
                    className={`w-full text-left p-3 rounded-lg transition ${
                      selectedStep === log.step 
                        ? 'bg-purple-900/40 border border-purple-500/50' 
                        : log.step === currentStep
                        ? 'bg-purple-900/20 border border-purple-500/30'
                        : 'bg-[#15151f] hover:bg-[#1a1a25]'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-sm">Step {log.step}</span>
                      <span className={`text-xs px-2 py-0.5 rounded ${
                        log.status === 'thinking' ? 'bg-yellow-900/50 text-yellow-300' :
                        log.status === 'selecting' ? 'bg-blue-900/50 text-blue-300' :
                        log.status === 'executing' ? 'bg-purple-900/50 text-purple-300' :
                        log.status === 'complete' ? 'bg-green-900/50 text-green-300' :
                        'bg-red-900/50 text-red-300'
                      }`}>
                        {log.status}
                      </span>
                    </div>
                    {log.mode && (
                      <div className="text-xs text-gray-400 mt-1 truncate">
                        {log.mode}
                      </div>
                    )}
                  </button>
                ))}
              </div>
            )}
          </div>
          
          {/* State Summary */}
          {currentState && (
            <div className="p-4 border-t border-purple-900/20">
              <h3 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-3">
                Current State
              </h3>
              <div className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <span className="text-gray-500">Clarity</span>
                  <span className="text-purple-300">{((currentState.problem_clarity || 0) * 100).toFixed(0)}%</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-500">Open Questions</span>
                  <span className="text-yellow-300">{currentState.open_questions_count}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-500">Key Findings</span>
                  <span className="text-green-300">{currentState.key_findings_count}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-500">Decisions Pending</span>
                  <span className="text-orange-300">{currentState.decisions_pending}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-500">Constraints</span>
                  <span className="text-blue-300">{currentState.constraints_locked}</span>
                </div>
              </div>
            </div>
          )}
        </div>
        
        {/* Center Panel: Event Details */}
        <div className="flex-1 overflow-y-auto p-6">
          {displayEvents.length === 0 ? (
            <div className="flex items-center justify-center h-full text-gray-500">
              <div className="text-center">
                <div className="text-6xl mb-4">🧠</div>
                <p>Orchestrator events will appear here</p>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              {displayEvents.map((event, idx) => (
                <EventCard key={idx} event={event} />
              ))}
              <div ref={logsEndRef} />
            </div>
          )}
        </div>
        
        {/* Right Panel: Insights & Synthesis */}
        <div className="w-80 bg-[#0d0d14] border-l border-purple-900/20 overflow-y-auto">
          <div className="p-4">
            <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-4">
              Accumulated Insights ({allInsights.length})
            </h2>
            
            {allInsights.length === 0 ? (
              <div className="text-gray-500 text-sm text-center py-8">
                Insights will accumulate here as modes execute
              </div>
            ) : (
              <div className="space-y-3">
                {allInsights.slice(-20).reverse().map((insight, idx) => (
                  <div 
                    key={insight.id || idx}
                    className="p-3 bg-[#15151f] rounded-lg border border-purple-900/20"
                  >
                    <div className="flex items-center justify-between mb-2">
                      <span className={`text-xs px-2 py-0.5 rounded ${
                        insight.kind === 'finding' ? 'bg-green-900/50 text-green-300' :
                        insight.kind === 'constraint' ? 'bg-blue-900/50 text-blue-300' :
                        insight.kind === 'hypothesis' ? 'bg-yellow-900/50 text-yellow-300' :
                        insight.kind === 'decision' ? 'bg-purple-900/50 text-purple-300' :
                        'bg-gray-800 text-gray-400'
                      }`}>
                        {insight.kind}
                      </span>
                      <span className="text-xs text-gray-500">
                        {(insight.confidence * 100).toFixed(0)}%
                      </span>
                    </div>
                    <div className="text-sm text-gray-300 leading-relaxed prose prose-sm prose-invert max-w-none">
                      <ReactMarkdown>{insight.content}</ReactMarkdown>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
          
          {/* Final Summary */}
          {finalSummary && (
            <div className="p-4 border-t border-purple-900/20">
              <h3 className="text-sm font-semibold text-green-400 uppercase tracking-wider mb-3">
                ✓ Pipeline Complete
              </h3>
              <div className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <span className="text-gray-500">Steps Executed</span>
                  <span className="text-white">{finalSummary.steps_executed}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-500">Total Insights</span>
                  <span className="text-white">{finalSummary.total_insights}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-gray-500">Modes Used</span>
                  <span className="text-white">{finalSummary.modes_used?.length}</span>
                </div>
              </div>
              
              <button
                onClick={() => navigate(`/run/${runId}`)}
                className="w-full mt-4 px-4 py-2 bg-purple-600 hover:bg-purple-500 rounded-lg text-sm font-medium transition"
              >
                View Full Results →
              </button>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// Event Card Component
function EventCard({ event }: { event: OrchestratorEvent }) {
  const [expanded, setExpanded] = useState(false);
  
  const getEventIcon = () => {
    switch (event.type) {
      case 'orchestrator_thinking': return '🧠';
      case 'mode_candidates': return '📊';
      case 'mode_selected': return '✅';
      case 'orchestrator_reflection': return '🤔';
      case 'context_pack': return '📦';
      case 'mode_executing': return '⚡';
      case 'mode_output': return '📤';
      case 'insights_extracted': return '💡';
      case 'synthesis_update': return '🔗';
      case 'state_update': return '📈';
      case 'stage_transition': return '🚀';
      case 'mode_error': return '❌';
      case 'pipeline_complete': return '🎉';
      default: return '📌';
    }
  };
  
  const getEventColor = () => {
    switch (event.type) {
      case 'orchestrator_thinking': return 'border-yellow-500/30 bg-yellow-900/10';
      case 'mode_candidates': return 'border-blue-500/30 bg-blue-900/10';
      case 'mode_selected': return 'border-green-500/30 bg-green-900/10';
      case 'orchestrator_reflection': return 'border-orange-500/30 bg-orange-900/10';
      case 'context_pack': return 'border-purple-500/30 bg-purple-900/10';
      case 'mode_executing': return 'border-purple-500/30 bg-purple-900/10';
      case 'mode_output': return 'border-cyan-500/30 bg-cyan-900/10';
      case 'insights_extracted': return 'border-amber-500/30 bg-amber-900/10';
      case 'synthesis_update': return 'border-pink-500/30 bg-pink-900/10';
      case 'state_update': return 'border-indigo-500/30 bg-indigo-900/10';
      case 'stage_transition': return 'border-emerald-500/30 bg-emerald-900/10';
      case 'mode_error': return 'border-red-500/30 bg-red-900/10';
      default: return 'border-gray-500/30 bg-gray-900/10';
    }
  };
  
  return (
    <div className={`border rounded-lg p-4 ${getEventColor()}`}>
      <div 
        className="flex items-start justify-between cursor-pointer"
        onClick={() => setExpanded(!expanded)}
      >
        <div className="flex items-start gap-3">
          <span className="text-2xl">{getEventIcon()}</span>
          <div>
            <h3 className="font-semibold text-sm uppercase tracking-wider text-gray-300">
              {event.type.replace(/_/g, ' ')}
            </h3>
            {event.mode && (
              <p className="text-purple-400 text-sm font-medium mt-1">{event.mode}</p>
            )}
            {event.message && (
              <p className="text-gray-400 text-sm mt-1">{event.message}</p>
            )}
          </div>
        </div>
        <span className="text-gray-500 text-sm">
          {expanded ? '▼' : '▶'}
        </span>
      </div>
      
      {expanded && (
        <div className="mt-4 space-y-4">
          {/* Mode Candidates */}
          {event.candidates && (
            <div>
              <h4 className="text-xs font-semibold text-gray-500 uppercase mb-2">VOI Rankings</h4>
              <div className="space-y-2">
                {event.candidates.map((c, i) => (
                  <div key={i} className="flex items-center gap-3 text-sm">
                    <span className="w-4 text-gray-500">{i + 1}</span>
                    <div className="flex-1">
                      <div className="flex justify-between">
                        <span className="text-gray-300">{c.mode}</span>
                        <span className="text-purple-400 font-mono">{c.final_score.toFixed(3)}</span>
                      </div>
                      <div className="flex gap-4 text-xs text-gray-500 mt-0.5">
                        <span>VOI: {c.voi.toFixed(2)}</span>
                        <span>Cost: {c.cost.toFixed(2)}</span>
                        <span>Risk: {c.risk.toFixed(2)}</span>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
          
          {/* Selection Details */}
          {event.selection_details && (
            <div>
              <h4 className="text-xs font-semibold text-gray-500 uppercase mb-2">Selection Reasoning</h4>
              <div className="bg-black/30 rounded p-3 text-sm">
                <p className="text-gray-300">{event.selection_details.reasoning}</p>
                <div className="flex gap-4 mt-2 text-xs text-gray-500">
                  <span>VOI: {event.selection_details.voi}</span>
                  <span>Cost: {event.selection_details.cost}</span>
                  <span>Risk: {event.selection_details.risk}</span>
                  <span className="text-purple-400">Score: {event.selection_details.final_score}</span>
                </div>
              </div>
            </div>
          )}
          
          {/* Context Pack */}
          {event.context && (
            <div>
              <h4 className="text-xs font-semibold text-gray-500 uppercase mb-2">Context Pack</h4>
              <div className="space-y-2 text-sm">
                {event.context.mission && (
                  <div>
                    <span className="text-gray-500">Mission:</span>
                    <p className="text-gray-300 mt-1">{event.context.mission}</p>
                  </div>
                )}
                {event.context.binding_constraints && event.context.binding_constraints.length > 0 && (
                  <div>
                    <span className="text-gray-500">Constraints ({event.context.binding_constraints_count}):</span>
                    <ul className="list-disc list-inside text-gray-400 mt-1">
                      {event.context.binding_constraints.map((c, i) => (
                        <li key={i}>{c}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {event.context.key_findings && event.context.key_findings.length > 0 && (
                  <div>
                    <span className="text-gray-500">Key Findings ({event.context.key_findings_count}):</span>
                    <ul className="list-disc list-inside text-gray-400 mt-1">
                      {event.context.key_findings.map((f, i) => (
                        <li key={i}>{f}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </div>
          )}
          
          {/* Mode Output */}
          {event.output && (
            <div>
              <h4 className="text-xs font-semibold text-gray-500 uppercase mb-2">Mode Output</h4>
              <div className="space-y-2 text-sm">
                {event.output.summary && (
                  <div className="bg-black/30 rounded p-3">
                    <p className="text-gray-300 whitespace-pre-wrap">{event.output.summary}</p>
                  </div>
                )}
                {event.output.key_findings && event.output.key_findings.length > 0 && (
                  <div>
                    <span className="text-gray-500">Key Findings:</span>
                    <ul className="list-disc list-inside text-green-400/80 mt-1">
                      {event.output.key_findings.map((f, i) => (
                        <li key={i}>{f}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {event.output.constraints_to_lock && event.output.constraints_to_lock.length > 0 && (
                  <div>
                    <span className="text-gray-500">Constraints to Lock:</span>
                    <ul className="list-disc list-inside text-blue-400/80 mt-1">
                      {event.output.constraints_to_lock.map((c, i) => (
                        <li key={i}>{c}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {event.output.recommended_next_mode && (
                  <div className="flex items-center gap-2">
                    <span className="text-gray-500">Recommended Next:</span>
                    <span className="text-purple-400">{event.output.recommended_next_mode}</span>
                  </div>
                )}
              </div>
            </div>
          )}
          
          {/* Insights */}
          {event.new_insights && event.new_insights.length > 0 && (
            <div>
              <h4 className="text-xs font-semibold text-gray-500 uppercase mb-2">
                Insights Extracted ({event.new_insights.length})
              </h4>
              <div className="space-y-2">
                {event.new_insights.map((insight, i) => (
                  <div key={i} className="bg-black/30 rounded p-2 text-sm">
                    <div className="flex items-center gap-2 mb-1">
                      <span className="text-xs px-1.5 py-0.5 rounded bg-purple-900/50 text-purple-300">
                        {insight.kind}
                      </span>
                      <span className="text-xs text-gray-500">
                        {(insight.confidence * 100).toFixed(0)}% confidence
                      </span>
                    </div>
                    <div className="text-gray-300 prose prose-sm prose-invert max-w-none">
                      <ReactMarkdown>{insight.content}</ReactMarkdown>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
          
          {/* Stage Transition */}
          {event.type === 'stage_transition' && (
            <div className="bg-emerald-900/20 rounded p-3">
              <div className="flex items-center gap-4">
                <div className="text-center">
                  <div className="text-2xl">📍</div>
                  <div className="text-xs text-gray-500">Stage {event.from_stage}</div>
                </div>
                <div className="text-2xl text-emerald-500">→</div>
                <div className="text-center">
                  <div className="text-2xl">🎯</div>
                  <div className="text-xs text-emerald-400">Stage {event.to_stage}</div>
                  <div className="text-sm text-emerald-300">{event.new_stage_name}</div>
                </div>
              </div>
              {event.available_modes && (
                <div className="mt-3 text-sm text-gray-400">
                  Available modes: {event.available_modes.join(', ')}
                </div>
              )}
            </div>
          )}
          
          {/* Orchestrator Reflection */}
          {event.reflection && (
            <div>
              <h4 className="text-xs font-semibold text-gray-500 uppercase mb-3">Orchestrator Reflection</h4>
              
              {/* Goal Progress Bar */}
              <div className="mb-4">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-sm text-gray-400">Goal Progress</span>
                  <span className={`text-sm font-semibold ${
                    event.reflection.goal_progress >= 80 ? 'text-green-400' :
                    event.reflection.goal_progress >= 50 ? 'text-yellow-400' :
                    'text-orange-400'
                  }`}>
                    {event.reflection.goal_progress.toFixed(0)}%
                  </span>
                </div>
                <div className="w-full h-2 bg-gray-800 rounded-full overflow-hidden">
                  <div 
                    className={`h-full transition-all duration-500 ${
                      event.reflection.goal_progress >= 80 ? 'bg-green-500' :
                      event.reflection.goal_progress >= 50 ? 'bg-yellow-500' :
                      'bg-orange-500'
                    }`}
                    style={{ width: `${event.reflection.goal_progress}%` }}
                  />
                </div>
              </div>
              
              {/* Key Learnings */}
              {event.reflection.key_learnings?.length > 0 && (
                <div className="mb-4">
                  <h5 className="text-xs font-semibold text-gray-500 mb-2">Key Learnings</h5>
                  <ul className="list-disc list-inside space-y-1">
                    {event.reflection.key_learnings.map((learning, i) => (
                      <li key={i} className="text-sm text-green-300">{learning}</li>
                    ))}
                  </ul>
                </div>
              )}
              
              {/* Questions Answered */}
              {event.reflection.questions_answered?.length > 0 && (
                <div className="mb-4">
                  <h5 className="text-xs font-semibold text-gray-500 mb-2">
                    Questions Resolved ({event.reflection.questions_answered.length})
                  </h5>
                  <div className="space-y-2">
                    {event.reflection.questions_answered.map((qa, i) => (
                      <div key={i} className="bg-black/30 rounded p-2">
                        <div className="text-sm text-blue-300 font-medium">Q: {qa.question}</div>
                        <div className="text-sm text-gray-300 mt-1">A: {qa.answer}</div>
                        <span className={`text-xs px-1.5 py-0.5 rounded mt-1 inline-block ${
                          qa.status === 'fully_answered' ? 'bg-green-900/50 text-green-300' : 'bg-yellow-900/50 text-yellow-300'
                        }`}>
                          {qa.status === 'fully_answered' ? 'Fully Resolved' : 'Partially Resolved'}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              
              {/* New Questions */}
              {event.reflection.new_questions?.length > 0 && (
                <div className="mb-4">
                  <h5 className="text-xs font-semibold text-gray-500 mb-2">
                    New Questions Identified ({event.reflection.new_questions.length})
                  </h5>
                  <ul className="list-disc list-inside space-y-1">
                    {event.reflection.new_questions.map((q, i) => (
                      <li key={i} className="text-sm text-orange-300">{q}</li>
                    ))}
                  </ul>
                </div>
              )}
              
              {/* Recommended Focus */}
              {event.reflection.recommended_focus && (
                <div className="mb-4 bg-purple-900/20 border border-purple-500/30 rounded p-3">
                  <h5 className="text-xs font-semibold text-purple-300 mb-1">Recommended Focus</h5>
                  <p className="text-sm text-gray-300">{event.reflection.recommended_focus}</p>
                </div>
              )}
              
              {/* Reasoning */}
              {event.reflection.reasoning && (
                <div className="bg-black/30 rounded p-3">
                  <h5 className="text-xs font-semibold text-gray-500 mb-1">Orchestrator Reasoning</h5>
                  <p className="text-sm text-gray-400 italic">{event.reflection.reasoning}</p>
                </div>
              )}
              
              {/* Continue Status */}
              {!event.reflection.should_continue && (
                <div className="mt-3 bg-red-900/20 border border-red-500/30 rounded p-2 flex items-center gap-2">
                  <span className="text-red-400 text-lg">⚠️</span>
                  <span className="text-sm text-red-300">Orchestrator recommends stopping pipeline</span>
                </div>
              )}
            </div>
          )}
          
          {/* Error */}
          {event.error && (
            <div className="bg-red-900/20 rounded p-3">
              <p className="text-red-400 text-sm">{event.error}</p>
              {event.traceback && (
                <pre className="text-xs text-red-300/60 mt-2 overflow-x-auto">
                  {event.traceback}
                </pre>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

