# Orphaned Supabase Storage cleanup

CloudTune uploads audio and cover objects with canonical UUID filenames to the
configured private music bucket. This maintenance script only considers those
managed filename patterns and only when no row in the `songs` table references
the object as either `file_path` or `cover_path`.

## Safety defaults

- Dry-run is the default. It prints eligible paths and removes nothing.
- Objects must be at least 24 hours old; the default grace period is 48 hours.
- Unrecognized filenames and objects without verifiable creation timestamps
  are never deleted.
- Deletion requires both `--apply` and the exact confirmation token
  `DELETE_ORPHAN_STORAGE_OBJECTS`.
- Objects are removed in batches of at most 100.
- The script does not delete database rows, user data, playlists, or account
  records. It only removes unreferenced audio/artwork objects from the
  configured Supabase bucket.

## Run from the backend directory

First take a verified database backup, then run a dry-run:

```bash
python -m scripts.sweep_orphaned_storage --min-age-hours 48
```

Review every listed path and verify that the configured bucket is the
intended CloudTune private bucket. To apply the same query after review:

```bash
python -m scripts.sweep_orphaned_storage --min-age-hours 48 \
  --apply --confirm DELETE_ORPHAN_STORAGE_OBJECTS
```

Use an age threshold appropriate to the longest upload/metadata-commit path.
Do not schedule the destructive command until the process has been validated
against a staging bucket and the account's storage-retention policy.
