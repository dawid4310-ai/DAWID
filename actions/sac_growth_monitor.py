"""One weekly Europe PMC search for public records needing manual review."""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPRedirectHandler

from run_cycle import SAC_MONITOR_STATE, json_bytes, write_json
from state_git import persist

SEARCH_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
PERIOD = timedelta(days=7)
PAGE_SIZE = 30
MAX_RESPONSE_BYTES = 512_000
# Older public receipts remain accessible through Git history.
RETAIN_WINDOWS = 12

# Match title/abstract vocabulary. All returned references are candidates.
TOPIC = (
    '(TITLE_ABS:EVAR OR TITLE_ABS:endograft* OR '
    '(TITLE_ABS:endovascular AND TITLE_ABS:aneurysm*)) AND '
    '(TITLE_ABS:sac OR TITLE_ABS:sacs) AND '
    '(TITLE_ABS:expan* OR TITLE_ABS:enlarg* OR TITLE_ABS:growth OR '
    'TITLE_ABS:growing OR TITLE_ABS:increas* OR TITLE_ABS:dilat*) AND '
    '(TITLE_ABS:endotension OR '
    '(TITLE_ABS:endoleak* AND (TITLE_ABS:"type IV" OR TITLE_ABS:"type 4" OR '
    'TITLE_ABS:"type V" OR TITLE_ABS:"type 5")) OR '
    'TITLE_ABS:"no endoleak" OR TITLE_ABS:"no endoleaks" OR '
    'TITLE_ABS:"without endoleak" OR TITLE_ABS:"without endoleaks" OR TITLE_ABS:"without an endoleak" OR '
    'TITLE_ABS:"no visible endoleak" OR TITLE_ABS:"without visible endoleak" OR '
    'TITLE_ABS:"without a visible endoleak" OR TITLE_ABS:"without a detectable endoleak" OR '
    'TITLE_ABS:"no detectable endoleak" OR TITLE_ABS:"without detectable endoleak" OR '
    'TITLE_ABS:"no identifiable endoleak" OR TITLE_ABS:"without an identifiable endoleak" OR '
    'TITLE_ABS:"absence of endoleak" OR TITLE_ABS:"absence of an endoleak" OR '
    'TITLE_ABS:"no evidence of endoleak" OR TITLE_ABS:"occult endoleak" OR '
    'TITLE_ABS:"endoleak negative")'
)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch_page(start, end):
    params = urlencode({
        "query": f"({TOPIC}) AND FIRST_IDATE:[{start} TO {end}]",
        "resultType": "lite", "pageSize": PAGE_SIZE, "format": "json",
    })
    with build_opener(NoRedirect()).open(f"{SEARCH_URL}?{params}", timeout=20) as response:
        payload = response.read(MAX_RESPONSE_BYTES + 1)
    if len(payload) > MAX_RESPONSE_BYTES:
        raise ValueError("Europe PMC response exceeds the size limit")
    return json.loads(payload)


def public_page(payload, start, end):
    hits = payload["hitCount"]
    rows = payload["resultList"]["result"]
    if type(hits) is not int or hits < 0 or not isinstance(rows, list) or len(rows) > min(hits, PAGE_SIZE):
        raise ValueError("Unexpected Europe PMC result counts")
    records = []
    identifiers = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        source, identifier, indexed = (row.get(key) for key in ("source", "id", "firstIndexDate"))
        if not all(isinstance(value, str) and value for value in (source, identifier, indexed)):
            continue
        try:
            indexed_date = date.fromisoformat(indexed)
        except ValueError:
            continue
        if not (start <= indexed_date <= end) or len(source) > 24 or len(identifier) > 128:
            continue
        key = (source, identifier)
        if key in identifiers:
            continue
        identifiers.add(key)
        record = {"source": source, "id": identifier, "firstIndexDate": indexed_date.isoformat()}
        for field, limit in (("title", 512), ("journalTitle", 160), ("pubYear", 4),
                             ("doi", 256), ("pmid", 16), ("pmcid", 24)):
            value = row.get(field)
            if isinstance(value, str) and value.strip():
                record[field] = value.strip()[:limit]
        records.append(record)
    return {
        "status": "complete" if hits == len(records) else "partial",
        "hit_count": hits,
        "rows_returned": len(rows),
        "rows_skipped": len(rows) - len(records),
        "unreturned_hits": hits - len(rows),
        "truncated_by_page_limit": hits > PAGE_SIZE,
        "records": records,
    }


def run(repo, context, today, *, no_network=False, fetch=fetch_page, checkpoint=persist):
    if no_network:
        return "network_disabled"
    path = repo / ".evar-state" / SAC_MONITOR_STATE
    # A missing or unreadable state must never silently rewind the cursor.
    state = json.loads(json_bytes(path))
    start = date.fromisoformat(state["next_window_start_utc"])
    due = date.fromisoformat(state["next_eligible_utc"])
    if state["schema_version"] != 1 or due != start + PERIOD or not isinstance(state["windows"], list):
        raise ValueError("Invalid sac growth monitor checkpoint")
    if today < due:
        return "not_due"

    end = today - timedelta(days=1)
    window = {"start_utc": start.isoformat(), "end_utc": end.isoformat(),
              "attempt_date_utc": today.isoformat(), "status": "reserved_outcome_unknown"}
    state["windows"] = (state["windows"] + [window])[-RETAIN_WINDOWS:]
    state["next_window_start_utc"] = today.isoformat()
    state["next_eligible_utc"] = (today + PERIOD).isoformat()
    # Reserve the exact interval on main before contacting Europe PMC. A lost
    # runner leaves the unresolved interval visible and never replays it.
    write_json(path, state)
    checkpoint(repo, context)
    try:
        window.update(public_page(fetch(start, end), start, end))
    except Exception as error:
        window.update(status="failed_coverage_unknown", error_kind=type(error).__name__)
    write_json(path, state)
    return window["status"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = run(Path(__file__).resolve().parents[1], args.context.resolve(),
                     datetime.now(timezone.utc).date(), no_network=os.environ.get("EVAR_NO_NETWORK") == "1")
    except Exception as error:
        print(json.dumps({"sac_growth_monitor": "checkpoint_error", "error_kind": type(error).__name__}))
        return 1
    print(json.dumps({"sac_growth_monitor": result}))
    return int(result == "failed_coverage_unknown")


if __name__ == "__main__":
    raise SystemExit(main())
