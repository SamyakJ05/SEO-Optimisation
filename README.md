# seo-audit-tool

Free, self-hosted SEO / site-health / AI-crawler-readiness audit tool for your own sites.

## Setup

1. Python 3.11+ required.
2. Create and activate a virtualenv:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   playwright install chromium
   ```

### Free PageSpeed Insights API key (optional but recommended)

1. Go to Google Cloud Console → create/select a project.
2. APIs & Services → Library → enable "PageSpeed Insights API". No billing account required.
3. APIs & Services → Credentials → Create Credentials → API key.
4. `export PAGESPEED_API_KEY=your-key-here`

Without this, Performance scores show as N/A in the dashboard — everything else still runs.

### Free Search Console API access (optional but recommended)

1. Verify each domain as a property in Google Search Console (Settings → Ownership
   verification → DNS TXT record or HTML file).
2. In the same Google Cloud project, enable the "Google Search Console API".
3. Credentials → Create Credentials → OAuth client ID → Desktop app. Download the JSON,
   save as `credentials.json` in this directory (gitignored).
4. First run will open a browser to authorize; the resulting token is cached in
   `token.json` (gitignored) so you won't re-authenticate every run.

Without `credentials.json`, GSC data shows as N/A — everything else still runs.

## Running

```bash
python run_audit.py --sites config/sites.yaml --out reports/
```

Prints a pass/fail summary table to stdout, writes `reports/dashboard.html`
(self-contained, open directly in a browser), and appends history to
`audit_history.db` (SQLite) for trend charts on future runs.

## Tests

```bash
pytest
```
