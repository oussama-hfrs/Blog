# Community platform implementation progress

## Status

- Current phase: **Final browser smoke and closure**.
- Exact stop point: Phase 7 is committed. Browser smoke covered registration/
  login, profile editing and public profile, publishing an article, and seeing it
  on `/` while logged out. The user then requested stopping the browser/server
  before like/bookmark, reply, follow, notification, and moderation checks.
- Phase gates:
  - Phase 1 — **PASSED** (38 passed, 5 subtests; 98.57% coverage at its gate).
  - Phase 2 — **PASSED** (45 passed, 5 subtests; 97.45% coverage).
  - Phase 3 — **PASSED** (49 passed, 5 subtests; 97.60% coverage).
  - Phase 4 — **PASSED** (54 passed, 5 subtests; 97.60% coverage).
  - Phase 5 — **PASSED** (59 passed, 5 subtests; 97.78% coverage).
  - Phase 6 — **PASSED** (66 passed, 5 subtests; 97.60% coverage).
  - Phase 7 — **PASSED** (72 passed, 5 subtests; 97.66% coverage).
- Last test result: full suite **72 passed, 5 subtests, 3 warnings** in 66.88s;
  coverage was 97.66%, above the configured 80% threshold.
- Resume verification: the worktree was clean before this task. The project
  venv's pip reports Django 6.1.3. PowerShell blocked `Activate.ps1` under its
  execution policy, so the venv executables were invoked directly. Test and
  check commands used a temporary test-only `SECRET_KEY`.
- Step 0 baseline: a baseline test-suite result was **not recorded** in the
  saved session history. Do not infer one from later phase results.
- The local development server used for browser smoke tests was stopped at the
  user's request; a request to port 8000 confirmed it no longer responds.
- Existing development database was not reset or backed up. Do not commit
  `.env`, `src/db.sqlite3`, the virtual environment, or media files.

## Done

- Phase 1: implemented `/submit/`, public article discovery,
  drafts, validation, sanitization, rate limits, preview/autosave, and author
  editing. Main files: `src/accounts/forms.py`, `src/accounts/views.py`,
  `src/posts/services.py`, `src/posts/views.py`, `src/config/urls.py`,
  `src/templates/accounts/post_form.html`, `src/static/js/site.js`,
  `src/static/css/site.css`, and focused tests. Committed as
  `f347189 feat(posts): publish user submissions instantly`.
- Phase 2: added Profiles, reports, distinct-user auto-hide, staff moderation,
  author publishing bans, admin controls, and tests. A user-save signal was
  fixed to load via `AccountsConfig.ready()`. Migrations
  `accounts.0001_initial` (including existing-user profile backfill) and
  `comments.0002_comment_hidden_comment_removed_reason_report` were applied.
- Phase 3: added avatar, bio, website, and validated social URLs; public
  profiles and owner-only profile settings. Migrations
  `accounts.0002_profile_avatar_profile_bio_profile_social_links_and_more`
  was applied. Added profile tests and README routes.
- Phase 4: added unique Likes and Bookmarks, POST toggles, annotated like
  counts, a private bookmarks page, progressive enhancement, and tests.
  Migration `posts.0003_bookmark_like` was applied.
- Phase 5: added one-level threaded replies, owner-only 15-minute editing,
  confirmed deletion, soft deletion where replies exist, and tests. Migration
  `comments.0003_comment_is_deleted_comment_parent` was applied.
- Existing comment pre-moderation was preserved. The user chose to keep its
  **5 comments per 10 minutes** rate limit rather than switch to 10 per hour.
- Django 6.1 rejected combining the project's legacy
  `MAILERS` setting with `EMAIL_BACKEND`. The settings were changed to use
  Django's `EMAIL_BACKEND` (console by default; SMTP in production, with the
  old `MAILER_BACKEND` environment variable retained as a fallback). The dev
  and production settings both pass Django's system check. Ruff formatting
  removed the pre-existing trailing blank line in `dev.py`.
- Phase 6: generated and applied
  `accounts.0003_profile_email_notifications_follow_notification`. Focused
  Phase 6 tests passed (30 passed, 36 deselected). Ruff lint, formatting,
  Django system checks, and `makemigrations --check --dry-run` pass. The full
  suite passes at 97.60% coverage. Committed as `c5ac02d`.
- Phase 7 implementation: added session-deduplicated post views with author and
  common-bot exclusions; a 30-day popular list ranked by views plus likes;
  relevance-ranked related published posts; a three-heading Markdown TOC; and
  reading-time labels on cards and detail pages. Added and applied
  `posts.0004_post_view_count`. Focused tests pass (**7 passed, 19 deselected**).
  Ruff lint/format, Django `check`, and `makemigrations --check --dry-run` pass;
  the full suite passes at 97.66% coverage.

## Previous stop point

