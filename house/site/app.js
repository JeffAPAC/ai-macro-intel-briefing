/* Frontend controller for tw-presale-tracker */
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const charts = {};
  const state = {
    data: {}, repKind: "daily", repId: null, newsCat: null,
    ngGran: "q", ngZScope: "outer", ngProjZ: "outer_plus",
    mkCity: "臺北市", mkCls: "presale",
    pjCmpMode: "gross", mkQMode: "city", rtPMode: "all",
  };

  const COLORS = {
    teal: "#1e6b73",
    tealFill: "rgba(30, 107, 115, 0.14)",
    terra: "#d1542e",
    terraFill: "rgba(209, 84, 46, 0.16)",
    gold: "#c78d1c",
    slate: "#6b7b82",
    slateFill: "rgba(107, 123, 130, 0.18)",
    bad: "#bf2c37",
    good: "#2b8257",
    grid: "rgba(120, 110, 95, 0.14)",
  };

  // ---------- helpers ----------
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const safeUrl = (u) => (/^https?:\/\//i.test(String(u || "")) ? String(u) : "");
  const num = (v, d = 1) => (v == null || Number.isNaN(v) ? "—" : Number(v).toLocaleString("zh-TW", { minimumFractionDigits: d, maximumFractionDigits: d }));
  const int = (v) => (v == null || Number.isNaN(v) ? "—" : Math.round(v).toLocaleString("zh-TW"));
  const fmtPct = (v, showPlus = true) => {
    if (v == null || Number.isNaN(v)) return `<span class="neutral">—</span>`;
    const cls = v > 0 ? "up" : v < 0 ? "down" : "neutral";
    const sign = showPlus && v > 0 ? "+" : "";
    return `<span class="${cls}">${sign}${num(v, 1)}%</span>`;
  };
  const fmtDate = (s) => (s && s.length === 8 ? `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6)}` : s || "—");
  const fmtPub = (s) => (s ? s.slice(0, 16).replace("T", " ") : "");
  let dataVersion = "";
  const getJSON = async (path, fresh = false) => {
    const r = await fetch(fresh ? path : `${path}?v=${encodeURIComponent(dataVersion)}`, fresh ? { cache: "no-store" } : {});
    if (!r.ok) throw new Error(`${path}: ${r.status}`);
    return r.json();
  };

  function makeChart(id, cfg) {
    const canvas = document.getElementById(id);
    if (!canvas || typeof Chart === "undefined") return;
    if (charts[id]) charts[id].destroy();
    charts[id] = new Chart(canvas, cfg);
  }

  const setPressed = (selector, current) => $$(selector).forEach((x) => {
    const on = typeof current === "function" ? current(x) : x === current;
    x.classList.toggle("on", on);
    x.setAttribute("aria-pressed", String(on));
  });

  function renderTable(el, cols, rows, opts = {}) {
    if (!el) return;
    let sortKey = opts.defaultSort || null;
    let asc = !!opts.asc;
    const draw = (focusKey = null) => {
      const list = [...rows];
      if (sortKey) {
        list.sort((a, b) => {
          const av = a[sortKey], bv = b[sortKey];
          if (av == null && bv == null) return 0;
          if (av == null) return 1;
          if (bv == null) return -1;
          const cmp = typeof av === "number" && typeof bv === "number"
            ? av - bv
            : String(av).localeCompare(String(bv), "zh-Hant");
          return asc ? cmp : -cmp;
        });
      }
      const thead = `<thead><tr>${cols.map((c) => {
        const cls = [c.num ? "n" : "", sortKey === c.key ? `sorted${asc ? " asc" : ""}` : ""].filter(Boolean).join(" ");
        const sort = sortKey === c.key ? (asc ? "ascending" : "descending") : "none";
        return `<th scope="col" class="${cls}" aria-sort="${sort}"><button type="button" class="th-sort" data-k="${esc(c.key)}">${esc(c.label)}</button></th>`;
      }).join("")}</tr></thead>`;
      const tbody = list.length
        ? `<tbody>${list.map((r) => {
            const trCls = opts.rowClass ? opts.rowClass(r) : "";
            return `<tr class="${trCls}">${cols.map((c) => {
              const v = c.render ? c.render(r) : esc(r[c.key] ?? "—");
              return `<td class="${c.num ? "n" : ""}">${v}</td>`;
            }).join("")}</tr>`;
          }).join("")}</tbody>`
        : `<tbody><tr><td colspan="${cols.length}" class="skeleton">目前無資料</td></tr></tbody>`;
      el.innerHTML = thead + tbody;
      $$("button.th-sort", el).forEach((btn) => btn.addEventListener("click", () => {
        const k = btn.dataset.k;
        if (sortKey === k) asc = !asc;
        else { sortKey = k; asc = false; }
        draw(k);
      }));
      if (focusKey) $$("button.th-sort", el).find((btn) => btn.dataset.k === focusKey)?.focus();
    };
    draw();
  }

  function renderSignals(el, signals) {
    if (!el) return;
    el.innerHTML = (signals || []).map((s) => `
      <div class="sig ${esc(s.level || "info")}">
        <div class="dot"></div>
        <div><b>${esc(s.title)}</b><span>${esc(s.detail)}</span></div>
      </div>`).join("");
  }

  function renderNewsList(el, items, todayStr) {
    if (!el) return;
    if (!items || !items.length) {
      el.innerHTML = `<div class="skeleton">目前無此類別新聞</div>`;
      return;
    }
    el.innerHTML = items.map((i) => {
      const isNew = todayStr && i.first_seen && i.first_seen.slice(0, 10) === todayStr;
      const href = safeUrl(i.link);
      const title = href ? `<a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(i.title)}</a>` : esc(i.title);
      return `<div class="news-item">
        <div>${isNew ? `<span class="new">NEW</span>` : ""}${title}</div>
        <div class="src">${esc(i.source || "")}<br>${esc(fmtPub(i.published))}</div>
      </div>`;
    }).join("");
  }

  function renderThermoCard(el, title, t) {
    if (!el || !t) return;
    const lamps = ["blue", "yellow-blue", "green", "yellow-red", "red"];
    el.innerHTML = `
      <div class="thermo-head">
        <div>
          <h3 style="margin:0">${esc(title)} <small>0–100 綜合燈號</small></h3>
          <div class="note" style="margin:2px 0 0">${esc(t.desc)}</div>
        </div>
        <div class="thermo-score">
          <span class="num">${int(t.score)}</span>
          <span class="lbl ${esc(t.lamp)}">${esc(t.label)}</span>
          <div class="lamps" title="藍(冷卻) → 黃藍(偏冷) → 綠(盤整) → 黃紅(偏熱) → 紅(過熱)">
            ${lamps.map((l) => `<span class="lamp-${l}${l === t.lamp ? " on" : ""}"></span>`).join("")}
          </div>
        </div>
      </div>
      <div class="factors">
        ${(t.factors || []).map((f) => `
          <div class="factor">
            <span>${esc(f.name)}</span>
            <span class="fv">${esc(f.val)}（${int(f.score)}分）</span>
            <div class="bar"><i style="width:${Math.max(4, f.score)}%"></i></div>
          </div>`).join("")}
      </div>`;
  }

  // ---------- routing ----------
  const SOURCES = {
    overview: "insight/overview.json",
    explore: "data/explore.json", project: "data/project.json", nangang: "data/nangang.json",
    national: "data/national.json", districts: "data/districts.json", rates: "data/rates.json", loans: "data/loans.json",
    permits: "data/permits.json", alerts: "data/alerts.json", news: "data/news.json",
    policies: "data/policies.json", repIndex: "data/reports/index.json",
  };
  const OPTIONAL = new Set(["rates", "loans", "permits", "alerts"]);
  const SCRIPTS = {
    chart: "vendor/chart-4.4.4.umd.js",
    research: "research.js?v=20261230b",
    outlook: "outlook.js?v=20261229",
  };
  const BASE_TITLE = document.title;
  const VIEWS = {
    overview: { needs: ["overview"], render: renderOverview },
    budget: { title: "預算找房", needs: ["explore", "rates"], render: (q) => ExploreView.renderBudget(q, state.data.rates), always: true },
    rank: { title: "建案排行", needs: ["explore"], render: (q) => ExploreView.renderRank(q), always: true },
    project: { title: "中研硯", needs: ["project", "nangang", "rates", "alerts"], scripts: ["chart"], render: () => { renderAlerts(); renderProject(); } },
    nangang: { title: "南港", needs: ["nangang", "project", "explore"], scripts: ["chart"], render: renderNangang },
    market: { title: "縣市走勢", needs: ["national", "districts"], scripts: ["chart"], render: renderMarket },
    rates: { title: "利率・政策", needs: ["rates", "loans", "permits", "policies"], scripts: ["chart"], render: renderRates },
    news: { title: "新聞", needs: ["news"], render: renderNews },
    reports: { title: "日週月報", needs: ["repIndex"], render: renderReports },
    research: { title: "解約潮專題", needs: [], scripts: ["chart", "research"], render: () => window.ResearchView?.onShow(), always: true },
    outlook: { title: "房仲怎麼看", needs: [], scripts: ["outlook"], render: () => window.OutlookView?.onShow(), always: true },
    method: { title: "分析方法", needs: [], render: () => {} },
  };
  const kit = { esc, num, int, fmtPct, renderTable };
  const pending = {};
  const loadedScripts = {};
  const rendered = new Set();
  const load = (key) => (pending[key] ??= getJSON(SOURCES[key])
    .catch((e) => { if (OPTIONAL.has(key)) return null; delete pending[key]; throw e; })
    .then((d) => {
      state.data[key] = d;
      if (key === "explore") ExploreView.init(kit, d);
    }));
  const loadScript = (key) => (loadedScripts[key] ??= new Promise((resolve, reject) => {
    if ((key === "chart" && typeof Chart !== "undefined")
        || (key === "research" && window.ResearchView)
        || (key === "outlook" && window.OutlookView)) {
      resolve();
      return;
    }
    const s = document.createElement("script");
    s.src = SCRIPTS[key];
    s.onload = () => resolve();
    s.onerror = () => { delete loadedScripts[key]; reject(new Error(`${SCRIPTS[key]} 載入失敗`)); };
    document.head.appendChild(s);
  }));

  let current = null;
  async function showView(hash) {
    const [name, query = ""] = hash.split("?");
    const v = VIEWS[name] ? name : "overview";
    const changed = v !== current;
    current = v;
    const view = VIEWS[v];
    document.title = view.title ? `${view.title}｜台灣房價真相` : BASE_TITLE;
    $$("section.view").forEach((s) => s.classList.toggle("active", s.id === `view-${v}`));
    $$("#tabs a").forEach((a) => {
      const on = a.dataset.view === v;
      a.classList.toggle("active", on);
      if (on) { a.setAttribute("aria-current", "page"); a.parentElement.scrollLeft = a.offsetLeft - 60; } else a.removeAttribute("aria-current");
    });
    if (changed) window.scrollTo({ top: 0, behavior: "instant" });
    try {
      await Promise.all([
        ...view.needs.map(load),
        ...(view.scripts || []).map(loadScript),
      ]);
      if (current !== v) return;
      $(`#view-${v} .load-error`)?.remove();
      if (view.always || !rendered.has(v)) {
        view.render(new URLSearchParams(query));
        rendered.add(v);
      }
      Object.values(charts).forEach((c) => c?.resize?.());
    } catch (e) {
      console.error(e);
      const box = $(`#view-${v}`);
      if (!$(".load-error", box)) box.insertAdjacentHTML("afterbegin", `<div class="card load-error">資料載入失敗（${esc(e.message)}）。請重新整理頁面。</div>`);
    }
  }

  window.addEventListener("hashchange", () => {
    if (location.hash === "#main" && current) return;
    showView(location.hash.slice(1));
  });

  // ---------- views ----------
  function renderAlerts() {
    $("#ov-alerts").innerHTML = (state.data.alerts || []).map((a) => `
      <a class="alert ${esc(a.level || "info")}" href="${esc(a.href || "#overview")}">
        <span class="pill">${esc(a.tag)}</span><span>${esc(a.text)}</span>
      </a>`).join("");
  }

  function renderOverview() {
    const { meta, overview: ov } = state.data;
    if (!ov) return;
    const ssrKey = `${meta.updated || ""}|${ov.latest || ""}`;
    const ssr = $("#view-overview")?.dataset.ssr === ssrKey;
    ExploreView.renderHome(ov, kit, () => load("explore"), ssr);
    if (ssr) return;
    if (ov.thermometer) {
      renderThermoCard($("#thermo-nat"), "全台房市溫度計", ov.thermometer.national);
      renderThermoCard($("#thermo-ng"), "南港房市溫度計", ov.thermometer.nangang);
    }
    if (ov.project && ov.project.ref_price != null) {
      $("#hm-project").textContent = `參考價 ${num(ov.project.ref_price, 1)} 萬/坪，已揭露 ${int(ov.project.sold)} 戶。逐戶銷控表、樓層價差、鑑價壓力試算。`;
    }
    renderNewsList($("#ov-news"), ov.news || [], (meta.updated || "").slice(0, 10));
  }

  function renderProjectMatrix(pj) {
    const mx = pj.matrix;
    const box = $("#pj-matrix");
    if (!mx || !mx.wings?.length) {
      box.innerHTML = `<div class="skeleton">尚無棟別資料</div>`;
      return;
    }
    const vals = Object.values(mx.cells || {}).filter((c) => !c.cancel).map((c) => c.unit);
    const p25 = vals.length ? [...vals].sort((a, b) => a - b)[Math.floor(vals.length * 0.25)] : 95;
    const p75 = vals.length ? [...vals].sort((a, b) => a - b)[Math.floor(vals.length * 0.75)] : 105;
    const bgFor = (u) => u >= p75 ? "hsl(14 75% 91%)" : u <= p25 ? "hsl(184 45% 93%)" : "hsl(36 72% 92%)";

    $("#pj-matrix-sub").textContent = `已揭露 ${Object.keys(mx.cells).length} 格（共 ${mx.wings.length} 棟 × ${mx.floors.length} 樓層）`;
    const head = `<tr><th scope="col">樓層</th>${mx.wings.map((w) => `<th scope="col">${esc(w)} 棟</th>`).join("")}</tr>`;
    const body = mx.floors.map((fl) => {
      const tds = mx.wings.map((w) => {
        const c = mx.cells[`${w}-${fl}`];
        if (!c) return `<td><div class="cell empty">未揭露</div></td>`;
        const tags = [...(c.tags || []), ...(c.cancel ? ["解約"] : [])];
        const tip = `${c.unitno}｜${c.date}｜${c.rooms}房 ${num(c.area, 1)}坪｜總價 ${int(c.price)}萬${c.park ? `（含車位${int(c.park)}萬）` : ""}${c.note ? `｜${c.note}` : ""}`;
        return `<td><div class="cell sold${c.cancel ? " cancel" : ""}" style="background:${bgFor(c.unit)}" title="${esc(tip)}">
          <div class="cu">${num(c.unit, 1)}<small>萬</small></div>
          <div class="cm">${int(c.price)}萬 · ${num(c.area, 1)}坪 · ${c.date.slice(2, 7).replace("-", "/")}</div>
          ${tags.length ? `<div class="ct">${tags.map((t) => `<span>${esc(t)}</span>`).join("")}</div>` : ""}
        </div></td>`;
      }).join("");
      return `<tr><th scope="row" class="fl-lbl">${fl}F</th>${tds}</tr>`;
    }).join("");
    box.innerHTML = `<table class="matrix"><thead>${head}</thead><tbody>${body}</tbody></table>`;
  }

  function renderProject() {
    const { project: pj, nangang: ng, rates } = state.data;
    const info = pj.info;
    const st = pj.stats || {};
    $("#pj-title").textContent = `${info.name}（${info.district} ${info.address_hint}）`;
    $("#pj-lede").textContent = `基地規劃 ${info.floors}、共 ${info.total_units} 戶（住家 ${info.residential_units} 戶）、公設比 ${info.public_ratio}、坪數 ${info.unit_sizes}，預計完工 ${info.expected_completion}。`;

    $("#pj-kpis").innerHTML = [
      { k: "權狀參考價（近12月）", v: `${num(pj.ref_price, 1)}<small>萬/坪</small>`, d: `純住宅淨化 ${num(pj.ref_clean, 1)} · 全期 ${num(st.median, 1)} 萬` },
      { k: `室內實坪單價（扣${info.public_ratio}公設）`, v: `${num(pj.real_ping_unit, 1)}<small>萬/實坪</small>`, d: `區間 ${num(st.min, 1)}–${num(st.max, 1)} 萬/權狀坪` },
      { k: "實登有效戶數", v: `${int(pj.sold)}<small>/ ${info.residential_units} 戶</small>`, d: `去化率推估 ${num(pj.sold_ratio, 0)}% · 解約 ${int(pj.cancel)} 筆` },
      { k: "推估租金投報", v: pj.rental?.yield_project ? `${num(pj.rental.yield_project, 2)}<small>%</small>` : "—", d: pj.rental?.near_ping ? `周邊租金約 ${int(pj.rental.near_ping)} 元/坪/月` : "—" },
    ].map((x) => `<div class="card kpi"><div class="k">${x.k}</div><div class="v">${x.v}</div><div class="d">${x.d}</div></div>`).join("");

    // Dedicated outer-Nangang peer table (including cross-border Xizhi-Hengke)
    renderTable($("#pj-outer-peers"), [
      { key: "zone_label", label: "層級", render: (r) => `<span class="tag z-${esc(r.zone || "outer")}">${esc(r.zone_label)}</span>` },
      { key: "name", label: "建案", render: (r) => `<b>${esc(r.name)}</b>${r.mine ? ` <span class="tag terra">追蹤案</span>` : ""}` },
      { key: "addr", label: "路段位置", render: (r) => esc((r.addr || "").replace(/^臺北市南港區|^新北市汐止區/, "")) },
      { key: "median", label: "全期中位(萬)", num: true, render: (r) => `<b>${num(r.median, 1)}</b>` },
      { key: "vs_mine", label: "相對中研硯", num: true, render: (r) => (r.mine ? `<span class="tag teal">基準</span>` : fmtPct(r.vs_mine)) },
      { key: "min", label: "單價區間", num: true, render: (r) => `${num(r.min, 0)}–${num(r.max, 0)}` },
      { key: "n", label: "筆數", num: true, render: (r) => int(r.n) },
      { key: "area", label: "坪數中位", num: true, render: (r) => num(r.area, 1) },
      { key: "price", label: "總價中位(萬)", num: true, render: (r) => int(r.price) },
      { key: "last", label: "最新成交", render: (r) => fmtDate(r.last) },
    ], pj.outer_peers || ng.outer_peers || [], {
      defaultSort: "last",
      rowClass: (r) => (r.mine ? "mine" : ""),
    });

    renderProjectMatrix(pj);
    renderSignals($("#pj-signals"), pj.signals);

    // Scatter vs Outer-Nangang & Mid-Nangang monthly medians (no longer distorted by 164萬 南港之星)
    const recs = pj.records || [];
    const firstM = recs.length ? recs[0].date.slice(0, 7) : ng.months.slice(-18)[0];
    const startIdx = Math.max(0, ng.months.indexOf(firstM) - 2);
    const months = ng.months.slice(startIdx);
    const outerPre = ng.zones?.outer?.monthly_presale?.median?.slice(startIdx) || ng.monthly.presale.median.slice(startIdx);
    const midPre = ng.zones?.mid?.monthly_presale?.median?.slice(startIdx);

    const validPts = recs.filter((r) => !r.cancel).map((r) => ({ x: r.date.slice(0, 7), y: r.unit, rec: r }));
    const cancelPts = recs.filter((r) => r.cancel).map((r) => ({ x: r.date.slice(0, 7), y: r.unit, rec: r }));

    makeChart("pj-scatter", {
      type: "line",
      data: {
        labels: months,
        datasets: [
          {
            type: "scatter", label: `${info.name} 成交`, data: validPts,
            backgroundColor: COLORS.terra, borderColor: "#fff", borderWidth: 1.5, pointRadius: 6, pointHoverRadius: 8,
          },
          ...(cancelPts.length ? [{
            type: "scatter", label: "解約", data: cancelPts,
            backgroundColor: COLORS.bad, pointStyle: "crossRot", pointRadius: 8, borderWidth: 2, borderColor: COLORS.bad,
          }] : []),
          {
            label: "南港外圍預售月中位數", data: outerPre, borderColor: COLORS.teal, backgroundColor: "transparent",
            tension: 0.25, spanGaps: true, borderWidth: 2.4, pointRadius: 3,
          },
          ...(midPre ? [{
            label: "南港中段預售參考線", data: midPre, borderColor: COLORS.slate, borderDash: [5, 4],
            backgroundColor: "transparent", tension: 0.25, spanGaps: true, borderWidth: 1.6, pointRadius: 0,
          }] : []),
          {
            label: `開價下緣 (${info.list_price_low}萬)`, data: months.map(() => info.list_price_low),
            borderColor: COLORS.gold, borderDash: [6, 4], borderWidth: 1.4, pointRadius: 0, fill: false,
          },
          {
            label: `開價上緣 (${info.list_price_high}萬)`, data: months.map(() => info.list_price_high),
            borderColor: COLORS.gold, borderDash: [6, 4], borderWidth: 1.4, pointRadius: 0, fill: "-1",
            backgroundColor: "rgba(199, 141, 28, 0.08)",
          },
        ],
      },
      options: {
        ...baseLineOpts("萬/坪"),
        plugins: {
          ...baseLineOpts("萬/坪").plugins,
          tooltip: {
            callbacks: {
              label(ctx) {
                const raw = ctx.raw;
                if (raw && raw.rec) {
                  const r = raw.rec;
                  const t = r.tags?.length ? ` [${r.tags.join("/")}]` : "";
                  return `${r.date} ${r.unitno || ""} · ${num(r.unit, 1)} 萬/坪（總價 ${num(r.price, 0)} 萬 / ${num(r.area, 1)} 坪）${t}`;
                }
                return `${ctx.dataset.label}: ${num(ctx.parsed.y, 1)} 萬/坪`;
              },
            },
          },
        },
      },
    });

    makeChart("pj-floor", {
      type: "bar",
      data: {
        labels: (pj.by_floor || []).map((x) => `${x.floor}F (${x.n})`),
        datasets: [{ label: "中位數（萬/坪）", data: (pj.by_floor || []).map((x) => x.median), backgroundColor: COLORS.teal, borderRadius: 6 }],
      },
      options: baseBarOpts("萬/坪"),
    });

    // Compare chart with Gross vs Real-Ping toggle (now tiered!)
    const drawCompare = () => {
      const c = pj.compare || {};
      const isReal = state.pjCmpMode === "real";
      const items = isReal ? [
        { l: `${info.name}（扣37%公設）`, v: c.real_ping_project, col: COLORS.terra },
        { l: "中研院周邊新成屋實坪", v: c.real_ping_near_new, col: "#3d8b8c" },
        { l: "中研院周邊中古大樓實坪", v: c.real_ping_near_used, col: COLORS.slate },
        { l: "南港全區中古大樓實坪", v: c.real_ping_ng_used, col: "#244d5c" },
      ] : [
        { l: info.name, v: pj.ref_price, col: COLORS.terra },
        { l: "南港外圍預售（同級）", v: c.outer_presale_12m, col: COLORS.teal },
        { l: "跨溪橫科預售（新北）", v: c.border_presale_12m, col: COLORS.gold },
        { l: "中研院周邊新成屋", v: c.near_new_12m, col: "#3d8b8c" },
        { l: "中研院周邊中古大樓", v: c.near_used_clean_12m || c.near_used_12m, col: COLORS.slate },
        { l: "南港中段預售（參考）", v: c.mid_presale_12m, col: "#4a7380" },
        { l: "南港核心蛋黃（跨級參考）", v: c.core_presale_12m, col: "#244d5c" },
      ];
      const filtered = items.filter((x) => x.v != null);
      makeChart("pj-compare", {
        type: "bar",
        data: {
          labels: filtered.map((x) => x.l),
          datasets: [{ label: isReal ? "萬/實坪" : "萬/坪", data: filtered.map((x) => x.v), backgroundColor: filtered.map((x) => x.col), borderRadius: 6 }],
        },
        options: {
          responsive: true, maintainAspectRatio: false, indexAxis: "y",
          plugins: { legend: { display: false } },
          scales: {
            x: { grid: { color: COLORS.grid }, title: { display: true, text: isReal ? "萬/室內實坪" : "萬/權狀坪" } },
            y: { grid: { display: false } },
          },
        },
      });
      $("#pj-cmp-note").textContent = isReal
        ? "實坪單價 = 扣車位房價 ÷（主建物＋附屬建物含陽台）；中研硯依公設比 37% 換算。"
        : "將南港外圍同級、跨溪新北橫科、中段與車站核心蛋黃明確分層，避免跨級誤判。";
    };
    drawCompare();
    $$("#pj-cmp-mode button").forEach((b) => b.addEventListener("click", () => {
      state.pjCmpMode = b.dataset.v;
      setPressed("#pj-cmp-mode button", b);
      drawCompare();
    }));

    renderTable($("#pj-rooms"), [
      { key: "rooms", label: "房數", render: (r) => `${esc(r.rooms)} 房` },
      { key: "n", label: "筆數", num: true, render: (r) => int(r.n) },
      { key: "area", label: "坪數中位", num: true, render: (r) => `${num(r.area, 1)} 坪` },
      { key: "unit", label: "單價中位", num: true, render: (r) => `${num(r.unit, 1)} 萬` },
      { key: "price", label: "總價中位", num: true, render: (r) => `${num(r.price, 0)} 萬` },
    ], pj.by_rooms || []);

    $("#pj-info").innerHTML = `
      <table style="width:100%">
        <tr><td>位置</td><td>${esc(info.district)} ${esc(info.address_hint)}</td></tr>
        <tr><td>規劃</td><td>${esc(info.floors)}，${info.total_units} 戶（住家 ${info.residential_units} 戶），車位 ${info.parking} 個</td></tr>
        <tr><td>坪數 / 公設比</td><td>${esc(info.unit_sizes)} / ${esc(info.public_ratio)}</td></tr>
        <tr><td>開價區間</td><td>${info.list_price_low}–${info.list_price_high} 萬/坪</td></tr>
        <tr><td>預計完工</td><td>${esc(info.expected_completion)}</td></tr>
      </table>
      <p class="note">${(info.links || []).map((l) => `<a href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.title)} ↗</a>`).join("　·　")}</p>`;

    renderTable($("#pj-records"), [
      { key: "date", label: "交易日" },
      { key: "unitno", label: "棟/戶" },
      { key: "floor", label: "樓層", num: true, render: (r) => (r.floor ? `${r.floor}F` : "—") },
      { key: "rooms", label: "房", num: true },
      { key: "area", label: "坪數(扣車)", num: true, render: (r) => num(r.area, 2) },
      { key: "unit", label: "單價(萬/坪)", num: true, render: (r) => `<b>${num(r.unit, 1)}</b>` },
      { key: "price", label: "總價(萬)", num: true, render: (r) => int(r.price) },
      { key: "park", label: "車位(萬)", num: true, render: (r) => (r.park ? int(r.park) : "—") },
      { key: "note", label: "備註標籤", render: (r) => (r.tags?.length ? r.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join(" ") : "—") },
      { key: "cancel", label: "狀態", render: (r) => (r.cancel ? `<span class="tag bad">${esc(r.cancel)}</span>` : `<span class="tag teal">有效</span>`) },
    ], recs, { defaultSort: "date", asc: false });

    setupCalculator(pj, rates);
  }

  function setupCalculator(pj, rates) {
    const key = "tw_presale_my_unit_v1";
    const lastRate = rates?.rate?.filter((x) => x != null).slice(-1)[0] || 2.35;
    const saved = JSON.parse(localStorage.getItem(key) || "null") || {
      price: 2150, area: 21.5, park: 0, ltv: 75, years: 30, rate: Number(lastRate.toFixed(3)),
    };
    const ids = ["price", "area", "park", "ltv", "years", "rate"];
    ids.forEach((k) => { const inp = $(`#c-${k}`); if (inp) inp.value = saved[k]; });
    const calc = () => {
      const v = Object.fromEntries(ids.map((k) => [k, parseFloat($(`#c-${k}`).value) || 0]));
      localStorage.setItem(key, JSON.stringify(v));
      const total = v.price + v.park;
      const myUnit = v.area > 0 ? v.price / v.area : 0;
      const pubRatio = pj.info?.public_ratio_num || 0.37;
      const myRealUnit = myUnit ? myUnit / (1 - pubRatio) : 0;
      const ref = pj.ref_price || myUnit;
      const est = v.area * ref + v.park;
      const pnl = est - total;
      const pnlPct = total > 0 ? (pnl / total) * 100 : 0;

      const loan = total * (v.ltv / 100);
      const r = v.rate / 100 / 12;
      const n = v.years * 12;
      const pmt = r > 0 && n > 0 ? (loan * 10000 * r * Math.pow(1 + r, n)) / (Math.pow(1 + r, n) - 1) : 0;
      const rUp = (v.rate + 0.25) / 100 / 12;
      const pmtUp = rUp > 0 && n > 0 ? (loan * 10000 * rUp * Math.pow(1 + rUp, n)) / (Math.pow(1 + rUp, n) - 1) : 0;

      const bench = pj.compare?.near_new_12m || pj.compare?.near_used_clean_12m || pj.compare?.near_used_12m;
      const appr = bench ? v.area * bench + v.park : null;
      const gap = appr != null ? Math.max(0, loan - appr * (v.ltv / 100)) : null;

      const rentPing = pj.rental?.near_ping || pj.rental?.nangang_ping;
      const estRent = rentPing && v.area > 0 ? Math.round(rentPing * v.area) : null;
      const grossYield = estRent && total > 0 ? (estRent * 12) / (total * 10000) * 100 : null;
      const rentCover = estRent && pmt > 0 ? (estRent / pmt) * 100 : null;

      $("#calc-out").innerHTML = [
        { k: "我的買進單價", v: `${num(myUnit, 1)} 萬/坪`, d: `實坪約 ${num(myRealUnit, 1)} 萬（vs 參考價 ${fmtPct(myUnit ? (ref / myUnit - 1) * 100 : null)}）` },
        { k: "估計帳面損益", v: `${pnl >= 0 ? "+" : ""}${int(pnl)} 萬`, d: `估計市值 ${int(est)} 萬（${fmtPct(pnlPct)}）` },
        { k: `月付金（貸 ${int(loan)} 萬）`, v: `${int(pmt)} 元/月`, d: `若再升息 1 碼：${int(pmtUp)} 元（+${int(pmtUp - pmt)}）` },
        { k: "鑑價不足壓力測試", v: gap != null ? (gap > 0 ? `可能補 ${int(gap)} 萬` : "無明顯缺口") : "—", d: bench ? `以周邊成屋 ${num(bench, 1)} 萬/坪鑑價` : "樣本不足" },
        { k: "預估出租行情", v: estRent ? `${int(estRent)} 元/月` : "—", d: grossYield ? `毛投報 ${num(grossYield, 2)}% · 可抵 ${num(rentCover, 0)}% 月付金` : "無周邊租金樣本" },
      ].map((x) => `<div><div class="k">${x.k}</div><div class="v">${x.v}</div><div class="d">${x.d}</div></div>`).join("");
    };
    ids.forEach((k) => $(`#c-${k}`).addEventListener("input", calc));
    calc();
  }

  function renderNangang() {
    const ng = state.data.nangang;
    const k = ng.kpi;
    const r = ng.rental || {};
    const zs = ng.zones || {};
    const gaps = ng.zone_gaps || {};

    const town = ExploreView.townById("115");
    if (town?.p && town.same && Math.abs(town.p.y - town.same.v) >= 5) {
      const el = $("#ng-truth");
      el.hidden = false;
      el.innerHTML = `<b>南港預售真的一年變動 ${town.p.y > 0 ? "+" : ""}${num(town.p.y, 1)}% 嗎？</b><p>同一建案前後期相比，中位數是 ${town.same.v > 0 ? "+" : ""}${num(town.same.v, 1)}%（${int(town.same.n)} 案）。差距主要來自這一年成交的建案不同。<a href="insight/price-truth.html">看全台拆解</a></p>`;
    }

    // 3-tier Nangang zone cards
    const zoneOrder = [
      { key: "outer", badge: "中研硯所屬", gapText: gaps.outer_vs_core != null ? `比核心蛋黃便宜 ${Math.abs(gaps.outer_vs_core).toFixed(1)}%` : "" },
      { key: "mid", badge: "中段次核心", gapText: gaps.mid_vs_core != null ? `比核心蛋黃便宜 ${Math.abs(gaps.mid_vs_core).toFixed(1)}%` : "" },
      { key: "core", badge: "車站・經貿", gapText: "南港最高價帶（南港之星／衡岄等）" },
    ];
    $("#ng-zones").innerHTML = zoneOrder.map(({ key, badge, gapText }) => {
      const z = zs[key];
      if (!z) return "";
      const p = z.kpi.presale, u = z.kpi.used;
      return `<div class="card zone-card ${key}">
        <div class="zh"><h3 style="margin:0">${esc(z.label)}</h3><span class="tag z-${key}">${badge}</span></div>
        <div class="zsub">${esc(z.sub)}</div>
        <div class="zprice">${num(p.m12, 1)}<small>萬/坪（預售近12月）</small></div>
        <div class="zmeta">
          <div>預售 ${int(p.n12)} 筆 · 價年增 ${fmtPct(p.yoy)} · 量年增 ${fmtPct(p.n_yoy)}</div>
          <div>純中古大樓 <b>${num(u.clean_m12 || u.m12, 1)} 萬/坪</b>（${int(u.clean_n12 || u.n12)} 筆）</div>
          <div style="color:var(--ink-3)">${esc(gapText)}</div>
        </div>
      </div>`;
    }).join("");

    const zOut = zs.outer?.kpi?.presale || k.presale;
    $("#ng-kpis").innerHTML = [
      { k: "南港外圍預售（同級）", v: `${num(zOut.m12, 1)}<small>萬/坪</small>`, d: `${int(zOut.n12)} 筆 · 跨溪新北橫科 ${num(gaps.border_presale_12m, 1)} 萬` },
      { k: "南港全區預售（含核心）", v: `${num(k.presale.m12, 1)}<small>萬/坪</small>`, d: `${int(k.presale.n12)} 筆 · 年變動 ${fmtPct(k.presale.yoy)}` },
      { k: "南港大樓租金 / 投報", v: r.nangang_ping ? `${int(r.nangang_ping)}<small>元/坪</small>` : "—", d: `中研院周邊 ${int(r.near_ping)} 元/坪 · 中研硯投報 ${num(r.yield_project, 2)}%` },
      { k: "南港近 12 月解約", v: `${int(ng.cancel_12m)}<small>筆</small>`, d: `開放資料快照，實際可能更多（歷年揭露 ${int((ng.cancels || []).length)} 筆）` },
    ].map((x) => `<div class="card kpi"><div class="k">${x.k}</div><div class="v">${x.v}</div><div class="d">${x.d}</div></div>`).join("");

    const drawMain = () => {
      const isQ = state.ngGran === "q";
      const scope = state.ngZScope;
      const z = scope === "all" ? null : zs[scope];
      const labels = isQ ? ng.quarters : ng.months;
      let datasets = [];
      if (!z) {
        const src = isQ ? ng.quarterly : ng.monthly;
        datasets = [
          { type: "line", label: "全南港預售", data: src.presale.median, borderColor: COLORS.terra, yAxisID: "y", tension: 0.25, spanGaps: true, borderWidth: 2.4 },
          { type: "line", label: "全南港新成屋", data: src.new.median, borderColor: COLORS.gold, yAxisID: "y", tension: 0.25, spanGaps: true, borderWidth: 1.8 },
          { type: "line", label: "全南港中古", data: src.used.median, borderColor: COLORS.teal, yAxisID: "y", tension: 0.25, spanGaps: true, borderWidth: 2 },
          { type: "bar", label: "預售成交筆數", data: src.presale.count, backgroundColor: "rgba(209, 84, 46, 0.22)", yAxisID: "y1", borderRadius: 4 },
        ];
      } else if (isQ) {
        datasets = [
          { type: "line", label: `${z.label}預售`, data: z.quarterly.presale.median, borderColor: COLORS.terra, yAxisID: "y", tension: 0.25, spanGaps: true, borderWidth: 2.6 },
          { type: "line", label: `${z.label}新成屋`, data: z.quarterly.new.median, borderColor: COLORS.gold, yAxisID: "y", tension: 0.25, spanGaps: true, borderWidth: 1.8 },
          { type: "line", label: `${z.label}中古`, data: z.quarterly.used.median, borderColor: COLORS.teal, yAxisID: "y", tension: 0.25, spanGaps: true, borderWidth: 2 },
          { type: "bar", label: `${z.label}預售筆數`, data: z.quarterly.presale.count, backgroundColor: "rgba(209, 84, 46, 0.24)", yAxisID: "y1", borderRadius: 4 },
        ];
      } else {
        datasets = [
          { type: "line", label: `${z.label}預售月中位數`, data: z.monthly_presale.median, borderColor: COLORS.terra, yAxisID: "y", tension: 0.25, spanGaps: true, borderWidth: 2.4 },
          { type: "bar", label: `${z.label}預售筆數`, data: z.monthly_presale.count, backgroundColor: "rgba(209, 84, 46, 0.24)", yAxisID: "y1", borderRadius: 4 },
        ];
      }
      makeChart("ng-chart", { data: { labels, datasets }, options: dualAxisOpts("萬/坪", "筆數") });
      const scopeName = !z ? "全南港" : `${z.label}（${z.sub}）`;
      const coverage = ng.zone_coverage;
      const coverageNote = coverage?.presale_n12 > 0
        ? ` 近 12 月全區預售 ${int(coverage.presale_n12)} 筆，其中 ${int(coverage.unknown_presale_n12)} 筆未分類；未分類只計入全區。`
        : "";
      $("#ng-note").textContent = `${scopeName} · ` + (isQ
        ? "季中位數可平滑單月案量波動；最新一季因申報時間差筆數尚未完整。"
        : `月資料自 ${ng.incomplete_from} 起受 30 日申報期影響，筆數偏低屬正常現象。`) + coverageNote;
    };
    drawMain();
    $$("#ng-zscope button").forEach((b) => b.addEventListener("click", () => {
      state.ngZScope = b.dataset.v;
      setPressed("#ng-zscope button", b);
      drawMain();
    }));
    $$("#ng-gran button").forEach((b) => b.addEventListener("click", () => {
      state.ngGran = b.dataset.v;
      setPressed("#ng-gran button", b);
      drawMain();
    }));

    // 3-tier quarterly comparison chart
    makeChart("ng-near", {
      type: "line",
      data: {
        labels: ng.quarters,
        datasets: [
          { label: "核心蛋黃預售（車站/經貿）", data: zs.core?.quarterly.presale.median, sampleCounts: zs.core?.quarterly.presale.count, borderColor: COLORS.slate, borderDash: [5, 4], tension: 0.25, spanGaps: true, borderWidth: 2 },
          { label: "中段・重陽預售", data: zs.mid?.quarterly.presale.median, sampleCounts: zs.mid?.quarterly.presale.count, borderColor: COLORS.teal, tension: 0.25, spanGaps: true, borderWidth: 2 },
          { label: "南港外圍預售（中研/舊莊/成福）", data: zs.outer?.quarterly.presale.median, sampleCounts: zs.outer?.quarterly.presale.count, borderColor: COLORS.terra, tension: 0.25, spanGaps: true, borderWidth: 2.6 },
          { label: "南港外圍中古", data: zs.outer?.quarterly.used.median, sampleCounts: zs.outer?.quarterly.used.count, borderColor: COLORS.gold, borderDash: [3, 3], tension: 0.25, spanGaps: true, borderWidth: 1.8 },
        ],
      },
      options: baseLineOpts("萬/坪", zoneSampleNote),
    });

    makeChart("ng-cancel", {
      type: "bar",
      data: {
        labels: ng.months.slice(-24),
        datasets: [{ label: "解約筆數", data: ng.monthly.presale.cancel.slice(-24), backgroundColor: COLORS.bad, borderRadius: 4 }],
      },
      options: baseBarOpts("筆"),
    });

    // Rental & Indoor tables
    renderTable($("#ng-rental-tbl"), [
      { key: "area", label: "區域 / 類型" },
      { key: "ping", label: "月租單價(元/坪)", num: true, render: (x) => `<b>${int(x.ping)}</b>` },
      { key: "yield", label: "毛租金投報率", num: true, render: (x) => (x.yield != null ? `${num(x.yield, 2)}%` : "—") },
      { key: "n", label: "實登樣本", num: true, render: (x) => int(x.n) },
    ], [
      { area: "台北市大樓（整戶）", ping: r.taipei_ping, yield: null, n: r.n_taipei },
      { area: "南港區大樓（中古計）", ping: r.nangang_ping, yield: r.yield_ng_used, n: r.n_nangang_elev },
      { area: "南港區大樓（預售計）", ping: r.nangang_ping, yield: r.yield_ng_presale, n: r.n_nangang_elev },
      { area: "中研院周邊大樓（中研硯計）", ping: r.near_ping, yield: r.yield_project, n: r.n_near },
    ]);

    const ind = ng.indoor || {};
    const pj = state.data.project;
    renderTable($("#ng-indoor-tbl"), [
      { key: "seg", label: "類型" },
      { key: "real", label: "室內實坪單價(萬)", num: true, render: (x) => `<b>${num(x.real, 1)}</b>` },
      { key: "pub", label: "平均公設比", num: true, render: (x) => (x.pub != null ? `${num(x.pub, 1)}%` : "—") },
      { key: "n", label: "樣本數", num: true, render: (x) => int(x.n) },
    ], [
      { seg: `${pj.info.name}（預售推估）`, real: pj.real_ping_unit, pub: (pj.info.public_ratio_num || 0.37) * 100, n: pj.sold },
      { seg: "中研院周邊新成屋大樓", real: ind.near_new?.real_unit, pub: ind.near_new?.pub_ratio, n: ind.near_new?.n },
      { seg: "中研院周邊中古大樓", real: ind.near_used?.real_unit, pub: ind.near_used?.pub_ratio, n: ind.near_used?.n },
      { seg: "南港全區新成屋大樓", real: ind.nangang_new?.real_unit, pub: ind.nangang_new?.pub_ratio, n: ind.nangang_new?.n },
      { seg: "南港全區中古大樓", real: ind.nangang_used?.real_unit, pub: ind.nangang_used?.pub_ratio, n: ind.nangang_used?.n },
    ]);

    // Projects table with 1-click zone filter (defaults to 南港外圍＋橫科!)
    const drawProjects = () => {
      let rows = [];
      if (state.ngProjZ === "outer_plus") rows = ng.outer_peers || [];
      else if (state.ngProjZ === "all") rows = ng.projects || [];
      else rows = (ng.projects || []).filter((p) => p.zone === state.ngProjZ);
      renderTable($("#ng-projects"), [
        { key: "zone_label", label: "生活圈", render: (r) => `<span class="tag z-${esc(r.zone || "mid")}">${esc(r.zone_label || "—")}</span>` },
        { key: "name", label: "建案", render: (r) => `${esc(r.name)}${r.mine ? ` <span class="tag terra">追蹤案</span>` : ""}` },
        { key: "n", label: "有效筆", num: true, render: (r) => int(r.n) },
        { key: "n90", label: "近90日", num: true, render: (r) => int(r.n90) },
        { key: "cancel", label: "解約", num: true, render: (r) => (r.cancel ? `<span class="tag bad">${int(r.cancel)}</span>` : "0") },
        { key: "median", label: "中位單價", num: true, render: (r) => `<b>${num(r.median, 1)}</b>` },
        { key: "min", label: "區間", num: true, render: (r) => `${num(r.min, 0)}–${num(r.max, 0)}` },
        { key: "trend", label: "後期vs前期", num: true, render: (r) => fmtPct(r.trend) },
        { key: "area", label: "坪數中位", num: true, render: (r) => num(r.area, 1) },
        { key: "price", label: "總價中位(萬)", num: true, render: (r) => int(r.price) },
        { key: "last", label: "最新成交", render: (r) => fmtDate(r.last) },
      ], rows, {
        defaultSort: "last",
        rowClass: (r) => [r.mine ? "mine" : "", r.near ? "near" : ""].filter(Boolean).join(" "),
      });
    };
    drawProjects();
    $$("#ng-proj-z button").forEach((b) => b.addEventListener("click", () => {
      state.ngProjZ = b.dataset.v;
      setPressed("#ng-proj-z button", b);
      drawProjects();
    }));

    const projNames = [...new Set((ng.recent || []).map((r) => r.project).filter(Boolean))].sort();
    const sel = $("#ng-filter");
    const zsel = $("#ng-zfilter");
    sel.innerHTML = `<option value="">全部建案（${ng.recent.length} 筆）</option>` + projNames.map((n) => `<option value="${esc(n)}">${esc(n)}</option>`).join("");
    const drawRecent = () => {
      const f = sel.value, zf = zsel.value;
      const rows = (ng.recent || []).filter((r) => (!f || r.project === f) && (!zf || r.zone === zf));
      renderTable($("#ng-recent"), [
        { key: "date", label: "交易日" },
        { key: "zone_label", label: "生活圈", render: (r) => `<span class="tag z-${esc(r.zone || "mid")}">${esc(r.zone_label || "—")}</span>` },
        { key: "project", label: "建案" },
        { key: "unitno", label: "棟/戶" },
        { key: "floor", label: "樓層", num: true, render: (r) => (r.floor ? `${r.floor}F` : "—") },
        { key: "area", label: "坪數", num: true, render: (r) => num(r.area, 1) },
        { key: "unit", label: "單價", num: true, render: (r) => `<b>${num(r.unit, 1)}</b>` },
        { key: "price", label: "總價(萬)", num: true, render: (r) => int(r.price) },
        { key: "cancel", label: "備註", render: (r) => (r.cancel ? `<span class="tag bad">${esc(r.cancel)}</span>` : (r.tags?.length ? r.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join(" ") : "")) },
      ], rows, { defaultSort: "date", rowClass: (r) => (r.project === state.data.project.info.name ? "mine" : "") });
    };
    sel.addEventListener("change", drawRecent);
    zsel.addEventListener("change", drawRecent);
    drawRecent();

    renderTable($("#ng-cancels"), [
      { key: "date", label: "原交易日" },
      { key: "zone_label", label: "生活圈", render: (r) => `<span class="tag z-${esc(r.zone || "mid")}">${esc(r.zone_label || "—")}</span>` },
      { key: "project", label: "建案" },
      { key: "unitno", label: "棟/戶" },
      { key: "area", label: "坪數", num: true, render: (r) => num(r.area, 1) },
      { key: "unit", label: "原單價", num: true, render: (r) => num(r.unit, 1) },
      { key: "price", label: "原總價(萬)", num: true, render: (r) => int(r.price) },
      { key: "cancel", label: "解約情形", render: (r) => `<span class="tag bad">${esc(r.cancel)}</span>` },
    ], ng.cancels || [], { defaultSort: "date" });
  }

  function renderMarket() {
    const nat = state.data.national;
    const dist = state.data.districts;

    // 4-Quadrant scatter chart plugin (0% crosshairs + point labels + quadrant labels)
    const quadPlugin = {
      id: "quadPlugin",
      afterDatasetsDraw(chart) {
        const { ctx, chartArea: { left, right, top, bottom }, scales: { x, y } } = chart;
        const x0 = x.getPixelForValue(0), y0 = y.getPixelForValue(0);
        ctx.save();
        ctx.strokeStyle = "rgba(120,110,95,0.45)";
        ctx.setLineDash([5, 4]);
        ctx.lineWidth = 1.2;
        if (x0 >= left && x0 <= right) { ctx.beginPath(); ctx.moveTo(x0, top); ctx.lineTo(x0, bottom); ctx.stroke(); }
        if (y0 >= top && y0 <= bottom) { ctx.beginPath(); ctx.moveTo(left, y0); ctx.lineTo(right, y0); ctx.stroke(); }
        ctx.setLineDash([]);
        // Quadrant captions
        ctx.font = "600 12px 'Noto Sans TC', sans-serif";
        ctx.fillStyle = "rgba(100,95,85,0.55)";
        ctx.textAlign = "right"; ctx.fillText("價量齊揚（多頭）", right - 8, top + 16);
        ctx.textAlign = "left"; ctx.fillText("價漲量縮（高檔盤整）", left + 8, top + 16);
        ctx.textAlign = "left"; ctx.fillText("價跌量縮（降溫）", left + 8, bottom - 8);
        ctx.textAlign = "right"; ctx.fillText("價跌量增（修正築底）", right - 8, bottom - 8);
        // Point labels with edge-flip + simple collision avoidance (focus points always placed first)
        ctx.font = "500 11px 'Noto Sans TC', sans-serif";
        const allPts = [];
        chart.data.datasets.forEach((ds, di) => {
          const meta = chart.getDatasetMeta(di);
          meta.data.forEach((pt, idx) => {
            const raw = ds.data[idx];
            if (raw?.name) allPts.push({ x: pt.x, y: pt.y, name: raw.name, focus: !!raw.focus });
          });
        });
        allPts.sort((a, b) => Number(b.focus) - Number(a.focus));
        const placed = [
          { x1: left, y1: top, x2: left + 140, y2: top + 24 },
          { x1: right - 140, y1: top, x2: right, y2: top + 24 },
          { x1: left, y1: bottom - 22, x2: left + 120, y2: bottom },
          { x1: right - 140, y1: bottom - 22, x2: right, y2: bottom },
        ];
        const hits = (b) => placed.some((p) => !(b.x2 < p.x1 || b.x1 > p.x2 || b.y2 < p.y1 || b.y1 > p.y2));
        for (const p of allPts) {
          const w = ctx.measureText(p.name).width + 4;
          const h = 13;
          const candidates = [
            { dx: 8, dy: 4, align: "left" },
            { dx: -8, dy: 4, align: "right" },
            { dx: 8, dy: -8, align: "left" },
            { dx: 8, dy: 15, align: "left" },
            { dx: -8, dy: -8, align: "right" },
          ];
          for (const c of candidates) {
            const tx = p.x + c.dx, ty = p.y + c.dy;
            const x1 = c.align === "left" ? tx : tx - w;
            const box = { x1, y1: ty - h + 2, x2: x1 + w, y2: ty + 2 };
            if (box.x1 < left + 2 || box.x2 > right - 2 || box.y1 < top + 2 || box.y2 > bottom - 2) continue;
            if (!hits(box) || p.focus) {
              ctx.fillStyle = p.focus ? COLORS.terra : "#2c3d42";
              ctx.textAlign = c.align;
              ctx.fillText(p.name, tx, ty);
              placed.push(box);
              break;
            }
          }
        }
        ctx.restore();
      },
    };

    const drawQuad = () => {
      let pts = [];
      if (state.mkQMode === "city") {
        pts = (nat.league || [])
          .filter((r) => r.presale.n >= 30 && r.presale.yoy != null && r.presale.n_yoy != null)
          .map((r) => ({ x: Math.max(-80, Math.min(120, r.presale.n_yoy)), y: r.presale.yoy, realX: r.presale.n_yoy,
                         name: r.city, med: r.presale.median, n: r.presale.n, focus: r.city === "臺北市" || r.city === "全國" }));
      } else {
        const cls = state.mkQMode === "dist_used" ? "used" : "presale";
        pts = (dist.rows || [])
          .filter((r) => r[cls].n >= 10 && r[cls].yoy != null && r[cls].n_yoy != null)
          .map((r) => ({ x: Math.max(-80, Math.min(120, r[cls].n_yoy)), y: r[cls].yoy, realX: r[cls].n_yoy,
                         name: r.dist, med: r[cls].median, n: r[cls].n, focus: r.dist === state.data.meta.district }));
      }
      makeChart("mk-quad", {
        type: "scatter",
        data: {
          datasets: [
            { label: "其他區域", data: pts.filter((p) => !p.focus), backgroundColor: COLORS.teal, pointRadius: 6, pointHoverRadius: 8 },
            { label: "關注區域", data: pts.filter((p) => p.focus), backgroundColor: COLORS.terra, borderColor: "#fff", borderWidth: 2, pointRadius: 9, pointHoverRadius: 11 },
          ],
        },
        plugins: [quadPlugin],
        options: {
          responsive: true, maintainAspectRatio: false,
          plugins: {
            legend: { position: "bottom" },
            tooltip: {
              callbacks: {
                label(ctx) {
                  const p = ctx.raw;
                  return `${p.name}：單價 ${num(p.med, 1)} 萬（年增 ${p.y > 0 ? "+" : ""}${num(p.y, 1)}%）、量 ${int(p.n)} 筆（年增 ${p.realX > 0 ? "+" : ""}${num(p.realX, 1)}%）`;
                },
              },
            },
          },
          scales: {
            x: { grid: { color: COLORS.grid }, title: { display: true, text: "成交量年增率 (%)" } },
            y: { grid: { color: COLORS.grid }, title: { display: true, text: "單價中位數年增率 (%)" } },
          },
        },
      });
    };
    drawQuad();
    $$("#mk-qmode button").forEach((b) => b.addEventListener("click", () => {
      state.mkQMode = b.dataset.v;
      setPressed("#mk-qmode button", b);
      drawQuad();
    }));

    const cities = Object.keys(nat.cities || {});
    const sel = $("#mk-city");
    sel.innerHTML = cities.map((c) => `<option value="${esc(c)}" ${c === state.mkCity ? "selected" : ""}>${esc(c)}</option>`).join("");

    const drawCity = () => {
      const s = nat.cities[state.mkCity]?.[state.mkCls];
      if (!s) return;
      makeChart("mk-chart", {
        data: {
          labels: nat.months,
          datasets: [
            { type: "line", label: `${state.mkCity} 單價中位數`, data: s.median, borderColor: COLORS.teal, yAxisID: "y", tension: 0.2, spanGaps: true, borderWidth: 2.4 },
            { type: "bar", label: "成交筆數", data: s.count, backgroundColor: "rgba(30, 107, 115, 0.22)", yAxisID: "y1", borderRadius: 3 },
          ],
        },
        options: dualAxisOpts("萬/坪", "筆數"),
      });
    };
    sel.addEventListener("change", () => { state.mkCity = sel.value; drawCity(); });
    $$("#mk-cls button").forEach((b) => b.addEventListener("click", () => {
      state.mkCls = b.dataset.v;
      setPressed("#mk-cls button", b);
      drawCity();
    }));
    drawCity();

    $("#mk-window").textContent = `${nat.league_window?.[0]} ~ ${nat.league_window?.[1]}（近 12 個完整月 vs 前一年）`;
    const flatLeague = (nat.league || []).map((r) => ({
      city: r.city,
      p_med: r.presale.median, p_yoy: r.presale.yoy, p_n: r.presale.n, p_nyoy: r.presale.n_yoy,
      u_med: r.used.median, u_yoy: r.used.yoy, u_n: r.used.n,
    }));
    renderTable($("#mk-league"), [
      { key: "city", label: "縣市" },
      { key: "p_med", label: "預售中位", num: true, render: (r) => `<b>${num(r.p_med, 1)}</b>` },
      { key: "p_yoy", label: "預售價年增", num: true, render: (r) => fmtPct(r.p_yoy) },
      { key: "p_n", label: "預售筆數", num: true, render: (r) => int(r.p_n) },
      { key: "p_nyoy", label: "預售量年增", num: true, render: (r) => fmtPct(r.p_nyoy) },
      { key: "u_med", label: "中古中位", num: true, render: (r) => num(r.u_med, 1) },
      { key: "u_yoy", label: "中古價年增", num: true, render: (r) => fmtPct(r.u_yoy) },
      { key: "u_n", label: "中古筆數", num: true, render: (r) => int(r.u_n) },
    ], flatLeague, { defaultSort: "p_med", rowClass: (r) => (r.city === "臺北市" ? "mine" : "") });

    $("#mk-dwindow").textContent = `${dist.window?.[0]} ~ ${dist.window?.[1]}`;
    const flatDist = (dist.rows || []).map((r) => ({
      dist: r.dist,
      p_med: r.presale.median, p_yoy: r.presale.yoy, p_n: r.presale.n, p_nyoy: r.presale.n_yoy,
      n_med: r.new.median, u_med: r.used.median, u_yoy: r.used.yoy, premium: r.premium,
    }));
    renderTable($("#mk-dist"), [
      { key: "dist", label: "行政區" },
      { key: "p_med", label: "預售中位", num: true, render: (r) => `<b>${num(r.p_med, 1)}</b>` },
      { key: "p_yoy", label: "預售價年增", num: true, render: (r) => fmtPct(r.p_yoy) },
      { key: "p_n", label: "預售筆數", num: true, render: (r) => int(r.p_n) },
      { key: "p_nyoy", label: "預售量年增", num: true, render: (r) => fmtPct(r.p_nyoy) },
      { key: "n_med", label: "新成屋中位", num: true, render: (r) => num(r.n_med, 1) },
      { key: "u_med", label: "中古中位", num: true, render: (r) => num(r.u_med, 1) },
      { key: "premium", label: "預售溢價", num: true, render: (r) => fmtPct(r.premium) },
    ], flatDist, { defaultSort: "p_med", rowClass: (r) => (r.dist === state.data.meta.district ? "mine" : "") });
  }

  function renderRates() {
    const { rates: rt, loans, permits, policies: pol } = state.data;
    const kpis = [];
    if (rt && rt.months?.length) {
      const n = rt.months.length;
      const lastR = rt.rate[n - 1], prevR = rt.rate[n - 2];
      const lastA = rt.amount[n - 1], yoyA = rt.amount[n - 13];
      kpis.push(
        { k: `五大銀行房貸利率 (${rt.months[n - 1]})`, v: `${num(lastR, 3)}<small>%</small>`, d: `較前月 ${(lastR - prevR) >= 0 ? "+" : ""}${num(lastR - prevR, 3)} 個百分點` },
        { k: "五大銀行新承做房貸", v: `${num(lastA, 0)}<small>億元</small>`, d: `年變動 ${fmtPct(yoyA ? (lastA / yoyA - 1) * 100 : null)}` }
      );
      const slice = Math.max(0, rt.months.indexOf("2018-01"));
      makeChart("rt-chart", {
        data: {
          labels: rt.months.slice(slice),
          datasets: [
            { type: "line", label: "購屋貸款利率 (%)", data: rt.rate.slice(slice), borderColor: COLORS.terra, yAxisID: "y", tension: 0.2, borderWidth: 2.4, pointRadius: 1.5 },
            { type: "bar", label: "新承做金額 (億元)", data: rt.amount.slice(slice), backgroundColor: "rgba(30, 107, 115, 0.22)", yAxisID: "y1", borderRadius: 3 },
          ],
        },
        options: dualAxisOpts("%", "億元"),
      });
    }
    if (loans && loans.months?.length) {
      const n = loans.months.length;
      kpis.push(
        { k: `購置住宅貸款餘額 (${loans.months[n - 1]})`, v: `${num(loans.housing_tril[n - 1], 2)}<small>兆元</small>`, d: `年增率 ${fmtPct(loans.housing_yoy[n - 1])}` },
        { k: `建築貸款(土建融)餘額`, v: `${num(loans.construction_tril[n - 1], 2)}<small>兆元</small>`, d: `年增率 ${fmtPct(loans.construction_yoy[n - 1])}` }
      );
      makeChart("rt-loans", {
        type: "line",
        data: {
          labels: loans.months,
          datasets: [
            { label: "購置住宅貸款餘額年增率 (%)", data: loans.housing_yoy, borderColor: COLORS.teal, tension: 0.2, borderWidth: 2.4, pointRadius: 1.5 },
            { label: "建築貸款（土建融）年增率 (%)", data: loans.construction_yoy, borderColor: COLORS.terra, tension: 0.2, borderWidth: 2.4, pointRadius: 1.5 },
            { label: "0% 榮枯線", data: loans.months.map(() => 0), borderColor: COLORS.slate, borderDash: [5, 4], borderWidth: 1.2, pointRadius: 0 },
          ],
        },
        options: baseLineOpts("年增率 (%)"),
      });
    }
    $("#rt-kpis").innerHTML = kpis.map((x) => `<div class="card kpi"><div class="k">${x.k}</div><div class="v">${x.v}</div><div class="d">${x.d}</div></div>`).join("");

    if (permits && permits.months?.length) {
      const drawPermits = () => {
        const isTP = state.rtPMode === "tp";
        makeChart("rt-permits", {
          type: "line",
          data: {
            labels: permits.months,
            datasets: [
              { label: `${isTP ? "臺北市" : "全國"}建造執照面積（未來供給）`, data: isTP ? permits.build_tp_area : permits.build_all_area, borderColor: COLORS.teal, backgroundColor: COLORS.tealFill, fill: true, tension: 0.25, borderWidth: 2, pointRadius: 1.5 },
              { label: `${isTP ? "臺北市" : "全國"}使用執照面積（交屋潮）`, data: isTP ? permits.use_tp_area : permits.use_all_area, borderColor: COLORS.terra, backgroundColor: COLORS.terraFill, fill: false, tension: 0.25, borderWidth: 2.2, pointRadius: 1.5 },
            ],
          },
          options: baseLineOpts("萬 m²"),
        });
      };
      drawPermits();
      $$("#rt-pmode button").forEach((b) => b.addEventListener("click", () => {
        state.rtPMode = b.dataset.v;
        setPressed("#rt-pmode button", b);
        drawPermits();
      }));
    }

    $("#policy-tl").innerHTML = (pol || []).map((p) => `
      <div class="tl-item">
        <div class="date">${esc(p.date)} <span class="tag">${esc(p.tag || "")}</span></div>
        <b>${esc(p.title)}</b>
        <p>${esc(p.detail)}</p>
      </div>`).join("");
  }

  function renderNews() {
    const news = state.data.news || {};
    const cats = Object.keys(news);
    const todayStr = (state.data.meta.updated || "").slice(0, 10);
    state.newsCat = state.newsCat || cats[0];
    const bar = $("#news-cats");
    const draw = () => {
      bar.innerHTML = cats.map((c) => {
        const on = c === state.newsCat;
        return `<button type="button" data-c="${esc(c)}" class="${on ? "on" : ""}" aria-pressed="${on}">${esc(c)} (${(news[c] || []).length})</button>`;
      }).join("");
      $$("button", bar).forEach((b) => b.addEventListener("click", () => { state.newsCat = b.dataset.c; draw(); }));
      renderNewsList($("#news-list"), news[state.newsCat] || [], todayStr);
    };
    draw();
  }

  function renderReports() {
    const idx = state.data.repIndex || { daily: [], weekly: [], monthly: [] };
    const loadList = async () => {
      const files = idx[state.repKind] || [];
      const listEl = $("#rep-list");
      listEl.innerHTML = files.length
        ? files.map((f) => `<button type="button" data-id="${esc(f)}" aria-pressed="false">${esc(f)}</button>`).join("")
        : `<div class="skeleton">尚無報告</div>`;
      $$("button", listEl).forEach((b) => b.addEventListener("click", () => loadOne(b.dataset.id)));
      if (files.length) loadOne(files[0]);
      else $("#rep-body").innerHTML = `<div class="skeleton">此類別尚無報告</div>`;
    };
    const loadOne = async (id) => {
      state.repId = id;
      setPressed("#rep-list button", (b) => b.dataset.id === id);
      const box = $("#rep-body");
      box.innerHTML = `<div class="skeleton">讀取中…</div>`;
      try {
        const rep = await getJSON(`data/reports/${state.repKind}/${id}.json`);
        box.innerHTML = formatReport(rep);
      } catch (e) {
        box.innerHTML = `<div class="skeleton">讀取失敗：${esc(e.message)}</div>`;
      }
    };
    $$("#rep-kind button").forEach((b) => b.addEventListener("click", () => {
      state.repKind = b.dataset.v;
      setPressed("#rep-kind button", b);
      loadList();
    }));
    loadList();
  }

  function formatReport(r) {
    const heads = (r.headline || []).map((h) => `<li>${esc(h)}</li>`).join("");
    const mine = r.new_mine || r.published_mine || [];
    const ng = r.new_ng || r.published_ng || [];
    const canc = r.new_cancel || r.published_cancel || [];

    let marketHtml = "";
    if (r.market) {
      const m = r.market;
      const rows = [
        ["南港預售", m.nangang_presale], ["南港中古", m.nangang_used],
        ["台北預售", m.taipei_presale], ["台北中古", m.taipei_used],
        ["全國預售", m.national_presale], ["全國中古", m.national_used],
      ].filter(([, x]) => x && x.median != null);
      if (rows.length) {
        marketHtml = `<h3>市場統計 <small>完整月份基準：${esc(m.ref_month)}</small></h3>
          <div class="tbl-wrap"><table><thead><tr><th scope="col">區隔</th><th scope="col" class="n">中位單價(萬/坪)</th><th scope="col" class="n">月變動</th><th scope="col" class="n">年變動</th><th scope="col" class="n">筆數</th></tr></thead>
          <tbody>${rows.map(([lbl, x]) => `<tr><td>${lbl}</td><td class="n"><b>${num(x.median, 1)}</b></td><td class="n">${fmtPct(x.mom)}</td><td class="n">${fmtPct(x.yoy)}</td><td class="n">${int(x.count)}</td></tr>`).join("")}</tbody></table></div>`;
      }
    }

    const txTbl = (title, list) => !list.length ? "" : `<h3>${title} <small>${list.length} 筆</small></h3>
      <div class="tbl-wrap"><table><thead><tr><th scope="col">交易日</th><th scope="col">建案</th><th scope="col">棟/戶</th><th scope="col" class="n">坪數</th><th scope="col" class="n">單價</th><th scope="col" class="n">總價(萬)</th><th scope="col">狀態</th></tr></thead>
      <tbody>${list.slice(0, 40).map((x) => `<tr><td>${esc(x.date)}</td><td>${esc(x.project)}</td><td>${esc(x.unitno)}</td><td class="n">${num(x.area, 1)}</td><td class="n"><b>${num(x.unit, 1)}</b></td><td class="n">${int(x.price)}</td><td>${x.cancel ? `<span class="tag bad">${esc(x.cancel)}</span>` : "有效"}</td></tr>`).join("")}</tbody></table></div>`;

    const newsBlocks = Object.entries(r.news || {}).filter(([, arr]) => arr && arr.length).map(([cat, arr]) => `
      <h3>${esc(cat)}新聞 <small>${arr.length} 則</small></h3>
      <div class="news-list">${arr.slice(0, 8).map((i) => `<div class="news-item"><a href="${esc(i.link)}" target="_blank" rel="noopener">${esc(i.title)}</a><div class="src">${esc(i.source || "")}<br>${esc(fmtPub(i.published))}</div></div>`).join("")}</div>`).join("");

    return `
      <h2 class="title" style="font-size:1.35rem">${esc(r.title)}</h2>
      <p class="note" style="margin-top:0">產生時間：${esc(fmtPub(r.generated))}${r.lvr_build ? ` ｜ ${esc(r.lvr_build)}` : ""}</p>
      <h3>重點摘要</h3>
      <ul class="heads">${heads}</ul>
      ${marketHtml}
      ${txTbl("中研硯新揭露成交", mine)}
      ${txTbl("南港新揭露解約", canc)}
      ${txTbl("南港新揭露預售成交", ng)}
      ${newsBlocks}
    `;
  }

  // ---------- chart presets ----------
  function zoneSampleNote(context) {
    const n = context.dataset.sampleCounts?.[context.dataIndex];
    if (!Number.isInteger(n) || n < 0) return "";
    if (n === 0) return "本季無有效成交樣本";
    return `${int(n)} 筆有效成交${n < 5 ? "（樣本少，請勿單看中位數）" : ""}`;
  }

  function baseLineOpts(unit, afterLabel) {
    const legend = { position: "bottom", labels: { boxWidth: 12, usePointStyle: true } };
    return {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: afterLabel ? { legend, tooltip: { callbacks: { afterLabel } } } : { legend },
      scales: {
        x: { grid: { display: false }, ticks: { maxTicksLimit: 12 } },
        y: { grid: { color: COLORS.grid }, title: { display: true, text: unit } },
      },
    };
  }
  function baseBarOpts(unit) {
    return {
      responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { grid: { display: false } },
        y: { grid: { color: COLORS.grid }, title: { display: true, text: unit } },
      },
    };
  }
  function dualAxisOpts(u1, u2) {
    return {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: { legend: { position: "bottom", labels: { boxWidth: 12, usePointStyle: true } } },
      scales: {
        x: { grid: { display: false }, ticks: { maxTicksLimit: 12 } },
        y: { position: "left", grid: { color: COLORS.grid }, title: { display: true, text: u1 } },
        y1: { position: "right", grid: { drawOnChartArea: false }, title: { display: true, text: u2 } },
      },
    };
  }

  // ---------- boot ----------
  async function boot() {
    $(".skip")?.addEventListener("click", (e) => {
      const target = $("#main");
      if (!target) return;
      e.preventDefault();
      target.focus();
      target.scrollIntoView({ block: "start" });
    });
    try {
      const meta = await getJSON("data/meta.json", true);
      state.data.meta = meta;
      dataVersion = meta.updated || "";
      $("#updated").textContent = `更新於 ${fmtPub(meta.updated)}${meta.lvr_stale ? "，實價登錄沿用前次資料" : ""}`;
    } catch (e) {
      $("#updated").textContent = "資料載入失敗";
      state.data.meta = {};
    }
    showView(location.hash.slice(1) || "overview");
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
