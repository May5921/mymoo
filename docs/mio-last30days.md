# Current preferred deployment

Set `MAY_LAST30DAYS_ENGINE=/opt/last30days/skills/last30days/scripts/last30days.py` in the existing backend environment. Optionally set `MAY_LAST30DAYS_DOMAINS` (comma-separated, up to 6 public research domains, e.g. `"AI agents,developer tools,science"`) or the single-domain fallback `MAY_LAST30DAYS_DOMAIN`. The existing MIO worker refreshes each domain into the shared SQLite snapshot every six hours, merges/deduplicates them for trends, and ranks `research.recent` queries with bilingual BM25-style scoring. Do not enable the legacy cron simultaneously. No separate database is needed. The worker may spend up to 240 seconds per domain. The old snapshot configuration below is compatibility-only.

# MIO research integration

The existing public boards remain independent. Last30days discovery is an additional board, not a replacement for platform ranks. May can synthesize selected evidence into in-app articles.

## Deployment

Install Python 3.12 and provision the upstream engine outside the application checkout. Pin upstream commit `38a6cfb52081aa77c3bf9264cc254bc959d3903a` (MIT). Provision its native core during setup rather than relying on a first production request.

Set `MAY_LAST30DAYS_SNAPSHOT=/var/lib/mymoo/discovery.json` in the backend environment. The service account must be able to read that file. Set `MAY_MIO_TAVILY=1` and the existing `TAVILY_KEY` or `TAVILY_API_KEY` in the backend environment if Tavily is desired. Do not put credentials in cron or source control.

Example cron entry, every six hours (operator must adapt paths and permissions):

```
0 */6 * * * flock -n /var/lib/mymoo/last30days.lock /opt/mymoo/venv/bin/python /opt/mymoo/scripts/refresh_last30days.py --engine /opt/last30days/skills/last30days/scripts/last30days.py --output /var/lib/mymoo/discovery.json --domain "AI agents"
```

Run once manually before enabling cron. The refresh retains the previous snapshot on empty results. Snapshots older than 24 hours are marked stale and excluded from fresh synthesis. The default shallow mode is not the full host-judged discovery protocol. The public domain is operator-configured; do not pass private preferences.

Tavily daily caps are optional; set MAY_MIO_TAVILY_SEARCH_DAILY and MAY_MIO_TAVILY_EXTRACT_DAILY to enable them. Provider limits still apply. Existing per-topic caching remains.

## Verification

Run the MIO Last30days integration workflow. Check the real snapshot outcome and source status separately from process success. An empty ranking is not a successful data-quality result. Verify actual model synthesis and Tavily extraction with authorized credentials in staging before production deployment.
