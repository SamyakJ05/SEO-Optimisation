"""Google Search Console API wrapper. Gracefully skips if unconfigured or unverified."""
import datetime
import logging
import os

logger = logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]


def _get_credentials(credentials_path: str, token_path: str):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    creds = None
    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_path, "w") as f:
            f.write(creds.to_json())
    return creds


def run_search_console_checks(
    domain: str, credentials_path: str = "credentials.json", token_path: str = "token.json"
) -> dict | None:
    if not os.path.exists(credentials_path):
        logger.warning("credentials.json not found — skipping Search Console checks for %s", domain)
        return None

    try:
        from googleapiclient.discovery import build

        creds = _get_credentials(credentials_path, token_path)
        service = build("searchconsole", "v1", credentials=creds)
        site_url = f"sc-domain:{domain}"

        end_date = datetime.date.today()
        start_date = end_date - datetime.timedelta(days=90)

        response = service.searchanalytics().query(
            siteUrl=site_url,
            body={
                "startDate": start_date.isoformat(),
                "endDate": end_date.isoformat(),
                "dimensions": ["query"],
                "rowLimit": 20,
            },
        ).execute()

        rows = response.get("rows", [])
        total_clicks = sum(r.get("clicks", 0) for r in rows)
        total_impressions = sum(r.get("impressions", 0) for r in rows)
        avg_ctr = (total_clicks / total_impressions) if total_impressions else 0.0
        avg_position = (sum(r.get("position", 0) for r in rows) / len(rows)) if rows else 0.0

        top_queries = [
            {"query": r["keys"][0], "clicks": r.get("clicks", 0), "impressions": r.get("impressions", 0),
             "ctr": r.get("ctr", 0.0), "position": r.get("position", 0.0)}
            for r in rows
        ]

        sitemaps_response = service.sitemaps().list(siteUrl=site_url).execute()
        sitemap_status = [
            {"path": s.get("path"), "lastDownloaded": s.get("lastDownloaded")}
            for s in sitemaps_response.get("sitemap", [])
        ]

        return {
            "clicks": total_clicks,
            "impressions": total_impressions,
            "avg_ctr": avg_ctr,
            "avg_position": avg_position,
            "top_queries": top_queries,
            "sitemap_status": sitemap_status,
        }
    except Exception as exc:
        logger.warning("Search Console check failed for %s: %s", domain, exc)
        return None
