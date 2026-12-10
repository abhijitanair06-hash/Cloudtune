/* CloudTune personal listening statistics dashboard. */
(() => {
    "use strict";

    const section = document.getElementById("listening-stats-section");
    const message = document.getElementById("listening-stats-message");
    const refreshButton = document.getElementById("listening-stats-refresh");
    const metrics = document.getElementById("listening-stats-metrics");
    const trend = document.getElementById("listening-stats-trend");
    const artists = document.getElementById("listening-stats-artists");
    const tracks = document.getElementById("listening-stats-tracks");
    const genres = document.getElementById("listening-stats-genres");
    const recent = document.getElementById("listening-stats-recent");
    const period = document.getElementById("listening-stats-period");
    if (!section || !message || !refreshButton || !metrics || !trend || !artists || !tracks || !genres || !recent || !period) return;

    let loading = false;

    function player() {
        return window.CloudTunePlayer || null;
    }

    function setMessage(value, isError = false) {
        message.textContent = value;
        message.classList.toggle("is-error", isError);
    }

    async function request(days) {
        const response = await fetch((player()?.getApiUrl?.() || "") + "/api/statistics/overview?days=" + encodeURIComponent(days), {
            credentials: "include",
            cache: "no-store",
            headers: player()?.getAuthHeaders?.() || {},
        });
        let data = null;
        try { data = await response.json(); } catch (_) { data = null; }
        if (response.status === 401) {
            window.CloudTuneAuth?.expire?.();
            throw new Error("Your login session has expired.");
        }
        if (!response.ok) {
            throw new Error((data && data.detail) || "Statistics request failed (" + response.status + ")");
        }
        return data;
    }

    function element(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined && text !== null) node.textContent = String(text);
        return node;
    }

    function metric(label, value, note) {
        const card = element("article", "listening-stat-metric");
        card.append(
            element("span", "listening-stat-label", label),
            element("strong", "listening-stat-value", value),
            element("small", "listening-stat-note", note)
        );
        return card;
    }

    function formatDuration(seconds) {
        const totalMinutes = Math.max(0, Math.round(Number(seconds || 0) / 60));
        if (totalMinutes >= 60) {
            const hours = Math.floor(totalMinutes / 60);
            return hours + "h " + (totalMinutes % 60) + "m";
        }
        return totalMinutes + "m";
    }

    function formatDate(value, options = { month: "short", day: "numeric" }) {
        if (!value) return "—";
        const date = new Date(value);
        if (Number.isNaN(date.getTime())) return "—";
        return new Intl.DateTimeFormat(undefined, options).format(date);
    }

    function renderList(container, items, kind, emptyText) {
        container.replaceChildren();
        if (!items.length) {
            container.appendChild(element("p", "empty-state", emptyText));
            return;
        }
        const list = element("ol", "listening-stat-list " + kind);
        items.forEach((item, index) => {
            const row = element("li", "listening-stat-row");
            const position = element("span", "listening-stat-rank", String(index + 1).padStart(2, "0"));
            const copy = element("div", "listening-stat-item-copy");
            const title = kind === "top-artists"
                ? item.artist
                : kind === "top-genres" ? item.genre : item.title;
            const subtitle = kind === "top-artists" || kind === "top-genres"
                ? item.plays + (item.plays === 1 ? " play" : " plays") + " · " + formatDuration(item.listened_seconds)
                : (item.artist || "Unknown artist") + " · " + formatDuration(item.listened_seconds);
            copy.append(element("strong", "", title || "Unknown"));
            copy.append(element("small", "", subtitle));
            row.append(position, copy);
            list.appendChild(row);
        });
        container.appendChild(list);
    }

    function renderDailyChart(container, daily) {
        container.replaceChildren();
        const maxSeconds = Math.max(1, ...daily.map(item => Number(item.seconds || 0)));
        if (!daily.length || daily.every(item => !Number(item.seconds))) {
            container.appendChild(element("p", "empty-state", "Your listening trend will appear as play history is recorded."));
            return;
        }
        const chart = element("div", "listening-stat-bars");
        chart.setAttribute("role", "img");
        chart.setAttribute("aria-label", "Daily listening time for the selected period");
        daily.forEach(item => {
            const day = element("div", "listening-stat-day");
            const barWrap = element("div", "listening-stat-bar-wrap");
            const fill = element("div", "listening-stat-bar-fill");
            const percent = Math.max(0, Math.min(100, Number(item.seconds || 0) / maxSeconds * 100));
            fill.style.height = Math.max(2, percent) + "%";
            fill.title = formatDuration(item.seconds);
            barWrap.appendChild(fill);
            day.append(barWrap, element("small", "", formatDate(item.date, { day: "numeric" })));
            chart.appendChild(day);
        });
        container.appendChild(chart);
    }

    function render(data) {
        const summary = data.summary || {};
        metrics.replaceChildren(
            metric("LISTENING TIME", Number(summary.listening_hours || 0).toFixed(2) + " HRS", "Tracked playback"),
            metric("PLAY SESSIONS", summary.total_plays || 0, "Recorded plays"),
            metric("TRACKS HEARD", summary.unique_tracks || 0, "Unique tracks"),
            metric("ARTISTS", summary.unique_artists || 0, "Artists in history"),
            metric("COMPLETION RATE", Math.round(Number(summary.completion_rate || 0) * 100) + "%", (summary.completed_plays || 0) + " completed plays"),
            metric("SKIP RATE", Math.round(Number(summary.skip_rate || 0) * 100) + "%", (summary.skipped_plays || 0) + " skipped plays")
        );
        renderDailyChart(trend, data.daily || []);
        renderList(artists, data.top_artists || [], "top-artists", "No artist history yet.");
        renderList(tracks, data.top_tracks || [], "top-tracks", "No track history yet.");
        renderList(genres, data.top_genres || [], "top-genres", "No genre history yet.");

        recent.replaceChildren();
        const recentItems = data.recent_plays || [];
        if (!recentItems.length) {
            recent.appendChild(element("p", "empty-state", "Your recently played tracks will appear here."));
        } else {
            const list = element("ol", "listening-stat-list recent-plays");
            recentItems.forEach(item => {
                const row = element("li", "listening-stat-row");
                const copy = element("div", "listening-stat-item-copy");
                copy.append(
                    element("strong", "", item.title || "Unknown track"),
                    element("small", "", (item.artist || "Unknown artist") + " · " + formatDate(item.started_at, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }))
                );
                row.appendChild(copy);
                list.appendChild(row);
            });
            recent.appendChild(list);
        }
        setMessage(data.message || "Statistics updated.");
    }

    async function load() {
        if (loading) return;
        if (!window.CloudTuneAuth?.isAuthenticated?.()) {
            setMessage("Sign in to see your listening statistics.");
            return;
        }
        loading = true;
        refreshButton.disabled = true;
        section.setAttribute("aria-busy", "true");
        try {
            const data = await request(Number(period.value || 30));
            render(data);
        } catch (error) {
            setMessage(error.message || "Could not load listening statistics.", true);
        } finally {
            loading = false;
            refreshButton.disabled = false;
            section.removeAttribute("aria-busy");
        }
    }

    refreshButton.addEventListener("click", load);
    period.addEventListener("change", load);
    window.addEventListener("cloudtune:login-success", load);
    window.addEventListener("cloudtune:auth-expired", () => {
        metrics.replaceChildren();
        trend.replaceChildren();
        artists.replaceChildren();
        tracks.replaceChildren();
        genres.replaceChildren();
        recent.replaceChildren();
        setMessage("Sign in again to view listening statistics.");
    });

    void load();
})();
