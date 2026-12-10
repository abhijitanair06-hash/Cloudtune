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

Remote sign-out takes effect server-side immediately. A browser with a revoked
cookie receives HTTP 401 on its next authenticated API request; the frontend
then stops playback and returns to the sign-in screen. A currently cached
signed media URL may remain valid until its own expiry, but the client player
is also stopped when it observes the revoked session.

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
- The 30-day session has a fixed expiry. Sliding renewal and password-change
  revocation policy can be added separately once account recovery exists.
