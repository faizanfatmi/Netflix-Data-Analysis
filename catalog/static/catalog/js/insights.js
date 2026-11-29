(() => {
    const el = document.getElementById("insights-eda-data");
    if (!el || typeof Chart === "undefined") return;

    const data = JSON.parse(el.textContent);
    Chart.defaults.color = "#cbd5e1";
    Chart.defaults.borderColor = "rgba(148, 163, 184, 0.14)";
    Chart.defaults.font.family = '"Inter", system-ui, sans-serif';

    function renderBar(canvasId, labels, values, color, horizontal = true) {
        const ctx = document.getElementById(canvasId);
        if (!ctx) return;
        new Chart(ctx, {
            type: "bar",
            data: {
                labels,
                datasets: [{ data: values, backgroundColor: color, borderRadius: 4 }],
            },
            options: {
                indexAxis: horizontal ? "y" : "x",
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: horizontal
                    ? { x: { beginAtZero: true }, y: { ticks: { autoSkip: false } } }
                    : { y: { beginAtZero: true } },
            },
        });
    }

    renderBar(
        "directorsChart",
        data.top_directors.map((d) => d.name),
        data.top_directors.map((d) => d.count),
        "#e50914",
        true
    );

    renderBar(
        "actorsChart",
        data.top_actors.map((a) => a.name),
        data.top_actors.map((a) => a.count),
        "#14b8a6",
        true
    );

    renderBar(
        "lagChart",
        data.release_lag.labels,
        data.release_lag.counts,
        "#6366f1",
        false
    );

    const kws = (data.top_keywords || []).slice(0, 12);
    renderBar(
        "keywordsChart",
        kws.map((k) => k.term),
        kws.map((k) => k.count),
        "#f59e0b",
        true
    );
})();
