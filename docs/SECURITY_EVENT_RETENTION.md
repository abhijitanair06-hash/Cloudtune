# Security event retention

CloudTune's `security_events` table records account security activity. The
maintenance script `backend/scripts/prune_security_events.py` provides
controlled retention without changing login sessions, user accounts, library
records or music objects.

## Defaults and limits

- Default retention: 365 days.
- Minimum allowed retention: 30 days.
- Maximum allowed retention: 3,650 days.
- The retention cutoff is calculated in UTC.

These are product defaults, not legal advice. Operators must choose a retention
period appropriate to their jurisdiction, security requirements and privacy
policy before scheduling cleanup.

## Dry run

From `backend/` with the normal CloudTune environment loaded:

```bash
python scripts/prune_security_events.py --days 365
```

The script counts matching rows and prints the number that would be removed.
No rows are changed.

## Apply a deletion

Only run after reviewing the dry-run count and taking a database backup:

```bash
python scripts/prune_security_events.py --days 365 --apply --confirm DELETE_OLD_SECURITY_EVENTS
```

The exact confirmation phrase is required along with `--apply`. Invalid
windows are rejected before a database connection is opened. The script
deletes only rows from `security_events` older than the configured cutoff.

Do not schedule this automatically until the retention period has been
approved and the dry-run result is monitored. Keep backup retention and audit
event retention as separate policies.
