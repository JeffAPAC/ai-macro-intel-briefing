/* Frontend controller for tw-presale-tracker */
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const charts = {};
  const state = { data: {}, repKind: "daily", repId: null, newsCat: null, ngGran: "q", mkCity: "臺北市", mkCls: "presale" };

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
  const getJSON = async (path) => {
    const r = await fetch(path, { cache: "no-store" });
    if (!r.ok) throw new Error(`${path}: ${r.status}`);
    return r.json();
  };

  function makeChart(id, cfg) {
    const canvas = document.getElementById(id);
    if (!canvas || typeof Chart === "undefined") return;
    if (charts[id]) charts[id].destroy();
    charts[id] = new Chart(canvas, cfg);
  }

  function renderTable(el, cols, rows, opts = {}) {
    if (!el) return;
    let sortKey = opts.defaultSort || null;
    let asc = !!opts.asc;
    const draw = () => {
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
        return `<th data-k="${esc(c.key)}" class="${cls}">${esc(c.label)}</th>`;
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
      $$("th", el).forEach((th) => th.addEventListener("click", () => {
        const k = th.dataset.k;
        if (sortKey === k) asc = !asc;
        else { sortKey = k; asc = false; }
        draw();
      }));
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
      return `<div class="news-item">
        <div>${isNew ? `<span class="new">NEW</span>` : ""}<a href="${esc(i.link)}" target="_blank" rel="noopener">${esc(i.title)}</a></div>
        <div class="src">${esc(i.source || "")}<br>${esc(fmtPub(i.published))}</div>
      </div>`;
    }).join("");
  }

  // ---------- routing ----------
  function showView(name) {
    const valid = ["overview", "project", "nangang", "market", "rates", "news", "reports", "method"];
    const v = valid.includes(name) ? name : "overview";
    $$("section.view").forEach((s) => s.classList.toggle("active", s.id === `view-${v}`));
    $$("#tabs a").forEach((a) => a.classList.toggle("active", a.dataset.view === v));
    // resize charts cleanly when tab becomes visible
    Object.values(charts).forEach((c) => c && c.resize && c.resize());
  }

  window.addEventListener("hashchange", () => showView(location.hash.slice(1)));

  // ---------- views ----------
  function renderOverview() {
    const { meta, project: pj, nangang: ng, rates, news, latestDaily } = state.data;
    const todayStr = (meta.updated || "").slice(0, 10);
    $("#updated").textContent = `最後更新：${fmtPub(meta.updated)}（實登至 ${meta.coverage?.latest_presale_trade || "—"}）`;

    const info = pj.info;
    $("#hero-name").textContent = info.name;
    $("#hero-meta").textContent = `${info.district} ${info.address_hint} · ${info.floors} · 住家 ${info.residential_units} 戶 · ${info.unit_sizes} · 預計 ${info.expected_completion} 完工`;
    $("#hero-ref").innerHTML = `${num(pj.ref_price, 1)}<small>萬/坪</small>`;

    const lastRate = rates?.rate?.filter((x) => x != null).slice(-1)[0];
    const lastRateM = rates?.months?.slice(-1)[0] || "";
    $("#hero-kpis").innerHTML = [
      { k: "實登有效成交", v: `${int(pj.sold)} 戶`, d: `約佔住家 ${num(pj.sold_ratio, 0)}%（開價 ${info.list_price_low}–${info.list_price_high} 萬）` },
      { k: "本案解約筆數", v: `${int(pj.cancel)} 筆`, d: pj.last_date ? `最近成交日 ${fmtDate(pj.last_date)}` : "尚無實登" },
      { k: "南港預售 12 月均價", v: `${num(ng.kpi.presale.m12, 1)} 萬`, d: `共 ${int(ng.kpi.presale.n12)} 筆 · 年變動 ${ng.kpi.presale.yoy != null ? (ng.kpi.presale.yoy > 0 ? "+" : "") + num(ng.kpi.presale.yoy, 1) + "%" : "—"}` },
      { k: "五大銀行房貸利率", v: lastRate != null ? `${num(lastRate, 3)}%` : "—", d: `${lastRateM} 新承做購屋貸款` },
    ].map((x) => `<div><div class="k">${x.k}</div><div class="v">${x.v}</div><div class="d">${x.d}</div></div>`).join("");

    // today headline
    if (latestDaily) {
      $("#today-date").textContent = latestDaily.id;
      $("#today-heads").innerHTML = (latestDaily.headline || []).map((h) => `<li>${esc(h)}</li>`).join("");
    }
    renderSignals($("#ov-signals"), (pj.signals || []).slice(0, 5));

    // Nangang quarterly trend
    makeChart("ov-ng-chart", {
      type: "line",
      data: {
        labels: ng.quarters,
        datasets: [
          { label: "南港預售", data: ng.quarterly.presale.median, borderColor: COLORS.terra, backgroundColor: COLORS.terraFill, tension: 0.25, spanGaps: true, borderWidth: 2.4 },
          { label: "南港中古", data: ng.quarterly.used.median, borderColor: COLORS.teal, backgroundColor: COLORS.tealFill, tension: 0.25, spanGaps: true, borderWidth: 2 },
          { label: "中研院周邊中古", data: ng.near_quarterly.used.median, borderColor: COLORS.gold, borderDash: [5, 4], tension: 0.25, spanGaps: true, borderWidth: 2 },
        ],
      },
      options: baseLineOpts("萬/坪"),
    });

    // combined top news (deduplicated by title)
    const seenNews = new Set();
    const combined = [...(news["中研硯"] || []).slice(0, 6), ...(news["南港房市"] || []).slice(0, 10)]
      .filter((i) => {
        const k = (i.title || "").replace(/\s+/g, "");
        if (!k || seenNews.has(k)) return false;
        seenNews.add(k);
        return true;
      })
      .sort((a, b) => (b.published || "").localeCompare(a.published || "")).slice(0, 8);
    renderNewsList($("#ov-news"), combined, todayStr);
  }

  function renderProject() {
    const { project: pj, nangang: ng, rates } = state.data;
    const info = pj.info;
    const st = pj.stats || {};
    $("#pj-title").textContent = `${info.name}（${info.district} ${info.address_hint}）`;
    $("#pj-lede").textContent = `基地規劃 ${info.floors}、共 ${info.total_units} 戶（住家 ${info.residential_units} 戶）、公設比 ${info.public_ratio}、坪數 ${info.unit_sizes}，預計完工 ${info.expected_completion}。`;

    $("#pj-kpis").innerHTML = [
      { k: "近 12 月中位數", v: `${num(pj.ref_price, 1)}<small>萬/坪</small>`, d: `全期中位數 ${num(st.median, 1)} 萬/坪` },
      { k: "價格區間", v: `${num(st.min, 1)}–${num(st.max, 1)}<small>萬/坪</small>`, d: `四分位 ${num(st.p25, 1)}–${num(st.p75, 1)} 萬` },
      { k: "實登有效戶數", v: `${int(pj.sold)}<small>/ ${info.residential_units} 戶</small>`, d: `去化率推估 ${num(pj.sold_ratio, 0)}%` },
      { k: "解約筆數", v: `${int(pj.cancel)}<small>筆</small>`, d: pj.last_date ? `最新成交 ${fmtDate(pj.last_date)}` : "—" },
    ].map((x) => `<div class="card kpi"><div class="k">${x.k}</div><div class="v">${x.v}</div><div class="d">${x.d}</div></div>`).join("");

    renderSignals($("#pj-signals"), pj.signals);

    // Scatter + Nangang monthly median line
    const recs = pj.records || [];
    const firstM = recs.length ? recs[0].date.slice(0, 7) : ng.months.slice(-18)[0];
    const startIdx = Math.max(0, ng.months.indexOf(firstM) - 2);
    const months = ng.months.slice(startIdx);
    const ngPre = ng.monthly.presale.median.slice(startIdx);
    const mapX = (d) => months.indexOf(d.slice(0, 7));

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
            label: "南港區預售月中位數", data: ngPre, borderColor: COLORS.teal, backgroundColor: "transparent",
            tension: 0.25, spanGaps: true, borderWidth: 2, pointRadius: 2,
          },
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
                  return `${r.date} ${r.unitno || ""} ${r.floor ? r.floor + "F" : ""} · ${num(r.unit, 1)} 萬/坪（總價 ${num(r.price, 0)} 萬 / ${num(r.area, 1)} 坪）`;
                }
                return `${ctx.dataset.label}: ${num(ctx.parsed.y, 1)} 萬/坪`;
              },
            },
          },
        },
      },
    });

    // Floor chart
    makeChart("pj-floor", {
      type: "bar",
      data: {
        labels: (pj.by_floor || []).map((x) => `${x.floor}F (${x.n})`),
        datasets: [{ label: "中位數（萬/坪）", data: (pj.by_floor || []).map((x) => x.median), backgroundColor: COLORS.teal, borderRadius: 6 }],
      },
      options: baseBarOpts("萬/坪"),
    });

    // Compare chart
    const c = pj.compare || {};
    const cmpItems = [
      { l: info.name, v: pj.ref_price, col: COLORS.terra },
      { l: "開價中值", v: c.list_mid, col: COLORS.gold },
      { l: "中研院周邊預售", v: c.near_presale_12m, col: COLORS.teal },
      { l: "中研院周邊新成屋", v: c.near_new_12m, col: "#3d8b8c" },
      { l: "中研院周邊中古", v: c.near_used_12m, col: COLORS.slate },
      { l: "南港全區預售", v: c.nangang_presale_12m, col: "#244d5c" },
    ].filter((x) => x.v != null);
    makeChart("pj-compare", {
      type: "bar",
      data: {
        labels: cmpItems.map((x) => x.l),
        datasets: [{ label: "萬/坪", data: cmpItems.map((x) => x.v), backgroundColor: cmpItems.map((x) => x.col), borderRadius: 6 }],
      },
      options: {
        responsive: true, maintainAspectRatio: false, indexAxis: "y",
        plugins: { legend: { display: false } },
        scales: {
          x: { grid: { color: COLORS.grid }, title: { display: true, text: "萬/坪" } },
          y: { grid: { display: false } },
        },
      },
    });

    // Rooms table
    renderTable($("#pj-rooms"), [
      { key: "rooms", label: "房數", render: (r) => `${esc(r.rooms)} 房` },
      { key: "n", label: "筆數", num: true, render: (r) => int(r.n) },
      { key: "area", label: "坪數中位", num: true, render: (r) => `${num(r.area, 1)} 坪` },
      { key: "unit", label: "單價中位", num: true, render: (r) => `${num(r.unit, 1)} 萬` },
      { key: "price", label: "總價中位", num: true, render: (r) => `${num(r.price, 0)} 萬` },
    ], pj.by_rooms || []);

    // Info card
    $("#pj-info").innerHTML = `
      <table style="width:100%">
        <tr><td>位置</td><td>${esc(info.district)} ${esc(info.address_hint)}</td></tr>
        <tr><td>規劃</td><td>${esc(info.floors)}，${info.total_units} 戶（住家 ${info.residential_units} 戶），車位 ${info.parking} 個</td></tr>
        <tr><td>坪數 / 公設比</td><td>${esc(info.unit_sizes)} / ${esc(info.public_ratio)}</td></tr>
        <tr><td>開價區間</td><td>${info.list_price_low}–${info.list_price_high} 萬/坪</td></tr>
        <tr><td>預計完工</td><td>${esc(info.expected_completion)}</td></tr>
      </table>
      <p class="note">${(info.links || []).map((l) => `<a href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.title)} ↗</a>`).join("　·　")}</p>`;

    // Unit records table
    renderTable($("#pj-records"), [
      { key: "date", label: "交易日" },
      { key: "unitno", label: "棟/戶" },
      { key: "floor", label: "樓層", num: true, render: (r) => (r.floor ? `${r.floor}F` : "—") },
      { key: "rooms", label: "房", num: true },
      { key: "area", label: "坪數(扣車)", num: true, render: (r) => num(r.area, 2) },
      { key: "unit", label: "單價(萬/坪)", num: true, render: (r) => `<b>${num(r.unit, 1)}</b>` },
      { key: "price", label: "總價(萬)", num: true, render: (r) => int(r.price) },
      { key: "park", label: "車位(萬)", num: true, render: (r) => (r.park ? int(r.park) : "—") },
      { key: "cancel", label: "狀態", render: (r) => (r.cancel ? `<span class="tag bad">${esc(r.cancel)}</span>` : `<span class="tag teal">有效</span>`) },
    ], recs, { defaultSort: "date", asc: false });

    // Personal unit calculator (localStorage only)
    setupCalculator(pj, rates);
  }

  function setupCalculator(pj, rates) {
    const key = "tw_presale_my_unit_v1";
    const lastRate = rates?.rate?.filter((x) => x != null).slice(-1)[0] || 2.35;
    const saved = JSON.parse(localStorage.getItem(key) || "null") || {
      price: 2150, area: 21.5, park: 0, ltv: 75, years: 30, rate: Number(lastRate.toFixed(3)),
    };
    const ids = ["price", "area", "park", "ltv", "years", "rate"];
    ids.forEach((k) => {
      const inp = $(`#c-${k}`);
      if (inp) inp.value = saved[k];
    });
    const calc = () => {
      const v = Object.fromEntries(ids.map((k) => [k, parseFloat($(`#c-${k}`).value) || 0]));
      localStorage.setItem(key, JSON.stringify(v));
      const total = v.price + v.park;
      const myUnit = v.area > 0 ? v.price / v.area : 0;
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

      const bench = pj.compare?.near_new_12m || pj.compare?.near_used_12m;
      const appr = bench ? v.area * bench + v.park : null;
      const gap = appr != null ? Math.max(0, loan - appr * (v.ltv / 100)) : null;

      $("#calc-out").innerHTML = [
        { k: "我的買進單價", v: `${num(myUnit, 1)} 萬/坪`, d: `總價 ${int(total)} 萬（vs 參考價 ${fmtPct(myUnit ? (ref / myUnit - 1) * 100 : null)}）` },
        { k: "估計帳面損益", v: `${pnl >= 0 ? "+" : ""}${int(pnl)} 萬`, d: `估計市值 ${int(est)} 萬（${fmtPct(pnlPct)}）` },
        { k: `月付金（貸 ${int(loan)} 萬）`, v: `${int(pmt)} 元/月`, d: `若再升息 1 碼（+0.25%）：${int(pmtUp)} 元（+${int(pmtUp - pmt)}）` },
        { k: "鑑價不足壓力測試", v: gap != null ? (gap > 0 ? `可能補 ${int(gap)} 萬` : "無明顯缺口") : "—", d: bench ? `假設銀行以周邊成屋 ${num(bench, 1)} 萬/坪鑑價` : "周邊成屋樣本不足" },
      ].map((x) => `<div><div class="k">${x.k}</div><div class="v">${x.v}</div><div class="d">${x.d}</div></div>`).join("");
    };
    ids.forEach((k) => $(`#c-${k}`).addEventListener("input", calc));
    calc();
  }

  function renderNangang() {
    const ng = state.data.nangang;
    const k = ng.kpi;
    const totalCancel = (ng.cancels || []).length;
    $("#ng-kpis").innerHTML = [
      { k: "南港預售近 12 月中位數", v: `${num(k.presale.m12, 1)}<small>萬/坪</small>`, d: `${int(k.presale.n12)} 筆 · 年變動 ${fmtPct(k.presale.yoy)}` },
      { k: "南港中古近 12 月中位數", v: `${num(k.used.m12, 1)}<small>萬/坪</small>`, d: `${int(k.used.n12)} 筆 · 年變動 ${fmtPct(k.used.yoy)}` },
      { k: "預售 vs 中古溢價", v: `${k.presale.m12 && k.used.m12 ? "+" + num(ng.premium_presale_vs_used, 1) + "%" : "—"}`, d: `中研院周邊中古 ${num(ng.near_kpi.used.m12, 1)} 萬/坪` },
      { k: "南港預售解約紀錄", v: `${int(totalCancel)}<small>筆</small>`, d: `含歷年實登揭露之全部解約` },
    ].map((x) => `<div class="card kpi"><div class="k">${x.k}</div><div class="v">${x.v}</div><div class="d">${x.d}</div></div>`).join("");

    const drawMain = () => {
      const isQ = state.ngGran === "q";
      const labels = isQ ? ng.quarters : ng.months;
      const src = isQ ? ng.quarterly : ng.monthly;
      makeChart("ng-chart", {
        data: {
          labels,
          datasets: [
            { type: "line", label: "預售中位數", data: src.presale.median, borderColor: COLORS.terra, yAxisID: "y", tension: 0.25, spanGaps: true, borderWidth: 2.4 },
            { type: "line", label: "新成屋中位數", data: src.new.median, borderColor: COLORS.gold, yAxisID: "y", tension: 0.25, spanGaps: true, borderWidth: 1.8 },
            { type: "line", label: "中古中位數", data: src.used.median, borderColor: COLORS.teal, yAxisID: "y", tension: 0.25, spanGaps: true, borderWidth: 2 },
            { type: "bar", label: "預售成交筆數", data: src.presale.count, backgroundColor: "rgba(209, 84, 46, 0.22)", yAxisID: "y1", borderRadius: 4 },
          ],
        },
        options: dualAxisOpts("萬/坪", "筆數"),
      });
      $("#ng-note").textContent = isQ
        ? "每季中位數較穩定；最新一季因尚未結束及申報時間差，筆數不完整。"
        : `月資料自 ${ng.incomplete_from} 起受 30 日申報期與 10 天發布期影響，筆數會明顯偏低。`;
    };
    drawMain();
    $$("#ng-gran button").forEach((b) => b.addEventListener("click", () => {
      state.ngGran = b.dataset.v;
      $$("#ng-gran button").forEach((x) => x.classList.toggle("on", x === b));
      drawMain();
    }));

    makeChart("ng-near", {
      type: "line",
      data: {
        labels: ng.quarters,
        datasets: [
          { label: "中研院周邊預售", data: ng.near_quarterly.presale.median, borderColor: COLORS.terra, tension: 0.25, spanGaps: true, borderWidth: 2.2 },
          { label: "中研院周邊中古", data: ng.near_quarterly.used.median, borderColor: COLORS.teal, tension: 0.25, spanGaps: true, borderWidth: 2 },
          { label: "南港全區預售", data: ng.quarterly.presale.median, borderColor: COLORS.slate, borderDash: [5, 4], tension: 0.25, spanGaps: true, borderWidth: 1.8 },
        ],
      },
      options: baseLineOpts("萬/坪"),
    });

    const cancelM = ng.months.slice(-24);
    const cancelC = ng.monthly.presale.cancel.slice(-24);
    makeChart("ng-cancel", {
      type: "bar",
      data: {
        labels: cancelM,
        datasets: [{ label: "解約筆數", data: cancelC, backgroundColor: COLORS.bad, borderRadius: 4 }],
      },
      options: baseBarOpts("筆"),
    });

    // Projects table
    renderTable($("#ng-projects"), [
      { key: "name", label: "建案", render: (r) => `${esc(r.name)}${r.mine ? ` <span class="tag terra">我的案</span>` : ""}` },
      { key: "n", label: "有效筆", num: true, render: (r) => int(r.n) },
      { key: "n90", label: "近90日", num: true, render: (r) => int(r.n90) },
      { key: "cancel", label: "解約", num: true, render: (r) => (r.cancel ? `<span class="tag bad">${int(r.cancel)}</span>` : "0") },
      { key: "median", label: "中位單價", num: true, render: (r) => `<b>${num(r.median, 1)}</b>` },
      { key: "min", label: "區間", num: true, render: (r) => `${num(r.min, 0)}–${num(r.max, 0)}` },
      { key: "trend", label: "後期vs前期", num: true, render: (r) => fmtPct(r.trend) },
      { key: "area", label: "坪數中位", num: true, render: (r) => num(r.area, 1) },
      { key: "price", label: "總價中位(萬)", num: true, render: (r) => int(r.price) },
      { key: "last", label: "最新成交", render: (r) => fmtDate(r.last) },
    ], ng.projects || [], {
      defaultSort: "last",
      rowClass: (r) => [r.mine ? "mine" : "", r.near ? "near" : ""].filter(Boolean).join(" "),
    });

    // Recent transactions + filter
    const projNames = [...new Set((ng.recent || []).map((r) => r.project).filter(Boolean))].sort();
    const sel = $("#ng-filter");
    sel.innerHTML = `<option value="">全部建案（${ng.recent.length} 筆）</option>` + projNames.map((n) => `<option value="${esc(n)}">${esc(n)}</option>`).join("");
    const drawRecent = () => {
      const f = sel.value;
      const rows = f ? ng.recent.filter((r) => r.project === f) : ng.recent;
      renderTable($("#ng-recent"), [
        { key: "date", label: "交易日" },
        { key: "project", label: "建案" },
        { key: "unitno", label: "棟/戶" },
        { key: "floor", label: "樓層", num: true, render: (r) => (r.floor ? `${r.floor}F` : "—") },
        { key: "area", label: "坪數", num: true, render: (r) => num(r.area, 1) },
        { key: "unit", label: "單價", num: true, render: (r) => `<b>${num(r.unit, 1)}</b>` },
        { key: "price", label: "總價(萬)", num: true, render: (r) => int(r.price) },
        { key: "cancel", label: "備註", render: (r) => (r.cancel ? `<span class="tag bad">${esc(r.cancel)}</span>` : "") },
      ], rows, { defaultSort: "date", rowClass: (r) => (r.project === state.data.project.info.name ? "mine" : "") });
    };
    sel.addEventListener("change", drawRecent);
    drawRecent();

    renderTable($("#ng-cancels"), [
      { key: "date", label: "原交易日" },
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
      $$("#mk-cls button").forEach((x) => x.classList.toggle("on", x === b));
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
      p_med: r.presale.median, p_yoy: r.presale.yoy, p_n: r.presale.n,
      n_med: r.new.median, u_med: r.used.median, u_yoy: r.used.yoy, premium: r.premium,
    }));
    renderTable($("#mk-dist"), [
      { key: "dist", label: "行政區" },
      { key: "p_med", label: "預售中位", num: true, render: (r) => `<b>${num(r.p_med, 1)}</b>` },
      { key: "p_yoy", label: "預售年增", num: true, render: (r) => fmtPct(r.p_yoy) },
      { key: "p_n", label: "預售筆數", num: true, render: (r) => int(r.p_n) },
      { key: "n_med", label: "新成屋中位", num: true, render: (r) => num(r.n_med, 1) },
      { key: "u_med", label: "中古中位", num: true, render: (r) => num(r.u_med, 1) },
      { key: "u_yoy", label: "中古年增", num: true, render: (r) => fmtPct(r.u_yoy) },
      { key: "premium", label: "預售溢價", num: true, render: (r) => fmtPct(r.premium) },
    ], flatDist, { defaultSort: "p_med", rowClass: (r) => (r.dist === state.data.meta.district ? "mine" : "") });
  }

  function renderRates() {
    const rt = state.data.rates;
    const pol = state.data.policies || [];
    if (rt && rt.months?.length) {
      const n = rt.months.length;
      const lastR = rt.rate[n - 1], prevR = rt.rate[n - 2], yoyR = rt.rate[n - 13];
      const lastA = rt.amount[n - 1], yoyA = rt.amount[n - 13];
      const base2022 = rt.rate[rt.months.indexOf("2022-02")] ?? rt.rate[0];
      $("#rt-kpis").innerHTML = [
        { k: `最新房貸利率 (${rt.months[n - 1]})`, v: `${num(lastR, 3)}<small>%</small>`, d: `較前月 ${(lastR - prevR) >= 0 ? "+" : ""}${num(lastR - prevR, 3)} 個百分點` },
        { k: "近一年利率變動", v: `${(lastR - yoyR) >= 0 ? "+" : ""}${num(lastR - yoyR, 3)}<small>%</small>`, d: `一年前 ${num(yoyR, 3)}%` },
        { k: "較 2022 升息前", v: `+${num(lastR - base2022, 3)}<small>%</small>`, d: `2022-02 低點 ${num(base2022, 3)}%` },
        { k: "單月新承做房貸", v: `${num(lastA, 0)}<small>億元</small>`, d: `年變動 ${fmtPct(yoyA ? (lastA / yoyA - 1) * 100 : null)}` },
      ].map((x) => `<div class="card kpi"><div class="k">${x.k}</div><div class="v">${x.v}</div><div class="d">${x.d}</div></div>`).join("");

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

    $("#policy-tl").innerHTML = pol.map((p) => `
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
      bar.innerHTML = cats.map((c) => `<button data-c="${esc(c)}" class="${c === state.newsCat ? "on" : ""}">${esc(c)} (${(news[c] || []).length})</button>`).join("");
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
        ? files.map((f) => `<button data-id="${esc(f)}">${esc(f)}</button>`).join("")
        : `<div class="skeleton">尚無報告</div>`;
      $$("button", listEl).forEach((b) => b.addEventListener("click", () => loadOne(b.dataset.id)));
      if (files.length) loadOne(files[0]);
      else $("#rep-body").innerHTML = `<div class="skeleton">此類別尚無報告</div>`;
    };
    const loadOne = async (id) => {
      state.repId = id;
      $$("#rep-list button").forEach((b) => b.classList.toggle("on", b.dataset.id === id));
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
      $$("#rep-kind button").forEach((x) => x.classList.toggle("on", x === b));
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
          <div class="tbl-wrap"><table><thead><tr><th>區隔</th><th class="n">中位單價(萬/坪)</th><th class="n">月變動</th><th class="n">年變動</th><th class="n">筆數</th></tr></thead>
          <tbody>${rows.map(([lbl, x]) => `<tr><td>${lbl}</td><td class="n"><b>${num(x.median, 1)}</b></td><td class="n">${fmtPct(x.mom)}</td><td class="n">${fmtPct(x.yoy)}</td><td class="n">${int(x.count)}</td></tr>`).join("")}</tbody></table></div>`;
      }
    }

    const txTbl = (title, list) => !list.length ? "" : `<h3>${title} <small>${list.length} 筆</small></h3>
      <div class="tbl-wrap"><table><thead><tr><th>交易日</th><th>建案</th><th>棟/戶</th><th class="n">坪數</th><th class="n">單價</th><th class="n">總價(萬)</th><th>狀態</th></tr></thead>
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
  function baseLineOpts(unit) {
    return {
      responsive: true, maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: { legend: { position: "bottom", labels: { boxWidth: 12, usePointStyle: true } } },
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
    try {
      const [meta, project, nangang, national, districts, rates, news, policies, repIndex] = await Promise.all([
        getJSON("data/meta.json"),
        getJSON("data/project.json"),
        getJSON("data/nangang.json"),
        getJSON("data/national.json"),
        getJSON("data/districts.json"),
        getJSON("data/rates.json").catch(() => null),
        getJSON("data/news.json"),
        getJSON("data/policies.json"),
        getJSON("data/reports/index.json"),
      ]);
      const latestDaily = repIndex.daily?.[0] ? await getJSON(`data/reports/daily/${repIndex.daily[0]}.json`).catch(() => null) : null;
      state.data = { meta, project, nangang, national, districts, rates, news, policies, repIndex, latestDaily };

      renderOverview();
      renderProject();
      renderNangang();
      renderMarket();
      renderRates();
      renderNews();
      renderReports();
      showView(location.hash.slice(1) || "overview");
    } catch (e) {
      $("#updated").textContent = "資料載入失敗";
      $("main").innerHTML = `<div class="card"><h3>無法讀取資料</h3><p>${esc(e.message)}</p><p class="note">請確認已執行 scripts/run_all.py 並透過網頁伺服器開啟。</p></div>`;
    }
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
