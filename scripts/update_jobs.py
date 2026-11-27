#!/usr/bin/env python3
"""Aspirant's Planner: Teletalk (Grade 9-13) + BPSC official government job sources."""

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
BPSC_NONCADRE = "https://bpsc.gov.bd/pages/static-pages/6ad5e44f3c97e6c4ab675017"
NATIONAL_PORTAL = (
    "https://bangladesh.gov.bd/pages/np-services"
    "?filters=%7B%22service_category%22%3A%2269a5597fc4774958d7c92fdb%22%7D&page=1"
)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; AspirantsPlannerJobFeed/1.3)",
    "Accept": "text/html,application/xhtml+xml,application/json",
}

INCLUDE = (
    "নিয়োগ বিজ্ঞপ্তি",
    "নিয়োগ বিজ্ঞপ্তি",
    "নন-ক্যাডার",
    "নন ক্যাডার",
    "বিসিএস",
    "recruitment circular",
    "job circular",
)

EXCLUDE = (
    "নিয়োগপত্র",
    "নিয়োগপত্র",
    "নিয়োগের প্রজ্ঞাপন",
    "নিয়োগের প্রজ্ঞাপন",
    "আবেদনপত্র অনলাইনে পূরণ",
    "এসএমএস এর মাধ্যমে ফি",
    "অবসর",
    "ছুটি",
    "ফলাফল",
    "প্রবেশপত্র",
    "পরীক্ষার সময়সূচি",
    "পরীক্ষার সময়সূচি",
)

# Grade 9-13 post classifier (Bangladesh National Pay Scale 2015)
LOWER_GRADE_EXCL = re.compile(
    r"\b(office\s+assistant|office\s+support|steno[- ]?typist|driver|cleaner|"
    r"guard|bearer|peon|mlss|laskar|mali|cook|cash\s+sarkar|dispatch|"
    r"data\s+entry|store\s+keeper|ward\s+master)\b|"
    r"অফিস\s*(সহায়ক|সহায়ক|সহকারী)|সাঁট[- ]?মুদ্রাক্ষরিক|"
    r"গা[ড়ড়]ি\s*চালক|পরিচ্ছন্নতাকর্মী|নিরাপত্তা\s*প্রহরী|বেয়ারার|বেয়ারার|"
    r"লস্কর|মালী|মালি|পাচক|ক্যাশ\s*সরকার|ডাটা\s*এন্ট্রি|স্টোর\s*কিপার|ওয়ার্ড\s*মা[স্স্ট]ার",
    re.I,
)

GRADE_RULES = [
    (
        "৯ম গ্রেড",
        re.compile(
            r"\b(assistant\s+(engineer|director|commissioner|programmer|architect|"
            r"surgeon|chemist|librarian|manager|coordinator|registrar|analyst|"
            r"professor|judge)|medical\s+officer|scientific\s+officer|research\s+officer|"
            r"education\s+officer|law\s+officer|planning\s+officer|probation\s+officer|"
            r"lecturer|executive\s+engineer|senior\s+officer)\b|"
            r"সহকারী\s*(প্রকৌশলী|পরিচালক|কমিশনার|প্রোগ্রামার|স্থপতি|সার্জন|ব্যবস্থাপক|"
            r"রেজিস্ট্রার|অধ্যাপক)|মেডিকেল\s*অফিসার|বৈজ্ঞানিক\s*কর্মকর্তা|"
            r"গবেষণা\s*কর্মকর্তা|প্রভাষক|সিনিয়র\s*অফিসার",
            re.I,
        ),
    ),
    (
        "১০ম গ্রেড",
        re.compile(
            r"\b(sub[- ]?assistant\s+engineer|administrative\s+officer|personal\s+officer|"
            r"accounts\s+officer|security\s+officer|monitoring\s+officer|"
            r"public\s+relations\s+officer|transport\s+officer|store\s+officer|"
            r"estate\s+officer|senior\s+staff\s+nurse|staff\s+nurse|sub[- ]?inspector|"
            r"inspector|statistician|1st\s+class\s+master|deputy\s+marine)\b|"
            r"উপ[- ]?সহকারী\s*প্রকৌশলী|প্রশাসনিক\s*কর্মকর্তা|ব্যক্তিগত\s*কর্মকর্তা|"
            r"হিসাব\s*রক্ষণ\s*কর্মকর্তা|হিসাবরক্ষণ\s*কর্মকর্তা|নিরাপত্তা\s*কর্মকর্তা|"
            r"সিনিয়র\s*স্টাফ\s*নার্স|উপ[- ]?পরিদর্শক|পরিসংখ্যানবিদ|১ম\s*শ্রেণির\s*মাস্টার|উপ[- ]?নৌ",
            re.I,
        ),
    ),
    (
        "১১-১২তম গ্রেড",
        re.compile(
            r"\b(auditor|junior\s+auditor|medical\s+technologist|technologist|"
            r"pharmacist|draftsman|field\s+supervisor|supervisor|instructor|"
            r"accountant|2nd\s+class\s+master)\b|"
            r"অডিটর|নিরীক্ষক|মেডিকেল\s*টেকনোলজিস্ট|টেকনোলজিস্ট|ফার্মাসিস্ট|"
            r"ড্রাফটসম্যান|সুপারভাইজার|ইন্সট্রাক্টর|হিসাবরক্ষক|২য়\s*শ্রেণির\s*মাস্টার",
            re.I,
        ),
    ),
    (
        "১৩তম গ্রেড",
        re.compile(
            r"\b(computer\s+operator|stenographer|personal\s+assistant|"
            r"head\s+assistant|assistant\s+teacher)\b|"
            r"(?<!কাম[- ])(?<!কাম\s)কম্পিউটার\s*অপারেটর|সাঁটলিপিকার|"
            r"ব্যক্তিগত\s*সহকা[ররিী]+|প্রধান\s*সহকারী|সহকারী\s*শিক্ষক",
            re.I,
        ),
    ),
]


