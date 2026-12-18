# CloudTune authentication sessions

CloudTune issues an HttpOnly, SameSite=Strict access cookie backed by a database
session. Each login creates an independent session record with a random session
ID, browser label, optional local browser ID, user-agent string, creation time,
last activity and hard expiry.

## Session lifecycle

- A successful login creates a 30-day server-side session and a signed token
  containing that session's opaque ID. The token itself is never returned to
  frontend JavaScript.
- Every authenticated API request validates that the token's session belongs
  to the user, has not been revoked and has not expired.
- Last activity is updated at most once every five minutes per session to
  reduce database writes.
- Logging out revokes the current session before clearing its cookie.
- The Library's **Where you're signed in** panel lists active sessions and
  allows an individual remote sign-out or sign-out of every other session.
- Device labels are included in the login request and are kept in sync when a
  browser is renamed in the playback-sync device inventory.

## API

All listed operations except login/registration require an active session.

- `GET /api/auth/sessions` — list active sessions, with the current browser marked.
- `DELETE /api/auth/sessions/{session_id}` — revoke one of this account's sessions.
- `POST /api/auth/sessions/revoke-others` — revoke every other active session.
- `POST /api/auth/logout` — revoke the current session and clear its cookie.
- `PATCH /api/auth/password` — verify the current password, set a new password, rotate the current session and revoke all other active sessions.

Remote sign-out takes effect server-side immediately. A browser with a revoked
cookie receives HTTP 401 on its next authenticated API request; the frontend
then stops playback and returns to the sign-in screen. A currently cached
signed media URL may remain valid until its own expiry, but the client player
is also stopped when it observes the revoked session.

## Change password

The Library's **Change Password** form calls `PATCH /api/auth/password` and
requires the current password plus a new password of at least 12 characters.

On success CloudTune:

1. Verifies the current password against the stored password hash.
2. Updates the account's password hash.
3. Revokes the current session ID and creates a replacement session for this
   same browser, preserving its device label and browser identity.
4. Revokes every other active login session for the account.
5. Replaces the current browser's HttpOnly cookie with a token containing the
   new session ID and a fresh 30-day expiry.

The old token is invalid immediately because its server-side session is
revoked. The current browser remains signed in, while other browsers receive
HTTP 401 at their next authenticated API request. Password-change requests are
rate-limited to five per hour and require an authenticated, active session.

This is an authenticated password change, not email-based account recovery.
A user who cannot sign in still needs a separate verified recovery process.

## Security activity

The Library's **Security Activity** panel shows recent account-owned security
events such as successful logins, logouts, remote sign-outs, password changes,
playback-sync device changes and cross-device handoffs. The authenticated
`GET /api/auth/security-events?limit=50` endpoint returns at most 100 events
for the current user. Event metadata is deliberately limited; it does not
contain credentials, access tokens, IP addresses or raw request headers.
See `docs/SECURITY_ACTIVITY.md`.

## Migration and compatibility

Apply Alembic revision `0006_auth_sessions` after `0005_user_devices`:

```powershell
cd backend
python -m app.db.init_db
```

Existing stateless login cookies do not have a server-side session ID and are
intentionally rejected by the new authentication dependency. After deploying
this migration and code, users must sign in again once to create the new
revocable session. No existing music, account or library rows are changed.

## Security and privacy notes

- Session IDs are random UUIDs and are stored server-side; only a signed token
  carrying the session ID is placed in the HttpOnly cookie.
- Session list responses do not expose the raw user-agent string or token.
- Sessions are scoped to the authenticated account; a user cannot revoke a
  different account's session by guessing its ID.
- Playback-sync device registration remains separate. Forgetting a browser
  from playback sync does not sign it out; the login-session panel controls
  authentication revocation.
- The 30-day session has a fixed expiry. A successful password change creates a
  replacement 30-day session for the current browser and revokes all other sessions.
