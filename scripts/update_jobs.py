#!/usr/bin/env python3
"""Fetch live government job cards from Teletalk Alljobs and publish JSON."""
from __future__ import annotations

import json
import re
import sys
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads(
    (ROOT / "config/sources.json").read_text(encoding="utf-8")
)
OUT = ROOT / "data/jobs.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; AspirantsPlannerJobFeed/1.0)",
    "Accept": "text/html,application/xhtml+xml"
}


def clean(text):
    return re.sub(r"\s+", " ", text or "").strip()


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.active = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a":
            self.active = {
                "href": attrs.get("href", ""),
                "text": ""
            }

    def handle_data(self, data):
        if self.active is not None:
            self.active["text"] += data

    def handle_endtag(self, tag):
        if tag == "a" and self.active is not None:
            self.active["text"] = clean(self.active["text"])
            self.links.append(self.active)
            self.active = None


def fetch(url):
    request = Request(url, headers=HEADERS)

    with urlopen(request, timeout=35) as response:
        return response.read().decode(
            response.headers.get_content_charset() or "utf-8",
            "replace"
        )


def find_value(text, label):
    plain = clean(re.sub(r"<[^>]+>", " ", text))

    match = re.search(
        label + r"\s*:?\s*(\d{4}-\d{2}-\d{2}(?:\s+\d{1,2}:\d{2}\s*[AP]M)?)",
        plain,
        re.I
    )

    return match.group(1) if match else ""


def parse_detail(detail_url, listing_text):
    html = fetch(detail_url)
    plain = clean(re.sub(r"<[^>]+>", " ", html))

    status_match = re.search(
        r"\bStatus\s*:?\s*(Live|Closed|Upcoming)\b",
        plain,
        re.I
    )

    status = status_match.group(1).title() if status_match else ""

    start = find_value(html, r"Application Start Date")
    deadline = find_value(
        html,
        r"Application End Date|Application Deadline"
    )

    parser = LinkParser()
    parser.feed(html)

    apply_url = ""

    for item in parser.links:
        href = urljoin(detail_url, item["href"])
        host = (urlparse(href).hostname or "").lower()

        if (
            href.startswith("https://")
            and (host.endswith(".teletalk.com.bd")
                 or host == "teletalk.com.bd")
            and (
                "apply" in item["text"].lower()
                or "apply" in href.lower()
            )
        ):
            apply_url = href
            break

    if not apply_url:
        for item in parser.links:
            href = urljoin(detail_url, item["href"])
            host = (urlparse(href).hostname or "").lower()

            if href.startswith("https://") and host.endswith(".teletalk.com.bd"):
                apply_url = href
                break

    title_match = re.search(
        r"<title[^>]*>(.*?)</title>",
        html,
        re.I | re.S
    )

    title = ""
    if title_match:
        title = clean(
            re.sub(r"<[^>]+>", " ", title_match.group(1))
        )

    title = listing_text or title or "Government job circular"

    return {
        "status": status,
        "application_start": start,
        "deadline": deadline,
        "apply_url": apply_url,
        "page_title": title
    }


def main():
    listing_url = CFG["listing_url"]

    html = fetch(listing_url)

    parser = LinkParser()
    parser.feed(html)

    found = {}

    for link in parser.links:
        href = urljoin(CFG["base_url"], link["href"])

        if re.search(
            r"/jobs/government/\d+",
            urlparse(href).path
        ):
            found[href] = link["text"]

    if not found:
        raise RuntimeError(
            "No government job detail links found. "
            "The website structure may have changed."
        )

    jobs = []
    today = datetime.now().date()

    for detail_url, card_title in found.items():
        try:
            detail = parse_detail(detail_url, card_title)

            if detail["status"].lower() != "live":
                continue

            deadline = detail["deadline"]

            if deadline:
                date_match = re.search(
                    r"\d{4}-\d{2}-\d{2}",
                    deadline
                )

                if date_match:
                    end_date = datetime.strptime(
                        date_match.group(),
                        "%Y-%m-%d"
                    ).date()

                    if end_date < today:
                        continue

            jobs.append({
                "id": urlparse(detail_url).path.rstrip("/").split("/")[-1],
                "title": detail["page_title"],
                "organization": "",
                "category": CFG.get("category", "Government"),
                "application_start": detail["application_start"],
                "deadline": deadline,
                "status": "Live",
                "details_url": detail_url,
                "apply_url": detail["apply_url"] or detail_url,
                "source_name": CFG["source_name"],
                "source_url": listing_url
            })

            time.sleep(0.2)

        except Exception as exc:
            print(
                f"WARNING: Could not parse {detail_url}: {exc}",
                file=sys.stderr
            )

    if not jobs:
        raise RuntimeError(
            "No valid Live government jobs were parsed. "
            "Previous feed preserved."
        )

    payload = {
        "schema_version": 1,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "source_count": 1,
        "job_count": len(jobs),
        "jobs": jobs
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)

    OUT.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )

    print(f"SUCCESS: wrote {len(jobs)} live government job entries.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
