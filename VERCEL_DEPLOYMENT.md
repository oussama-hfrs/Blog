# Fieldnotes deployment on Vercel

This guide assumes the production domain is `https://fieldnotes.vercel.app`
and that no custom domain is connected yet. The repository uses Python 3.14,
Neon PostgreSQL, Resend SMTP, Vercel Blob, and Vercel Cron Jobs.

## 1. Prerequisites

- A Vercel account and a GitHub repository containing the Fieldnotes project.
- A Neon project with a production PostgreSQL branch and pooled connection URL.
- A Resend account with a verified sending domain.
- A public Vercel Blob store connected to the Vercel project.
- PostgreSQL client tools for `pg_dump`/`pg_restore` if you use manual backups.
- Vercel CLI installed and logged in.
- A fresh Neon snapshot before the first migration or schema change.

Do not deploy from the local `review` branch. Deploy only after the intended
changes are merged into the repository's production branch, normally `main`.

## 2. Import the repository in Vercel

1. In the Vercel dashboard, create a new project from the GitHub repository.
2. Set the root directory to the repository root.
3. Select the Django framework preset.
4. Keep the Build Command empty. Vercel's official Django integration runs
   `collectstatic` automatically when `STATIC_ROOT` is configured.
5. Set the Production Branch to `main`.
6. Confirm `.python-version` contains `3.14`.
7. Confirm `vercel.json` contains the Django WSGI entrypoint
   `src/config/wsgi.py`, a 300-second function duration, and the two Cron
   entries.

The repository already includes `src/config/wsgi.py` and
`src/config/settings/prod.py`. Vercel detects the Django entrypoint through
`manage.py`.

## 3. Create and connect Neon PostgreSQL

1. Create a Neon project and production branch.
2. Use the pooled connection URL, not the direct connection URL.
3. Set `DATABASE_URL` in Vercel Production to the pooled Neon URL.
4. Keep `sslmode=require` in the URL.
5. Confirm the database is not SQLite.

The application sets `CONN_MAX_AGE=0` and connection health checks for
serverless execution. Do not enable persistent database connections for
Vercel Functions.

Before the first migration, create a Neon snapshot or use the backup/restore
procedure in `BACKUP_AND_RESTORE.md`.

## 4. Configure Resend SMTP

1. Verify the sending domain in Resend.
2. Create a Resend API key.
3. Set `EMAIL_HOST=smtp.resend.com`.
4. Set `EMAIL_PORT=587`.
5. Set `EMAIL_HOST_USER=resend`.
6. Set `EMAIL_HOST_PASSWORD` to the Resend API key.
7. Set `EMAIL_USE_TLS=True` and `EMAIL_USE_SSL=False`.
8. Set `DEFAULT_FROM_EMAIL` and `SERVER_EMAIL` to an address on the verified
   domain.

Do not use the example sender address in production.

## 5. Create and connect Vercel Blob

1. Create a public Blob store in the Vercel dashboard.
2. Connect it to the project for Production.
3. Set `BLOB_STORE_ID` to the store ID.
4. Prefer Vercel OIDC credentials for runtime access. If the project connection
   does not provide OIDC, add `BLOB_READ_WRITE_TOKEN` as a sensitive
   environment variable.

The application uses public Blob URLs for avatars, covers, and generated
article images. The filesystem is not durable on Vercel.

The current upload limit is 2 MB. The default Vercel request body limit is
4.5 MB. If uploads grow beyond that limit, use direct browser uploads to Vercel
Blob instead of sending files through Django.

## 6. Add production environment variables

Use `.env.production.example` as the variable checklist. Add the values in the
Vercel dashboard under Project Settings > Environment Variables for the
Production environment.

Use Secret visibility for:

- `SECRET_KEY`
- `DATABASE_URL`
- `EMAIL_HOST_PASSWORD`
- `BLOB_READ_WRITE_TOKEN`
- `CRON_SECRET`
- `UNSPLASH_ACCESS_KEY`
- `SENTRY_DSN`

Use Config visibility for non-sensitive values. Keep `DEBUG=False`.

The required variables are:

```text
DJANGO_SETTINGS_MODULE
SECRET_KEY
DEBUG
SITE_URL
ALLOWED_HOSTS
CSRF_TRUSTED_ORIGINS
DATABASE_URL
SECURE_SSL_REDIRECT
SECURE_HSTS_SECONDS
SECURE_HSTS_INCLUDE_SUBDOMAINS
SECURE_HSTS_PRELOAD
EMAIL_BACKEND
EMAIL_HOST
EMAIL_PORT
EMAIL_HOST_USER
EMAIL_HOST_PASSWORD
EMAIL_USE_TLS
EMAIL_USE_SSL
EMAIL_TIMEOUT
DEFAULT_FROM_EMAIL
SERVER_EMAIL
BLOB_STORE_ID
BLOB_READ_WRITE_TOKEN
REQUIRE_VERIFIED_EMAIL_TO_PUBLISH
REPORT_AUTO_HIDE_THRESHOLD
COMMENT_TRUSTED_THRESHOLD
AXES_ENABLED
AXES_FAILURE_LIMIT
AXES_COOLOFF_MINUTES
AXES_USE_ATTEMPT_EXPIRATION
AXES_IPWARE_META_PRECEDENCE_ORDER
AXES_IPWARE_PROXY_COUNT
SENTRY_DSN
SENTRY_TRACES_SAMPLE_RATE
SENTRY_ENVIRONMENT
CRON_SECRET
DAILY_ARTICLE_LANGUAGES
DAILY_ARTICLE_IMAGE_MODE
DAILY_ARTICLE_IMAGE_MAX_BYTES
DAILY_ARTICLE_IMAGE_ALLOWED_HOSTS
DAILY_ARTICLE_IMAGE_REQUIRED
UNSPLASH_ACCESS_KEY
```

