# Fieldnotes project resume

## 1. Project overview

Fieldnotes is a server-rendered Django site for publishing and reading community-written articles. Readers can browse, search, and follow authors; registered members can write articles, save bookmarks, and join moderated discussions. Authors can group posts into series and view private post analytics. Members can opt in to a weekly digest, and trusted commenters may have new comments auto-approved. The project also includes a manually run daily-article command, RSS, and crawler-facing SEO endpoints.

## 2. Tech stack

- **Python:** 3.14.10 in the project virtual environment (`pyvenv.cfg`).
- **Django:** 6.1.3, pinned in `requirements.txt`.
- **Database:** SQLite by default (`src/db.sqlite3`); settings parse `DATABASE_URL`, but PostgreSQL requires a driver that is not listed in `requirements.txt`.
- **Main packages:** `django-environ` for environment configuration, `Markdown` and `Pygments` for article rendering and code highlighting, `bleach` for sanitization, and `Pillow` for image validation and processing. Pytest, pytest-django, pytest-cov, and Ruff are also listed.
- **External services:** Optional Unsplash API access for stock image search, configured with `UNSPLASH_ACCESS_KEY`. Without a usable stock provider, the image code can produce a local cover with Pillow. Email uses Django's configured email backend; development defaults to console output and production defaults to SMTP.
- **No AI or external search API is present:** daily article text is assembled from a fixed template, and search queries the local database.

## 3. Features

### Accounts and profiles

- Members can register, log in/out, and request a password reset. Implemented in `src/accounts/views.py`, `src/accounts/forms.py`, and `src/accounts/urls.py`, using Django authentication.
- A profile is created when a user is created. Members can edit their avatar, bio, website, social links, and email-notification preference; public profiles show those details and published posts. Implemented in `src/accounts/models.py`, `src/accounts/signals.py`, `src/accounts/forms.py`, and the account templates.
- Members can follow and unfollow authors, see a feed of followed authors, and receive in-app notifications for supported events. Notification emails are sent when the recipient has enabled email notifications. Implemented in `src/accounts/models.py`, `src/accounts/views.py`, `src/accounts/services.py`, `src/posts/signals.py`, and `src/templates/accounts/`.
- Members can separately opt in to a weekly email digest of recent posts by followed authors. The digest includes HTML and plain-text versions and a signed, anonymous unsubscribe flow. Implemented in `src/accounts/models.py`, `src/accounts/management/commands/send_weekly_digest.py`, and the account templates.

### Articles and discovery

- Signed-in members can publish immediately or save drafts, edit and delete their own posts, and preview them. Submissions support Markdown, one category, up to five tags, an optional cover upload, a generated excerpt, local draft recovery, and a live browser preview. Implemented in `src/accounts/views.py`, `src/accounts/forms.py`, `src/posts/services.py`, and `src/static/js/site.js`.
- The site lists published articles, paginates results, searches article title/body, and browses by category, tag, or author. The home page also ranks recent popular articles using views plus likes. Implemented in `src/posts/views.py`, `src/posts/services.py`, `src/posts/urls.py`, and `src/templates/posts/`.
- Article detail pages include sanitized Markdown, reading-time estimates, related and adjacent articles, and a table of contents when the article has at least three headings. View counts are session-deduplicated and exclude the author and common bot user agents. Implemented in `src/posts/views.py` and `src/posts/services.py`.
- Authors can create series and assign their own posts; public series pages list published parts in order. Article pages show navigation among series parts, canonical/social metadata, Article JSON-LD, and plain-link sharing options. Implemented in `src/posts/models.py`, `src/posts/views.py`, `src/posts/sitemaps.py`, and the post templates.
- Markdown fenced code blocks are highlighted by Pygments and sanitized with a restricted code-class allow-list. The syntax theme follows the light/dark mode. Authors can edit `cover_alt`; if it is blank, cover images use the post title as alternative text.
- The private `/my-posts/` dashboard displays author-only totals and sortable per-post views, likes, bookmarks, and approved comments, plus daily views for the last 30 days. `PostViewDaily` records are updated only when a view is newly counted; historic views are not backfilled.
- Signed-in members can like and bookmark published articles. Bookmarks are private to the member; likes are shown with article cards. Implemented in `src/posts/models.py`, `src/posts/views.py`, and `src/templates/posts/`.
- Markdown links are sanitized and marked `nofollow ugc`. Submission limits vary by account age and recent posting volume; cover and avatar uploads are validated and size-limited. Implemented in `src/posts/services.py` and `src/accounts/forms.py`.

