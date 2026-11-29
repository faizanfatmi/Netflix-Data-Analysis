(() => {
    const initialEl = document.getElementById("initial-eda-data");
    if (!initialEl || typeof Chart === "undefined") return;

    let currentData = JSON.parse(initialEl.textContent);
    let timelineMode = "added";
    let mixMode = "format";
    let durationMode = "movies";
    let activeType = "";

    Chart.defaults.color = "#cbd5e1";
    Chart.defaults.borderColor = "rgba(148, 163, 184, 0.14)";
    Chart.defaults.font.family = '"Inter", system-ui, sans-serif';

    const COLORS = {
        red: "#e50914",
        redSoft: "rgba(229, 9, 20, 0.22)",
        teal: "#14b8a6",
        tealSoft: "rgba(20, 184, 166, 0.22)",
        amber: "#f59e0b",
        indigo: "#6366f1",
        slate: "#64748b",
    };

    const charts = {};

    function upsertChart(key, canvasId, config) {
        const ctx = document.getElementById(canvasId);
        if (!ctx) return;
        if (charts[key]) {
            charts[key].destroy();
        }
        charts[key] = new Chart(ctx, config);
    }

    function renderTimelineChart() {
        const src = timelineMode === "added" ? currentData.year_added_trend : currentData.release_year_trend;
        upsertChart("timeline", "timelineChart", {
            type: timelineMode === "added" ? "line" : "bar",
            data: {
                labels: src.labels,
                datasets: [
                    {
                        label: "Movies",
                        data: src.movies,
                        borderColor: COLORS.red,
                        backgroundColor: timelineMode === "added" ? COLORS.redSoft : COLORS.red,
                        fill: timelineMode === "added",
                        tension: 0.3,
                        borderWidth: 2.2,
                    },
                    {
                        label: "TV Shows",
                        data: src.tv_shows,
                        borderColor: COLORS.teal,
                        backgroundColor: timelineMode === "added" ? COLORS.tealSoft : COLORS.teal,
                        fill: timelineMode === "added",
                        tension: 0.3,
                        borderWidth: 2.2,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                interaction: { mode: "index", intersect: false },
                scales: {
                    x: { stacked: timelineMode === "release" },
                    y: { stacked: timelineMode === "release", beginAtZero: true },
                },
                plugins: { legend: { position: "top" } },
            },
        });
    }

    function renderMixChart() {
        const isFormat = mixMode === "format";
        const labels = isFormat ? currentData.type_split.labels : currentData.audience_tiers.labels;
        const counts = isFormat ? currentData.type_split.counts : currentData.audience_tiers.totals;
        const bgColors = isFormat
            ? [COLORS.red, COLORS.teal]
            : [COLORS.red, COLORS.amber, COLORS.teal, COLORS.slate];

        upsertChart("mix", "mixChart", {
            type: "doughnut",
            data: {
                labels,
                datasets: [{ data: counts, backgroundColor: bgColors, borderColor: "#131722", borderWidth: 3 }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                cutout: "60%",
                plugins: { legend: { position: "bottom" } },
            },
        });
    }

    function renderHorizontalSplitChart(key, canvasId, src) {
        upsertChart(key, canvasId, {
            type: "bar",
            data: {
                labels: src.labels,
                datasets: [
                    { label: "Movies", data: src.movies, backgroundColor: COLORS.red, borderRadius: 3 },
                    { label: "TV Shows", data: src.tv_shows, backgroundColor: COLORS.teal, borderRadius: 3 },
                ],
            },
            options: {
                indexAxis: "y",
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    x: { stacked: true, beginAtZero: true },
                    y: { stacked: true, ticks: { autoSkip: false } },
                },
                plugins: { legend: { position: "top" } },
            },
        });
    }

    function renderRatingsChart() {
        const src = currentData.ratings_breakdown;
        upsertChart("ratings", "ratingsChart", {
            type: "bar",
            data: {
                labels: src.labels,
                datasets: [
                    { label: "Movies", data: src.movies, backgroundColor: COLORS.red },
                    { label: "TV Shows", data: src.tv_shows, backgroundColor: COLORS.teal },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: {
                    x: { stacked: true },
                    y: { stacked: true, beginAtZero: true },
                },
                plugins: { legend: { position: "top" } },
            },
        });
    }

    function renderDurationChart() {
        const isMovies = durationMode === "movies";
        const labels = isMovies ? currentData.movie_duration.buckets.labels : currentData.tv_seasons.labels;
        const counts = isMovies ? currentData.movie_duration.buckets.counts : currentData.tv_seasons.counts;
        upsertChart("duration", "durationChart", {
            type: "bar",
            data: {
                labels,
                datasets: [
                    {
                        label: isMovies ? "Movies" : "TV Shows",
                        data: counts,
                        backgroundColor: isMovies ? COLORS.amber : COLORS.indigo,
                        borderRadius: 6,
                    },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: { y: { beginAtZero: true } },
                plugins: { legend: { display: false } },
            },
        });
    }

    function renderMonthlyChart() {
        const src = currentData.monthly_seasonality;
        upsertChart("monthly", "monthlyChart", {
            type: "bar",
            data: {
                labels: src.labels,
                datasets: [
                    { label: "Movies", data: src.movies, backgroundColor: COLORS.red, borderRadius: 4 },
                    { label: "TV Shows", data: src.tv_shows, backgroundColor: COLORS.teal, borderRadius: 4 },
                ],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                scales: { y: { beginAtZero: true } },
                plugins: { legend: { position: "top" } },
            },
        });
    }

    function formatNum(val) {
        return Number(val || 0).toLocaleString();
    }

    function updateKPIsAndInsights() {
        const k = currentData.kpis;
        document.getElementById("kpi-total").textContent = formatNum(k.total_titles);
        document.getElementById("kpi-years").textContent =
            k.min_release_year ? `${k.min_release_year}–${k.max_release_year} span` : "No titles in range";
        document.getElementById("kpi-mix").textContent = `${k.movies_pct}% / ${k.tv_shows_pct}%`;
        document.getElementById("kpi-mix-counts").textContent =
            `${formatNum(k.movies_count)} Movies · ${formatNum(k.tv_shows_count)} TV`;
        document.getElementById("kpi-geo").textContent = `${formatNum(k.unique_countries)} / ${formatNum(k.unique_genres)}`;
        document.getElementById("kpi-peak-added").textContent = k.peak_added_year ?? "—";
        document.getElementById("kpi-peak-added-count").textContent = `${formatNum(k.peak_added_count)} titles added`;
        document.getElementById("kpi-runtime").textContent = `${k.median_movie_minutes} min`;
        document.getElementById("kpi-single-season").textContent = `${k.single_season_tv_pct}%`;

        const insightsEl = document.getElementById("insights-list");
        insightsEl.innerHTML = "";
        (currentData.insights || []).forEach((line) => {
            const div = document.createElement("div");
            div.className = "insight-item";
            div.textContent = line;
            insightsEl.appendChild(div);
        });
    }

    function renderAll() {
        updateKPIsAndInsights();
        renderTimelineChart();
        renderMixChart();
        renderHorizontalSplitChart("genres", "genresChart", currentData.top_genres);
        renderHorizontalSplitChart("countries", "countriesChart", currentData.top_countries);
        renderRatingsChart();
        renderDurationChart();
        renderMonthlyChart();
    }

    async function fetchSlice() {
        const status = document.getElementById("filter-status");
        const yFrom = document.getElementById("filter-year-from").value;
        const yTo = document.getElementById("filter-year-to").value;
        const params = new URLSearchParams();
        if (activeType) params.set("type", activeType);
        if (yFrom) params.set("year_from", yFrom);
        if (yTo) params.set("year_to", yTo);

        status.textContent = "Updating charts...";
        try {
            const resp = await fetch(`${window.NETFLIX_ANALYTICS_API}?${params.toString()}`);
            if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
            currentData = await resp.json();
            renderAll();
            status.textContent = `Showing ${formatNum(currentData.kpis.total_titles)} matching titles`;
        } catch (err) {
            status.textContent = "Could not load slice";
        }
    }

    document.querySelectorAll("[data-type]").forEach((btn) => {
        btn.addEventListener("click", () => {
            document.querySelectorAll("[data-type]").forEach((b) => b.classList.remove("active"));
            btn.classList.add("active");
            activeType = btn.dataset.type;
            if (activeType === "TV Show") durationMode = "tv";
            if (activeType === "Movie") durationMode = "movies";
            document.querySelectorAll("[data-duration]").forEach((b) => {
                b.classList.toggle("active", b.dataset.duration === durationMode);
            });
            fetchSlice();
        });
    });

    document.querySelectorAll("[data-timeline]").forEach((btn) => {
        btn.addEventListener("click", () => {
            document.querySelectorAll("[data-timeline]").forEach((b) => b.classList.remove("active"));
            btn.classList.add("active");
            timelineMode = btn.dataset.timeline;
            renderTimelineChart();
        });
    });

    document.querySelectorAll("[data-mix]").forEach((btn) => {
        btn.addEventListener("click", () => {
            document.querySelectorAll("[data-mix]").forEach((b) => b.classList.remove("active"));
            btn.classList.add("active");
            mixMode = btn.dataset.mix;
            renderMixChart();
        });
    });

    document.querySelectorAll("[data-duration]").forEach((btn) => {
        btn.addEventListener("click", () => {
            document.querySelectorAll("[data-duration]").forEach((b) => b.classList.remove("active"));
            btn.classList.add("active");
            durationMode = btn.dataset.duration;
            renderDurationChart();
        });
    });

    document.getElementById("apply-filters-btn").addEventListener("click", fetchSlice);
    document.getElementById("reset-filters-btn").addEventListener("click", () => {
        activeType = "";
        document.querySelectorAll("[data-type]").forEach((b) => {
            b.classList.toggle("active", b.dataset.type === "");
        });
        document.getElementById("filter-year-from").value = window.NETFLIX_MIN_YEAR;
        document.getElementById("filter-year-to").value = window.NETFLIX_MAX_YEAR;
        fetchSlice();
    });

    renderAll();
})();
