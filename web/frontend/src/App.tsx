import { useEffect, useState } from 'react'
import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import Landing from './pages/Landing'
import Overview from './pages/Overview'
import SiteDetail from './pages/SiteDetail'
import SiteAudit from './pages/SiteAudit'
import Trends from './pages/Trends'
import SchedulePage from './pages/Schedule'
import CompetitivePage from './pages/Competitive'
import ScoreSite from './pages/ScoreSite'
import { getFlowBStatus } from './api'

const navLinkClass = ({ isActive }: { isActive: boolean }) =>
  `app-nav-link ${
    isActive ? 'app-nav-active' : ''
  }`

export default function App() {
  const [flowBEnabled, setFlowBEnabled] = useState(false)

  useEffect(() => {
    getFlowBStatus().then((s) => setFlowBEnabled(s.enabled)).catch(() => setFlowBEnabled(false))
  }, [])

  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/app/*" element={<div className="app-shell">
        <nav className="app-sidebar">
          <NavLink to="/" className="brand"><img src="/brand/signalscan-logo.png" alt="SignalScan" /><span>SignalScan</span></NavLink>
          <p className="nav-label">Workspace</p>
          <NavLink to="/app" end className={navLinkClass}><span>◈</span> Overview</NavLink>
          <NavLink to="/app/audit" className={navLinkClass}><span>⌁</span> Site Audit</NavLink>
          <NavLink to="/app/trends" className={navLinkClass}><span>↗</span> Trends</NavLink>
          <NavLink to="/app/schedule" className={navLinkClass}><span>◷</span> Schedule</NavLink>
          <NavLink to="/app/score" className={navLinkClass}><span>⌕</span> Score a Site</NavLink>
          {flowBEnabled && <NavLink to="/app/competitive" className={navLinkClass}><span>◎</span> Competitive</NavLink>}
          <div className="sidebar-bottom"><span className="pulse-dot" />System ready</div>
        </nav>
        <main className="app-main">
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/sites/:domain" element={<SiteDetail />} />
            <Route path="/audit" element={<SiteAudit />} />
            <Route path="/trends" element={<Trends />} />
            <Route path="/schedule" element={<SchedulePage />} />
            <Route path="/score" element={<ScoreSite />} />
            <Route path="/competitive" element={<CompetitivePage />} />
          </Routes>
        </main></div>} />
      </Routes>
    </BrowserRouter>
  )
}
