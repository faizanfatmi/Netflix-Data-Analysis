(() => {
    const modeBtns = document.querySelectorAll("[data-rec-mode]");
    const titleForm = document.getElementById("mode-title-form");
    const queryForm = document.getElementById("mode-query-form");

    modeBtns.forEach((btn) => {
        btn.addEventListener("click", () => {
            const mode = btn.dataset.recMode;
            modeBtns.forEach((b) => b.classList.toggle("active", b === btn));
            if (titleForm && queryForm) {
                titleForm.style.display = mode === "title" ? "flex" : "none";
                queryForm.style.display = mode === "query" ? "flex" : "none";
            }
        });
    });

    const input = document.getElementById("seed-title-input");
    const hiddenId = document.getElementById("seed-show-id");
    const list = document.getElementById("seed-autocomplete");
    if (!input || !hiddenId || !list || !window.NETFLIX_SUGGEST_API) return;

    let timer = null;

    function closeList() {
        list.classList.remove("open");
        list.innerHTML = "";
    }

    input.addEventListener("input", () => {
        hiddenId.value = "";
        clearTimeout(timer);
        const q = input.value.trim();
        if (q.length < 2) {
            closeList();
            return;
        }
        timer = setTimeout(async () => {
            try {
                const resp = await fetch(`${window.NETFLIX_SUGGEST_API}?q=${encodeURIComponent(q)}`);
                if (!resp.ok) return;
                const data = await resp.json();
                list.innerHTML = "";
                if (!data.results || !data.results.length) {
                    closeList();
                    return;
                }
                data.results.forEach((item) => {
                    const btn = document.createElement("button");
                    btn.type = "button";
                    btn.className = "autocomplete-item";

                    const left = document.createElement("span");
                    const strong = document.createElement("strong");
                    strong.textContent = item.title;
                    left.appendChild(strong);
                    left.appendChild(document.createTextNode(` (${item.release_year})`));

                    const badge = document.createElement("span");
                    badge.className = "badge";
                    badge.textContent = `${item.type} · ${item.rating}`;

                    btn.appendChild(left);
                    btn.appendChild(badge);
                    btn.addEventListener("click", () => {
                        hiddenId.value = item.show_id;
                        input.value = `${item.title} (${item.release_year})`;
                        closeList();
                        titleForm.submit();
                    });
                    list.appendChild(btn);
                });
                list.classList.add("open");
            } catch (err) {
                closeList();
            }
        }, 180);
    });

    document.addEventListener("click", (evt) => {
        if (!evt.target.closest(".autocomplete-wrap")) {
            closeList();
        }
    });
})();
