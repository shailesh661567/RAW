import { Routes, Route } from 'react-router-dom'
import Layout from './components/Layout'
import Dashboard from './pages/Dashboard'
import NewRun from './pages/NewRun'
import Clarify from './pages/Clarify'
import RunDetail from './pages/RunDetail'
import Knowledge from './pages/Knowledge'
import Modes from './pages/Modes'
import MapView from './pages/MapView'
import LedgerView from './pages/LedgerView'
import ReportView from './pages/ReportView'
import DecisionRoom from './pages/DecisionRoom'
import StateDashboard from './pages/StateDashboard'
import AnalyticsDashboard from './pages/AnalyticsDashboard'
import OrchestratorView from './pages/OrchestratorView'

function App() {
  return (
    <Routes>
      <Route path="/" element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="new" element={<NewRun />} />
        <Route path="run/:runId/clarify" element={<Clarify />} />
        <Route path="run/:runId" element={<RunDetail />} />
        <Route path="orchestrator/:runId" element={<OrchestratorView />} />
        <Route path="analytics/:runId" element={<AnalyticsDashboard />} />
        <Route path="map/:runId" element={<MapView />} />
        <Route path="ledger/:runId" element={<LedgerView />} />
        <Route path="reports/:runId" element={<ReportView />} />
        <Route path="decisions/:runId" element={<DecisionRoom />} />
        <Route path="state/:runId" element={<StateDashboard />} />
        <Route path="knowledge" element={<Knowledge />} />
        <Route path="modes" element={<Modes />} />
      </Route>
    </Routes>
  )
}

export default App

