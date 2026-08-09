import { useEffect, useState } from 'react'
import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import Overview from './pages/Overview'
import SiteDetail from './pages/SiteDetail'
import SiteAudit from './pages/SiteAudit'
import Trends from './pages/Trends'
import SchedulePage from './pages/Schedule'
import CompetitivePage from './pages/Competitive'
import { getFlowBStatus } from './api'

export default function App() {
  const [flowBEnabled, setFlowBEnabled] = useState(false)

  useEffect(() => {
    getFlowBStatus().then((s) => setFlowBEnabled(s.enabled)).catch(() => setFlowBEnabled(false))
  }, [])

  return (
    <BrowserRouter>
      <div className="app-layout">
        <nav className="sidebar">
          <h1 className="logo">SEO Audit</h1>
          <NavLink to="/" end>Overview</NavLink>
          <NavLink to="/audit">Site Audit</NavLink>
          <NavLink to="/trends">Trends</NavLink>
          <NavLink to="/schedule">Schedule</NavLink>
          {flowBEnabled && <NavLink to="/competitive">Competitive</NavLink>}
        </nav>
        <main className="content">
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/sites/:domain" element={<SiteDetail />} />
            <Route path="/audit" element={<SiteAudit />} />
            <Route path="/trends" element={<Trends />} />
            <Route path="/schedule" element={<SchedulePage />} />
            <Route path="/competitive" element={<CompetitivePage />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  )
}