def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def fetch(url):
    req = Request(url, headers=HEADERS)
    with urlopen(req, timeout=45) as r:
        raw = r.read()
        charset = r.headers.get_content_charset() or "utf-8"
    return raw.decode(charset, "replace")


def detect_grade(title, title_bn):
    txt = f"{title} {title_bn}".strip()
    if LOWER_GRADE_EXCL.search(txt):
        return ""
    for label, pat in GRADE_RULES:
        if pat.search(txt):
            return label
    return ""


class Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            self.current = {"href": dict(attrs).get("href", ""), "text": ""}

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
            self.link = {"href": attrs.get("href", ""), "text": ""}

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
            self.items.append({"text": clean(" ".join(self.row)), "links": self.links[:]})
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


def teletalk_records():
    raw = []
    for page in range(1, 30):
        url = TELETALK_API + "?" + urlencode({"searchKeyword": "", "page": page})
        data = json.loads(fetch(url))
        batch = data.get("govtJobs") if isinstance(data, dict) else None
        if not isinstance(batch, list):
            raise RuntimeError("Teletalk API did not return govtJobs list.")
        if not batch:
            break
        raw.extend(batch)
        total = int(data.get("count") or 0)
        if total and len(raw) >= total:
            break
        time.sleep(0.1)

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

        title = clean(str(x.get("job_title") or x.get("job_title_bn") or "Government job circular"))
        title_bn = clean(str(x.get("job_title_bn") or ""))
        grade = detect_grade(title, title_bn)
        if not grade:
            continue  # Keep only Grade 9-13 posts

        org = clean(str(x.get("org_name") or x.get("org_name_bn") or ""))
        org_id = clean(str(x.get("organization_id") or ""))
        detail = (
            f"https://alljobs.teletalk.com.bd/jobs/government/{org_id}?jobId={jid}"
            if org_id
            else f"https://alljobs.teletalk.com.bd/jobs/government/{jid}"
        )
        apply = clean(str(x.get("application_site_url") or ""))

        result.append({
            "id": "teletalk-" + jid,
            "title": title,
            "title_bn": title_bn,
            "organization": org,
            "organization_bn": clean(str(x.get("org_name_bn") or "")),
            "vacancy": x.get("vacancy"),
            "category": "Government",
            "grade": grade,
            "application_start": x.get("published_date") or x.get("application_start_date") or "",
            "deadline": deadline_raw or "",
            "status": "Live",
            "application_status": "আবেদন চলমান—অফিসিয়াল পেজে যাচাই করুন",
            "apply_url": apply if apply.startswith("https://") else detail,
            "details_url": detail,
            "source_name": "Teletalk Alljobs",
            "source_url": "https://alljobs.teletalk.com.bd/",
        })

    return result