### Comments and moderation

- Signed-in members can submit comments and one-level replies. Comments are hidden until staff approval; authors can edit comments for 15 minutes and delete their own comments. A comment with replies is soft-deleted so the thread remains intact. Implemented in `src/comments/models.py`, `src/comments/views.py`, `src/comments/forms.py`, and `src/comments/services.py`.
- Signed-in members can report published posts and visible comments. Reaching the configured distinct-reporter threshold automatically hides the reported content; staff can review, remove, restore, or block an author from publishing. Implemented in `src/comments/models.py`, `src/comments/services.py`, `src/comments/views.py`, and `src/templates/comments/moderation_queue.html`.
- Staff can approve comments and manage reports in Django admin. Approval can trigger notifications to the post author and, for replies, the parent comment's author. Implemented in `src/comments/admin.py` and `src/accounts/services.py`.
- New comments are auto-approved for members with at least `COMMENT_TRUSTED_THRESHOLD` approved, visible comments (default 3), except banned authors and authors with report-removed content in the last 30 days. Auto-approval uses the same approval notifications; report auto-hide behavior is unchanged.
- The moderation queue and moderation actions are staff-only. Publishing bans and the auto-hide threshold are enforced in the account and comment workflows.

### Admin, feeds, and browser behavior

- Django admin exposes posts, categories, tags, profiles, follows, notifications, comments, and reports, including comment-approval and report-management actions. Implemented in each app's `admin.py`.
- RSS serves up to 20 latest published articles. A sitemap covers published articles, categories, tags, and selected static pages; `robots.txt` links to it and disallows selected administrative/account paths. Implemented in `src/posts/feeds.py`, `src/posts/sitemaps.py`, and `src/posts/seo.py`.
- The shared layout provides a dark-mode toggle stored in browser local storage. Category filtering and enhanced like/bookmark requests are also implemented in `src/static/js/site.js`; the server-rendered pages remain the source of the content.

## 4. Data models

The project uses Django's built-in user model; it does not define a custom user model.

### Posts app

- **Post:** title, unique slug, Markdown body, excerpt, draft/published/removed status, publication and audit timestamps, view count, removal reason, and author foreign key. It has many-to-many relationships with categories and tags, optional `Series` membership and part order, plus cover/thumbnail files, `cover_alt`, and image provenance fields. `is_auto_generated` identifies posts created by the daily command.
- **Series:** title, unique slug, description, author, and creation time; a series can contain many posts.
- **PostViewDaily:** one row per post and date, with a unique post/date constraint and a daily view count.
- **Category:** unique name and slug, description, and creation time. A category can be assigned to many posts.
- **Tag:** unique name and slug, and creation time. A tag can be assigned to many posts.
- **Like:** links one user to one post, with a creation time and a unique user/post constraint.
- **Bookmark:** links one user to one post, with a creation time and a unique user/post constraint.
- **TopicLog:** records a generated topic, optional category, and run date; topic plus date is unique.

### Accounts app

- **Profile:** one-to-one with a user; stores publishing-ban and email-verification flags, avatar, bio, website, social links (JSON list), email-notification preference, and a separate weekly-digest preference (off by default).
- **Follow:** links a follower user to an author user, with a creation time. A user cannot follow the same author twice or follow themselves.
- **Notification:** recipient, optional actor, event verb, read state, timestamp, and a generic optional target reference to a related object such as a post, comment, or user.

### Comments app

- **Comment:** belongs to a post and author; contains body, approval/hidden state, removal reason, optional self-referential parent for one-level replies, soft-delete flag, and timestamps.
- **Report:** reporter, generic target reference, reason, optional note, status, timestamps, and optional reviewing staff user. A reporter can report a given target only once.

## 5. Pages & URLs

“Public” means no login is required. Write actions use POST unless noted.

