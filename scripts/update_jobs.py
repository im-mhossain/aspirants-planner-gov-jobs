import json
import re
import sys
from pathlib import Path
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_FILE = ROOT / "data" / "jobs.json"

API_URL = "https://alljobs.teletalk.com.bd/api/v1/published-jobs/search"

HEADERS = {
    "User-Agent": "Mozilla/5.0 AspirantsPlanner/1.0",
    "Accept": "application/json"
}


def fetch_jobs():
    params = urlencode({"searchKeyword": ""})
    url = f"{API_URL}?{params}"

    request = Request(url, headers=HEADERS)

    with urlopen(request, timeout=40) as response:
        if response.status != 200:
            raise RuntimeError(
                f"API returned HTTP status {response.status}"
            )

        data = json.loads(
            response.read().decode("utf-8")
        )

    if not isinstance(data, dict):
        raise RuntimeError("Unexpected API response format.")

    jobs = data.get("govtJobs")

    if not isinstance(jobs, list):
        raise RuntimeError(
            "Government jobs list (govtJobs) not found in API response."
        )

    return jobs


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


def is_active(job):
    deadline = parse_deadline(job.get("deadline_date"))

    # Deadline পাওয়া না গেলে চাকরিটি বাদ দেওয়া হবে না।
    if deadline is None:
        return True

    return deadline > datetime.now(timezone.utc)


def clean(value):
    if value is None:
        return ""

    return re.sub(r"\s+", " ", str(value)).strip()


def build_feed(raw_jobs):
    jobs = []
    seen = set()

    for item in raw_jobs:

        if not isinstance(item, dict):
            continue

        job_id = clean(item.get("job_primary_id"))

        if not job_id or job_id in seen:
            continue

        seen.add(job_id)

        if not is_active(item):
            continue

        title = clean(item.get("job_title"))
        title_bn = clean(item.get("job_title_bn"))

        organization = clean(item.get("org_name"))
        organization_bn = clean(item.get("org_name_bn"))

        deadline = item.get("deadline_date")

        apply_url = clean(
            item.get("application_site_url")
        )

        jobs.append({
            "id": job_id,
            "title": title,
            "title_bn": title_bn,
            "organization": organization,
            "organization_bn": organization_bn,
            "vacancy": item.get("vacancy"),
            "category": "Government",
            "deadline": deadline,
            "status": "Live",
            "apply_url": apply_url,
            "details_url": (
                "https://alljobs.teletalk.com.bd/jobs/government/"
                + job_id
            ),
            "source_name": "Teletalk Alljobs",
            "source_url": API_URL
        })

    return jobs


def save_feed(jobs):

    if not jobs:
        raise RuntimeError(
            "No active government jobs found. "
            "Previous jobs.json has been preserved."
        )

    payload = {
        "schema_version": 1,
        "updated_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "source_count": 1,
        "job_count": len(jobs),
        "jobs": jobs
    }

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    OUTPUT_FILE.write_text(
        json.dumps(
            payload,
            ensure_ascii=False,
            indent=2
        ) + "\n",
        encoding="utf-8"
    )

    print(f"SUCCESS: {len(jobs)} government jobs saved.")


def main():

    print("Connecting to Teletalk Alljobs API...")

    raw_jobs = fetch_jobs()

    print(f"API returned {len(raw_jobs)} government jobs.")

    jobs = build_feed(raw_jobs)

    save_feed(jobs)


if __name__ == "__main__":

    try:
        main()

    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise
    
