# Fieldnotes Vercel deployment progress

## Current step

- Exact step: complete; final verdict is GO WITH CONDITIONS.
- Current git branch: `review`.
- Last commit before this progress update: `241c854`.
- Last code commit: `854f89f` (`docs: add Vercel deployment guide`).

## Done

- Fix 1 - PostgreSQL/Neon serverless database configuration: `9d4946e`.
  - Main files: `requirements.txt`, `src/config/settings/prod.py`, `.gitignore`,
    `.env.production.example`.
- Fix 2 - Resend SMTP configuration: `4a9ea10`.
  - Main files: `src/config/settings/prod.py`, `.env.production.example`.
- Fix 3 - Vercel static/media configuration: `7deb41b`.
  - Main files: `.python-version`, `vercel.json`, `requirements.txt`,
    `src/config/settings/prod.py`, `src/posts/storage.py`,
    `src/posts/storage_tests.py`, `.env.production.example`.
- Fix 4 - Database-backed login protection: `8f61951`.
  - Main files: `requirements.txt`, `src/config/settings/base.py`,
    `src/accounts/tests.py`, `.env.production.example`.
- Fix 5 - Structured stdout logging and optional Sentry: `49751bb`.
  - Main files: `requirements.txt`, `src/config/settings/base.py`,
    `src/config/settings/prod.py`, `src/config/logging.py`,
    `src/config/logging_tests.py`, `.env.production.example`.
- Fix 6 - Backup/restore documentation: `58e4cc4`.
  - Main file: `BACKUP_AND_RESTORE.md`.
- Fix 7 - Secured Vercel Cron endpoints: `6872ffb`.
  - Main files: `vercel.json`, `src/config/cron_views.py`,
    `src/config/cron_tests.py`, `src/config/urls.py`,
    `src/config/settings/base.py`, `src/config/settings/prod.py`,
    `.env.production.example`.
- Fix 8 - Signed digest test flake: `5ee2af0`.
  - Main file: `src/accounts/tests.py`.
- Fix 9 - Ruff lint and formatting cleanup: `de19c5d`.
  - Main files: `src/accounts/forms.py`, `src/comments/forms.py`,
    `src/posts/migrations/0006_remove_post_type.py`,
    `src/posts/migrations/0007_add_default_categories.py`,
    `src/posts/migrations/0012_post_language.py`, `src/posts/tests.py`.
- Fix 10 - Hreflang/multilingual SEO: `7ce1ecb`.
  - Main files: `src/accounts/context_processors.py`,
    `src/accounts/context_processor_tests.py`,
    `src/config/settings/base.py`, `src/templates/base.html`.
- Fix 11 - Privacy and terms pages: `3dde0b3`.
  - Main files: `src/config/urls.py`, `src/config/legal_tests.py`,
    `src/templates/base.html`, `src/templates/pages/privacy.html`,
    `src/templates/pages/terms.html`.
- Vercel host/proxy settings: `d4ff736`.
  - Main files: `src/config/settings/prod.py`, `.env.production.example`.
- Full environment example and deployment guide: `854f89f`.
  - Main files: `.env.production.example`, `VERCEL_DEPLOYMENT.md`.

## Still to do

- [x] Finish fix 11: add privacy and terms routes, templates, footer links,
      tests, and a legal-review warning.
- [x] Add Vercel host settings: include `fieldnotes.vercel.app` in
      `ALLOWED_HOSTS`.
- [x] Add `CSRF_TRUSTED_ORIGINS` for `fieldnotes.vercel.app`.
- [x] Add `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")`.
- [ ] Confirm the Vercel static build behavior: Vercel auto-runs `collectstatic`;
      do not add an unnecessary explicit collectstatic build step.
- [ ] Add clear production migration instructions for Neon.
- [x] Complete `.env.production.example` with the full Vercel dashboard variable
      list and fake values only.
- [x] Create or update the exact Vercel deployment guide.
- [x] Run the final full test suite: 140 passed.
- [x] Run `python .\src\manage.py check --deploy`: 0 warnings.
- [x] Run repository-wide Ruff lint and format checks: passed.
- [x] Run `python .\src\manage.py makemigrations --check --dry-run`: no changes.
- [x] Produce the final GO / NO-GO verdict: GO WITH CONDITIONS.

## Decisions

- Approved: Python 3.14.
- Approved: Neon as the PostgreSQL provider.
- Approved: Resend via SMTP.
- Approved: Vercel Blob for external media storage.
- Approved: Vercel Cron Jobs.
- Approved: PostgreSQL everywhere; SQLite is not a production option.
- Approved: Hobby plan limits and 300-second function duration.
- Approved: current branch `review`.
- Rejected: an explicit `collectstatic` build step, because official Vercel
  Django documentation says Vercel runs `collectstatic` automatically.
- Rejected: WhiteNoise for Vercel static serving; Vercel CDN static handling is
  the selected approach.
- Final verdict: GO WITH CONDITIONS.
- Conditions: set real Vercel/Neon/Resend/Blob values, run production
  migrations, verify live email/media/Cron/static behavior, and complete legal
  review of privacy/terms. The weekly digest may exceed Hobby's 300-second
  limit as recipient volume grows.
- Questions still waiting for an answer: none. No custom domain was supplied;
  add it later by updating `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`.

## Problems

- No current failing tests or half-done code.
- The previous full test run passed 138 tests.
- The `EMAIL_BACKEND` deprecation warning remains and is a future Django
  2028 migration concern.
- Vercel Cron Jobs are legacy; the current implementation uses them because
  that was approved.
- Weekly digest duplicate delivery is not yet idempotent. Vercel Cron can
  duplicate or miss invocations.
- The current hreflang alternates use existing `/en/`, `/fr/`, and `/ar/`
  redirect routes; permanent language-specific URLs would be a later SEO
  architecture change.

## Resume instructions

- First action: edit the privacy and terms fix only, with no other changes.
- Second action: run the full tests, `manage.py check --deploy`, Ruff, and
  migration check after that fix.
- Third action: create one local commit for the privacy/terms fix, then
  continue with Vercel host settings.
- Rules: work on the current `review` branch; one local commit per fix; ask
  before each change; run tests and `manage.py check --deploy` after each fix;
  no push, merge, or deploy; never write real secrets; never touch database
  contents, media files, or the virtual environment; never commit `.env`,
  database files, virtual-environment files, or media files.