`SECURE_PROXY_SSL_HEADER` is configured in code for Vercel's
`HTTP_X_FORWARDED_PROTO` header. Do not add a different proxy-header value
unless the serving architecture changes.

## 7. Run production migrations

The Vercel build does not run Django migrations. Run them from a trusted local
machine using the Production environment variables.

1. Link the project:

```powershell
vercel link
```

2. Confirm the linked project and production environment.
3. Create a Neon snapshot before migration.
4. Run the migration command:

```powershell
vercel env run -e production -- python .\src\manage.py migrate
```

5. Run the production deploy check:

```powershell
vercel env run -e production -- python .\src\manage.py check --deploy
```

Do not print the production environment variables. `vercel env run` passes
them to the command without writing a local `.env` file.

If the database is new, create a staff/superuser only after the migration:

```powershell
vercel env run -e production -- python .\src\manage.py createsuperuser
```

## 8. Deploy

1. Push the intended changes to `main`, or merge the reviewed branch into
   `main`.
2. Let Vercel build the Production deployment.
3. Confirm the build log shows `collectstatic` running automatically.
4. Confirm the deployment uses Python 3.14.
5. Confirm the deployment has no environment-variable errors.
6. Promote the deployment to Production only after smoke testing.

Do not deploy the local `review` branch directly.

## 9. Configure a custom domain, if needed

No custom domain was supplied for this deployment. The current host allowlist
and trusted-origin settings use `fieldnotes.vercel.app`.

If you later add a custom domain:

1. Add the domain in Vercel.
2. Update `ALLOWED_HOSTS` to include the custom domain.
3. Update `CSRF_TRUSTED_ORIGINS` to include `https://` plus the custom domain.
4. Update `SITE_URL` to the custom domain.
5. Redeploy the project.

## 10. Verify Vercel Cron Jobs

`vercel.json` defines:

- Daily article: `0 5 * * *` at 05:00 UTC.
- Weekly digest: `0 9 * * 0` at 09:00 UTC on Sunday.

Vercel Cron Jobs are legacy and available on Hobby. Hobby schedules run once
per day and may start anywhere within the scheduled UTC hour. The function
duration limit is 300 seconds on Hobby.

The Cron endpoints require `Authorization: Bearer <CRON_SECRET>`. Vercel
sends this header automatically. Do not expose `CRON_SECRET` in logs or URLs.

Vercel Cron Jobs do not retry failures and can miss or duplicate invocations.
The daily article command has duplicate-topic/date guards. The weekly digest
currently has no per-run idempotency; keep recipient volume small or move it
to a queue/background worker before scaling.

For a large weekly digest, a Vercel Function can exceed 300 seconds. Use
batching, a queue, or a worker host if the send duration approaches the limit.

## 11. Post-deployment verification

Run the repository checks:

```powershell
python -m pytest
python .\src\manage.py check
python .\src\manage.py check --deploy
python .\src\manage.py makemigrations --check --dry-run
ruff check .\src
ruff format --check .\src
```

Then verify in the browser:

- Home, article, category, profile, login, signup, write-article, search,
  admin, privacy, and terms routes.
- `/en/`, `/fr/`, `/ar/`, and Arabic RTL layout.
- Static CSS/JS and Vercel CDN delivery.
- Avatar, cover, and generated image uploads to Vercel Blob.
- Resend email delivery and unsubscribe links.
- The daily article and weekly digest Cron endpoints.
- A database backup and restore on a separate Neon branch.
- A media backup and restore to a separate Blob target.

## 12. Vercel fit and alternatives

Vercel fits this project for a server-rendered Django application, static
files, and scheduled HTTP tasks. It does not fit long-running or continuously
running workers, large synchronous uploads, or unlimited background execution.

Use another host such as a managed VPS or container platform if you need:

- A continuously running worker or queue consumer.
- Longer than 300 seconds for a scheduled task.
- A larger request body without direct browser uploads.
- A local writable filesystem for media.
- A single always-on process with no serverless cold starts.

For the current Fieldnotes workload, Vercel with Neon, Resend, and Vercel Blob
is suitable after the production variables, migrations, backups, and smoke
tests are complete.
