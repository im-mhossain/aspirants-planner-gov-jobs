import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("update_jobs", ROOT / "scripts" / "update_jobs.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

html = (ROOT / "tests/fixtures/teletalk_live_sample.html").read_text(encoding="utf-8")
source = {
    "name": "Test source",
    "url": "https://vas.teletalk.com.bd/clientLivejobs.php",
    "category": "Government"
}
jobs = module.extract_live_jobs(html, source)
assert len(jobs) == 1, jobs
assert jobs[0]["organization"] == "Example Department"
assert jobs[0]["short_name"] == "EXD"
assert jobs[0]["deadline"] == "2026-12-21"
assert jobs[0]["apply_url"] == "https://example.teletalk.com.bd/"
print("PASS: Teletalk table parser fixture")