| Route | What it shows or does | Access |
|---|---|---|
| `/` | Paginated published articles and popular-this-month list | Public |
| `/<slug>/` | Published article, metadata, interactions, and approved comments | Public |
| `/series/<slug>/` | Public series page with published posts in order | Public |
| `/search/` | Search published article titles and bodies; optional category filter | Public |
| `/categories/`, `/categories/<slug>/`, `/category/<slug>/` | Category index and category articles; `/category/` is an alias | Public |
| `/tags/`, `/tags/<slug>/` | Tag index and tagged articles | Public |
| `/authors/<username>/` | Published articles by an author | Public |
| `/u/<username>/` | Public profile, follower count, and published articles | Public |
| `/submit/` | Publish an article or save it as a draft | Login required |
| `/my-posts/` | Author-only totals, sortable post metrics, and 30-day views chart | Login required |
| `/accounts/posts/new/` | Legacy author-studio post creation form | Login required |
| `/accounts/posts/<id>/edit/`, `/delete/`, `/preview/` | Manage or preview a post owned by the signed-in user | Login required; owner only |
| `/accounts/` | Account post dashboard | Login required |
| `/accounts/profile/` | Account information page | Login required |
| `/settings/profile/` | Edit profile information and preferences | Login required |
| `/accounts/series/new/` | Create an author-owned series | Login required |
| `/accounts/digest/unsubscribe/<signed-token>/` | Confirm a weekly-digest unsubscribe without logging in | Public; signed token |
| `/bookmarks/` | Signed-in user's saved published articles | Login required |
| `/<slug>/like/`, `/<slug>/bookmark/` | Toggle like or bookmark | Login required; POST |
| `/u/<username>/follow/` | Follow/unfollow an author | Login required; POST |
| `/following/` | Latest published posts by followed authors | Login required |
| `/notifications/` | Member's notifications | Login required |
| `/notifications/read-all/`, `/notifications/<id>/read/` | Mark notifications read | Login required; POST |
| `/comments/<post-slug>/` | Submit a comment or reply | Login required |
| `/comments/<id>/edit/`, `/comments/<id>/delete/` | Edit or delete an owned comment | Login required; owner only |
| `/reports/posts/<id>/`, `/reports/comments/<id>/` | Report a published post or visible comment | Login required |
| `/moderation/` | Reported or automatically hidden content queue | Staff only |
| `/moderation/reports/<id>/` | Remove, restore, or ban the author of reported content | Staff only; POST |
| `/accounts/register/`, `/accounts/login/`, `/accounts/password-reset/...` | Registration, authentication, and password-reset flow | Public |
| `/accounts/logout/` | Log out | POST |
| `/admin/` | Django administration | Django staff/superuser permissions |
| `/feed/`, `/sitemap.xml`, `/robots.txt` | RSS, sitemap, and crawler instructions | Public |
| `/stories/`, `/articles/`, `/types/<type>/` | Legacy paths redirected to the article home page | Public |

## 6. Automation

There is **no task queue or in-project scheduler**. The daily article and weekly digest commands run only when invoked; schedule them externally if recurring execution is desired. The README documents Windows Task Scheduler and cron examples for the weekly digest.

- `python .\src\manage.py generate_daily_article` creates at most one auto-generated article per local date. By default, it selects a deterministic topic for the date and the Technology category, uses a staff/superuser as author, and tries the configured cover-image provider chain. The article body is fixed template text, not AI-generated. Options: `--topic`, `--category`, and `--dry-run`.
- `python .\src\manage.py backfill_article_images` reports auto-generated posts without covers without changing them. Add `--apply` to attempt cover generation and save image metadata.
- `python .\src\manage.py seed_demo` creates or reuses demo users, categories, tags, posts, and sample comments for local development.
- `python .\src\manage.py send_weekly_digest [--dry-run]` previews or sends the weekly digest to opted-in members with new posts from authors they follow. `SITE_URL` supplies the public origin used in digest links.

## 7. Setup & run

The README documents Windows PowerShell setup. From the project root:

