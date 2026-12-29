# Fieldnotes backup and restore

This guide covers the production PostgreSQL database and Vercel Blob media.
It does not replace provider-level backups. Test restoration on a separate
database and Blob store before relying on it.

## PostgreSQL database

The production database is Neon PostgreSQL. Use Neon's Backup & Restore page
for point-in-time restore and snapshots. A restore creates a backup branch,
but the restore target and application connection must be checked before
changing production traffic.

### Neon-managed recovery

1. In the Neon Console, open Backup & Restore.
2. For point-in-time recovery, choose the restore timestamp within the
   project's history window and preview the data.
3. For a snapshot, create a manual snapshot before risky schema or data work,
   or configure a paid backup schedule.
4. Restore into a separate branch first.
5. Run migrations and application smoke tests against the restored branch.
6. Only after verification, update `DATABASE_URL` for the production
   deployment or promote the restored branch according to the Neon procedure.

Keep at least one manual snapshot before migrations or bulk data changes.

### Manual `pg_dump` backup

Install PostgreSQL client tools on the machine that runs the backup. Set
`DATABASE_URL` in the shell from the Vercel dashboard; do not paste it into
source files or logs.

```powershell
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$env:DATABASE_URL = "postgresql://USER:PASSWORD@HOST/DATABASE?sslmode=require"
pg_dump --format=custom --no-owner --no-privileges `
  --file="fieldnotes-$timestamp.dump" "$env:DATABASE_URL"
```

Store the dump in encrypted storage with restricted access. Test the dump
before assuming it is usable.

### Manual restore

Restore only into a new or disposable database. Do not restore over the
production database without a verified recovery plan.

```powershell
$env:DATABASE_URL = "postgresql://USER:PASSWORD@RESTORE_HOST/RESTORE_DATABASE?sslmode=require"
pg_restore --clean --if-exists --no-owner --no-privileges `
  --dbname="$env:DATABASE_URL" "fieldnotes-YYYYMMDD-HHMMSS.dump"
```

After restore:

1. Run `python .\src\manage.py check --deploy`.
2. Run `python .\src\manage.py migrate`.
3. Run the application tests.
4. Verify users, posts, comments, reports, and media URLs.
5. Keep the old production database available until the restore is accepted.

## Vercel Blob media

Vercel Blob is durable object storage, not a backup. Export a second copy
before destructive changes or account/store deletion.

### Export media

Link the project and authenticate with Vercel CLI credentials:

```powershell
vercel link
vercel blob list --prefix avatars/ --limit 1000
vercel blob list --prefix covers/ --limit 1000
```

For every blob pathname or URL shown by `list`, download it to a local
backup directory:

```powershell
vercel blob get "avatars/example.png" --access public --output "backup\avatars\example.png"
```

For a private store, use `--access private`. Keep the backup encrypted and
outside the Vercel filesystem.

### Restore media

After verifying the target store:

```powershell
vercel blob put "backup\avatars\example.png" `
  --pathname "avatars/example.png" `
  --access public
```

Use `--access private` for a private store. Check the target pathname and
store before uploading. Avoid `--force` unless an overwrite is intentional.

### Backup cadence

- Database: create a Neon snapshot before migrations and schedule provider
  backups according to the recovery point objective.
- Media: export a full Blob copy at least weekly, or before bulk deletion,
  migration, or account/store changes.
- Verify: restore one database dump and one media object to a separate target
  at least quarterly.
