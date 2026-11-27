# Aspirant's Planner — Government Job Feed

A GitHub Actions project that publishes a JSON feed from Teletalk's public live government / semi-government / autonomous jobs list.

## Source used
- Teletalk VAS live list: https://vas.teletalk.com.bd/clientLivejobs.php
- Teletalk describes this page as its live government/semi-government/autonomous jobs list.

## What the feed contains
This Teletalk VAS table provides organization name, short name, application start/end dates, status and an official Teletalk portal link. It does **not** list each individual post title or full circular text. The JSON therefore presents organization-level entries and links to the official portal for details.

## Run automatically
GitHub Actions is scheduled every six hours. You can also run it manually:
1. Open the repository's Actions tab.
2. Choose **Update Government Job Feed**.
3. Click **Run workflow**.

## Check the output
Open `data/jobs.json`. A successful update should have a non-null `updated_at`, `source_count` greater than 0, and `job_count` greater than 0.

## Run locally
Requires Python 3.10+:
```bash
python scripts/update_jobs.py
python -m unittest discover -s tests
```

## Reliability notes
- This is a public-page parser, not a documented official API.
- If Teletalk changes its HTML layout or blocks automated requests, the workflow will fail visibly and preserve the last successful `jobs.json`.
- Confirm dates and eligibility on the linked official portal before applying.
- This feed is only the Teletalk VAS live list; it is not a complete list of every government vacancy in Bangladesh.