1. Create and activate a Python 3.14 virtual environment:

   ```powershell
   py -3.14 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. Install dependencies and create a local environment file:

   ```powershell
   python -m pip install -r requirements.txt
   Copy-Item .env.example .env
   ```

3. Configure the environment variable **names** below in `.env`; supply local values yourself. Do not commit `.env` or use development values in production:
   - Core: `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `DATABASE_URL`
   - Email: `EMAIL_BACKEND`, `MAILER_BACKEND` (legacy fallback)
   - Publishing and moderation: `REQUIRE_VERIFIED_EMAIL_TO_PUBLISH`, `REPORT_AUTO_HIDE_THRESHOLD`, `COMMENT_TRUSTED_THRESHOLD`
   - Digest links: `SITE_URL`
   - Daily article images: `DAILY_ARTICLE_IMAGE_MODE`, `DAILY_ARTICLE_IMAGE_MAX_BYTES`, `DAILY_ARTICLE_IMAGE_ALLOWED_HOSTS`, `DAILY_ARTICLE_IMAGE_REQUIRED`, `UNSPLASH_ACCESS_KEY`
   - Production settings: `CSRF_TRUSTED_ORIGINS`, `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS`, `SECURE_HSTS_INCLUDE_SUBDOMAINS`, `SECURE_HSTS_PRELOAD`

   `DAILY_ARTICLE_IMAGE_REQUIRED` is present in settings and the example environment file but is not currently used by the image-generation code. Email verification itself also has no user-facing verification flow.

4. Apply migrations; optionally create an admin user and demo content:

   ```powershell
   python .\src\manage.py migrate
   python .\src\manage.py createsuperuser
   python .\src\manage.py seed_demo
   ```

5. Start the development server:

   ```powershell
   python .\src\manage.py runserver 127.0.0.1:8000
   ```

   Open `http://127.0.0.1:8000/`. If using demo accounts, they are created with unusable passwords; set passwords locally with `python .\src\manage.py changepassword demo-editor` or `demo-reader`.

For production, select `config.settings.prod`, configure a production secret, hosts, trusted origins, database and email backend, then run Django's deployment check. HTTPS and secure cookies/HSTS are enabled by the production settings. PostgreSQL URLs are parsed, but a PostgreSQL driver must be added separately.

## 8. Project structure

```text
.
├── README.md                 # Existing setup and route notes
├── resume.md                 # Current project features, models, URLs, and known gaps
├── PROGRESS.md               # Development history, test gates, and remaining smoke checks
├── requirements.txt          # Runtime and development package pins
├── .env.example              # Environment variable names and local configuration template
├── pytest.ini                # Pytest/Django settings and coverage threshold
├── ruff.toml                 # Ruff lint and formatting configuration
└── src/
    ├── manage.py             # Django command entry point
    ├── config/
    │   ├── settings/         # Shared, development, and production settings
    │   └── urls.py           # Project routes and app URL includes
    ├── accounts/             # Profiles, publishing, follows, notifications, auth
    ├── posts/                # Articles, taxonomy, discovery, image tools, SEO, commands
    ├── comments/             # Comments, reports, and moderation workflows
    ├── templates/            # Shared, account, article, and comment pages
    ├── static/               # Site CSS and browser JavaScript
    ├── media/                # Local uploaded/generated avatars and covers
    └── db.sqlite3            # Local development SQLite database
```

## 9. Known gaps / TODOs

- Latest full automated test run: 119 passed, 5 subtests, and 5 Django email-setting deprecation warnings (95.15% coverage). Ruff formatting and lint on changed Python files pass. Full-project `ruff check .\src` still reports two pre-existing issues in untouched migration files `posts/migrations/0006_remove_post_type.py` and `posts/migrations/0007_add_default_categories.py`.
- `PROGRESS.md` records an earlier browser smoke test covering registration/login, profile editing/display, publishing, and public home visibility; it stopped before validating likes, bookmarks, replies, follows, notifications, and moderation workflows end to end. These flows still need browser smoke coverage.
- No scheduled runner is configured for `generate_daily_article`; it must be invoked manually or scheduled outside the project.
- `Profile.email_verified` and `REQUIRE_VERIFIED_EMAIL_TO_PUBLISH` support a publishing gate, but the code has no email-verification workflow or verification routes. The profile field can be changed through administration.
- `DAILY_ARTICLE_IMAGE_REQUIRED` is defined but not referenced by the command or image provider implementation.
- `PostViewDaily` only tracks views counted after its migration; there is no historical daily-view backfill.
- PostgreSQL is accepted as a `DATABASE_URL` option in the README/settings, but its driver is absent from the dependency list.
- No literal `TODO`, `FIXME`, or `XXX` markers were found in the application source. `NotImplementedError` methods in the image-provider and relation-view base classes are extension points implemented by their concrete subclasses, not unfinished routes.
