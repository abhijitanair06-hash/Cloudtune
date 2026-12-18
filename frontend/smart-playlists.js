/* CloudTune dynamic smart playlists. Saved rules are re-evaluated on every open. */
(() => {
    "use strict";

    const section = document.getElementById("smart-playlists-section");
    const nameInput = document.getElementById("smart-playlist-name");
    const genreInput = document.getElementById("smart-playlist-genre");
    const artistInput = document.getElementById("smart-playlist-artist");
    const yearFromInput = document.getElementById("smart-playlist-year-from");
    const yearToInput = document.getElementById("smart-playlist-year-to");
    const minPlaysInput = document.getElementById("smart-playlist-min-plays");
    const recentDaysInput = document.getElementById("smart-playlist-recent-days");
    const unplayedInput = document.getElementById("smart-playlist-unplayed");
    const sortInput = document.getElementById("smart-playlist-sort");
    const limitInput = document.getElementById("smart-playlist-limit");
    const createButton = document.getElementById("smart-playlist-create");
    const refreshButton = document.getElementById("smart-playlist-refresh");
    const message = document.getElementById("smart-playlist-message");
    const savedList = document.getElementById("smart-playlist-list");
    const detail = document.getElementById("smart-playlist-detail");
    if (!section || !nameInput || !createButton || !refreshButton || !message || !savedList || !detail) return;

    let loading = false;
    let currentPlaylistId = null;

    function player() {
        return window.CloudTunePlayer || null;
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
            throw new Error(typeof detail === "string" ? detail : "Smart playlist request failed (" + response.status + ")");
        }
        return data;
    }

    function el(tag, className, value) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (value !== undefined && value !== null) node.textContent = String(value);
        return node;
    }

    function selectedRules() {
        const rules = {
            sort_by: sortInput.value || "recently_added",
            limit: Number(limitInput.value || 100),
            only_unplayed: Boolean(unplayedInput.checked),
        };
        if (genreInput.value.trim()) rules.genre = genreInput.value.trim();
        if (artistInput.value.trim()) rules.artist_contains = artistInput.value.trim();
        if (yearFromInput.value) rules.year_from = Number(yearFromInput.value);
        if (yearToInput.value) rules.year_to = Number(yearToInput.value);
        if (!rules.only_unplayed && minPlaysInput.value) rules.min_plays = Number(minPlaysInput.value);
        if (!rules.only_unplayed && recentDaysInput.value) rules.played_within_days = Number(recentDaysInput.value);
        return rules;
    }

    function updateUnplayedControls() {
        const disabled = Boolean(unplayedInput.checked);
        minPlaysInput.disabled = disabled;
        recentDaysInput.disabled = disabled;
    }

    function ruleSummary(rules = {}) {
        const parts = [];
        if (rules.genre) parts.push("GENRE " + rules.genre);
        if (rules.artist_contains) parts.push("ARTIST " + rules.artist_contains);
        if (rules.year_from || rules.year_to) parts.push("YEAR " + (rules.year_from || "ANY") + "–" + (rules.year_to || "ANY"));
        if (rules.only_unplayed) parts.push("UNPLAYED");
        else if (rules.min_plays) parts.push(rules.min_plays + "+ PLAYS");
        if (rules.played_within_days) parts.push("PLAYED IN " + rules.played_within_days + "D");
        parts.push("SORT " + String(rules.sort_by || "recently_added").replaceAll("_", " ").toUpperCase());
        return parts.join(" · ") || "ALL TRACKS";
    }

    function makeButton(label, className, onClick) {
        const button = el("button", className, label);
        button.type = "button";
        button.addEventListener("click", onClick);
        return button;
    }

    async function openSmartPlaylist(item) {
        currentPlaylistId = item.id;
        detail.hidden = false;
        detail.replaceChildren(el("p", "empty-state", "Refreshing this smart crate from your current library…"));
        try {
            const data = await request("/api/library/smart-playlists/" + encodeURIComponent(item.id) + "/tracks");
            renderSmartTracks(data);
        } catch (error) {
            detail.replaceChildren(el("p", "feature-message is-error", error.message || "Could not open smart playlist."));
        }
    }

    function renderSmartTracks(data) {
        detail.replaceChildren();
        const heading = el("div", "section-heading smart-playlist-detail-heading");
        const titleWrap = el("div", "");
        titleWrap.append(el("p", "eyebrow", "SMART CRATE / LIVE RULES"), el("h3", "", data.name || "SMART PLAYLIST"));
        heading.append(titleWrap, makeButton("CLOSE ×", "plain-action", () => {
            currentPlaylistId = null;
            detail.hidden = true;
            detail.replaceChildren();
        }));
        detail.append(heading);
        detail.append(el("p", "smart-playlist-rule-summary", ruleSummary(data.rules)));
        detail.append(el("p", "feature-message", data.count + (data.count === 1 ? " track currently matches." : " tracks currently match.")));

        const list = el("ol", "smart-playlist-track-list");
        (data.tracks || []).forEach((track, index) => {
            const row = el("li", "smart-playlist-track-row");
            const number = el("span", "smart-playlist-track-number", String(index + 1).padStart(2, "0"));
            const copy = el("div", "smart-playlist-track-copy");
            copy.append(
                el("strong", "", track.title || "Unknown track"),
                el("small", "", (track.artist || "Unknown artist") + " · " + track.play_count + " PLAYS")
            );
            const play = makeButton("PLAY ↗", "secondary-feature-button", () => {
                const found = player()?.getSongs?.().some(song => String(song.id) === String(track.id));
                if (found) void player()?.playSong?.(track.id);
                else setMessage("This track is no longer available in your current library.");
            });
            row.append(number, copy, play);
            list.appendChild(row);
        });
        if (!(data.tracks || []).length) {
            list.appendChild(el("li", "empty-state", "No tracks currently match these rules. Add music or adjust the filters."));
        }
        detail.append(list);
    }

    function renderSaved(items) {
        savedList.replaceChildren();
        if (!items.length) {
            savedList.appendChild(el("p", "empty-state", "No smart crates saved yet. Create one from the rules above."));
            return;
        }
        items.forEach(item => {
            const card = el("article", "smart-playlist-card");
            const copy = el("div", "smart-playlist-card-copy");
            copy.append(el("strong", "", item.name), el("small", "", ruleSummary(item.rules)));
            const actions = el("div", "smart-playlist-card-actions");
            actions.append(
                makeButton("OPEN ↗", "secondary-feature-button", () => void openSmartPlaylist(item)),
                makeButton("DELETE", "smart-playlist-delete", async () => {
                    if (!window.confirm("Delete the smart crate “" + item.name + "”? Your music will not be deleted.")) return;
                    try {
                        await request("/api/library/smart-playlists/" + encodeURIComponent(item.id), { method: "DELETE" });
                        if (String(currentPlaylistId) === String(item.id)) {
                            detail.hidden = true;
                            detail.replaceChildren();
                            currentPlaylistId = null;
                        }
                        setMessage("Smart crate deleted. Your songs are untouched.");
                        await loadSaved();
                    } catch (error) {
                        setMessage(error.message || "Could not delete smart crate.", true);
                    }
                })
            );
            card.append(copy, actions);
            savedList.appendChild(card);
        });
    }

    async function loadSaved() {
        if (loading) return;
        if (!window.CloudTuneAuth?.isAuthenticated?.()) {
            savedList.replaceChildren();
            setMessage("Sign in to create and manage smart playlists.");
            return;
        }
        loading = true;
        refreshButton.disabled = true;
        section.setAttribute("aria-busy", "true");
        try {
            const data = await request("/api/library/smart-playlists");
            renderSaved(Array.isArray(data) ? data : []);
            setMessage((data || []).length + ((data || []).length === 1 ? " smart crate saved." : " smart crates saved."));
        } catch (error) {
            setMessage(error.message || "Could not load smart playlists.", true);
        } finally {
            loading = false;
            refreshButton.disabled = false;
            section.removeAttribute("aria-busy");
        }
    }

    async function createSmartPlaylist() {
        const name = nameInput.value.trim();
        if (!name) {
            setMessage("Give your smart crate a name first.", true);
            nameInput.focus();
            return;
        }
        createButton.disabled = true;
        try {
            const item = await request("/api/library/smart-playlists", {
                method: "POST",
                body: JSON.stringify({ name, rules: selectedRules() }),
            });
            nameInput.value = "";
            setMessage("Smart crate saved. Its tracks will refresh each time you open it.");
            await loadSaved();
            await openSmartPlaylist(item);
        } catch (error) {
            setMessage(error.message || "Could not save smart crate.", true);
        } finally {
            createButton.disabled = false;
        }
    }

    unplayedInput.addEventListener("change", updateUnplayedControls);
    createButton.addEventListener("click", createSmartPlaylist);
    refreshButton.addEventListener("click", loadSaved);
    window.addEventListener("cloudtune:login-success", loadSaved);
    window.addEventListener("cloudtune:auth-expired", () => {
        savedList.replaceChildren();
        detail.replaceChildren();
        detail.hidden = true;
        currentPlaylistId = null;
        setMessage("Sign in again to manage smart playlists.");
    });

    updateUnplayedControls();
    void loadSaved();
})();
