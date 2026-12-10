/* CloudTune login-session inventory and remote sign-out. */
(() => {
    "use strict";

    const panel = document.getElementById("auth-session-panel");
    const list = document.getElementById("auth-session-list");
    const message = document.getElementById("auth-session-message");
    const refreshButton = document.getElementById("auth-session-refresh");
    const revokeOthersButton = document.getElementById("auth-session-revoke-others");
    const passwordForm = document.getElementById("password-change-form");
    const currentPasswordInput = document.getElementById("password-current");
    const newPasswordInput = document.getElementById("password-new");
    const confirmPasswordInput = document.getElementById("password-confirm");
    const passwordSubmit = document.getElementById("password-change-submit");
    const passwordMessage = document.getElementById("password-change-message");
    const eventPanel = document.getElementById("security-event-panel");
    const eventList = document.getElementById("security-event-list");
    const eventMessage = document.getElementById("security-event-message");
    const eventRefreshButton = document.getElementById("security-event-refresh");
    if (!panel || !list || !message || !refreshButton || !revokeOthersButton
        || !passwordForm || !currentPasswordInput || !newPasswordInput
        || !confirmPasswordInput || !passwordSubmit || !passwordMessage
        || !eventPanel || !eventList || !eventMessage || !eventRefreshButton) return;

    let loading = false;

    function player() {
        return window.CloudTunePlayer || null;
    }

    function isAuthenticated() {
        return Boolean(window.CloudTuneAuth && window.CloudTuneAuth.isAuthenticated?.());
    }

    function setMessage(value, isError = false) {
        message.textContent = value;
        message.classList.toggle("is-error", isError);
    }

    async function request(path, options = {}) {
        const response = await fetch((player()?.getApiUrl?.() || "") + path, {
            ...options,
            credentials: "include",
            cache: "no-store",
            headers: {
                ...(options.body ? { "Content-Type": "application/json" } : {}),
                ...(player()?.getAuthHeaders?.() || {}),
                ...(options.headers || {}),
            },
        });
        let data = null;
        try { data = await response.json(); } catch (_) { data = null; }
        if (response.status === 401) {
            window.CloudTuneAuth?.expire?.();
            throw new Error("Your login session has expired.");
        }
        if (!response.ok) {
            const detail = data && data.detail;
            throw new Error(typeof detail === "string" ? detail : "Session request failed (" + response.status + ")");
        }
        return data;
    }

    function formatDate(value) {
        if (!value) return "time unavailable";
        const date = new Date(value);
        if (Number.isNaN(date.getTime())) return "time unavailable";
        return new Intl.DateTimeFormat(undefined, {
            dateStyle: "medium",
            timeStyle: "short",
        }).format(date);
    }

    function makeButton(label, className, handler) {
        const element = document.createElement("button");
        element.type = "button";
        element.className = className;
        element.textContent = label;
        element.addEventListener("click", handler);
        return element;
    }

    function renderSession(session) {
        const row = document.createElement("article");
        row.className = "auth-session-item";

        const copy = document.createElement("div");
        copy.className = "auth-session-copy";
        const heading = document.createElement("div");
        heading.className = "auth-session-title";

        const name = document.createElement("strong");
        name.textContent = session.device_name || "CloudTune browser";
        heading.appendChild(name);

        const badge = document.createElement("span");
        badge.className = session.is_current ? "auth-session-current" : "auth-session-remote";
        badge.textContent = session.is_current ? "THIS SESSION" : "OTHER SESSION";
        heading.appendChild(badge);

        const details = document.createElement("p");
        details.textContent = "LAST ACTIVE · " + formatDate(session.last_seen_at)
            + " · SIGNED IN · " + formatDate(session.created_at);
        copy.append(heading, details);

        const actions = document.createElement("div");
        actions.className = "auth-session-actions";
        if (session.is_current) {
            const currentNote = document.createElement("span");
            currentNote.textContent = "Use EXIT above to sign out here.";
            currentNote.className = "auth-session-current-note";
            actions.appendChild(currentNote);
        } else {
            actions.appendChild(makeButton("SIGN OUT", "auth-session-revoke", async () => {
                if (!window.confirm("Sign out " + (session.device_name || "this browser") + "? Its next API request will be rejected.")) return;
                try {
                    await request("/api/auth/sessions/" + encodeURIComponent(session.session_id), {
                        method: "DELETE",
                    });
                    setMessage("That login session has been revoked.");
                    await refreshSessions();
                } catch (error) {
                    setMessage(error.message || "Could not sign out that session.", true);
                }
            }));
        }
        row.append(copy, actions);
        return row;
    }

    async function refreshSessions() {
        if (loading) return;
        if (!isAuthenticated()) {
            list.replaceChildren();
            setMessage("Sign in to manage your active login sessions.");
            revokeOthersButton.disabled = true;
            return;
        }

        loading = true;
        refreshButton.disabled = true;
        panel.setAttribute("aria-busy", "true");
        try {
            const sessions = await request("/api/auth/sessions");
            const items = Array.isArray(sessions) ? sessions : [];
            list.replaceChildren();
            items.forEach(session => list.appendChild(renderSession(session)));
            const remoteCount = items.filter(session => !session.is_current).length;
            revokeOthersButton.disabled = remoteCount === 0;
            setMessage(items.length + (items.length === 1 ? " active login session." : " active login sessions.")
                + " Revoking a session blocks its next authenticated API request.");
            if (!items.length) setMessage("No active login sessions were found.");
        } catch (error) {
            setMessage(error.message || "Could not load login sessions.", true);
            revokeOthersButton.disabled = true;
        } finally {
            loading = false;
            refreshButton.disabled = false;
            panel.removeAttribute("aria-busy");
        }
    }

    revokeOthersButton.addEventListener("click", async () => {
        if (!window.confirm("Sign out every other CloudTune browser and keep this one signed in?")) return;
        revokeOthersButton.disabled = true;
        try {
            const result = await request("/api/auth/sessions/revoke-others", { method: "POST" });
            setMessage("Signed out " + Number(result.revoked_count || 0) + " other session(s).");
            await refreshSessions();
        } catch (error) {
            setMessage(error.message || "Could not revoke other sessions.", true);
        }
    });

    function renderSecurityEvent(event) {
        const row = document.createElement("article");
        row.className = "security-event-item";

        const copy = document.createElement("div");
        copy.className = "security-event-copy";
        const heading = document.createElement("div");
        heading.className = "security-event-title";

        const title = document.createElement("strong");
        title.textContent = String(event.event_type || "security_event").replaceAll("_", " ").toUpperCase();
        heading.appendChild(title);

        const severity = document.createElement("span");
        severity.className = "security-event-severity severity-" + String(event.severity || "info");
        severity.textContent = String(event.severity || "info").toUpperCase();
        heading.appendChild(severity);

        const description = document.createElement("p");
        description.textContent = event.description || "A security-related action occurred.";
        const meta = document.createElement("small");
        meta.textContent = formatDate(event.created_at)
            + (event.device_name ? " · " + event.device_name : "");
        copy.append(heading, description, meta);
        row.appendChild(copy);
        return row;
    }

    async function refreshSecurityEvents() {
        if (!window.CloudTuneAuth?.isAuthenticated?.()) {
            eventList.replaceChildren();
            eventMessage.textContent = "Sign in to view recent security activity.";
            return;
        }

        eventRefreshButton.disabled = true;
        eventMessage.classList.remove("is-error");
        eventPanel.setAttribute("aria-busy", "true");
        try {
            const events = await request("/api/auth/security-events?limit=50");
            const items = Array.isArray(events) ? events : [];
            eventList.replaceChildren();
            items.forEach(item => eventList.appendChild(renderSecurityEvent(item)));
            eventMessage.textContent = items.length
                ? "Showing " + items.length + " recent security event(s)."
                : "No security events have been recorded yet.";
        } catch (error) {
            eventMessage.textContent = error.message || "Could not load security activity.";
            eventMessage.classList.add("is-error");
        } finally {
            eventRefreshButton.disabled = false;
            eventPanel.removeAttribute("aria-busy");
        }
    }

    passwordForm.addEventListener("submit", async event => {
        event.preventDefault();
        const currentPassword = currentPasswordInput.value;
        const newPassword = newPasswordInput.value;
        const confirmPassword = confirmPasswordInput.value;

        passwordMessage.textContent = "";
        passwordMessage.classList.remove("is-error");

        if (newPassword.length < 12) {
            passwordMessage.textContent = "Use at least 12 characters for the new password.";
            passwordMessage.classList.add("is-error");
            newPasswordInput.focus();
            return;
        }
        if (newPassword !== confirmPassword) {
            passwordMessage.textContent = "The new passwords do not match.";
            passwordMessage.classList.add("is-error");
            confirmPasswordInput.focus();
            return;
        }

        if (!window.confirm("Change your CloudTune password and sign out every other browser?")) return;

        passwordSubmit.disabled = true;
        passwordSubmit.textContent = "UPDATING…";
        try {
            const result = await request("/api/auth/password", {
                method: "PATCH",
                body: JSON.stringify({
                    current_password: currentPassword,
                    new_password: newPassword,
                }),
            });
            passwordForm.reset();
            passwordMessage.textContent =
                "Password updated. " + Number(result.revoked_other_sessions_count || 0)
                + " other session(s) signed out. This browser stays signed in.";
            await refreshSessions();
        } catch (error) {
            passwordMessage.textContent = error.message || "Could not change the password.";
            passwordMessage.classList.add("is-error");
        } finally {
            passwordSubmit.disabled = false;
            passwordSubmit.textContent = "UPDATE PASSWORD ↗";
        }
    });

    refreshButton.addEventListener("click", refreshSessions);
    eventRefreshButton.addEventListener("click", refreshSecurityEvents);
    window.addEventListener("cloudtune:login-success", refreshSessions);
    window.addEventListener("cloudtune:login-success", refreshSecurityEvents);
    window.addEventListener("cloudtune:auth-expired", () => {
        list.replaceChildren();
        revokeOthersButton.disabled = true;
        setMessage("Sign in again to manage login sessions.");
        eventList.replaceChildren();
        eventMessage.textContent = "Sign in again to view security activity.";
    });
    window.addEventListener("cloudtune:device-sync-registration", refreshSessions);
    void refreshSessions();
    void refreshSecurityEvents();
})();