def bpsc_item(title, detail_url, source_url):
    html = fetch(detail_url)
    lp = Links()
    lp.feed(html)

    pdf = ""
    for a in lp.items:
        u = urljoin(detail_url, a["href"])
        if ".pdf" in u.lower() or "objectstorage" in (urlparse(u).hostname or ""):
            pdf = u
            break

    h = re.search(r"<h[1-3][^>]*>(.*?)</h[1-3]>", html, re.I | re.S)
    if h:
        title = clean(re.sub(r"<[^>]+>", " ", h.group(1)))

    if any(word in title for word in EXCLUDE):
        return None
    if not any(word.lower() in title.lower() for word in INCLUDE):
        return None

    uid = hashlib.sha1(detail_url.encode("utf-8")).hexdigest()[:14]
    return {
        "id": "bpsc-" + uid,
        "title": title or "BPSC recruitment notice",
        "title_bn": title,
        "organization": "বাংলাদেশ সরকারি কর্ম কমিশন (BPSC)",
        "organization_bn": "বাংলাদেশ সরকারি কর্ম কমিশন (BPSC)",
        "category": "BPSC",
        "grade": "৯ম–১২তম গ্রেড",
        "application_start": "",
        "deadline": "",
        "status": "Notice",
        "application_status": "আবেদনের সময়সীমা জানতে মূল বিজ্ঞপ্তি দেখুন",
        "apply_url": pdf or detail_url,
        "details_url": detail_url,
        "source_name": "BPSC Official Website",
        "source_url": source_url,
    }


def bpsc_records():
    records = []
    seen = set()

    page = fetch(BPSC_NOTICES)
    rows = Rows()
    rows.feed(page)

    for row in rows.items:
        txt = row["text"]
        if not any(k.lower() in txt.lower() for k in INCLUDE):
            continue
        if any(k in txt for k in EXCLUDE):
            continue
        for a in row["links"]:
            href = urljoin(BPSC_NOTICES, a["href"])
            if "/pages/notification-circulars/" not in href or href in seen:
                continue
            seen.add(href)
            try:
                item = bpsc_item(txt, href, BPSC_NOTICES)
                if item:
                    records.append(item)
            except Exception as e:
                print(f"WARNING: BPSC notice skipped: {e}")
            time.sleep(0.15)

    nc_page = fetch(BPSC_NONCADRE)
    lp = Links()
    lp.feed(nc_page)

    for a in lp.items:
        href = urljoin(BPSC_NONCADRE, a["href"])
        host = (urlparse(href).hostname or "").lower()
        if href in seen:
            continue
        if ".pdf" not in href.lower() and "objectstorage" not in host:
            continue
        label = a["text"] or "BPSC চলমান নন-ক্যাডার নিয়োগ বিজ্ঞপ্তি"
        if any(word in label for word in EXCLUDE):
            continue
        seen.add(href)
        uid = hashlib.sha1(href.encode("utf-8")).hexdigest()[:14]
        records.append({
            "id": "bpsc-noncadre-" + uid,
            "title": label,
            "title_bn": label,
            "organization": "বাংলাদেশ সরকারি কর্ম কমিশন (BPSC)",
            "organization_bn": "বাংলাদেশ সরকারি কর্ম কমিশন (BPSC)",
            "category": "BPSC Non-Cadre",
            "grade": "৯ম–১২তম গ্রেড",
            "application_start": "",
            "deadline": "",
            "status": "Notice",
            "application_status": "বিজ্ঞপ্তিতে আবেদন সময়সীমা যাচাই করুন",
            "apply_url": href,
            "details_url": BPSC_NONCADRE,
            "source_name": "BPSC Official Non-Cadre Page",
            "source_url": BPSC_NONCADRE,
        })

    return records


def main():
    print("Reading Teletalk Alljobs (all pages, Grade 9-13 filter)...")
    teletalk = teletalk_records()
    print(f"Teletalk Grade 9-13 active records: {len(teletalk)}")

    bpsc = []
    try:
        print("Reading BPSC official recruitment pages...")
        bpsc = bpsc_records()
        print(f"BPSC official notices: {len(bpsc)}")
    except Exception as e:
        print(f"WARNING: BPSC source unavailable: {e}")

    combined = []
    seen = set()
    for item in teletalk + bpsc:
        key = item.get("details_url") or item.get("apply_url")
        if key and key not in seen:
            seen.add(key)
            combined.append(item)

    if not combined:
        raise RuntimeError("No records from Teletalk or BPSC. Previous feed preserved.")

    payload = {
        "schema_version": 2,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "source_count": 2,
        "job_count": len(combined),
        "active_job_count": len(teletalk),
        "official_notice_count": len(bpsc),
        "jobs": combined,
        "official_sources": [
            {"name": "BPSC বিজ্ঞপ্তি ও প্রজ্ঞাপন", "url": BPSC_NOTICES},
            {"name": "BPSC চলমান নন-ক্যাডার বিজ্ঞপ্তি", "url": BPSC_NONCADRE},
            {"name": "জাতীয় তথ্য বাতায়ন—নিয়োগ আবেদন সেবাসমূহ", "url": NATIONAL_PORTAL},
        ],
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"SUCCESS: {len(combined)} total Grade 9-13 records saved.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
