# App integration

Raw JSON URL after the repository is public:

`https://raw.githubusercontent.com/OWNER/REPOSITORY/main/data/jobs.json`

Replace OWNER/REPOSITORY with your GitHub account and repository name.

The app should read `jobs` and display:
- `title` / `organization`
- `application_start`
- `deadline`
- `status`
- `details_url` / `apply_url`

The title is the organization name because the Teletalk VAS live-list page does not provide individual post names.
