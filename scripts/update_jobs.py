"""Builds data/jobs.json for Aspirant's Planner.

Sources
  1. Teletalk Alljobs API (official government portal)
  2. data/manual.json     (circulars you add by hand from official notices: BCS, banks, etc.)

Each source is isolated: if one fails, the others still work.
jobs.json is rewritten ONLY when the job list really changes, so GitHub
does not get a new commit every 6 hours.
"""
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_FILE = ROOT / "data" / "jobs.json"
MANUAL_FILE = ROOT / "data" / "manual.json"

API_URL = "https://alljobs.teletalk.com.bd/api/v1/published-jobs/search"
HEADERS = {"User-Agent": "Mozilla/5.0 AspirantsPlanner/1.0", "Accept": "application/json"}


# ---------- helpers ----------
def clean(value):
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def parse_deadline(value):
    if not value:
        return None
    try:
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        result = datetime.fromisoformat(text)
        if result.tzinfo is None:
            result = result.replace(tzinfo=timezone.utc)
        return result
    except (ValueError, TypeError):
        return None


def is_active(deadline_value):
    deadline = parse_deadline(deadline_value)
    if deadline is None:  # unknown deadline: keep the job
        return True
    return deadline > datetime.now(timezone.utc)


def http_get_json(url, attempts=3):
    last = None
    for i in range(attempts):
        try:
            with urlopen(Request(url, headers=HEADERS), timeout=40) as response:
                if response.status != 200:
                    raise RuntimeError(f"HTTP {response.status}")
                return json.loads(response.read().decode("utf-8"))
        except Exception as error:  # noqa: BLE001
            last = error
            print(f"  attempt {i + 1}/{attempts} failed: {error}", file=sys.stderr)
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"request failed: {last}")


# ---------- source 1: Teletalk Alljobs ----------
def source_teletalk():
    data = http_get_json(f"{API_URL}?{urlencode({'searchKeyword': ''})}")
    if not isinstance(data, dict):
        raise RuntimeError("Unexpected API response format.")

    # Diagnostics: shows in the GitHub Actions log what the API really returns,
    # so we can see whether more pages / more fields exist.
    print("  API top-level keys:")
    for key, value in data.items():
        size = f"list[{len(value)}]" if isinstance(value, list) else repr(value)[:80]
        print(f"    {key}: {size}")

    raw_jobs = data.get("govtJobs")
    if not isinstance(raw_jobs, list):
        raise RuntimeError("govtJobs list not found in API response.")
    if raw_jobs and isinstance(raw_jobs[0], dict):
        print("  fields in one job:", ", ".join(sorted(raw_jobs[0].keys())))

    jobs = []
    for item in raw_jobs:
        if not isinstance(item, dict):
            continue
        job_id = clean(item.get("job_primary_id"))
        if not job_id or not is_active(item.get("deadline_date")):
            continue
        jobs.append({
            "id": job_id,
            "title": clean(item.get("job_title")),
            "title_bn": clean(item.get("job_title_bn")),
            "organization": clean(item.get("org_name")),
            "organization_bn": clean(item.get("org_name_bn")),
            "vacancy": item.get("vacancy"),
            "category": "Government",
            "deadline": item.get("deadline_date"),
            "status": "Live",
            "apply_url": clean(item.get("application_site_url")),
            "details_url": "https://alljobs.teletalk.com.bd/jobs/government/" + job_id,
            "source_name": "Teletalk Alljobs",
            "source_url": API_URL,
        })
    return jobs


# ---------- source 2: manual.json ----------
def normalize_manual_deadline(value):
    text = clean(value)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):  # date only -> end of that day, Bangladesh time
        return text + "T23:59:00+06:00"
    return text


def source_manual():
    if not MANUAL_FILE.exists():
        return []
    data = json.loads(MANUAL_FILE.read_text(encoding="utf-8"))
    items = data.get("jobs", []) if isinstance(data, dict) else data
    jobs = []
    for item in items:
        if not isinstance(item, dict) or not clean(item.get("title") or item.get("title_bn")):
            continue
        deadline = normalize_manual_deadline(item.get("deadline"))
        if not is_active(deadline):
            continue
        key = clean(item.get("id")) or clean(item.get("title")) + "|" + clean(item.get("organization"))
        job = {
            "id": "manual-" + re.sub(r"[^A-Za-z0-9_-]+", "-", key).strip("-")[:80],
            "title": clean(item.get("title")),
            "title_bn": clean(item.get("title_bn")),
            "organization": clean(item.get("organization")),
            "organization_bn": clean(item.get("organization_bn")),
            "vacancy": item.get("vacancy", ""),
            "category": clean(item.get("category")) or "Government",
            "deadline": deadline,
            "status": "Live",
            "apply_url": clean(item.get("apply_url")),
            "details_url": clean(item.get("details_url")),
            "source_name": clean(item.get("source_name")) or "Official notice",
            "source_url": clean(item.get("source_url")) or clean(item.get("details_url")),
        }
        if clean(item.get("application_start")):
            job["application_start"] = clean(item.get("application_start"))
        jobs.append(job)
    return jobs


SOURCES = [("Teletalk Alljobs", source_teletalk), ("manual.json", source_manual)]


# ---------- build + save ----------
def sort_key(job):
    deadline = parse_deadline(job.get("deadline"))
    return (deadline.timestamp() if deadline else 9e15, job["id"])


def load_existing():
    try:
        return json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def main():
    all_jobs, seen, worked = [], set(), 0
    for name, fn in SOURCES:
        print(f"Source: {name}")
        try:
            found = fn()
        except Exception as error:  # noqa: BLE001
            print(f"  FAILED: {error}", file=sys.stderr)
            continue
        worked += 1
        added = 0
        for job in found:
            if job["id"] not in seen:
                seen.add(job["id"])
                all_jobs.append(job)
                added += 1
        print(f"  {added} jobs added")

    old = load_existing()

    # Keep earlier jobs that are still open even if the API no longer lists them.
    # (manual.json is the single source of truth for manual entries, so those are not carried over.)
    kept = 0
    for job in old.get("jobs", []):
        if (isinstance(job, dict) and job.get("id") and job["id"] not in seen
                and not str(job["id"]).startswith("manual-") and is_active(job.get("deadline"))):
            seen.add(job["id"])
            all_jobs.append(job)
            kept += 1
    if kept:
        print(f"Kept {kept} earlier jobs that are still open.")

    if worked == 0 or not all_jobs:
        raise RuntimeError("No jobs collected. Previous jobs.json has been preserved.")

    all_jobs.sort(key=sort_key)
    if old.get("jobs") == all_jobs:
        print(f"No change ({len(all_jobs)} jobs). jobs.json left untouched.")
        return

    payload = {
        "schema_version": 1,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "source_count": worked,
        "job_count": len(all_jobs),
        "jobs": all_jobs,
    }
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"SUCCESS: {len(all_jobs)} jobs saved.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001
        print(f"ERROR: {error}", file=sys.stderr)
        raise
