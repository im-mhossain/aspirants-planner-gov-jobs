#!/usr/bin/env python3
"""Aspirant's Planner: Teletalk + BPSC official government job sources."""

import hashlib
import json
import re
import sys
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode, urljoin, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "jobs.json"

TELETALK_API = "https://alljobs.teletalk.com.bd/api/v1/published-jobs/search"

BPSC_NOTICES = "https://bpsc.gov.bd/pages/notification-circulars"

BPSC_NONCADRE = (
    "https://bpsc.gov.bd/pages/static-pages/"
    "6ad5e44f3c97e6c4ab675017"
)

NATIONAL_PORTAL = (
    "https://bangladesh.gov.bd/pages/np-services"
    "?filters=%7B%22service_category%22%3A%2269a5597fc4774958d7c92fdb%22%7D&page=1"
)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; AspirantsPlannerJobFeed/1.2)",
    "Accept": "text/html,application/xhtml+xml,application/json"
}

INCLUDE = (
    "নিয়োগ বিজ্ঞপ্তি",
    "নিয়োগ বিজ্ঞপ্তি",
    "নন-ক্যাডার",
    "নন ক্যাডার",
    "বিসিএস",
    "recruitment circular",
    "job circular"
)

EXCLUDE = (
    "নিয়োগপত্র",
    "নিয়োগপত্র",
    "নিয়োগের প্রজ্ঞাপন",
    "নিয়োগের প্রজ্ঞাপন",
    "অবসর",
    "ছুটি",
    "ফলাফল",
    "প্রবেশপত্র",
    "পরীক্ষার সময়সূচি",
    "পরীক্ষার সময়সূচি"
)


def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def fetch(url):
    req = Request(url, headers=HEADERS)

    with urlopen(req, timeout=45) as r:
        raw = r.read()
        charset = r.headers.get_content_charset() or "utf-8"

    return raw.decode(charset, "replace")


class Links(HTMLParser):

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            self.current = {
                "href": dict(attrs).get("href", ""),
                "text": ""
            }

    def handle_data(self, data):
        if self.current is not None:
            self.current["text"] += data

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self.current is not None:
            self.current["text"] = clean(self.current["text"])
            self.items.append(self.current)
            self.current = None


class Rows(HTMLParser):

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items = []
        self.active = False
        self.row = []
        self.links = []
        self.link = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if tag.lower() == "tr":
            self.active = True
            self.row = []
            self.links = []

        elif self.active and tag.lower() == "a":
            self.link = {
                "href": attrs.get("href", ""),
                "text": ""
            }

    def handle_data(self, data):
        if self.active:
            self.row.append(data)

            if self.link is not None:
                self.link["text"] += data

    def handle_endtag(self, tag):

        if tag.lower() == "a" and self.link is not None:
            self.link["text"] = clean(self.link["text"])
            self.links.append(self.link)
            self.link = None

        elif tag.lower() == "tr" and self.active:
            self.items.append({
                "text": clean(" ".join(self.row)),
                "links": self.links[:]
            })

            self.active = False


def parse_date(value):

    if not value:
        return None

    try:
        s = str(value).strip()

        if s.endswith("Z"):
            s = s[:-1] + "+00:00"

        d = datetime.fromisoformat(s)

        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)

        return d

    except (TypeError, ValueError):
        return None


# -------------------------------------------------
# SOURCE 1: TELETALK ALLJOBS
# -------------------------------------------------

def teletalk_records():

    url = TELETALK_API + "?" + urlencode({
        "searchKeyword": ""
    })

    data = json.loads(fetch(url))

    raw = data.get("govtJobs") if isinstance(data, dict) else None

    if not isinstance(raw, list):
        raise RuntimeError(
            "Teletalk API did not return govtJobs list."
        )

    now = datetime.now(timezone.utc)

    result = []
    seen = set()

    for x in raw:

        if not isinstance(x, dict):
            continue

        jid = clean(str(x.get("job_primary_id") or ""))

        if not jid or jid in seen:
            continue

        seen.add(jid)

        deadline_raw = x.get("deadline_date")
        deadline = parse_date(deadline_raw)

        if deadline and deadline <= now:
            continue

        title = clean(
            str(
                x.get("job_title")
                or x.get("job_title_bn")
                or "Government job circular"
            )
        )

        org = clean(
            str(
                x.get("org_name")
                or x.get("org_name_bn")
                or ""
            )
        )

        detail = (
            "https://alljobs.teletalk.com.bd/"
            f"jobs/government/{jid}"
        )

        apply = clean(
            str(x.get("application_site_url") or "")
        )

        result.append({

            "id": "teletalk-" + jid,

            "title": title,

            "title_bn": clean(
                str(x.get("job_title_bn") or "")
            ),

            "organization": org,

            "organization_bn": clean(
                str(x.get("org_name_bn") or "")
            ),

            "vacancy": x.get("vacancy"),

            "category": "Government",

            "grade": "",

            "application_start": (
                x.get("application_start_date") or ""
            ),

            "deadline": deadline_raw or "",

            "status": "Live",

            "application_status": (
                "আবেদন চলমান—অফিসিয়াল পেজে যাচাই করুন"
            ),

            "apply_url": (
                apply if apply.startswith("https://") else detail
            ),

            "details_url": detail,

            "source_name": "Teletalk Alljobs",

            "source_url": "https://alljobs.teletalk.com.bd/"

        })

    return result


# -------------------------------------------------
# SOURCE 2: BPSC OFFICIAL NOTICES
# -------------------------------------------------

