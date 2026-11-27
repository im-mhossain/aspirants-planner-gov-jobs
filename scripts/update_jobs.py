#!/usr/bin/env python3
"""Build Aspirant's Planner's government-job JSON feed from Teletalk's live list.

The Teletalk VAS live list provides organization-level recruitment links and
application dates; it does not provide individual post titles in this table.
The app should label these as organization circulars and link to the official
organization's Teletalk portal for the full circular and post details.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CONFIG_FILE = ROOT / "config" / "sources.json"
OUTPUT_FILE = ROOT / "data" / "jobs.json"
TIMEOUT_SECONDS = 30
USER_AGENT = "AspirantsPlannerJobFeed/1.0 (+https://github.com/)"

class TableParser(HTMLParser):
    """Extract HTML table rows while retaining anchor URLs and image alt text."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables = []
        self.rows = []
        self.row = None
        self.cell = None
        self.in_cell = False
        self.in_anchor = False
        self.anchor = None
        self.in_img = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "table":
            self.rows = []
        elif tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = {"text": "", "links": [], "images": []}
            self.in_cell = True
        elif tag == "a" and self.in_cell:
            self.in_anchor = True
            self.anchor = {"href": attrs.get("href", ""), "text": ""}
        elif tag == "img" and self.in_cell:
            self.cell["images"].append(attrs.get("alt", ""))

    def handle_data(self, data):
        if self.in_cell and self.cell is not None:
            self.cell["text"] += data
            if self.in_anchor and self.anchor is not None:
                self.anchor["text"] += data

    def handle_endtag(self, tag):
        if tag == "a" and self.in_anchor:
            self.cell["links"].append(self.anchor)
            self.anchor = None
            self.in_anchor = False
        elif tag in ("td", "th") and self.in_cell and self.row is not None:
            self.cell["text"] = clean(self.cell["text"])
            self.row.append(self.cell)
            self.cell = None
            self.in_cell = False
        elif tag == "tr" and self.row is not None:
            if self.row:
                self.rows.append(self.row)
            self.row = None
        elif tag == "table":
            if self.rows:
                self.tables.append(self.rows)

def clean(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()

def fetch_html(url: str) -> str:
    request = Request(url, headers={
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml"
    })
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")

def parse_date(value: str) -> str:
    value = clean(value)
    for fmt in ("%d-%b-%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    return value

def is_teletalk_url(url: str) -> bool:
    try:
        host = (urlparse(url).hostname or "").lower()
        return host == "teletalk.com.bd" or host.endswith(".teletalk.com.bd")
    except Exception:
        return False

def extract_live_jobs(html: str, source: dict) -> list[dict]:
    parser = TableParser()
    parser.feed(html)
    jobs = []
    seen = set()

    for table in parser.tables:
        if not table:
            continue

        header = [clean(cell["text"]).lower() for cell in table[0]]
        # Use the Teletalk table header to avoid confusing unrelated tables.
        if "organization name" not in header or "weblink" not in header:
            continue

        def col(*names):
            for name in names:
                for idx, item in enumerate(header):
                    if name in item:
                        return idx
            return None

        org_i = col("organization name")
        short_i = col("short name")
        start_i = col("start date")
        end_i = col("end date")
        status_i = col("status")
        link_i = col("weblink")

        for row in table[1:]:
            def cell_text(idx):
                return clean(row[idx]["text"]) if idx is not None and idx < len(row) else ""

            organization = cell_text(org_i)
            short_name = cell_text(short_i)
            start_date = cell_text(start_i)
            end_date = cell_text(end_i)
            status = cell_text(status_i)

            if not organization:
                continue
            if status and status.lower() not in {"live", "running", "open"}:
                continue

            portal = ""
            if link_i is not None and link_i < len(row):
                for link in row[link_i]["links"]:
                    candidate = urljoin(source["url"], link.get("href", "").strip())
                    if candidate.startswith(("http://", "https://")) and is_teletalk_url(candidate):
                        portal = candidate
                        break

            # Some versions place the apply link in another cell.
            if not portal:
                for cell in row:
                    for link in cell["links"]:
                        candidate = urljoin(source["url"], link.get("href", "").strip())
                        if candidate.startswith(("http://", "https://")) and is_teletalk_url(candidate):
                            portal = candidate
                            break
                    if portal:
                        break

            if not portal:
                continue

            key = portal.rstrip("/").lower()
            if key in seen:
                continue
            seen.add(key)

            jobs.append({
                "id": re.sub(r"[^a-z0-9]+", "-", short_name.lower()).strip("-") or key,
                "title": organization,
                "organization": organization,
                "short_name": short_name,
                "category": source.get("category", "Government"),
                "application_start": parse_date(start_date),
                "deadline": parse_date(end_date),
                "status": status or "Live",
                "details_url": portal,
                "apply_url": portal,
                "source_name": source.get("name", "Teletalk"),
                "source_url": source["url"],
                "note": "Teletalk live list entry; open official portal for circular and post details."
            })

    return jobs

def main():
    config = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    sources = [s for s in config.get("sources", []) if s.get("enabled", True)]
    if not sources:
        raise RuntimeError("No enabled sources in config/sources.json")

    collected = []
    successful = 0
    errors = []

    for source in sources:
        try:
            html = fetch_html(source["url"])
            jobs = extract_live_jobs(html, source)
            if not jobs:
                raise RuntimeError("No live job rows parsed; source page layout may have changed.")
            successful += 1
            collected.extend(jobs)
            print(f'{source["name"]}: parsed {len(jobs)} live entries')
        except Exception as exc:
            message = f'{source.get("name", source.get("url"))}: {exc}'
            errors.append(message)
            print("WARNING:", message, file=sys.stderr)

    if successful == 0:
        if OUTPUT_FILE.exists():
            print("All sources failed; previous data/jobs.json preserved.")
            return
        raise RuntimeError("All configured sources failed: " + "; ".join(errors))

    unique = {}
    for item in collected:
        unique[item["details_url"].rstrip("/").lower()] = item

    payload = {
        "schema_version": 1,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "source_count": successful,
        "job_count": len(unique),
        "jobs": list(unique.values())
    }

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )
    print(f"SUCCESS: wrote {len(unique)} live organization entries to data/jobs.json")

if __name__ == "__main__":
    main()
