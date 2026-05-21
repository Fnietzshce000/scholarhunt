(function () {
    "use strict";

    const PDF_STATUS_LABELS = {
        verified_pdf: "Dogrulanmis PDF",
        likely_pdf: "Muhtemel PDF",
        browser_required: "Tarayici gerekebilir",
        landing_page_only: "Makale sayfasi",
        no_pdf: "PDF yok",
    };

    const STRATEGY_LABELS = {
        direct_pdf: "Dogrudan PDF",
        repository_document: "Kurumsal depo",
        browser_cookie: "Tarayici oturumu",
        manual_browser: "Manuel tarayici",
        landing_page: "Makale sayfasi",
        unavailable: "Yok",
        auto: "Otomatik",
    };

    const DOWNLOAD_STATUS_LABELS = {
        downloaded: "Indirildi",
        already_present: "Zaten vardi",
        resolved: "PDF bulundu",
        blocked_by_bot_check: "Bot korumasi",
        browser_required: "Tarayici gerekli",
        login_required: "Giris gerekli",
        no_real_pdf: "Gercek PDF degil",
        timed_out: "Zaman asimi",
        cookie_missing: "Tarayici oturumu yok",
        no_candidate: "Aday yok",
        browser_failed: "Tarayici basarisiz",
        failed: "Basarisiz",
        cancelled: "Iptal edildi",
    };

    const WIDE_SEARCH_MODES = new Set(["wide", "books", "biomedical", "ai"]);
    const MODE_SOURCE_PRESETS = {
        books: ["DataCite", "DOAB", "Open Library", "Google Books", "Internet Archive"],
        biomedical: ["Europe PMC", "PubMed", "bioRxiv", "medRxiv", "PLOS", "OpenAlex"],
        ai: ["arXiv", "DBLP", "Semantic Scholar", "OpenAlex", "CORE", "OpenAIRE"],
    };

    let currentTab = "search";
    let searchResults = [];
    let selectedIndices = new Set();
    let activeSources = [];
    let allSources = [];
    let stableSources = [];
    let experimentalSources = [];
    let lastQuery = "";
    let currentResultId = null;
    let currentSearchMeta = null;
    let downloadPollingId = null;

    document.addEventListener("DOMContentLoaded", init);

    function init() {
        setupTabs();
        setupSearch();
        setupExport();
        setupDownloads();
        setupSettings();
        setupFavorites();
        setupLibrary();
        loadSources();
        loadHistory();
        loadStats();
        loadFavorites();
    }

    function setupTabs() {
        document.querySelectorAll(".nav-btn").forEach((btn) => {
            btn.addEventListener("click", () => switchTab(btn.dataset.tab));
        });
    }

    function switchTab(tab) {
        currentTab = tab;
        document.querySelectorAll(".nav-btn").forEach((btn) => btn.classList.remove("active"));
        document.querySelectorAll(".tab-content").forEach((panel) => panel.classList.remove("active"));
        const nav = document.querySelector(`[data-tab="${tab}"]`);
        const panel = document.getElementById(`tab-${tab}`);
        if (nav) nav.classList.add("active");
        if (panel) panel.classList.add("active");

        if (tab === "history") loadHistory();
        if (tab === "stats") loadStats();
        if (tab === "favorites") loadFavorites();
    }

    async function loadSources() {
        try {
            const response = await fetch("/api/sources");
            const data = await response.json();
            stableSources = data.sources || [];
            experimentalSources = data.experimental_sources || [];
            allSources = currentVisibleSources();
            applySearchModePreset(false);
        } catch (error) {
            console.error("Failed to load sources:", error);
            const statusText = document.getElementById("api-status-text");
            if (statusText) statusText.textContent = "Kaynaklar yuklenemedi";
        }
    }

    function renderSourceChips() {
        const container = document.getElementById("source-chips");
        if (!container) return;
        container.innerHTML = "";
        allSources = currentVisibleSources();

        allSources.forEach((source) => {
            const chip = document.createElement("button");
            chip.type = "button";
            chip.className = "source-chip active";
            chip.textContent = source;
            chip.addEventListener("click", () => {
                chip.classList.toggle("active");
                updateActiveSources();
            });
            container.appendChild(chip);
        });

        updateActiveSources();
    }

    function updateActiveSources() {
        activeSources = Array.from(document.querySelectorAll(".source-chip.active")).map((chip) => chip.textContent);
    }

    function currentVisibleSources() {
        const wideToggle = document.getElementById("wide-source-toggle");
        if (wideToggle && wideToggle.checked) {
            return Array.from(new Set([...stableSources, ...experimentalSources]));
        }
        return stableSources.slice();
    }

    function getSearchMode() {
        return document.getElementById("search-mode")?.value || "balanced";
    }

    function shouldUseExperimentalSources() {
        return Boolean(document.getElementById("wide-source-toggle")?.checked) || WIDE_SEARCH_MODES.has(getSearchMode());
    }

    function applySearchModePreset(showMessage) {
        const mode = getSearchMode();
        const wideToggle = document.getElementById("wide-source-toggle");
        if (wideToggle) {
            wideToggle.checked = WIDE_SEARCH_MODES.has(mode);
        }

        renderSourceChips();
        const preset = MODE_SOURCE_PRESETS[mode];
        if (preset && preset.length) {
            document.querySelectorAll(".source-chip").forEach((chip) => {
                chip.classList.toggle("active", preset.includes(chip.textContent));
            });
        }

        updateActiveSources();
        updateSourceLabels();
        if (showMessage) {
            showToast(`Arama modu: ${modeLabel(mode)}`, "info");
        }
    }

    function updateSourceLabels() {
        const count = allSources.length;
        const statusText = document.getElementById("api-status-text");
        const emptyHint = document.getElementById("empty-sources-hint");
        const mode = getSearchMode();

        if (statusText) {
            statusText.textContent = count > 0 ? `${modeLabel(mode)} | ${count} kaynak` : "Kaynak bulunamadi";
        }

        if (emptyHint) {
            if (!count) {
                emptyHint.textContent = "Kaynak listesi su an bos";
                return;
            }
            const preview = allSources.slice(0, 6).join(", ");
            emptyHint.textContent = `${count} kaynak hazir: ${preview}${count > 6 ? " ve daha fazlasi" : ""}`;
        }
    }

    function setupSearch() {
        const form = document.getElementById("search-form");
        const selectAllBtn = document.getElementById("select-all-btn");
        const downloadBtn = document.getElementById("download-selected-btn");
        const wideToggle = document.getElementById("wide-source-toggle");
        const modeSelect = document.getElementById("search-mode");

        if (form) {
            form.addEventListener("submit", (event) => {
                event.preventDefault();
                performSearch();
            });
        }
        if (selectAllBtn) selectAllBtn.addEventListener("click", toggleSelectAll);
        if (downloadBtn) downloadBtn.addEventListener("click", downloadSelected);
        if (modeSelect) modeSelect.addEventListener("change", () => applySearchModePreset(true));
        if (wideToggle) {
            wideToggle.addEventListener("change", () => {
                renderSourceChips();
                updateSourceLabels();
            });
        }
    }

    async function performSearch() {
        const query = document.getElementById("search-query").value.trim();
        if (!query) return;

        lastQuery = query;
        const payload = {
            query,
            max_results: parseInt(document.getElementById("max-results").value, 10),
            year_from: parseOptionalInt(document.getElementById("year-from").value),
            year_to: parseOptionalInt(document.getElementById("year-to").value),
            sources: activeSources.length < allSources.length ? activeSources : null,
            language: normalizeLanguage(document.getElementById("language-filter").value),
            deep_search: Boolean(document.getElementById("deep-search-toggle").checked),
            include_experimental: shouldUseExperimentalSources(),
            search_mode: getSearchMode(),
        };

        const button = document.getElementById("search-btn");
        const buttonText = button.querySelector(".btn-text");
        const buttonLoader = button.querySelector(".btn-loader");
        button.disabled = true;
        buttonText.style.display = "none";
        buttonLoader.style.display = "block";

        try {
            const response = await fetch("/api/search", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
            });
            const data = await response.json();

            if (data.error) {
                showToast(data.error, "error");
                return;
            }

            currentResultId = data.result_id || null;
            currentSearchMeta = data;
            searchResults = data.papers || [];
            selectedIndices.clear();
            renderResults(data);
            showToast(`${data.total} kayit bulundu (${data.search_time}s)`, "success");
        } catch (error) {
            showToast(`Arama basarisiz: ${error.message}`, "error");
        } finally {
            button.disabled = false;
            buttonText.style.display = "inline";
            buttonLoader.style.display = "none";
        }
    }

    function renderResults(data) {
        const section = document.getElementById("results-section");
        const emptyState = document.getElementById("empty-state");
        const list = document.getElementById("results-list");
        const title = document.getElementById("results-title");
        const count = document.getElementById("results-count");

        if (!data.papers || data.papers.length === 0) {
            section.style.display = "none";
            emptyState.style.display = "block";
            emptyState.innerHTML = `
                <div class="empty-icon">
                    <svg width="64" height="64" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" opacity="0.3">
                        <circle cx="11" cy="11" r="8"></circle>
                        <path d="m21 21-4.3-4.3"></path>
                    </svg>
                </div>
                <p>Sonuc bulunamadi</p>
                <span class="empty-hint">Farkli filtreler deneyin</span>
            `;
            return;
        }

        emptyState.style.display = "none";
        section.style.display = "block";
        title.textContent = `"${data.query}"`;
        count.textContent = buildResultsSummary(data);
        list.innerHTML = data.papers.map((paper, index) => createPaperCard(paper, index)).join("");

        list.querySelectorAll(".paper-checkbox").forEach((checkbox) => {
            checkbox.addEventListener("change", (event) => {
                const index = parseInt(event.target.dataset.index, 10);
                const card = event.target.closest(".paper-card");
                if (event.target.checked) {
                    selectedIndices.add(index);
                    if (card) card.classList.add("selected");
                } else {
                    selectedIndices.delete(index);
                    if (card) card.classList.remove("selected");
                }
                updateDownloadBtn();
            });
        });

        updateDownloadBtn();
    }

    function createPaperCard(paper, index) {
        const titleHtml = paper.url
            ? `<a href="${escapeHtml(paper.url)}" target="_blank" rel="noopener">${escapeHtml(paper.title)}</a>`
            : escapeHtml(paper.title);

        const tags = [
            `<span class="tag tag-source">${escapeHtml(paper.source || "Kaynak")}</span>`,
            `<span class="tag tag-status-${escapeHtmlClass(paper.pdf_status)}">${escapeHtml(pdfStatusLabel(paper.pdf_status))}</span>`,
            `<span class="tag tag-strategy">${escapeHtml(strategyLabel(paper.download_strategy))}</span>`,
        ];

        if (paper.open_access) tags.push(`<span class="tag tag-oa">Acik erisim</span>`);
        if (paper.citation_count) tags.push(`<span class="tag tag-citations">${paper.citation_count} atif</span>`);
        if (paper.quality_score) tags.push(`<span class="tag tag-quality">Skor ${Number(paper.quality_score).toFixed(1)}</span>`);

        const reasonHtml = !paper.can_download && paper.download_reason
            ? `<div class="paper-reason">${escapeHtml(paper.download_reason)}</div>`
            : "";

        const abstractHtml = paper.abstract
            ? `<p class="paper-abstract">${escapeHtml(paper.abstract)}</p>`
            : "";

        const snowballButtons = paper.doi
            ? `
                <div class="snowball-actions" style="margin-top: 8px;">
                    <button class="tag tag-source snowball-btn" onclick="event.stopPropagation(); doSnowball('${escapeHtml(paper.doi)}', 'references')" style="cursor:pointer; border:none;">Referanslar</button>
                    <button class="tag tag-citations snowball-btn" onclick="event.stopPropagation(); doSnowball('${escapeHtml(paper.doi)}', 'citations')" style="cursor:pointer; border:none;">Atiflar</button>
                </div>
            `
            : "";

        return `
            <div class="paper-card" data-index="${index}">
                <div class="paper-top">
                    <input
                        type="checkbox"
                        class="paper-checkbox"
                        data-index="${index}"
                        ${paper.can_download ? "" : "disabled title='Indirilebilir aday yok'"}
                    >
                    <div class="paper-body">
                        <div class="paper-title">${titleHtml}</div>
                        <div class="paper-meta">
                            <span class="meta-item"><strong>${escapeHtml(paper.authors_str || "Bilinmiyor")}</strong></span>
                            <span class="meta-item">${paper.year || "Yil yok"}</span>
                            ${paper.journal ? `<span class="meta-item">${escapeHtml(paper.journal)}</span>` : ""}
                            ${paper.doi ? `<span class="meta-item">${escapeHtml(paper.doi)}</span>` : ""}
                            ${paper.source_category ? `<span class="meta-item">${escapeHtml(paper.source_category)}</span>` : ""}
                        </div>
                        ${abstractHtml}
                        <div class="paper-tags">${tags.join("")}</div>
                        ${reasonHtml}
                        ${snowballButtons}
                    </div>
                </div>
            </div>
        `;
    }

    function buildResultsSummary(data) {
        const parts = [`${data.total} kayit`, `${data.downloadable_count || 0} indirilebilir`, `${data.search_time}s`];
        const pdfSummary = data.pdf_status_summary || {};
        if (pdfSummary.browser_required) {
            parts.push(`${pdfSummary.browser_required} tarayici gerekebilir`);
        }
        if (pdfSummary.landing_page_only) {
            parts.push(`${pdfSummary.landing_page_only} makale sayfasi`);
        }
        return parts.join(" | ");
    }

    function toggleSelectAll() {
        const checkboxes = Array.from(document.querySelectorAll(".paper-checkbox:not(:disabled)"));
        if (!checkboxes.length) return;

        const shouldClear = selectedIndices.size === checkboxes.length;
        checkboxes.forEach((checkbox) => {
            const index = parseInt(checkbox.dataset.index, 10);
            const card = checkbox.closest(".paper-card");
            checkbox.checked = !shouldClear;
            if (shouldClear) {
                selectedIndices.delete(index);
                if (card) card.classList.remove("selected");
            } else {
                selectedIndices.add(index);
                if (card) card.classList.add("selected");
            }
        });
        updateDownloadBtn();
    }

    function updateDownloadBtn() {
        const button = document.getElementById("download-selected-btn");
        const text = document.getElementById("download-btn-text");
        if (!button || !text) return;

        const count = Array.from(selectedIndices).filter((index) => searchResults[index] && searchResults[index].can_download).length;
        button.disabled = count === 0;
        text.textContent = count > 0 ? `Indir (${count})` : "Indir";
    }

    window.doSnowball = async function (paperId, direction) {
        showToast(`${direction === "citations" ? "Atiflar" : "Referanslar"} araniyor...`, "info");
        try {
            const response = await fetch("/api/snowball", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ paper_id: paperId, direction }),
            });
            const data = await response.json();
            if (data.error) {
                showToast(data.error, "error");
                return;
            }
            currentResultId = data.result_id || null;
            currentSearchMeta = data;
            searchResults = data.papers || [];
            selectedIndices.clear();
            renderResults(data);
            showToast(`${data.total} kayit bulundu`, "success");
        } catch (error) {
            showToast(`Kar topu aramasi basarisiz: ${error.message}`, "error");
        }
    };

    function setupFavorites() {
        const button = document.getElementById("fav-search-btn");
        if (button) button.addEventListener("click", saveFavorite);
    }

    async function saveFavorite() {
        if (!lastQuery) return;

        const payload = {
            query: lastQuery,
            sources: activeSources,
            year_from: parseOptionalInt(document.getElementById("year-from").value),
            year_to: parseOptionalInt(document.getElementById("year-to").value),
            language: normalizeLanguage(document.getElementById("language-filter").value),
            note: document.getElementById("deep-search-toggle").checked ? "Derin arama" : "",
        };

        try {
            const response = await fetch("/api/favorites", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
            });
            const data = await response.json();
            if (data.error) {
                showToast(data.error, "error");
                return;
            }
            showToast("Arama favorilere eklendi", "success");
            loadFavorites();
        } catch (error) {
            showToast(`Favori eklenemedi: ${error.message}`, "error");
        }
    }

    async function loadFavorites() {
        try {
            const response = await fetch("/api/favorites");
            const data = await response.json();
            renderFavorites(data.favorites || []);
        } catch (error) {
            console.error(error);
        }
    }

    function renderFavorites(items) {
        const list = document.getElementById("favorites-list");
        const empty = document.getElementById("favorites-empty");
        if (!list || !empty) return;

        if (!items.length) {
            list.innerHTML = "";
            empty.style.display = "block";
            return;
        }

        empty.style.display = "none";
        list.innerHTML = items.map((item) => {
            const filters = [];
            if (item.year_from && item.year_to) filters.push(`${item.year_from}-${item.year_to}`);
            else if (item.year_from) filters.push(`${item.year_from}+`);
            if (item.language) filters.push(item.language === "tr" ? "TR" : "EN");
            return `
                <div class="history-item" data-id="${item.id}">
                    <div>
                        <div class="history-query">"${escapeHtml(item.query)}"</div>
                        <div class="history-meta">${formatDate(item.created_at)}${filters.length ? ` | ${filters.join(", ")}` : ""}</div>
                    </div>
                    <button class="history-delete" onclick="event.stopPropagation(); deleteFavorite(${item.id})" title="Sil">Sil</button>
                </div>
            `;
        }).join("");

        list.querySelectorAll(".history-item").forEach((element) => {
            element.addEventListener("click", () => {
                document.getElementById("search-query").value = element.querySelector(".history-query").textContent.replace(/"/g, "");
                switchTab("search");
            });
        });
    }

    window.deleteFavorite = async function (id) {
        try {
            await fetch(`/api/favorites/${id}`, { method: "DELETE" });
            loadFavorites();
            showToast("Favori kaldirildi", "info");
        } catch (error) {
            console.error(error);
        }
    };

    async function loadStats() {
        try {
            const response = await fetch("/api/stats");
            const data = await response.json();

            setText("stat-searches", data.total_searches || 0);
            setText("stat-papers", data.total_papers || 0);
            setText("stat-favorites", data.total_favorites || 0);

            renderBarChart("source-bars", data.source_totals || {});
            renderBarChart("pdf-status-bars", data.pdf_status_totals || {}, pdfStatusLabel);
            renderBarChart("download-strategy-bars", data.download_strategy_totals || {}, strategyLabel);
            renderSourceHealthTable(data.source_health || []);
            renderRecentSearches(data.recent_searches || []);
        } catch (error) {
            console.error("Failed to load stats:", error);
        }
    }

    function renderBarChart(containerId, values, labelFormatter = defaultLabel) {
        const container = document.getElementById(containerId);
        if (!container) return;

        const entries = Object.entries(values);
        if (!entries.length) {
            container.innerHTML = "<div class='history-meta'>Veri yok</div>";
            return;
        }

        entries.sort((left, right) => right[1] - left[1]);
        const maxValue = Math.max(...entries.map((entry) => entry[1]), 1);
        container.innerHTML = entries.map(([name, count], index) => {
            const width = Math.max((count / maxValue) * 100, 3);
            const color = index < 3 ? "var(--gradient-main)" : "var(--text-muted)";
            return `
                <div class="source-bar-row">
                    <div class="sbr-label">${escapeHtml(labelFormatter(name))}</div>
                    <div class="sbr-track">
                        <div class="sbr-fill" style="width:${width}%; background:${color};"></div>
                    </div>
                    <div class="sbr-count">${count}</div>
                </div>
            `;
        }).join("");
    }

    function renderSourceHealthTable(items) {
        const container = document.getElementById("source-health-table");
        if (!container) return;

        if (!items.length) {
            container.innerHTML = "<div class='history-meta'>Kaynak sagligi verisi yok</div>";
            return;
        }

        container.innerHTML = `
            <table>
                <thead>
                    <tr>
                        <th>Kaynak</th>
                        <th>Kategori</th>
                        <th>Skor</th>
                        <th>Ham Sonuc</th>
                        <th>Kalan</th>
                        <th>PDF Adayi</th>
                        <th>Hata</th>
                        <th>Sure</th>
                    </tr>
                </thead>
                <tbody>
                    ${items.map((item) => `
                        <tr>
                            <td><strong>${escapeHtml(item.source)}</strong></td>
                            <td>${escapeHtml(item.category || "-")}</td>
                            <td>${item.health_score || 0}</td>
                            <td>${item.result_count || 0}</td>
                            <td>${item.kept_count || 0}</td>
                            <td>${item.pdf_candidates || 0}</td>
                            <td>${item.error_runs || 0}</td>
                            <td>${item.avg_latency_ms || 0} ms</td>
                        </tr>
                    `).join("")}
                </tbody>
            </table>
        `;
    }

    function renderRecentSearches(items) {
        const container = document.getElementById("recent-searches-table");
        if (!container) return;

        if (!items.length) {
            container.innerHTML = "<div class='history-meta'>Kayit yok</div>";
            return;
        }

        container.innerHTML = `
            <table>
                <thead>
                    <tr>
                        <th>Arama</th>
                        <th>Sonuc</th>
                        <th>Indirilebilir</th>
                        <th>Sure</th>
                        <th>Tarih</th>
                    </tr>
                </thead>
                <tbody>
                    ${items.map((item) => `
                        <tr>
                            <td><strong>${escapeHtml(item.query)}</strong></td>
                            <td>${item.total_results || 0}</td>
                            <td>${item.total_pdfs || 0}</td>
                            <td>${item.search_time ? `${item.search_time}s` : "-"}</td>
                            <td>${formatDate(item.created_at)}</td>
                        </tr>
                    `).join("")}
                </tbody>
            </table>
        `;
    }

    function setupDownloads() {
        const button = document.getElementById("cancel-download-btn");
        if (button) button.addEventListener("click", cancelDownload);
    }

    async function downloadSelected() {
        const indices = Array.from(selectedIndices).filter((index) => searchResults[index] && searchResults[index].can_download);
        if (!indices.length) {
            showToast("Indirilebilir kayit secin", "error");
            return;
        }
        if (!currentResultId) {
            showToast("Arama oturumu bulunamadi. Lutfen tekrar arama yapin", "error");
            return;
        }

        try {
            const response = await fetch("/api/download", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ indices, result_id: currentResultId }),
            });
            const data = await response.json();
            if (data.error) {
                showToast(data.error, "error");
                return;
            }

            switchTab("downloads");
            showToast(`${data.total} kayit indiriliyor`, "info");
            startProgressPolling();
        } catch (error) {
            showToast(`Indirme baslatilamadi: ${error.message}`, "error");
        }
    }

    function startProgressPolling() {
        if (downloadPollingId) clearInterval(downloadPollingId);

        const progressCard = document.getElementById("download-progress-card");
        const empty = document.getElementById("downloads-empty");
        const resultsPanel = document.getElementById("download-results-panel");
        if (progressCard) progressCard.style.display = "block";
        if (empty) empty.style.display = "none";
        if (resultsPanel) resultsPanel.style.display = "block";

        downloadPollingId = setInterval(async () => {
            try {
                const response = await fetch("/api/download/progress");
                const data = await response.json();
                updateProgress(data);
                renderDownloadResults(data.results || {});
                if (data.status === "done" || data.status === "cancelled") {
                    clearInterval(downloadPollingId);
                    downloadPollingId = null;
                    if (data.status === "done") {
                        showToast(`${data.completed || 0} kayit indirildi`, "success");
                    }
                }
            } catch (error) {
                clearInterval(downloadPollingId);
                downloadPollingId = null;
            }
        }, 800);
    }

    function updateProgress(data) {
        const total = data.total || 1;
        const processed = (data.completed || 0) + (data.failed || 0);
        const percent = Math.round((processed / total) * 100);

        const bar = document.getElementById("progress-bar");
        const text = document.getElementById("progress-text");
        const current = document.getElementById("progress-current");
        const title = document.getElementById("progress-title");

        if (bar) bar.style.width = `${percent}%`;
        if (text) {
            const summaryParts = [];
            const summary = data.summary || {};
            Object.keys(summary).forEach((key) => {
                summaryParts.push(`${downloadStatusLabel(key)}: ${summary[key]}`);
            });
            if (data.needs_attention) {
                summaryParts.push(`Dikkat isteyen: ${data.needs_attention}`);
            }
            text.textContent = summaryParts.length
                ? summaryParts.join(" | ")
                : `${data.completed || 0} basarili / ${data.failed || 0} basarisiz`;
        }
        if (current) current.textContent = data.current || "";
        if (title) {
            title.textContent = data.status === "done"
                ? "Indirme tamamlandi"
                : data.status === "cancelled"
                    ? "Indirme iptal edildi"
                    : `Indiriliyor... %${percent}`;
        }
    }

    function renderDownloadResults(results) {
        const container = document.getElementById("download-results-list");
        const panel = document.getElementById("download-results-panel");
        if (!container || !panel) return;

        const entries = Object.entries(results);
        if (!entries.length) {
            container.innerHTML = "<div class='history-meta'>Henuz sonuc yok</div>";
            panel.style.display = "block";
            return;
        }

        entries.sort((left, right) => {
            const leftSuccess = left[1].success ? 1 : 0;
            const rightSuccess = right[1].success ? 1 : 0;
            return rightSuccess - leftSuccess;
        });

        container.innerHTML = entries.map(([title, detail]) => {
            const nextAction = detail.next_action
                ? `<div class="download-next-action"><strong>Sonraki adim:</strong> ${escapeHtml(detail.next_action)}</div>`
                : "";
            return `
                <div class="download-result-item ${detail.recoverable ? "recoverable" : ""}">
                    <div>
                        <strong>${escapeHtml(title)}</strong>
                        <div class="download-result-meta">${escapeHtml(downloadStatusLabel(detail.status))} | ${escapeHtml(detail.method || "bilinmiyor")} | ${escapeHtml(strategyLabel(detail.strategy || "auto"))}</div>
                        <div class="download-result-meta">${escapeHtml(detail.reason || "")}</div>
                        ${nextAction}
                    </div>
                    <div class="download-result-status status-${escapeHtmlClass(detail.status || "failed")}">${escapeHtml(downloadStatusLabel(detail.status))}</div>
                </div>
            `;
        }).join("");
        panel.style.display = "block";
    }

    async function cancelDownload() {
        try {
            await fetch("/api/download/cancel", { method: "POST" });
            showToast("Indirme iptal edildi", "info");
        } catch (error) {
            console.error(error);
        }
    }

    function setupExport() {
        const button = document.getElementById("export-btn");
        const menu = document.getElementById("export-menu");
        if (!button || !menu) return;

        button.addEventListener("click", (event) => {
            event.stopPropagation();
            menu.style.display = menu.style.display === "none" ? "block" : "none";
        });

        document.addEventListener("click", () => {
            menu.style.display = "none";
        });

        document.querySelectorAll(".export-option").forEach((option) => {
            option.addEventListener("click", async () => {
                menu.style.display = "none";
                await doExport(option.dataset.format);
            });
        });
    }

    async function doExport(format) {
        if (!searchResults.length) {
            showToast("Disa aktarilacak sonuc yok", "error");
            return;
        }
        if (!currentResultId) {
            showToast("Arama oturumu bulunamadi. Lutfen tekrar arama yapin", "error");
            return;
        }

        try {
            const response = await fetch("/api/export", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ format, query: lastQuery, result_id: currentResultId }),
            });
            const data = await response.json();
            if (data.error) {
                showToast(data.error, "error");
                return;
            }

            const link = document.createElement("a");
            link.href = data.download_url;
            link.download = "";
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
            showToast(`${format.toUpperCase()} olusturuldu`, "success");
        } catch (error) {
            showToast(`Disa aktarma basarisiz: ${error.message}`, "error");
        }
    }

    async function loadHistory() {
        try {
            const response = await fetch("/api/history");
            const data = await response.json();
            renderHistory(data.history || []);
        } catch (error) {
            console.error("Failed to load history:", error);
        }
    }

    function renderHistory(items) {
        const list = document.getElementById("history-list");
        const empty = document.getElementById("history-empty");
        if (!list || !empty) return;

        if (!items.length) {
            list.innerHTML = "";
            empty.style.display = "block";
            return;
        }

        empty.style.display = "none";
        list.innerHTML = items.map((item) => `
            <div class="history-item" data-id="${item.id}">
                <div>
                    <div class="history-query">"${escapeHtml(item.query)}"</div>
                    <div class="history-meta">${item.result_count || 0} sonuc | ${formatDate(item.created_at)}</div>
                </div>
                <button class="history-delete" onclick="event.stopPropagation(); deleteHistory(${item.id})" title="Sil">Sil</button>
            </div>
        `).join("");

        list.querySelectorAll(".history-item").forEach((element) => {
            element.addEventListener("click", () => {
                document.getElementById("search-query").value = element.querySelector(".history-query").textContent.replace(/"/g, "");
                switchTab("search");
            });
        });
    }

    window.deleteHistory = async function (id) {
        try {
            await fetch(`/api/history/${id}`, { method: "DELETE" });
            loadHistory();
            showToast("Gecmis silindi", "info");
        } catch (error) {
            console.error(error);
        }
    };

    function setupSettings() {
        loadSettings();
        const button = document.getElementById("save-settings-btn");
        if (button) button.addEventListener("click", saveSettings);
    }

    async function loadSettings() {
        try {
            const response = await fetch("/api/settings");
            const data = await response.json();
            setInputValue("setting-download-dir", data.download_dir || "");
            setInputValue("setting-max-results", data.max_results || 20);
            setInputValue("setting-organize", data.organize_by || "year");
            setInputValue("setting-concurrent", data.max_concurrent || 5);
            setInputValue("max-results", data.max_results || 100);
        } catch (error) {
            console.error(error);
        }
    }

    async function saveSettings() {
        try {
            const response = await fetch("/api/settings", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    download_dir: document.getElementById("setting-download-dir").value,
                    max_results: document.getElementById("setting-max-results").value,
                    organize_by: document.getElementById("setting-organize").value,
                    max_concurrent: document.getElementById("setting-concurrent").value,
                }),
            });
            const data = await response.json();
            if (data.error) {
                showToast(data.error, "error");
                return;
            }

            if (data.settings) {
                setInputValue("setting-download-dir", data.settings.download_dir || "");
                setInputValue("setting-max-results", data.settings.max_results || 20);
                setInputValue("setting-organize", data.settings.organize_by || "year");
                setInputValue("setting-concurrent", data.settings.max_concurrent || 5);
                setInputValue("max-results", data.settings.max_results || 100);
            }
            showToast("Ayarlar kaydedildi", "success");
        } catch (error) {
            showToast("Ayarlar kaydedilemedi", "error");
        }
    }

    function setupLibrary() {
        const button = document.getElementById("library-scan-btn");
        if (!button) return;

        button.addEventListener("click", async () => {
            const input = document.getElementById("library-dir-input");
            const dirPath = input.value.trim();
            if (!dirPath) {
                showToast("Lutfen tam klasor yolunu girin", "error");
                return;
            }

            const buttonText = button.querySelector(".btn-text");
            const buttonLoader = button.querySelector(".btn-loader");
            button.disabled = true;
            buttonText.style.display = "none";
            buttonLoader.style.display = "block";

            try {
                const response = await fetch("/api/library/scan", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ dir_path: dirPath }),
                });
                const data = await response.json();
                if (!response.ok || data.error) {
                    showToast(data.error || "Tarama hatasi", "error");
                    return;
                }
                renderLibraryResults(data);
                showToast(`${data.total || 0} dosya tarandi`, "info");
            } catch (error) {
                showToast("Sunucuya baglanilamadi", "error");
            } finally {
                button.disabled = false;
                buttonText.style.display = "inline";
                buttonLoader.style.display = "none";
            }
        });
    }

    function renderLibraryResults(data) {
        const container = document.getElementById("library-results");
        if (!container) return;

        container.style.display = "block";
        setText("lib-stat-total", data.total || 0);
        setText("lib-stat-success", (data.stats && data.stats.success) || 0);
        setText("lib-stat-error", (data.stats && ((data.stats.error || 0) + (data.stats.skipped || 0))) || 0);

        const tbody = document.querySelector("#library-results-table tbody");
        if (!tbody) return;

        if (!data.results || !data.results.length) {
            tbody.innerHTML = "<tr><td colspan='4' style='text-align:center;'>Gosterilecek sonuc yok.</td></tr>";
            return;
        }

        tbody.innerHTML = data.results.map((result) => {
            const statusClass = result.status === "success"
                ? "status-success"
                : result.status === "skipped"
                    ? "status-skipped"
                    : "status-error";
            const statusLabel = result.status === "success"
                ? "Duzeltildi"
                : result.status === "skipped"
                    ? "Atlandi"
                    : "Basarisiz";
            const outputValue = result.status === "success" || result.status === "skipped"
                ? (result.new_name || result.message)
                : result.message;
            return `
                <tr>
                    <td><span class="status-badge ${statusClass}">${statusLabel}</span></td>
                    <td title="${escapeHtml(result.old_path || "")}">${escapeHtml(result.old_name || "")}</td>
                    <td><strong>${escapeHtml(outputValue || "")}</strong></td>
                    <td>${escapeHtml(result.doi || "-")}</td>
                </tr>
            `;
        }).join("");
    }

    function showToast(message, type = "info") {
        const container = document.getElementById("toast-container");
        if (!container) return;

        const toast = document.createElement("div");
        toast.className = `toast ${type}`;
        toast.textContent = message;
        container.appendChild(toast);

        setTimeout(() => {
            toast.style.opacity = "0";
            toast.style.transform = "translateX(40px)";
            toast.style.transition = "0.3s ease";
            setTimeout(() => toast.remove(), 300);
        }, 4000);
    }

    function setText(id, value) {
        const element = document.getElementById(id);
        if (element) element.textContent = value;
    }

    function setInputValue(id, value) {
        const element = document.getElementById(id);
        if (element) element.value = value;
    }

    function parseOptionalInt(value) {
        if (value === null || value === undefined || value === "") return null;
        const parsed = parseInt(value, 10);
        return Number.isNaN(parsed) ? null : parsed;
    }

    function normalizeLanguage(value) {
        return value && value !== "all" ? value : null;
    }

    function defaultLabel(value) {
        return value;
    }

    function modeLabel(value) {
        return {
            balanced: "Dengeli",
            fast: "Hizli",
            wide: "Genis",
            pdf: "Sadece PDF",
            books: "Kitap / Tez",
            biomedical: "Biyomedikal",
            ai: "AI / ML",
        }[value] || "Dengeli";
    }

    function pdfStatusLabel(value) {
        return PDF_STATUS_LABELS[value] || value || "Bilinmiyor";
    }

    function strategyLabel(value) {
        return STRATEGY_LABELS[value] || value || "Bilinmiyor";
    }

    function downloadStatusLabel(value) {
        return DOWNLOAD_STATUS_LABELS[value] || value || "Bilinmiyor";
    }

    function escapeHtml(value) {
        if (value === null || value === undefined) return "";
        const div = document.createElement("div");
        div.textContent = String(value);
        return div.innerHTML;
    }

    function escapeHtmlClass(value) {
        return String(value || "").replace(/[^a-zA-Z0-9_-]+/g, "-");
    }

    function formatDate(dateString) {
        if (!dateString) return "";
        try {
            const normalized = String(dateString).includes("T")
                ? dateString
                : String(dateString).replace(" ", "T");
            const date = new Date(normalized);
            return date.toLocaleString("tr-TR", {
                day: "numeric",
                month: "short",
                year: "numeric",
                hour: "2-digit",
                minute: "2-digit",
            });
        } catch {
            return dateString;
        }
    }
})();

