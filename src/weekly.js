(() => {
  "use strict";

  const DATA = window.INTEL_EDITIONS;
  if (!DATA || !Array.isArray(DATA.editions) || DATA.editions.length === 0) {
    document.body.innerHTML = "<main style='padding:40px;font-family:sans-serif'>無法載入情報簡報資料集（src/data/editions.js）。</main>";
    return;
  }

  const state = {
    editionId: DATA.meta.latestEditionId || DATA.editions[0].id,
    powerSpeaker: "all",
    powerTag: "all",
    kolView: "all",
    stanceFilter: "all",
    sourceSection: "all",
    sourceQuery: "",
    watchlistChecked: loadWatchlistState(),
  };

  function loadWatchlistState() {
    try {
      return JSON.parse(localStorage.getItem("intel_watchlist_v1") || "{}");
    } catch {
      return {};
    }
  }

  function saveWatchlistState() {
    try {
      localStorage.setItem("intel_watchlist_v1", JSON.stringify(state.watchlistChecked));
    } catch {
      // ignore storage errors
    }
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function getEdition() {
    return DATA.editions.find((e) => e.id === state.editionId) || DATA.editions[0];
  }

  function tagToneClass(tag) {
    if (tag.includes("政策") || tag.includes("警報") || tag.includes("監督")) return "tag-crimson";
    if (tag.includes("產品") || tag.includes("前沿") || tag.includes("定錨") || tag.includes("受惠")) return "tag-emerald";
    if (tag.includes("預期") || tag.includes("金融") || tag.includes("拐點") || tag.includes("觀點")) return "tag-amber";
    return "";
  }

  /* ---------------- Theme & Navigation ---------------- */
  function initTheme() {
    const saved = localStorage.getItem("intel_theme");
    const theme = saved || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    document.documentElement.setAttribute("data-theme", theme);
    updateThemeLabel(theme);

    document.getElementById("theme-toggle").addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme");
      const next = current === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem("intel_theme", next);
      updateThemeLabel(next);
    });
  }

  function updateThemeLabel(theme) {
    const lbl = document.getElementById("theme-label");
    if (lbl) lbl.textContent = theme === "dark" ? "淺色" : "深色";
  }

  function initScrollTracking() {
    const bar = document.getElementById("reading-progress");
    const navLinks = Array.from(document.querySelectorAll(".nav-link"));
    const sections = navLinks
      .map((a) => document.getElementById(a.dataset.section))
      .filter(Boolean);

    function onScroll() {
      const docHeight = document.documentElement.scrollHeight - window.innerHeight;
      const pct = docHeight > 0 ? Math.min(100, Math.max(0, (window.scrollY / docHeight) * 100)) : 0;
      bar.style.width = `${pct.toFixed(1)}%`;

      let activeId = sections[0]?.id;
      const offset = 140;
      for (const sec of sections) {
        if (sec.getBoundingClientRect().top <= offset) {
          activeId = sec.id;
        }
      }
      navLinks.forEach((a) => a.classList.toggle("active", a.dataset.section === activeId));
    }

    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  /* ---------------- Masthead & Edition Picker ---------------- */
  function renderMasthead() {
    const shareLink = document.getElementById("footer-share-link");
    if (shareLink && DATA.meta.sourceShareUrl) {
      shareLink.href = DATA.meta.sourceShareUrl;
    }

    const select = document.getElementById("edition-select");
    select.innerHTML = DATA.editions
      .map((ed) => `<option value="${escapeHtml(ed.id)}">${escapeHtml(ed.id)} · ${escapeHtml(ed.periodLabel)}</option>`)
      .join("");
    select.value = state.editionId;
    select.addEventListener("change", (e) => {
      state.editionId = e.target.value;
      renderEdition();
    });
  }

  /* ---------------- Edition Content Renderer ---------------- */
  function renderEdition() {
    const ed = getEdition();

    // Hero
    document.getElementById("edition-badge").textContent = ed.editionBadge || ed.id;
    document.getElementById("edition-period").textContent = `情報窗口：${ed.periodLabel}`;
    document.getElementById("edition-title").textContent = ed.title;
    document.getElementById("edition-subtitle").textContent = ed.subtitle;
    document.getElementById("hero-cover-img").src = ed.coverImage || "assets/hero-intel-cover.jpg";
    document.getElementById("hero-cover-caption").textContent = ed.coverCaption || "";
    document.getElementById("executive-summary").innerHTML = (ed.executiveSummary || [])
      .map((p) => `<p>${escapeHtml(p)}</p>`)
      .join("");

    document.getElementById("hero-kpi-strip").innerHTML = (ed.kpiStrip || [])
      .map(
        (k) => `
        <div class="kpi-card tone-${escapeHtml(k.tone || "navy")}">
          <div class="kpi-label">${escapeHtml(k.label)}</div>
          <div class="kpi-value">${escapeHtml(k.value)}</div>
          <div class="kpi-delta">${escapeHtml(k.delta)}</div>
        </div>`
      )
      .join("");

    // Section 1: Power Core
    document.getElementById("power-intro").textContent = ed.powerCore.intro;
    renderPowerTable();
    document.getElementById("power-motives-grid").innerHTML = (ed.powerCore.motives || [])
      .map(
        (m) => `
        <article class="essay-card">
          <div class="essay-kicker">${escapeHtml(m.actor)}</div>
          <h4 class="essay-title">${escapeHtml(m.headline)}</h4>
          <p>${escapeHtml(m.body)}</p>
        </article>`
      )
      .join("");

    // Section 2: AI Frontier
    const ai = ed.aiFrontier;
    document.getElementById("ai-intro").textContent = ai.intro;
    if (ai.illustration) document.getElementById("ai-illustration-img").src = ai.illustration;
    document.getElementById("ai-illustration-caption").textContent = ai.illustrationCaption || "";
    document.getElementById("ai-breakthroughs").innerHTML = (ai.breakthroughs || [])
      .map(
        (b) => `
        <article class="essay-card">
          <div class="essay-kicker">${escapeHtml(b.badge)}</div>
          <h3 class="essay-title">${escapeHtml(b.title)}</h3>
          <p>${escapeHtml(b.body)}</p>
        </article>`
      )
      .join("");

    renderOversightChart(ai.oversightChart);
    document.getElementById("ai-oversight-analysis").textContent = ai.oversightAnalysis;

    // KOLs
    document.getElementById("ai-kols-intro").textContent = ai.kols.intro;
    document.getElementById("kol-consensus-title").textContent = ai.kols.consensus.title;
    document.getElementById("kol-consensus-list").innerHTML = (ai.kols.consensus.items || [])
      .map(
        (item) => `
        <div class="kol-item">
          <div class="kol-item-head">
            <span class="kol-creator">${escapeHtml(item.creator)}</span>
            <span class="kol-date">${escapeHtml(item.date)}</span>
          </div>
          <div class="kol-work">${escapeHtml(item.work)}</div>
          <p>${escapeHtml(item.summary)}</p>
        </div>`
      )
      .join("");

    document.getElementById("kol-counter-list").innerHTML = (ai.kols.counterIntuitive || [])
      .map(
        (item) => `
        <div class="kol-item">
          <div class="kol-item-head">
            <span class="kol-creator">${escapeHtml(item.creator)}</span>
            <span class="kol-date">${escapeHtml(item.date)}</span>
          </div>
          <div class="kol-work">${escapeHtml(item.question)}</div>
          <p>${escapeHtml(item.summary)}</p>
        </div>`
      )
      .join("");
    applyKolView();

    // Section 3: Macro & Semis
    const macro = ed.macroTech;
    document.getElementById("macro-intro").textContent = macro.intro;
    document.getElementById("macro-cb-notes").innerHTML = (macro.centralBanksNote || [])
      .map(
        (n, idx) => `
        <article class="essay-card">
          <div class="essay-kicker">MONETARY POLICY 0${idx + 1}</div>
          <h3 class="essay-title">${escapeHtml(n.title)}</h3>
          <p>${escapeHtml(n.body)}</p>
        </article>`
      )
      .join("");

    renderMacroChart(macro.macroChart);

    document.getElementById("macro-semis-analysis").innerHTML = (macro.semisAnalysis || [])
      .map(
        (s, idx) => `
        <article class="essay-card">
          <div class="essay-kicker">SEMICONDUCTOR PULSE 0${idx + 1}</div>
          <h3 class="essay-title">${escapeHtml(s.title)}</h3>
          <p>${escapeHtml(s.body)}</p>
        </article>`
      )
      .join("");

    document.getElementById("macro-flow-intro").textContent = macro.flowDivergence.intro;
    document.getElementById("macro-flow-points").innerHTML = (macro.flowDivergence.points || [])
      .map(
        (pt) => `
        <article class="essay-card">
          <div class="essay-kicker">${escapeHtml(pt.num)}</div>
          <h4 class="essay-title">${escapeHtml(pt.title)}</h4>
          <p>${escapeHtml(pt.body)}</p>
        </article>`
      )
      .join("");

    // Section 4: Cross-Axis Deduction
    const cross = ed.crossAxis;
    document.getElementById("cross-intro").textContent = cross.intro;
    if (cross.illustration) document.getElementById("cross-illustration-img").src = cross.illustration;
    document.getElementById("cross-illustration-caption").textContent = cross.illustrationCaption || "";
    document.getElementById("cross-correlations").innerHTML = (cross.correlations || [])
      .map(
        (c) => `
        <article class="essay-card">
          <div class="essay-kicker">${escapeHtml(c.num)}</div>
          <h3 class="essay-title">${escapeHtml(c.title)}</h3>
          <p>${escapeHtml(c.body)}</p>
        </article>`
      )
      .join("");

    renderBisNvidiaChart(cross.bisNvidiaChart);

    document.getElementById("second-order-intro").textContent = cross.secondOrder.intro;
    renderSecondOrderTable();
    document.getElementById("second-order-conclusion").textContent = cross.secondOrder.conclusion;

    // Watchlist
    document.getElementById("watchlist-period").textContent = cross.watchlist.period;
    document.getElementById("watchlist-intro").textContent = cross.watchlist.intro;
    renderWatchlist();

    // Sources
    const totalSources = (ed.sources || []).length;
    document.getElementById("nav-source-count").textContent = String(totalSources);
    document.getElementById("sources-total").textContent = String(totalSources);
    renderSources();
  }

  /* ---------------- Section 1 Filterable Table ---------------- */
  function renderPowerTable() {
    const rows = getEdition().powerCore.rows || [];
    const filtered = rows.filter((r) => {
      const okSpeaker = state.powerSpeaker === "all" || r.speakerGroup === state.powerSpeaker;
      const okTag = state.powerTag === "all" || (r.tags || []).includes(state.powerTag);
      return okSpeaker && okTag;
    });

    const tbody = document.getElementById("power-table-body");
    if (!filtered.length) {
      tbody.innerHTML = `<tr><td colspan="4" style="text-align:center;color:var(--ink-muted);">沒有符合篩選條件的發言紀錄。</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered
      .map(
        (r) => `
        <tr>
          <td>
            <span class="speaker-name">${escapeHtml(r.speaker)}</span>
            <span class="speaker-date">${escapeHtml(r.dateContext)}</span>
          </td>
          <td>${escapeHtml(r.quote)}</td>
          <td>
            <div class="verdict-badges">
              ${(r.tags || []).map((t) => `<span class="tag-pill ${tagToneClass(t)}">${escapeHtml(t)}</span>`).join("")}
            </div>
            <div style="font-size:0.82rem;color:var(--ink-muted);">${escapeHtml(r.verdictText)}</div>
          </td>
          <td>${escapeHtml(r.verification)}</td>
        </tr>`
      )
      .join("");
  }

  /* ---------------- Chart 1: AI Oversight ---------------- */
  function renderOversightChart(chart) {
    document.getElementById("chart1-title").textContent = chart.title;
    document.getElementById("chart1-kpis").innerHTML = (chart.kpis || [])
      .map(
        (k) => `
        <div class="chart-kpi-box">
          <div class="chart-kpi-val">${escapeHtml(k.value)}</div>
          <div class="chart-kpi-lbl">${escapeHtml(k.label)}</div>
          <div class="chart-kpi-sub">${escapeHtml(k.sub)}</div>
        </div>`
      )
      .join("");

    document.getElementById("chart1-anthropic-bars").innerHTML = (chart.anthropicScaling || [])
      .map(
        (row) => `
        <div class="bar-row">
          <div class="bar-row-label">
            <span class="bar-row-name">${escapeHtml(row.label)}</span>
            <span class="bar-row-val">3月 ${row.mar}% → 10月 ${row.oct}% (+${row.oct - row.mar}pp)</span>
          </div>
          <div class="bar-track bar-track-slim" title="2026 年 3 月：${row.mar}%">
            <div class="bar-fill bar-fill-muted" style="width:${Math.max(row.mar, 1.5)}%"></div>
          </div>
          <div class="bar-track" title="2026 年 10 月：${row.oct}%">
            <div class="bar-fill bar-fill-navy" style="width:${row.oct}%"></div>
          </div>
        </div>`
      )
      .join("");

    const baseline = chart.randomBaseline || 33;
    document.getElementById("chart1-openai-bars").innerHTML = (chart.openaiBlindspot || [])
      .map((row) => {
        const fillClass =
          row.kind === "disclosure"
            ? "bar-fill-emerald"
            : row.kind === "blindspot"
            ? "bar-fill-crimson"
            : "bar-fill-amber";
        return `
          <div class="bar-row">
            <div class="bar-row-label">
              <span class="bar-row-name">${escapeHtml(row.label)}</span>
              <span class="bar-row-val">${row.value}%</span>
            </div>
            <div class="bar-track" title="${escapeHtml(row.label)}：${row.value}%（隨機基準 ${baseline}%）">
              <div class="bar-fill ${fillClass}" style="width:${row.value}%"></div>
              <div class="baseline-marker" style="left:${baseline}%" title="三選一隨機猜測基準 ${baseline}%"></div>
            </div>
          </div>`;
      })
      .join("");

    document.getElementById("chart1-caption").textContent = chart.caption;
    document.getElementById("chart1-sources").textContent = `資料來源：${chart.sourcesText}`;
  }

  /* ---------------- Chart 2: Macro Central Banks & Divergence ---------------- */
  function renderMacroChart(chart) {
    document.getElementById("chart2-title").textContent = chart.title;
    document.getElementById("chart2-divergence-badge").textContent = chart.divergenceBadge;

    const maxRate = 5.0;
    document.getElementById("chart2-central-banks").innerHTML = (chart.centralBanks || [])
      .map((cb) => {
        const oldPct = (cb.oldRate / maxRate) * 100;
        const newPct = (cb.newRate / maxRate) * 100;
        const fillCls = cb.status === "hold" ? "bar-fill-amber" : "bar-fill-crimson";
        const dotMarker = cb.dotPlot2027
          ? `<div class="dot-diamond" style="left:${(cb.dotPlot2027 / maxRate) * 100}%" title="Fed 2027 點陣圖中位數 ${cb.dotPlot2027}%"></div>`
          : "";
        return `
          <div class="bar-row">
            <div class="bar-row-label">
              <span class="bar-row-name">${escapeHtml(cb.name)} <span style="font-weight:400;color:var(--ink-muted)">(${escapeHtml(cb.date)})</span></span>
              <span class="bar-row-val">${cb.oldRate.toFixed(cb.oldRate === 2.125 ? 3 : 2)}% → ${cb.newRate}% · ${escapeHtml(cb.deltaLabel)}</span>
            </div>
            <div class="bar-track bar-track-slim">
              <div class="bar-fill bar-fill-muted" style="width:${oldPct}%"></div>
            </div>
            <div class="bar-track">
              <div class="bar-fill ${fillCls}" style="width:${newPct}%"></div>
              ${dotMarker}
            </div>
          </div>`;
      })
      .join("");

    // Diverging bar chart (-4% to +7% scale)
    const minVal = -4;
    const maxVal = 7;
    const span = maxVal - minVal;
    const zeroPct = ((0 - minVal) / span) * 100;

    document.getElementById("chart2-returns").innerHTML = (chart.weeklyReturns || [])
      .map((r) => {
        const isPos = r.value >= 0;
        const widthPct = (Math.abs(r.value) / span) * 100;
        const leftPct = isPos ? zeroPct : zeroPct - widthPct;
        const colorVar = isPos ? "var(--emerald)" : "var(--crimson)";
        return `
          <div class="div-row">
            <span class="div-label">${escapeHtml(r.name)}</span>
            <div class="div-track">
              <div class="div-zero" style="left:${zeroPct}%"></div>
              <div class="div-bar" style="left:${leftPct}%;width:${widthPct}%;background:${colorVar};"></div>
            </div>
            <span class="div-val" style="color:${colorVar};">${r.value >= 0 ? "+" : ""}${r.value.toFixed(2)}%</span>
          </div>`;
      })
      .join("");

    document.getElementById("chart2-warnings").innerHTML = (chart.warnings || [])
      .map(
        (w) => `
        <div class="warning-tile">
          <div class="warning-tile-lbl">${escapeHtml(w.label)}</div>
          <div class="warning-tile-val">${escapeHtml(w.value)}</div>
          <div class="warning-tile-sub">${escapeHtml(w.sub)}</div>
        </div>`
      )
      .join("");

    document.getElementById("chart2-caption").textContent = chart.caption;
    document.getElementById("chart2-sources").textContent = `資料來源：${chart.sourcesText}`;
  }

  /* ---------------- Chart 3: BIS Geo + Nvidia Landlord Model ---------------- */
  function renderBisNvidiaChart(chart) {
    document.getElementById("chart3-title").textContent = chart.title;
    document.getElementById("chart3-apac-badge").textContent = `亞太三大樞紐 ${chart.apacTotal} 筆 (${chart.apacPct}%)`;

    const maxCount = Math.max(...(chart.bisEntries || []).map((e) => e.count), 13);
    document.getElementById("chart3-bis-bars").innerHTML = (chart.bisEntries || [])
      .map((entry) => {
        const widthPct = (entry.count / maxCount) * 100;
        const cls = entry.hub ? "bar-fill-crimson" : "bar-fill-muted";
        return `
          <div class="bar-row">
            <div class="bar-row-label">
              <span class="bar-row-name">${escapeHtml(entry.region)}</span>
              <span class="bar-row-val">${entry.count} 筆 (${entry.pct}%)</span>
            </div>
            <div class="bar-track">
              <div class="bar-fill ${cls}" style="width:${widthPct}%"></div>
            </div>
          </div>`;
      })
      .join("");

    document.getElementById("chart3-tw-note").textContent = chart.taiwanNote || "";

    document.getElementById("chart3-landlord-tiers").innerHTML = (chart.landlordTiers || [])
      .map(
        (t) => `
        <div class="tier-box tier-${escapeHtml(t.tone || "navy")}">
          <div class="tier-top">
            <span class="tier-range">${escapeHtml(t.range)}</span>
            <span class="tier-owner">${escapeHtml(t.owner)}</span>
          </div>
          <p class="tier-detail">${escapeHtml(t.detail)}</p>
          <span class="tag-pill ${t.tone === "crimson" ? "tag-crimson" : t.tone === "amber" ? "tag-amber" : ""}">${escapeHtml(t.tag)}</span>
        </div>`
      )
      .join("");

    document.getElementById("chart3-caption").textContent = chart.caption;
    document.getElementById("chart3-sources").textContent = `資料來源：${chart.sourcesText}`;
  }

  /* ---------------- Second-Order Effects & Watchlist & Sources ---------------- */
  function renderSecondOrderTable() {
    const rows = getEdition().crossAxis.secondOrder.rows || [];
    const filtered = rows.filter(
      (r) => state.stanceFilter === "all" || r.stanceKey === state.stanceFilter
    );

    document.getElementById("second-order-body").innerHTML = filtered
      .map(
        (r) => `
        <tr>
          <td><span class="stance-badge stance-${escapeHtml(r.stanceKey)}">${escapeHtml(r.stance)}</span></td>
          <td style="font-weight:600;color:var(--ink);">${escapeHtml(r.targets)}</td>
          <td>${escapeHtml(r.mechanism)}</td>
        </tr>`
      )
      .join("");
  }

  function renderWatchlist() {
    const items = getEdition().crossAxis.watchlist.items || [];
    const doneCount = items.filter((i) => state.watchlistChecked[i.id]).length;
    document.getElementById("watchlist-progress").textContent = `已追蹤 ${doneCount} / ${items.length}`;

    const grid = document.getElementById("watchlist-grid");
    grid.innerHTML = items
      .map((item) => {
        const checked = Boolean(state.watchlistChecked[item.id]);
        return `
          <article class="watch-card ${checked ? "checked" : ""}">
            <label class="watch-check-label">
              <input type="checkbox" data-watch-id="${escapeHtml(item.id)}" ${checked ? "checked" : ""} />
              <div>
                <span class="watch-date">${escapeHtml(item.dateLabel)}</span>
                <span class="watch-title">${escapeHtml(item.title)}</span>
              </div>
            </label>
            <div class="watch-threshold"><strong>關鍵門檻：</strong>${escapeHtml(item.threshold)}</div>
            <p class="watch-summary">${escapeHtml(item.summary)}</p>
          </article>`;
      })
      .join("");

    grid.querySelectorAll("input[data-watch-id]").forEach((cb) => {
      cb.addEventListener("change", (e) => {
        const id = e.target.dataset.watchId;
        state.watchlistChecked[id] = e.target.checked;
        saveWatchlistState();
        renderWatchlist();
      });
    });
  }

  function renderSources() {
    const sources = getEdition().sources || [];
    const q = state.sourceQuery.trim().toLowerCase();
    const filtered = sources.filter((s) => {
      const okSec = state.sourceSection === "all" || s.section === state.sourceSection;
      const okQuery = !q || s.title.toLowerCase().includes(q) || s.url.toLowerCase().includes(q);
      return okSec && okQuery;
    });

    const list = document.getElementById("sources-grid");
    if (!filtered.length) {
      list.innerHTML = `<li class="source-item">查無符合「${escapeHtml(state.sourceQuery)}」的來源連結。</li>`;
      return;
    }

    list.innerHTML = filtered
      .map(
        (s) => `
        <li class="source-item">
          <span class="source-num">#${String(s.id).padStart(2, "0")}</span>
          <a class="source-link" href="${escapeHtml(s.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(s.title)}</a>
        </li>`
      )
      .join("");
  }

  function applyKolView() {
    const grid = document.getElementById("kol-split-grid");
    const consCol = grid.querySelector('[data-kol-col="consensus"]');
    const cntCol = grid.querySelector('[data-kol-col="counter"]');
    if (state.kolView === "all") {
      grid.classList.remove("single-col");
      consCol.hidden = false;
      cntCol.hidden = false;
    } else if (state.kolView === "consensus") {
      grid.classList.add("single-col");
      consCol.hidden = false;
      cntCol.hidden = true;
    } else {
      grid.classList.add("single-col");
      consCol.hidden = true;
      cntCol.hidden = false;
    }
  }

  /* ---------------- Event Listeners ---------------- */
  function bindInteractiveControls() {
    // Power speaker & tag filters
    document.querySelectorAll("#power-speaker-filters .chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#power-speaker-filters .chip").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.powerSpeaker = btn.dataset.speaker;
        renderPowerTable();
      });
    });

    document.querySelectorAll("#power-tag-filters .chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#power-tag-filters .chip").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.powerTag = btn.dataset.tag;
        renderPowerTable();
      });
    });

    // KOL view toggle
    document.querySelectorAll("#kol-view-toggle .seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#kol-view-toggle .seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.kolView = btn.dataset.kolView;
        applyKolView();
      });
    });

    // Second-order stance filters
    document.querySelectorAll("#stance-filters .chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#stance-filters .chip").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.stanceFilter = btn.dataset.stance;
        renderSecondOrderTable();
      });
    });

    // Source filters & search
    document.querySelectorAll("#source-section-filters .chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("#source-section-filters .chip").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.sourceSection = btn.dataset.sec;
        renderSources();
      });
    });

    document.getElementById("source-search").addEventListener("input", (e) => {
      state.sourceQuery = e.target.value;
      renderSources();
    });
  }

  /* ---------------- Boot ---------------- */
  initTheme();
  renderMasthead();
  renderEdition();
  bindInteractiveControls();
  initScrollTracking();
})();
