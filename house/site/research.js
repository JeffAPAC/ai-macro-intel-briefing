/* Interactive controller for #view-research (Gemini Deep Research Longread) */
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const int = (v) => (v == null || Number.isNaN(v) ? "—" : Math.round(v).toLocaleString("zh-TW"));
  const num = (v, d = 1) => (v == null || Number.isNaN(v) ? "—" : Number(v).toLocaleString("zh-TW", { minimumFractionDigits: d, maximumFractionDigits: d }));

  const COLORS = {
    teal: "#1e6b73",
    tealSoft: "rgba(30, 107, 115, 0.78)",
    terra: "#d1542e",
    terraSoft: "rgba(209, 84, 46, 0.82)",
    bad: "#bf2c37",
    badSoft: "rgba(191, 44, 55, 0.82)",
    gold: "#c78d1c",
    goldSoft: "rgba(199, 141, 28, 0.82)",
    slate: "#6b7b82",
    slateSoft: "rgba(107, 123, 130, 0.65)",
    grid: "rgba(120, 110, 95, 0.14)",
  };

  const charts = {};
  let data = null;
  let loaded = false;
  let chartsBuilt = false;
  let srcExpanded = false;
  let polFilter = "all";
  let citySort = { key: "count", asc: false };

  function makeChart(id, cfg) {
    const canvas = document.getElementById(id);
    if (!canvas || typeof Chart === "undefined") return;
    if (charts[id]) charts[id].destroy();
    charts[id] = new Chart(canvas, cfg);
  }

  function renderHeroAndSummary() {
    if (!data) return;
    const kpiEl = $("#res-kpis");
    if (kpiEl) {
      kpiEl.innerHTML = (data.kpis || []).map((x) => `
        <div>
          <div class="k">${esc(x.k)}</div>
          <div class="v">${esc(x.v)}<small style="font-size:.78rem;font-weight:400;margin-left:3px;opacity:.85">${esc(x.unit || "")}</small></div>
          <div class="d">${esc(x.d)}</div>
        </div>`).join("");
    }
    const execEl = $("#res-exec-text");
    if (execEl) execEl.textContent = data.executive_summary || "";
    const orig = $("#res-orig-link");
    if (orig && data.source_url) orig.href = data.source_url;
  }

  function buildCharts() {
    if (!data || typeof Chart === "undefined") return;
    const c = data.charts;

    // 1. Yearly surge
    makeChart("res-yearly-chart", {
      type: "bar",
      data: {
        labels: c.yearly.labels,
        datasets: [{
          label: "預售屋解約件數",
          data: c.yearly.values,
          backgroundColor: c.yearly.values.map((_, i) =>
            i === 5 ? "rgba(191, 44, 55, 0.35)" : i >= 3 ? COLORS.badSoft : i === 2 ? COLORS.terraSoft : COLORS.tealSoft
          ),
          borderColor: c.yearly.values.map((_, i) => (i >= 3 ? COLORS.bad : i === 2 ? COLORS.terra : COLORS.teal)),
          borderWidth: c.yearly.isEstimate.map((e) => (e ? 2 : 1)),
          borderRadius: 6,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (ctx) => `${ctx.label}：${int(ctx.raw)} 件${c.yearly.isEstimate[ctx.dataIndex] ? "（市場推估下限）" : ""}`,
            },
          },
        },
        scales: {
          x: { grid: { display: false }, ticks: { font: { size: 11 } } },
          y: { grid: { color: COLORS.grid }, title: { display: true, text: "件數" }, beginAtZero: true },
        },
      },
    });

    // 2. Cohort breakdown
    makeChart("res-cohort-chart", {
      type: "doughnut",
      data: {
        labels: c.cohorts.labels,
        datasets: [{
          data: c.cohorts.counts,
          backgroundColor: [COLORS.badSoft, COLORS.terraSoft, COLORS.goldSoft, COLORS.tealSoft],
          borderColor: "#fff",
          borderWidth: 2,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "54%",
        plugins: {
          legend: { position: "right", labels: { boxWidth: 12, padding: 12, font: { size: 12 } } },
          tooltip: {
            callbacks: {
              label: (ctx) => `${ctx.label}：${int(ctx.raw)} 件（${c.cohorts.shares[ctx.dataIndex]}%）`,
            },
          },
        },
      },
    });

    // 3. City horizontal bar
    makeChart("res-city-chart", {
      type: "bar",
      data: {
        labels: c.cities.labels,
        datasets: [{
          label: "2026 前 10 月解約件數",
          data: c.cities.counts,
          backgroundColor: c.cities.tier.map((t) =>
            t === "hot" ? COLORS.badSoft : t === "defensive" ? COLORS.tealSoft : COLORS.slateSoft
          ),
          borderRadius: 6,
        }],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (ctx) => `${ctx.label}：${int(ctx.raw)} 件（占全台 ${c.cities.shares[ctx.dataIndex]}%）`,
            },
          },
        },
        scales: {
          x: { grid: { color: COLORS.grid }, title: { display: true, text: "解約件數（件）" }, beginAtZero: true },
          y: { grid: { display: false } },
        },
      },
    });

    // 4. Four causes weights
    makeChart("res-causes-chart", {
      type: "bar",
      data: {
        labels: c.causes.labels,
        datasets: [{
          label: "評估影響力權重中值 (%)",
          data: c.causes.mid,
          backgroundColor: [COLORS.badSoft, COLORS.terraSoft, COLORS.goldSoft, COLORS.tealSoft],
          borderRadius: 6,
        }],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (ctx) => `評估影響力區間：${c.causes.min[ctx.dataIndex]}%–${c.causes.max[ctx.dataIndex]}%`,
            },
          },
        },
        scales: {
          x: { grid: { color: COLORS.grid }, max: 50, title: { display: true, text: "相對影響力權重（%）" } },
          y: { grid: { display: false }, ticks: { font: { size: 12 } } },
        },
      },
    });

    // 5. Highwealth forfeiture income
    makeChart("res-hff-chart", {
      type: "bar",
      data: {
        labels: c.highwealth.labels,
        datasets: [{
          label: "解約違約金收入（億元）",
          data: c.highwealth.values,
          backgroundColor: [
            COLORS.slateSoft,
            COLORS.tealSoft,
            COLORS.goldSoft,
            COLORS.badSoft,
            COLORS.terraSoft,
            COLORS.bad,
          ],
          borderRadius: 6,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (ctx) => `${ctx.label}：${num(ctx.raw, 2)} 億元`,
            },
          },
        },
        scales: {
          x: { grid: { display: false }, ticks: { font: { size: 11 } } },
          y: { grid: { color: COLORS.grid }, title: { display: true, text: "億元" }, beginAtZero: true },
        },
      },
    });

    chartsBuilt = true;
  }

  function renderCitiesTable(focusKey = null) {
    const tbl = $("#res-cities-tbl");
    if (!tbl || !data) return;
    const rows = [...(data.six_cities_table || [])];
    rows.sort((a, b) => {
      const av = a[citySort.key], bv = b[citySort.key];
      const cmp = typeof av === "number" ? av - bv : String(av).localeCompare(String(bv), "zh-Hant");
      return citySort.asc ? cmp : -cmp;
    });
    const thCls = (k, isNum) => [isNum ? "n" : "", citySort.key === k ? `sorted${citySort.asc ? " asc" : ""}` : ""].filter(Boolean).join(" ");
    const thSort = (k) => (citySort.key === k ? (citySort.asc ? "ascending" : "descending") : "none");
    tbl.innerHTML = `
      <thead><tr>
        <th scope="col" class="${thCls("city", false)}" aria-sort="${thSort("city")}"><button type="button" class="th-sort" data-k="city">縣市</button></th>
        <th scope="col" class="${thCls("count", true)}" aria-sort="${thSort("count")}"><button type="button" class="th-sort" data-k="count">2026 前 10 月解約（占全台%）</button></th>
        <th scope="col" class="${thCls("inventory", true)}" aria-sort="${thSort("inventory")}"><button type="button" class="th-sort" data-k="inventory">2025Q4 待售新成屋餘屋量</button></th>
        <th scope="col">核心重災行政區與指標重劃區</th>
        <th scope="col">結構性主因與市場特徵</th>
      </tr></thead>
      <tbody>
        ${rows.map((r) => `
          <tr>
            <td class="col-tight"><b>${esc(r.city)}</b><br><span class="tag ${r.tier === "hot" ? "bad" : "teal"}" style="margin-top:4px">${r.tier === "hot" ? "四都重災" : "雙北抗震"}</span></td>
            <td class="n"><b>${esc(r.count_text)}</b></td>
            <td class="n">${esc(r.inventory_text)}</td>
            <td class="col-wide">${esc(r.hotspots)}</td>
            <td class="col-wide">${esc(r.features)}</td>
          </tr>`).join("")}
      </tbody>`;
    $$("button.th-sort", tbl).forEach((btn) => btn.addEventListener("click", () => {
      const k = btn.dataset.k;
      if (citySort.key === k) citySort.asc = !citySort.asc;
      else { citySort.key = k; citySort.asc = false; }
      renderCitiesTable(k);
    }));
    if (focusKey) $$("button.th-sort", tbl).find((btn) => btn.dataset.k === focusKey)?.focus();
  }

  function renderCausesTable() {
    const tbl = $("#res-causes-tbl");
    if (!tbl || !data) return;
    tbl.innerHTML = `
      <thead><tr>
        <th scope="col">成因維度</th>
        <th scope="col">評估權重</th>
        <th scope="col">核心作用機制</th>
        <th scope="col">實證數據與關鍵佐證</th>
        <th scope="col">受創最重客群</th>
      </tr></thead>
      <tbody>
        ${(data.causes_table || []).map((r) => `
          <tr>
            <td class="col-med"><b>${esc(r.dim)}</b></td>
            <td class="col-badge"><span class="tag ${r.level === "bad" ? "bad" : r.level === "warn" ? "terra" : "teal"}">${esc(r.weight)}</span></td>
            <td class="col-wide">${esc(r.mechanism)}</td>
            <td class="col-wide">${esc(r.evidence)}</td>
            <td class="col-med">${esc(r.victims)}</td>
          </tr>`).join("")}
      </tbody>`;
  }

  function renderPolicyTable() {
    const tbl = $("#res-policy-tbl");
    if (!tbl || !data) return;
    const rows = (data.dec_policy_table || []).filter((r) => polFilter === "all" || r.kind === polFilter);
    tbl.innerHTML = `
      <thead><tr>
        <th scope="col">評估面向</th>
        <th scope="col">關鍵機制與數據佐證</th>
        <th scope="col">對 2026–2028 交屋潮與房價之實質影響</th>
      </tr></thead>
      <tbody>
        ${rows.map((r) => `
          <tr>
            <td class="col-med">
              <span class="tag ${r.kind === "relief" ? "teal" : "bad"}" style="margin-bottom:4px">${r.kind === "relief" ? "實質止血" : "天花板制約"}</span><br>
              <b>${esc(r.aspect)}</b>
            </td>
            <td class="col-wide">${esc(r.mechanism)}</td>
            <td class="col-wide">${esc(r.impact)}</td>
          </tr>`).join("")}
      </tbody>`;
  }

  function renderBlindSpots() {
    const el = $("#res-blinds");
    if (!el || !data) return;
    el.innerHTML = (data.blind_spots || []).map((b, i) => `
      <div class="res-blind-card">
        <span class="bn">BLIND SPOT 0${i + 1}</span>
        <h4>${esc(b.title)}</h4>
        <p>${esc(b.body)}</p>
      </div>`).join("");
  }

  function renderSources() {
    const listEl = $("#res-src-list");
    const countEl = $("#res-src-count");
    const toggleBtn = $("#res-src-toggle");
    if (!listEl || !data) return;
    const q = ($("#res-src-q")?.value || "").trim().toLowerCase();
    const all = data.sources || [];
    const filtered = q
      ? all.filter((s) => s.title.toLowerCase().includes(q) || s.url.toLowerCase().includes(q))
      : all;

    const showAll = srcExpanded || q.length > 0;
    const visible = showAll ? filtered : filtered.slice(0, 12);

    if (countEl) {
      countEl.textContent = q
        ? `篩選結果 ${filtered.length} / ${all.length} 篇`
        : `共 ${all.length} 篇官方文件、房仲研報與媒體報導（目前顯示 ${visible.length} 篇）`;
    }
    if (toggleBtn) {
      toggleBtn.style.display = q ? "none" : "";
      toggleBtn.setAttribute("aria-expanded", String(srcExpanded));
      toggleBtn.textContent = srcExpanded ? "收合為精選前 12 篇" : `展開全部 ${all.length} 篇來源`;
    }

    if (!visible.length) {
      listEl.innerHTML = `<div class="skeleton">找不到符合「${esc(q)}」的引用來源</div>`;
      return;
    }

    listEl.innerHTML = visible.map((s) => {
      const idx = all.indexOf(s) + 1;
      let host = "";
      try { host = new URL(s.url).hostname.replace(/^www\./, ""); } catch {}
      return `
        <div class="res-src-item">
          <span class="idx">${String(idx).padStart(2, "0")}</span>
          <div>
            <a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title)}</a>
            <span class="host">${esc(host)}</span>
          </div>
        </div>`;
    }).join("");
  }

  // ---------- Interactive Low-Downpayment Cash Gap Simulator ----------
  function updateSimulator() {
    const price = Math.max(100, Number($("#rs-price")?.value) || 1500);
    const paidPct = Math.max(1, Math.min(50, Number($("#rs-paid")?.value) || 8));
    const expPct = Math.max(30, Math.min(90, Number($("#rs-exp")?.value) || 80));
    const actPct = Math.max(20, Math.min(90, Number($("#rs-act")?.value) || 50));

    const paidAmt = price * (paidPct / 100);
    const expNeed = Math.max(0, price * ((100 - expPct - paidPct) / 100));
    const actNeed = Math.max(0, price * ((100 - actPct - paidPct) / 100));
    const extraGap = Math.max(0, actNeed - expNeed);
    const statutoryCap = price * 0.15;
    const actualForfeit = Math.min(paidAmt, statutoryCap);
    const loanShortfallRatio = expPct > 0 ? Math.max(0, ((expPct - actPct) / expPct) * 100) : 0;
    const ratioVsForfeit = actualForfeit > 0 ? actNeed / actualForfeit : 0;

    const out = $("#rs-out");
    if (out) {
      out.innerHTML = `
        <div>
          <div class="k">原預期交屋自備補款</div>
          <div class="v">${int(expNeed)} 萬</div>
          <div class="d">已繳 ${int(paidAmt)} 萬（${paidPct}%）＋預期貸 ${expPct}%</div>
        </div>
        <div class="${actNeed > actualForfeit * 1.8 ? "hi-bad" : ""}">
          <div class="k">實際核貸 ${actPct}% 交屋需補現金</div>
          <div class="v">${int(actNeed)} 萬</div>
          <div class="d">${extraGap > 0 ? `較預期多掏 +${int(extraGap)} 萬現金` : "無額外貸差"}</div>
        </div>
        <div class="${actualForfeit < actNeed ? "hi-good" : ""}">
          <div class="k">直接解約實際沒收金額</div>
          <div class="v">${int(actualForfeit)} 萬</div>
          <div class="d">法定 15% 上限 ${int(statutoryCap)} 萬，以已繳價款為限</div>
        </div>
        <div>
          <div class="k">契約第 18 點差額比例</div>
          <div class="v">${num(loanShortfallRatio, 1)}%</div>
          <div class="d">${loanShortfallRatio > 30 ? "已超過 30%（惟司法實務舉證仍極嚴）" : "未跨過 30% 無償解約門檻，依法僅得協商分期"}</div>
        </div>`;
    }

    const note = $("#rs-note");
    if (note) {
      if (actNeed > actualForfeit * 1.5 && paidPct <= 10) {
        note.innerHTML = `<b>財務停損判讀：</b>硬撐交屋需一口氣再籌 <b>${int(actNeed)} 萬元</b>（為實際沒收金額的 <b>${num(ratioVsForfeit, 1)} 倍</b>），遠高於斷頭認賠已繳的 <b>${int(actualForfeit)} 萬元</b>，這正是低首付買方在「禁轉售＋限貸」下傾向戰略性違約的核心算計。`;
      } else if (paidPct >= 14) {
        note.innerHTML = `<b>財務停損判讀：</b>對保前已繳達 <b>${paidPct}%（${int(paidAmt)} 萬元）</b>，沉沒成本已逼近或達法定 15% 上限，認賠代價高昂，這也是為何 2022–2023 年已繳 10%–20% 的舊約買方多選擇咬牙苦撐交屋。`;
      } else {
        note.innerHTML = `<b>財務停損判讀：</b>實際核貸 ${actPct}% 下交屋尚需補繳 <b>${int(actNeed)} 萬元</b>，相較於直接解約沒收 <b>${int(actualForfeit)} 萬元</b>，買方仍須綜合評估交屋後月付能力、無寬限期現金流與銀行鑑價落差。`;
      }
    }
  }

  function bindUI() {
    // TOC smooth scroll without mutating hash (keeps #research route active)
    const tocBtns = $$("#res-toc button");
    tocBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = document.getElementById(btn.dataset.target);
        if (target) {
          target.scrollIntoView({ behavior: "smooth", block: "start" });
          tocBtns.forEach((b) => b.classList.toggle("on", b === btn));
        }
      });
    });

    // Active chapter highlighting on scroll (deterministic even on rapid scroll to top)
    const secs = tocBtns.map((b) => document.getElementById(b.dataset.target)).filter(Boolean);
    let ticking = false;
    const syncToc = () => {
      ticking = false;
      if (!$("#view-research")?.classList.contains("active") || !secs.length) return;
      let activeId = secs[0].id;
      for (const s of secs) {
        if (s.getBoundingClientRect().top <= 185) activeId = s.id;
      }
      tocBtns.forEach((b) => b.classList.toggle("on", b.dataset.target === activeId));
    };
    window.addEventListener("scroll", () => {
      if (!ticking) {
        ticking = true;
        requestAnimationFrame(syncToc);
      }
    }, { passive: true });

    // Simulator presets & inputs
    $$("#res-sim-presets button").forEach((b) => b.addEventListener("click", () => {
      $$("#res-sim-presets button").forEach((x) => {
        const on = x === b;
        x.classList.toggle("on", on);
        x.setAttribute("aria-pressed", String(on));
      });
      $("#rs-price").value = b.dataset.p;
      $("#rs-paid").value = b.dataset.paid;
      $("#rs-exp").value = 80;
      $("#rs-act").value = b.dataset.ltv;
      updateSimulator();
    }));
    ["rs-price", "rs-paid", "rs-exp", "rs-act"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.addEventListener("input", updateSimulator);
    });

    // Policy filter buttons
    $$("#res-pol-filter button").forEach((b) => b.addEventListener("click", () => {
      polFilter = b.dataset.v;
      $$("#res-pol-filter button").forEach((x) => {
        const on = x === b;
        x.classList.toggle("on", on);
        x.setAttribute("aria-pressed", String(on));
      });
      renderPolicyTable();
    }));

    // Sources search & expand toggle
    $("#res-src-q")?.addEventListener("input", renderSources);
    $("#res-src-toggle")?.addEventListener("click", () => {
      srcExpanded = !srcExpanded;
      renderSources();
    });
  }

  async function init() {
    if (loaded) return;
    loaded = true;
    bindUI();
    updateSimulator();
    try {
      const res = await fetch("data/research_cancel_2026.json", { cache: "no-cache" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      data = await res.json();
      renderHeroAndSummary();
      renderCitiesTable();
      renderCausesTable();
      renderPolicyTable();
      renderBlindSpots();
      renderSources();
      if ($("#view-research")?.classList.contains("active")) {
        buildCharts();
      }
    } catch (e) {
      const execEl = $("#res-exec-text");
      if (execEl) execEl.textContent = `載入深度調研資料失敗：${e.message}`;
    }
  }

  function onShow() {
    if (!loaded) {
      init().then(() => {
        if (data && !chartsBuilt && $("#view-research")?.classList.contains("active")) buildCharts();
      });
      return;
    }
    if (data && !chartsBuilt) {
      requestAnimationFrame(() => buildCharts());
    } else {
      requestAnimationFrame(() => {
        Object.values(charts).forEach((ch) => ch && ch.resize && ch.resize());
      });
    }
  }

  window.ResearchView = { init, onShow };
})();
