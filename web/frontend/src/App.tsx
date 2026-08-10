import { useEffect, useState } from 'react'
import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import Overview from './pages/Overview'
import SiteDetail from './pages/SiteDetail'
import SiteAudit from './pages/SiteAudit'
import Trends from './pages/Trends'
import SchedulePage from './pages/Schedule'
import CompetitivePage from './pages/Competitive'
import ScoreSite from './pages/ScoreSite'
import { getFlowBStatus } from './api'

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `rounded-lg px-3 py-2 text-sm font-medium transition ${
    isActive ? 'bg-indigo-600 text-white' : 'text-slate-300 hover:bg-slate-800 hover:text-white'
  }`

export default function App() {
  const [flowBEnabled, setFlowBEnabled] = useState(false)

  useEffect(() => {
    getFlowBStatus().then((s) => setFlowBEnabled(s.enabled)).catch(() => setFlowBEnabled(false))
  }, [])

  return (
    <BrowserRouter>
      <div className="flex min-h-screen bg-slate-50">
        <nav className="flex w-56 flex-col gap-1 bg-slate-900 p-4">
          <h1 className="mb-6 px-3 text-lg font-semibold text-white">SEO Audit</h1>
          <NavLink to="/" end className={navLinkClass}>Overview</NavLink>
          <NavLink to="/audit" className={navLinkClass}>Site Audit</NavLink>
          <NavLink to="/trends" className={navLinkClass}>Trends</NavLink>
          <NavLink to="/schedule" className={navLinkClass}>Schedule</NavLink>
          <NavLink to="/score" className={navLinkClass}>Score a Site</NavLink>
          {flowBEnabled && <NavLink to="/competitive" className={navLinkClass}>Competitive</NavLink>}
        </nav>
        <main className="flex-1 overflow-x-auto p-8">
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/sites/:domain" element={<SiteDetail />} />
            <Route path="/audit" element={<SiteAudit />} />
            <Route path="/trends" element={<Trends />} />
            <Route path="/schedule" element={<SchedulePage />} />
            <Route path="/score" element={<ScoreSite />} />
            <Route path="/competitive" element={<CompetitivePage />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}