Phase 6 had stopped at the missing Accounts migration. Its full original
implementation spans account, post, comment, settings, route, template, and
test files; the schema gap is now resolved by the migration recorded above.

## Remaining work (from the stop point to the very end)

- [x] Stop-point test run completed; exact result is recorded above.
- [x] Record the incomplete state and next actions in this file.
- [x] Resume Phase 6 by running `makemigrations --check --dry-run`, then
  generate and inspect an Accounts migration for `Profile.email_notifications`,
  `Follow`, and `Notification` (including the self-follow and unique-follow
  constraints and notification index). Generated
  `accounts.0003_profile_email_notifications_follow_notification`; its
  operations include all of those fields, models, constraints, and index.
- [x] Before each `migrate`, report the planned migration summary; then apply
  the reversible migration to the existing development database. Do not reset
  or back up `src/db.sqlite3`. Applied
  `accounts.0003_profile_email_notifications_follow_notification`.
- [x] Validate that Django 6.1 accepts the standard email settings in dev and
  production; remove any leftover blank-line/style issue in
  `src/config/settings/dev.py` if present. `manage.py check` passed with both
  settings modules; no configuration behavior change was needed.
- [x] Run focused Phase 6 tests for follow/unfollow, self-follow rejection,
  following-feed visibility, post-publish notifications, comment-approval
  notifications, like notifications, moderation remove/restore notifications,
  no self-notifications, email preferences, private/read notification routes,
  unread counts, and constant notification query counts. Focused run:
  **30 passed, 36 deselected** (3 Django `EMAIL_BACKEND` deprecation warnings).
- [x] Fix Phase 6 root causes without weakening tests; run Ruff, formatting,
  Django `check`, and `makemigrations --check --dry-run`. All checks pass.
- [x] Run the full suite. Phase 6 passes only when all tests pass and the
  requested coverage threshold is met; then commit the verified phase. Result:
  **66 passed, 5 subtests, 3 warnings; 97.60% coverage**.
- [x] Implement Phase 7: session-scoped view counts that skip author views and
  simple bot user agents; 30-day popular posts using views/likes; related
  published posts by category/tags excluding the current post and hidden
  content; a table of contents when rendered Markdown has at least three
  headings; verify reading-time display on cards and detail pages. Applied
  `posts.0004_post_view_count`; no database reset or backup was performed.
- [x] Add Phase 7 tests for session de-duplication, author/bot exclusions,
  popular/related filtering and ordering, TOC generation threshold/anchors,
  reading time, and constant query behavior where applicable. Focused tests:
  **7 passed, 19 deselected**.
- [x] For Phase 7, run `makemigrations --check --dry-run`; summarize planned
  migration(s) before applying them. Then run Ruff, formatting, Django checks,
  and the full test suite; fix failures without removing or weakening tests.
  Applied `posts.0004_post_view_count`; final checks pass and the suite reports
  **72 passed, 5 subtests, 3 warnings, 97.66% coverage**.
- [x] Commit Phase 7 after its gate passes.
- [ ] Run end-to-end browser smoke tests at exact local routes: register/login;
  publish an article and view it logged out at `/`; edit profile and open `/u/<username>/`;
  like and bookmark a post; open `/bookmarks/`; reply to a comment; follow an
  author and open `/following/`; inspect and mark `/notifications/`; report
  content and inspect `/moderation/` as staff. Also verify the comment still
  awaits approval. Partial smoke passed registration/login, profile editing
  and display, and publish/logged-out home visibility; remaining checks were
  stopped at the user's request.
- [x] Confirm final `git status` and migration state. Worktree was clean and
  Accounts through `0003` and Posts through `0004` are applied. Do not include
  `.env`, `src/db.sqlite3`, the venv, or media in commits.
- [x] Deliver the final report with files/routes, actual test output, smoke
  steps, and any remaining decisions or incomplete items.

## Decisions and open questions

- Approved: implement the seven phases in order and wait for each phase's
  verification gate before proceeding.
- Approved: preserve the existing comment approval/moderation flow.
- Approved: preserve the existing 5-per-10-minute comment rate limiter.
- Approved: apply reversible migrations to the development database after
  summarizing the planned migration; no database reset or backup.
- No unanswered user decision is blocking implementation; the remaining smoke
  checks are incomplete at the user's request to stop the browser/server.

## Resume instructions

1. If requested, resume browser smoke tests for interactions, notifications,
   comment moderation, and staff moderation; then verify the comment remains
   unapproved.
2. Keep the local server stopped unless asked to run it again.

Continue following the user's autonomy and permission rules: work only in the
repository; do not install packages, read `.env`, reset/back up the database,
or perform destructive Git/network/admin actions without prior permission.
After each phase, run the full suite and report actual output; if a test fails,
fix its root cause and never skip, delete, or weaken it. Preserve confirmed
comment moderation and rate limits. Keep migration changes reversible and
summarize the plan before every `migrate`.
