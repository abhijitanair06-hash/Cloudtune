# CloudTune security activity log

CloudTune records selected security-relevant account actions in the
`security_events` table and exposes the most recent events in the Library's
**Security Activity** panel.

## Recorded events

The current event allowlist includes successful login, logout, remote session
sign-out, sign-out-others, password change and email password reset,
playback-sync device registration, rename and forget, plus cross-device
playback handoff. Password-reset requests are not logged with email addresses
or raw tokens; a successful reset records only a fixed description and the
account ID.

Each record includes:
- The owning user account (nullable only so the log can survive account deletion).
- A fixed event type, severity and short description.
- Optional browser ID/name and a creation timestamp.
- Only allowlisted numeric counters or boolean flags, when relevant.

## Privacy protections

The audit writer rejects unknown event types and severities. Event details
accept only an approved set of small values (currently a revoked-session count
and a playback-state-cleared flag). The audit log does not store passwords,
JWTs, access tokens, raw request headers, IP addresses or arbitrary client
metadata. The UI renders descriptions as text and does not use HTML from the
event payload.

The listing endpoint, `GET /api/auth/security-events?limit=50`, is authenticated
and returns events for the current account only. Results are ordered newest
first and limited to at most 100 records per request.

Audit rows are written in the same database transaction as the corresponding
security action. A transaction that fails does not leave a misleading
success-event entry. This is an application-level audit trail, not a
cryptographically tamper-evident ledger; database administrators with write
access can still alter records.
