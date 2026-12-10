/* CloudTune yearly listening recap from the user's recorded play sessions. */
(() => {
    "use strict";

    const section = document.getElementById("yearly-recap-section");
    const yearSelect = document.getElementById("yearly-recap-year");
    const refreshButton = document.getElementById("yearly-recap-refresh");
    const message = document.getElementById("yearly-recap-message");
    const metrics = document.getElementById("yearly-recap-metrics");
    const monthly = document.getElementById("yearly-recap-monthly");
    const topTracks = document.getElementById("yearly-recap-top-tracks");
    const topArtists = document.getElementById("yearly-recap-top-artists");
    if (!section || !yearSelect || !refreshButton || !message || !metrics || !monthly || !topTracks || !topArtists) return;

    let loading = false;

    function player() {
        return window.CloudTunePlayer || null;
    }

    function setMessage(value, error = false) {
        message.textContent = value;
        message.classList.toggle("is-error", error);
    }

    function el(tag, className, value) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (value !== undefined && value !== null) node.textContent = String(value);
        return node;
    }

    function fillYearOptions() {
        const current = new Date().getFullYear();
        yearSelect.replaceChildren();
        for (let year = current; year >= current - 5; year -= 1) {
            const option = document.createElement("option");
            option.value = String(year);
            option.textContent = String(year);
            yearSelect.appendChild(option);
        }
    }

    async function request(year) {
        const response = await fetch((player()?.getApiUrl?.() || "")
            + "/api/statistics/yearly?year=" + encodeURIComponent(year), {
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
            throw new Error((data && data.detail) || "Yearly recap request failed (" + response.status + ")");
        }
        return data;
    }

    function formatDuration(seconds) {
        const minutes = Math.max(0, Math.round(Number(seconds || 0) / 60));
        if (minutes >= 60) return Math.floor(minutes / 60) + "h " + (minutes % 60) + "m";
        return minutes + "m";
    }

    function metric(label, value, note) {
        const card = el("article", "yearly-recap-metric");
        card.append(
            el("span", "yearly-recap-label", label),
            el("strong", "yearly-recap-value", value),
            el("small", "yearly-recap-note", note)
        );
        return card;
    }

    function renderMonthly(items) {
        monthly.replaceChildren();
        if (!items.length || items.every(item => !Number(item.listening_seconds || 0))) {
            monthly.appendChild(el("p", "empty-state", "No tracked listening time for this year yet."));
            return;
        }
        const maxSeconds = Math.max(1, ...items.map(item => Number(item.listening_seconds || 0)));
        const chart = el("div", "yearly-recap-bars");
        chart.setAttribute("role", "img");
        chart.setAttribute("aria-label", "Monthly recorded listening time");
        items.forEach(item => {
            const column = el("div", "yearly-recap-month");
            const wrap = el("div", "yearly-recap-month-wrap");
            const fill = el("div", "yearly-recap-month-fill");
            const percent = Number(item.listening_seconds || 0) / maxSeconds * 100;
            fill.style.height = Math.max(2, percent) + "%";
            fill.title = formatDuration(item.listening_seconds) + " · " + item.plays + " plays";
            wrap.appendChild(fill);
            column.append(wrap, el("small", "", item.label));
            chart.appendChild(column);
        });
        monthly.appendChild(chart);
    }

    function renderRanked(container, items, field, emptyText) {
        container.replaceChildren();
        if (!items || !items.length) {
            container.appendChild(el("p", "empty-state", emptyText));
            return;
        }
        const list = el("ol", "yearly-recap-list");
        items.slice(0, 5).forEach((item, index) => {
            const row = el("li", "yearly-recap-row");
            const rank = el("span", "yearly-recap-rank", String(index + 1).padStart(2, "0"));
            const copy = el("div", "yearly-recap-copy");
            const label = item[field] || item.title || "Unknown";
            copy.append(
                el("strong", "", label),
                el("small", "", (item.plays || 0) + " plays · " + formatDuration(item.listened_seconds))
            );
            row.append(rank, copy);
            list.appendChild(row);
        });
        container.appendChild(list);
    }

    function render(data) {
        const summary = data.summary || {};
        const busy = data.busiest_month;
        metrics.replaceChildren(
            metric("LISTENING TIME", Number(summary.listening_hours || 0).toFixed(2) + " HRS", "Recorded in " + data.year),
            metric("PLAY SESSIONS", summary.total_plays || 0, "Recorded starts"),
            metric("TRACKS HEARD", summary.unique_tracks || 0, "Unique tracks"),
            metric("TOP MONTH", busy ? busy.label : "—", busy ? formatDuration(busy.listening_seconds) + " listened" : "No recorded plays")
        );
        renderMonthly(data.monthly || []);
        renderRanked(topTracks, data.top_tracks, "title", "No tracked tracks for this year.");
        renderRanked(topArtists, data.top_artists, "artist", "No tracked artists for this year.");
        setMessage(data.message || "Yearly recap updated.");
    }

    async function load() {
        if (loading) return;
        if (!window.CloudTuneAuth?.isAuthenticated?.()) {
            setMessage("Sign in to view your yearly recap.");
            return;
        }
        loading = true;
        refreshButton.disabled = true;
        section.setAttribute("aria-busy", "true");
        try {
            const data = await request(Number(yearSelect.value));
            render(data);
        } catch (error) {
            setMessage(error.message || "Could not load your yearly recap.", true);
        } finally {
            loading = false;
            refreshButton.disabled = false;
            section.removeAttribute("aria-busy");
        }
    }

    fillYearOptions();
    yearSelect.addEventListener("change", load);
    refreshButton.addEventListener("click", load);
    window.addEventListener("cloudtune:login-success", load);
    window.addEventListener("cloudtune:auth-expired", () => {
        metrics.replaceChildren();
        monthly.replaceChildren();
        topTracks.replaceChildren();
        topArtists.replaceChildren();
        setMessage("Sign in again to view your yearly recap.");
    });
    void load();
})();
