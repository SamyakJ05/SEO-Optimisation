import { Link } from 'react-router-dom'

const features = [
  ['One clear score', 'A weighted health score makes the next priority obvious without hiding the evidence behind it.'],
  ['Crawl beyond the homepage', 'Follow real internal links, inspect rendered pages, and surface the issues that compound.'],
  ['Built for modern discovery', 'Check technical SEO, performance, structured data, policy rules, and AI crawler readiness together.'],
]

export default function Landing() {
  return (
    <div className="marketing-shell">
      <header className="marketing-nav">
        <Link to="/" className="brand"><img src="/brand/signalscan-logo.png" alt="SignalScan" /><span>SignalScan</span></Link>
        <div className="marketing-nav-links"><a href="#features">Capabilities</a><a href="#workflow">How it works</a><Link className="nav-cta" to="/app">Open dashboard <span>→</span></Link></div>
      </header>
      <main>
        <section className="hero">
          <div className="hero-copy">
            <div className="eyebrow"><span className="pulse-dot" />Self-hosted SEO intelligence</div>
            <h1>Find the signals that <em>move your site</em> forward.</h1>
            <p className="hero-lede">SignalScan turns a full site audit into a calm, decisive action plan—across search, performance, structure, and AI discovery.</p>
            <div className="hero-actions"><Link to="/app" className="primary-link">Start auditing <span>→</span></Link><a href="#workflow" className="text-link">See how it works <span>↓</span></a></div>
            <div className="trust-row"><span>Private by design</span><i /> <span>Runs on your infrastructure</span><i /> <span>No vendor lock-in</span></div>
          </div>
          <div className="hero-visual" aria-label="Example site health dashboard">
            <div className="orb orb-one" /><div className="orb orb-two" />
            <div className="dashboard-preview">
              <div className="preview-top"><span className="mini-brand"><img src="/brand/signalscan-logo.png" alt="" />SignalScan</span><span className="preview-avatar">S</span></div>
              <div className="preview-body"><aside><b>Overview</b><span>Site audit</span><span>Trends</span><span>Schedule</span></aside><section><div className="preview-heading"><div><small>WEBSITE HEALTH</small><strong>Overview</strong></div><button>Run audit</button></div><div className="preview-cards"><div className="score-card"><small>Overall score</small><strong>84</strong><span>↑ 8 pts this month</span></div><div className="metric-card"><small>SEO</small><b>92</b><div><i style={{width: '92%'}} /></div></div><div className="metric-card"><small>Performance</small><b>76</b><div><i style={{width: '76%'}} /></div></div></div><div className="preview-chart"><div className="chart-label"><span>Health trend</span><small>Last 30 days</small></div><svg viewBox="0 0 430 100" preserveAspectRatio="none"><defs><linearGradient id="fill" x1="0" x2="0" y1="0" y2="1"><stop stopColor="#6d5dfc" stopOpacity=".35"/><stop offset="1" stopColor="#6d5dfc" stopOpacity="0"/></linearGradient></defs><path d="M0 85 L48 72 L93 76 L140 52 L184 61 L230 40 L274 48 L324 21 L378 31 L430 8 V100 H0Z" fill="url(#fill)"/><path d="M0 85 L48 72 L93 76 L140 52 L184 61 L230 40 L274 48 L324 21 L378 31 L430 8" fill="none" stroke="#7869ff" strokeWidth="4"/></svg></div></section></div>
            </div>
            <div className="floating-chip chip-one"><span>✓</span> 14 issues resolved</div><div className="floating-chip chip-two"><span>↗</span> Search-ready</div>
          </div>
        </section>
        <section className="logo-strip"><span>ONE AUDIT. A COMPLETE PICTURE.</span><b>SEO</b><b>PERFORMANCE</b><b>STRUCTURED DATA</b><b>AI READINESS</b><b>POLICY</b></section>
        <section id="features" className="features"><div className="section-intro"><div className="eyebrow">Designed for clarity</div><h2>Your website has a story.<br />Read the whole thing.</h2></div><div className="feature-list">{features.map(([title, copy], index) => <article key={title} className="feature"><span className="feature-number">0{index + 1}</span><div><h3>{title}</h3><p>{copy}</p></div><span className="feature-arrow">↗</span></article>)}</div></section>
        <section id="workflow" className="workflow"><div><div className="eyebrow">From signal to action</div><h2>A healthier site starts with a sharper view.</h2><p>Connect your sites, run an audit, and follow a prioritized list of the work worth doing next. SignalScan stays out of your way and keeps the full history close at hand.</p><Link to="/app" className="primary-link">Explore the dashboard <span>→</span></Link></div><div className="steps"><article><span>01</span><h3>Add a site</h3><p>Keep your audit configuration in version-controlled YAML.</p></article><article><span>02</span><h3>Run the scan</h3><p>Render, crawl, measure, and collect every relevant signal.</p></article><article><span>03</span><h3>Make progress visible</h3><p>Track health over time and give each issue the attention it needs.</p></article></div></section>
      </main>
      <footer><Link to="/" className="brand"><img src="/brand/signalscan-logo.png" alt="" /><span>SignalScan</span></Link><span>Open-source SEO intelligence, on your terms.</span><Link to="/app">Dashboard →</Link></footer>
    </div>
  )
}