def bpsc_item(title, detail_url, source_url):

    html = fetch(detail_url)

    lp = Links()
    lp.feed(html)

    pdf = ""

    for a in lp.items:

        u = urljoin(detail_url, a["href"])

        if (
            ".pdf" in u.lower()
            or "objectstorage" in (urlparse(u).hostname or "")
        ):
            pdf = u
            break

    h = re.search(
        r"<h[1-3][^>]*>(.*?)</h[1-3]>",
        html,
        re.I | re.S
    )

    if h:
        title = clean(
            re.sub(r"<[^>]+>", " ", h.group(1))
        )

    if any(word in title for word in EXCLUDE):
        return None

    if not any(
        word.lower() in title.lower()
        for word in INCLUDE
    ):
        return None

    uid = hashlib.sha1(
        detail_url.encode("utf-8")
    ).hexdigest()[:14]

    return {

        "id": "bpsc-" + uid,

        "title": title or "BPSC recruitment notice",

        "title_bn": title,

        "organization": "বাংলাদেশ সরকারি কর্ম কমিশন (BPSC)",

        "organization_bn": "বাংলাদেশ সরকারি কর্ম কমিশন (BPSC)",

        "category": "BPSC",

        "grade": "",

        "application_start": "",

        "deadline": "",

        "status": "Notice",

        "application_status": (
            "আবেদনের সময়সীমা জানতে মূল বিজ্ঞপ্তি দেখুন"
        ),

        "apply_url": pdf or detail_url,

        "details_url": detail_url,

        "source_name": "BPSC Official Website",

        "source_url": source_url
    }


def bpsc_records():

    records = []
    seen = set()

    # BPSC general notices
    page = fetch(BPSC_NOTICES)

    rows = Rows()
    rows.feed(page)

    for row in rows.items:

        txt = row["text"]

        if not any(
            k.lower() in txt.lower()
            for k in INCLUDE
        ):
            continue

        if any(k in txt for k in EXCLUDE):
            continue

        for a in row["links"]:

            href = urljoin(BPSC_NOTICES, a["href"])

            if (
                "/pages/notification-circulars/" not in href
                or href in seen
            ):
                continue

            seen.add(href)

            try:
                item = bpsc_item(
                    txt,
                    href,
                    BPSC_NOTICES
                )

                if item:
                    records.append(item)

            except Exception as e:
                print(
                    f"WARNING: BPSC notice skipped: {e}"
                )

            time.sleep(0.15)

    # BPSC ongoing non-cadre notices
    nc_page = fetch(BPSC_NONCADRE)

    lp = Links()
    lp.feed(nc_page)

    for a in lp.items:

        href = urljoin(BPSC_NONCADRE, a["href"])

        host = (urlparse(href).hostname or "").lower()

        if href in seen:
            continue

        if (
            ".pdf" not in href.lower()
            and "objectstorage" not in host
        ):
            continue

        seen.add(href)

        label = (
            a["text"]
            or "BPSC চলমান নন-ক্যাডার নিয়োগ বিজ্ঞপ্তি"
        )

        uid = hashlib.sha1(
            href.encode("utf-8")
        ).hexdigest()[:14]

        records.append({

            "id": "bpsc-noncadre-" + uid,

            "title": label,

            "title_bn": label,

            "organization": "বাংলাদেশ সরকারি কর্ম কমিশন (BPSC)",

            "organization_bn": "বাংলাদেশ সরকারি কর্ম কমিশন (BPSC)",

            "category": "BPSC Non-Cadre",

            "grade": "",

            "application_start": "",

            "deadline": "",

            "status": "Notice",

            "application_status": (
                "বিজ্ঞপ্তিতে আবেদন সময়সীমা যাচাই করুন"
            ),

            "apply_url": href,

            "details_url": BPSC_NONCADRE,

            "source_name": "BPSC Official Non-Cadre Page",

            "source_url": BPSC_NONCADRE

        })

    return records


# -------------------------------------------------
# BUILD FINAL JSON
# -------------------------------------------------

def main():

    print("Reading Teletalk Alljobs...")

    teletalk = teletalk_records()

    print(
        f"Teletalk active records: {len(teletalk)}"
    )

    bpsc = []

    try:

        print("Reading BPSC official recruitment pages...")

        bpsc = bpsc_records()

        print(
            f"BPSC official notices: {len(bpsc)}"
        )

    except Exception as e:

        print(
            f"WARNING: BPSC source unavailable: {e}"
        )

    combined = []
    seen = set()

    for item in teletalk + bpsc:

        key = (
            item.get("details_url")
            or item.get("apply_url")
        )

        if key and key not in seen:

            seen.add(key)
            combined.append(item)

    if not combined:

        raise RuntimeError(
            "No records from Teletalk or BPSC. "
            "Previous feed preserved."
        )

    payload = {

        "schema_version": 2,

        "updated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "source_count": 2,

        "job_count": len(combined),

        "active_job_count": len(teletalk),

        "official_notice_count": len(bpsc),

        "jobs": combined,

        "official_sources": [

            {
                "name": "BPSC বিজ্ঞপ্তি ও প্রজ্ঞাপন",
                "url": BPSC_NOTICES
            },

            {
                "name": "BPSC চলমান নন-ক্যাডার বিজ্ঞপ্তি",
                "url": BPSC_NONCADRE
            },

            {
                "name": "জাতীয় তথ্য বাতায়ন—নিয়োগ আবেদন সেবাসমূহ",
                "url": NATIONAL_PORTAL
            }

        ]

    }

    OUT.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    OUT.write_text(
        json.dumps(
            payload,
            ensure_ascii=False,
            indent=2
        ) + "\n",
        encoding="utf-8"
    )

    print(
        f"SUCCESS: {len(combined)} total records saved."
    )


if __name__ == "__main__":

    try:
        main()

    except Exception as exc:

        print(
            f"ERROR: {exc}",
            file=sys.stderr
        )

        raise
