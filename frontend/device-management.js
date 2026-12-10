/* CloudTune registered-browser inventory. */
(() => {
    "use strict";

    const panel = document.getElementById("device-inventory-panel");
    const list = document.getElementById("device-inventory-list");
    const message = document.getElementById("device-inventory-message");
    const refreshButton = document.getElementById("device-inventory-refresh");
    if (!panel || !list || !message || !refreshButton) return;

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

    function apiUrl() {
        return player()?.getApiUrl?.() || "";
    }

    async function request(path, options = {}) {
        const response = await fetch(apiUrl() + path, {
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
            window.dispatchEvent(new Event("cloudtune:auth-expired"));
            throw new Error("Your CloudTune session has expired.");
        }
        if (!response.ok) {
            const detail = data && data.detail;
            const error = new Error(
                typeof detail === "string"
                    ? detail
                    : (detail && detail.message) || "Device request failed (" + response.status + ")"
            );
            error.status = response.status;
            throw error;
        }
        return data;
    }

    function formatLastSeen(value) {
        if (!value) return "not seen yet";
        const date = new Date(value);
        if (Number.isNaN(date.getTime())) return "time unavailable";
        return new Intl.DateTimeFormat(undefined, {
            dateStyle: "medium",
            timeStyle: "short",
        }).format(date);
    }

    function button(label, className, handler) {
        const element = document.createElement("button");
        element.type = "button";
        element.className = className;
        element.textContent = label;
        element.addEventListener("click", handler);
        return element;
    }

    function renderDevice(device, currentDeviceId) {
        const isCurrent = Boolean(currentDeviceId && device.device_id === currentDeviceId);
        const row = document.createElement("article");
        row.className = "device-inventory-item";

        const copy = document.createElement("div");
        copy.className = "device-inventory-copy";
        const heading = document.createElement("div");
        heading.className = "device-inventory-title";

        const name = document.createElement("strong");
        name.textContent = device.device_name || "CloudTune device";
        heading.appendChild(name);

        const status = document.createElement("span");
        status.className = isCurrent ? "device-current-label" : "device-platform-label";
        status.textContent = isCurrent ? "THIS BROWSER" : (device.platform || "web").toUpperCase();
        heading.appendChild(status);

        const lastSeen = document.createElement("p");
        lastSeen.textContent = device.last_seen_at
            ? "LAST SEEN · " + formatLastSeen(device.last_seen_at)
            : "NOT REGISTERED ON THIS BROWSER YET";
        copy.append(heading, lastSeen);

        const actions = document.createElement("div");
        actions.className = "device-inventory-actions";
        const renameButton = button("RENAME", "secondary-feature-button", async () => {
            const nextName = window.prompt("Name this browser", device.device_name || "");
            if (nextName === null) return;
            try {
                await request("/api/devices/" + encodeURIComponent(device.device_id), {
                    method: "PATCH",
                    body: JSON.stringify({ device_name: nextName }),
                });
                setMessage("Device name saved.");
                await refreshDevices();
            } catch (error) {
                setMessage(error.message || "Could not rename this device.", true);
            }
        });
        renameButton.disabled = Boolean(device.not_registered);
        actions.appendChild(renameButton);

        const forgetLabel = isCurrent
            ? (device.not_registered ? "REGISTER THIS BROWSER" : "RESET SYNC ID")
            : "FORGET FROM SYNC";
        actions.appendChild(button(forgetLabel, "device-forget-button", async () => {
            const promptText = isCurrent
                ? "Replace this browser's playback-sync identity? You will remain signed in."
                : "Forget this browser from playback sync? This does not log it out or invalidate its CloudTune login.";
            if (!window.confirm(promptText)) return;
            try {
                if (isCurrent) {
                    await window.CloudTuneDeviceSync?.replaceCurrentIdentity?.();
                } else {
                    await request("/api/devices/" + encodeURIComponent(device.device_id), {
                        method: "DELETE",
                    });
                }
                setMessage(isCurrent
                    ? "This browser has a fresh playback-sync identity."
                    : "Browser removed from playback sync.");
                await refreshDevices();
            } catch (error) {
                setMessage(error.message || "Could not update this device.", true);
            }
        }));

        row.append(copy, actions);
        return row;
    }

    async function refreshDevices() {
        if (loading) return;
        if (!isAuthenticated()) {
            list.replaceChildren();
            setMessage("Sign in to view browsers connected to playback sync.");
            return;
        }

        loading = true;
        refreshButton.disabled = true;
        panel.setAttribute("aria-busy", "true");
        try {
            const devices = await request("/api/devices");
            const currentId = window.CloudTuneDeviceSync?.getDeviceId?.() || "";
            const rows = Array.isArray(devices) ? devices.slice() : [];
            const current = rows.some(device => device.device_id === currentId);

            list.replaceChildren();
            rows.forEach(device => list.appendChild(renderDevice(device, currentId)));

            if (currentId && !current) {
                const sync = window.CloudTuneDeviceSync;
                list.appendChild(renderDevice({
                    device_id: currentId,
                    device_name: sync?.getDeviceName?.() || "This browser",
                    platform: "web",
                    last_seen_at: null,
                    not_registered: true,
                }, currentId));
            }

            if (!rows.length) {
                setMessage("No active browsers are registered yet. Register this browser to enable playback handoff.");
            } else {
                setMessage(rows.length + (rows.length === 1 ? " registered browser." : " registered browsers.")
                    + " This list controls playback sync only, not account sign-in sessions.");
            }
        } catch (error) {
            setMessage(error.message || "Could not load your devices.", true);
        } finally {
            loading = false;
            refreshButton.disabled = false;
            panel.removeAttribute("aria-busy");
        }
    }

    refreshButton.addEventListener("click", refreshDevices);
    window.addEventListener("cloudtune:login-success", refreshDevices);
    window.addEventListener("cloudtune:auth-expired", () => {
        list.replaceChildren();
        setMessage("Sign in again to manage playback-sync devices.");
    });
    window.addEventListener("cloudtune:device-sync-registration", refreshDevices);

    void refreshDevices();
})();
