# Fieldnotes

Fieldnotes is a server-rendered Django blog with Markdown articles,
categories, tags, account registration and password reset, instant member
publishing, moderated comments, RSS, and a sitemap. It uses SQLite by default
and can use PostgreSQL through `DATABASE_URL`. Fenced Markdown code uses
Pygments highlighting, and article cover descriptions are editable with each
post.

## Windows PowerShell setup

Use Python 3.14 and PowerShell from the repository root:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python .\src\manage.py migrate
python .\src\manage.py createsuperuser
python .\src\manage.py seed_demo
python .\src\manage.py runserver 127.0.0.1:8000
```

Open `http://127.0.0.1:8000/` to be redirected to the English site. The
localized interfaces are available at `/en/`, `/fr/`, and `/ar/`; the navbar
language selector switches languages. The public home feed shows articles in
the current language by default, with a control to include all languages.
Admin, RSS (`/feed/en/`, `/feed/fr/`, `/feed/ar/`), sitemap, and static/media
URLs remain unprefixed. The demo editor and reader accounts are created
with unusable passwords; set local passwords with
`python .\src\manage.py changepassword demo-editor` and
`python .\src\manage.py changepassword demo-reader`.

The checked-in `.env.example` contains development-only values. Keep `.env`
local, replace `SECRET_KEY` with a private value, and never use the example
values in production. To use another database, set `DATABASE_URL` in `.env`;
for example, PostgreSQL URLs are parsed by `django-environ`. A PostgreSQL
driver is not included in this project's dependencies.

Daily article generation defaults to English. Set
`DAILY_ARTICLE_LANGUAGES=en,fr,ar` in `.env` to generate one natively written
article per language each day.

## Development checks

Run the full test suite and the linter from the repository root:

```powershell
python -m pytest
ruff check .\src
ruff format --check .\src
python .\src\manage.py check
python .\src\manage.py makemigrations --check --dry-run
```

For production configuration, set `DJANGO_SETTINGS_MODULE` to
`config.settings.prod`, provide a production `SECRET_KEY`, `ALLOWED_HOSTS`,
`CSRF_TRUSTED_ORIGINS`, and a production `DATABASE_URL`, then run
`python .\src\manage.py check --deploy`. Production settings enable secure
cookies, HTTPS redirection, and HSTS; configure HTTPS at the serving layer.

## Routes

- `/` — paginated published articles with 30-day popular posts ranked by views
  and likes.
- `/<post-slug>/` — published post detail with session-deduplicated views
  (excluding the author and common bots), related posts, a Markdown table of
  contents for posts with at least three headings, reading time, canonical and
  social metadata, Article JSON-LD, and share links.
- `/submit/` — logged-in post composer with publish-now and draft actions.
- `/my-posts/` — the signed-in user's post dashboard with totals, sortable
  per-post metrics, and a 30-day views chart.
- `/u/<username>/` — a public author profile and published posts.
- `/settings/profile/` — edit the signed-in user's avatar, bio, website, and
  social links.
- `/bookmarks/` — the signed-in user's saved published posts.
- `/following/` — the latest posts from authors the signed-in user follows.
- `/notifications/` — in-app alerts with individual and bulk read actions.
- `/settings/profile/` — profile, notification-email, and weekly digest preferences.
- `/accounts/digest/unsubscribe/<signed-token>/` — confirm digest unsubscribe
  without signing in.
- `python .\src\manage.py send_weekly_digest [--dry-run]` — send the weekly
  digest to opted-in members who have new posts from followed authors.
- `/<post-slug>/like/` and `/<post-slug>/bookmark/` — POST-only interaction
  toggles for a published post.
- `/u/<username>/follow/` — POST-only follow toggle.
- `/categories/`, `/tags/`, `/authors/<username>/` — browse articles.
- `/series/<slug>/` — public article series with published parts in order.
- `/accounts/series/new/` — create an author-owned series; assign it and its
  part order from either article form.
- `/moderation/` — staff review queue for reported content.
- `/accounts/` — signed-in users' article dashboard; registration, login, logout,
  password-reset, and the original author-studio routes are under `/accounts/`.
- `/feed/`, `/sitemap.xml`, `/robots.txt` — RSS and crawler endpoints.
- `/admin/` — Django admin for posts, categories, tags, users, and comment
  moderation.

Markdown output is sanitized before rendering, user links receive
`rel="nofollow ugc"`, and submissions are limited by account age and recent
post volume. Drafts are private; only published posts appear in public
discovery. Comments support one-level replies and author editing/deletion,
and normally remain visible only after staff approval. Members with at least
`COMMENT_TRUSTED_THRESHOLD` approved, visible comments (default `3`) have new
comments auto-approved unless banned or recently subject to report-based
content removal. Signed-in readers can report posts and comments; staff can
review reports and hide content.
Any signed-in user can publish and manage their own posts; other users can
read published posts but cannot edit or delete another author's work.

## Scheduling the weekly digest

Set `SITE_URL` to the public site origin so digest links point to the deployed
site. Preview eligible recipients with `--dry-run` before scheduling delivery.
The preference is off by default and separate from notification emails.

On Windows, create a weekly Task Scheduler task (replace both paths):

```powershell
schtasks /Create /SC WEEKLY /D SUN /ST 09:00 /TN "Fieldnotes weekly digest" /TR '"C:\path\to\blog\Scripts\python.exe" "C:\path\to\blog\src\manage.py" send_weekly_digest' /F
```

On Linux or macOS, add a cron entry (replace the paths and time as needed):

```cron
0 9 * * 0 /path/to/venv/bin/python /path/to/project/src/manage.py send_weekly_digest
```
