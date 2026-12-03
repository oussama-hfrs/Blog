# Community platform implementation progress

## Status

- Current phase: **Phase 6 — Follows and notifications**.
- Exact stop point: the Follow/Notification models, email preference, services,
  notification hooks, routes, context processor, templates, and tests were added
  or edited. The Accounts migration for those new model fields/tables has not
  been generated. The required full-suite run then failed.
- Phase gates:
  - Phase 1 — **PASSED** (38 passed, 5 subtests; 98.57% coverage at its gate).
  - Phase 2 — **PASSED** (45 passed, 5 subtests; 97.45% coverage).
  - Phase 3 — **PASSED** (49 passed, 5 subtests; 97.60% coverage).
  - Phase 4 — **PASSED** (54 passed, 5 subtests; 97.60% coverage).
  - Phase 5 — **PASSED** (59 passed, 5 subtests; 97.78% coverage).
  - Phase 6 — **IN PROGRESS**.
  - Phase 7 — **NOT STARTED**.
- Last test result: `pytest -q` reported **5 failed, 61 errors** in 37.90s;
  coverage was 24.75%, below the configured 80% threshold. The common error
  was `OperationalError: no such column: accounts_profile.email_notifications`.
- Step 0 baseline: a baseline test-suite result was **not recorded** in the
  saved session history. Do not infer one from later phase results.
- No development server or long-running process was started in this work
  segment. The earlier requested server run was stopped and verified stopped.
- Existing development database was not reset or backed up. Do not commit
  `.env`, `src/db.sqlite3`, the virtual environment, or media files.

## Done

- Phase 1: implemented `/submit/`, public article/story filters and discovery,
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
- Before the pause, Django 6.1 rejected combining the project's legacy
  `MAILERS` setting with `EMAIL_BACKEND`. The settings were changed to use
  Django's `EMAIL_BACKEND` (console by default; SMTP in production, with the
  old `MAILER_BACKEND` environment variable retained as a fallback). This
  adjustment still needs validation.

## Unfinished step (where to resume)

- Phase 6 is incomplete. `accounts.models.Profile` now has
  `email_notifications`; `Follow` and `Notification` models and their
  constraints/indexes are in the source, but there is no Accounts migration
  for them yet. The migration graph therefore builds a test database without
  the `email_notifications` column while the user-creation signal reads the
  new Profile model.
- The last suite's 61 setup errors and 5 failures all show the missing
  `accounts_profile.email_notifications` column as their common underlying
  database error. This strongly points to the missing Phase 6 migration; rerun
  after generating it rather than changing/weakening tests.
- Phase 6 changes are spread across `src/accounts/models.py`,
  `src/accounts/forms.py`, `src/accounts/views.py`, new
  `src/accounts/services.py` and `src/accounts/context_processors.py`,
  `src/accounts/admin.py`, `src/posts/signals.py`, `src/posts/apps.py`,
  `src/posts/views.py`, `src/comments/services.py`, `src/comments/admin.py`,
  `src/comments/views.py`, `src/config/settings/base.py`,
  `src/config/settings/dev.py`, `src/config/settings/prod.py`,
  `src/config/urls.py`, templates under `src/templates/accounts/`,
  `src/templates/base.html`, and the account/post/comment tests.
- No Phase 6 full-suite gate has passed. The full suite must be rerun and any
  remaining genuine failures fixed after the schema is migrated.

## Remaining work (from the stop point to the very end)

- [x] Stop-point test run completed; exact result is recorded above.
- [x] Record the incomplete state and next actions in this file.
- [ ] Resume Phase 6 by running `makemigrations --check --dry-run`, then
  generate and inspect an Accounts migration for `Profile.email_notifications`,
  `Follow`, and `Notification` (including the self-follow and unique-follow
  constraints and notification index).
- [ ] Before each `migrate`, report the planned migration summary; then apply
  the reversible migration to the existing development database. Do not reset
  or back up `src/db.sqlite3`.
- [ ] Validate that Django 6.1 accepts the standard email settings in dev and
  production; remove any leftover blank-line/style issue in
  `src/config/settings/dev.py` if present.
- [ ] Run focused Phase 6 tests for follow/unfollow, self-follow rejection,
  following-feed visibility, post-publish notifications, comment-approval
  notifications, like notifications, moderation remove/restore notifications,
  no self-notifications, email preferences, private/read notification routes,
  unread counts, and constant notification query counts.
- [ ] Fix Phase 6 root causes without weakening tests; run Ruff, formatting,
  Django `check`, and `makemigrations --check --dry-run`.
- [ ] Run the full suite. Phase 6 passes only when all tests pass and the
  requested coverage threshold is met; then commit the verified phase.
- [ ] Implement Phase 7: session-scoped view counts that skip author views and
  simple bot user agents; 30-day popular posts using views/likes; related
  published posts by category/tags excluding the current post and hidden
  content; a table of contents when rendered Markdown has at least three
  headings; verify reading-time display on cards and detail pages.
- [ ] Add Phase 7 tests for session de-duplication, author/bot exclusions,
  popular/related filtering and ordering, TOC generation threshold/anchors,
  reading time, and constant query behavior where applicable.
- [ ] For Phase 7, run `makemigrations --check --dry-run`; summarize planned
  migration(s) before applying them. Then run Ruff, formatting, Django checks,
  and the full test suite; fix failures without removing or weakening tests.
- [ ] Commit Phase 7 after its gate passes.
- [ ] Run end-to-end browser smoke tests at exact local routes: register/login;
  publish a story and view it logged out at `/`; edit profile and open `/u/<username>/`;
  like and bookmark a post; open `/bookmarks/`; reply to a comment; follow an
  author and open `/following/`; inspect and mark `/notifications/`; report
  content and inspect `/moderation/` as staff. Also verify the comment still
  awaits approval.
- [ ] Confirm final `git status` and migration state. Do not include `.env`,
  `src/db.sqlite3`, the venv, or media in commits.
- [ ] Deliver the final report with files/routes, actual test output, smoke
  steps, and any remaining decisions or incomplete items.

## Decisions and open questions

- Approved: implement the seven phases in order and wait for each phase's
  verification gate before proceeding.
- Approved: preserve the existing comment approval/moderation flow.
- Approved: preserve the existing 5-per-10-minute comment rate limiter.
- Approved: apply reversible migrations to the development database after
  summarizing the planned migration; no database reset or backup.
- No unanswered user decision is currently blocking Phase 6.

## Resume instructions

1. Inspect `git status`, the current Accounts model/migrations, and the last
   test output; verify no server/process was left running.
2. Generate and review the missing Accounts migration, then report its
   planned changes before migrating.
3. Rerun focused Phase 6 tests, fix the actual failures, and then run the
   full suite and checks before declaring the Phase 6 gate passed.

Continue following the user's autonomy and permission rules: work only in the
repository; do not install packages, read `.env`, reset/back up the database,
or perform destructive Git/network/admin actions without prior permission.
After each phase, run the full suite and report actual output; if a test fails,
fix its root cause and never skip, delete, or weaken it. Preserve confirmed
comment moderation and rate limits. Keep migration changes reversible and
summarize the plan before every `migrate`.
