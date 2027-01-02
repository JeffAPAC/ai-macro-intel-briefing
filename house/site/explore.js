/* 首頁、預算找房、建案排行 */
window.ExploreView = (() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const norm = (s) => String(s || "").replace(/台/g, "臺").toLowerCase().replace(/\s+/g, "");
  const townName = (t) => (t.c === t.d ? t.c : t.c + t.d);
  const areaUrl = (id) => `area/${id}.html`;
  const KIND = { p: "預售屋", u: "中古大樓" };
  let K, X, towns;

  function init(kit, explore) {
    K = kit; X = explore;
    towns = new Map(X.towns.map((t) => [t.id, t]));
  }

  const pageUrl = (hash) => `${location.origin}${location.pathname}#${hash}`;
  function setHash(view, params) {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v != null)).toString();
    const h = q ? `${view}?${q}` : view;
    history.replaceState(null, "", `#${h}`);
    return pageUrl(h);
  }
  function segment(el, value, onChange) {
    const paint = (v) => $$("button", el).forEach((b) => {
      b.classList.toggle("on", b.dataset.v === v);
      b.setAttribute("aria-pressed", b.dataset.v === v);
    });
    paint(value);
    el.onclick = (ev) => {
      const b = ev.target.closest("button");
      if (b) { paint(b.dataset.v); onChange(b.dataset.v); }
    };
  }

  // ---------- 首頁 ----------
  function bars(rows, unit, digits = 1) {
    const top = Math.max(...rows.map((r) => Math.abs(r.v)), 0.1);
    return `<div class="hbars">${rows.map((r) => `
      <div class="hb ${r.hot ? "hot" : ""}">
        <span class="hb-l">${r.href ? `<a href="${r.href}">${K.esc(r.l)}</a>` : K.esc(r.l)}</span>
        <span class="hb-t"><i style="width:${Math.max(0.6, Math.abs(r.v) / top * 100)}%"></i></span>
        <span class="hb-v">${r.v > 0 ? "+" : ""}${K.num(r.v, digits)}${unit}</span>
      </div>`).join("")}</div>`;
  }

  function renderHome(ov, kit, ensureExplore, ssr = false) {
    if (kit) K = kit;
    setupSearch($("#hm-q"), $("#hm-results"), ensureExplore);
    const drawMovers = (kind) => {
      const mv = ov.movers?.[kind] || { up: [], down: [] };
      const row = (t) => ({ l: t.l, v: t.v, href: areaUrl(t.id) });
      $("#hm-up").innerHTML = bars(mv.up.map(row), "%");
      $("#hm-down").innerHTML = bars(mv.down.map(row), "%");
      $("#hm-mv-note").textContent = kind === "u"
        ? "中古大樓單價中位數，近 12 月與前 12 月相比，只列成交 100 筆以上的行政區。"
        : "預售中位數很容易被單一新案拉高或拉低，請點進行政區看同建案變動。只列成交 100 筆以上的行政區。";
    };
    segment($("#hm-mv-kind"), "u", drawMovers);
    if (ssr) return;

    const insights = ov.insights || [];
    const m = ov.mix || {};
    const lead = insights.find((i) => i.slug === "price-truth");
    if (lead && m.raw != null && m.fixed != null && m.same != null) {
      $("#hm-title").textContent = lead.title;
      $("#hm-lead").textContent = "中位數上漲，可能只是今年賣的房子比較貴，不代表同樣的房子變貴。我們用全台實價登錄，把兩件事分開算。";
      $("#hm-fig").innerHTML = `<div class="fig-cap">全國預售大樓單價，一年變動</div>${bars([
        { l: "全部成交中位數", v: m.raw }, { l: "同一行政區相比", v: m.fixed }, { l: "同一建案相比", v: m.same, hot: true },
      ], "%")}<div class="fig-note">${ov.window[0]} 至 ${ov.window[1]} 對比前一年，同建案 ${K.int(m.n_same)} 案</div>`;
      const share = $("#hm-share");
      share.dataset.share = lead.title;
      share.dataset.url = new URL("insight/price-truth.html", location.href.split("#")[0]).href;
    }
    $("#hm-latest").textContent = `預售成交資料到 ${ov.latest}，每月 1、11、21 日更新`;
    $("#hm-insights").innerHTML = insights.filter((i) => i.slug !== "price-truth").map((i) => `
      <a class="ins-card" href="insight/${i.slug}.html"><span class="tag teal">${K.esc(i.tag)}</span>
        <strong>${K.esc(i.title)}</strong><span class="ins-stat">${K.esc(i.stat)}<small>${K.esc(i.stat_label)}</small></span></a>`).join("");
    drawMovers("u");

    const hot = ov.hot || [];
    $("#hm-hot").innerHTML = hot.map((p, i) => `<li><span class="rk">${i + 1}</span><div><b>${K.esc(p.s)}</b><a href="${areaUrl(p.t)}">${K.esc(p.town)}</a></div>
      <div class="hot-n"><b>${K.int(p.r)} 戶</b><span>${K.num(p.m, 1)} 萬/坪</span></div></li>`).join("");
  }

  function setupSearch(input, box, ensureExplore) {
    if (input.dataset.ready) return;
    input.dataset.ready = "1";
    const status = $("#hm-search-status");
    const setStatus = (text) => { if (status) status.textContent = text; };
    const options = () => $$('a[role="option"]', box);
    let active = -1;

    const close = () => {
      box.hidden = true;
      active = -1;
      input.setAttribute("aria-expanded", "false");
      input.removeAttribute("aria-activedescendant");
    };
    const highlight = (index) => {
      const opts = options();
      if (!opts.length) {
        active = -1;
        input.removeAttribute("aria-activedescendant");
        return;
      }
      active = ((index % opts.length) + opts.length) % opts.length;
      opts.forEach((a, i) => a.setAttribute("aria-selected", String(i === active)));
      const cur = opts[active];
      input.setAttribute("aria-activedescendant", cur.id);
      cur.scrollIntoView?.({ block: "nearest" });
    };
    const draw = async () => {
      const q = norm(input.value);
      if (!q) { close(); setStatus(""); return; }
      if (!X && ensureExplore) {
        box.innerHTML = `<p>載入搜尋資料中…</p>`;
        box.hidden = false;
        input.setAttribute("aria-expanded", "true");
        input.removeAttribute("aria-activedescendant");
        setStatus("載入搜尋資料中…");
        try { await ensureExplore(); } catch {
          box.innerHTML = `<p>搜尋資料載入失敗，請稍後再試。</p>`;
          setStatus("搜尋資料載入失敗，請稍後再試。");
          return;
        }
        if (norm(input.value) !== q) return;
      }
      if (!X) return;
      const ts = X.towns.filter((t) => norm(townName(t)).includes(q)).slice(0, 6);
      const ps = X.projects.filter((p) => norm(p.s).includes(q)).slice(0, 6);
      const items = [
        ...ts.map((t) => {
          const k = t.p ? "p" : "u";
          return { href: areaUrl(t.id), label: townName(t), meta: `${KIND[k]} ${K.num(t[k].m, 1)} 萬/坪` };
        }),
        ...ps.map((p) => {
          const town = towns.get(p.t);
          return { href: `#rank?q=${encodeURIComponent(p.s)}`, label: p.s, meta: `${town ? `${townName(town)}，` : ""}${K.num(p.m, 1)} 萬/坪` };
        }),
      ];
      if (items.length) {
        box.innerHTML = items.map((item, i) =>
          `<a id="hm-opt-${i}" role="option" aria-selected="false" href="${item.href}"><b>${K.esc(item.label)}</b><span>${K.esc(item.meta)}</span></a>`
        ).join("");
        box.hidden = false;
        input.setAttribute("aria-expanded", "true");
        highlight(0);
        setStatus(`找到 ${items.length} 筆符合的行政區或建案，可用上下方向鍵選擇。`);
      } else {
        box.innerHTML = `<p>找不到「${K.esc(input.value)}」。近一年成交太少的行政區與建案沒有列入。</p>`;
        box.hidden = false;
        input.setAttribute("aria-expanded", "true");
        active = -1;
        input.removeAttribute("aria-activedescendant");
        setStatus(`找不到「${input.value}」。`);
      }
    };
    input.addEventListener("focus", () => { if (!X && ensureExplore) ensureExplore().catch(() => {}); });
    input.addEventListener("input", (ev) => { if (!ev.isComposing) draw(); });
    input.addEventListener("compositionend", draw);
    input.addEventListener("keydown", (ev) => {
      if (ev.isComposing || ev.keyCode === 229) return;
      if (ev.key === "Escape") { if (!box.hidden) { ev.preventDefault(); close(); } return; }
      if (box.hidden) {
        if ((ev.key === "ArrowDown" || ev.key === "ArrowUp") && norm(input.value)) { ev.preventDefault(); draw(); }
        return;
      }
      const opts = options();
      if (!opts.length) return;
      if (ev.key === "ArrowDown") { ev.preventDefault(); highlight(active < 0 ? 0 : active + 1); }
      else if (ev.key === "ArrowUp") { ev.preventDefault(); highlight(active < 0 ? opts.length - 1 : active - 1); }
      else if (ev.key === "Home") { ev.preventDefault(); highlight(0); }
      else if (ev.key === "End") { ev.preventDefault(); highlight(opts.length - 1); }
      else if (ev.key === "Enter") { ev.preventDefault(); (opts[active] || opts[0]).click(); }
    });
    box.addEventListener("mousemove", (ev) => {
      const a = ev.target.closest('a[role="option"]');
      if (!a) return;
      const idx = options().indexOf(a);
      if (idx >= 0 && idx !== active) highlight(idx);
    });
    box.addEventListener("click", (ev) => { if (ev.target.closest("a")) close(); });
    input.closest(".search")?.addEventListener("focusout", (ev) => { if (!ev.currentTarget.contains(ev.relatedTarget)) close(); });
    document.addEventListener("click", (ev) => { if (!ev.target.closest(".search")) close(); });
  }

  // ---------- 預算找房 ----------
  /** t = [筆數, P10, P25, P50, P75, P90, 坪數]；以分位數線性內插估計預算內成交比例 */
  function share(t, budget) {
    const xs = t.slice(1, 6), ys = [10, 25, 50, 75, 90];
    if (budget < xs[0]) return 0;
    if (budget >= xs[4]) return 90;
    for (let i = 0; i < 4; i++) {
      if (budget < xs[i + 1]) return ys[i] + (ys[i + 1] - ys[i]) * (budget - xs[i]) / Math.max(1, xs[i + 1] - xs[i]);
    }
    return 90;
  }
  const shareText = (s) => (s >= 90 ? "九成以上" : `約 ${Math.round(s)}%`);

  function renderBudget(params, rates) {
    const st = {
      b: +params.get("b") || 2000, k: params.get("k") === "u" ? "u" : "p",
      r: ["1", "2", "3", "4"].includes(params.get("r")) ? params.get("r") : "2", c: params.get("c") || "", all: false,
    };
    const cities = [...new Set(X.towns.map((t) => t.c))];
    if (!cities.includes(st.c)) st.c = "";
    const num = $("#bg-num"), range = $("#bg-range"), city = $("#bg-city");
    city.innerHTML = `<option value="">全台灣</option>${cities.map((c) => `<option ${c === st.c ? "selected" : ""}>${K.esc(c)}</option>`).join("")}`;
    const lastRate = (rates?.rate || []).filter((x) => x != null).pop();
    if (lastRate && !$("#bg-rate").value) $("#bg-rate").value = lastRate.toFixed(2);

    const draw = () => {
      const url = setHash("budget", { b: st.b, k: st.k, r: st.r, c: st.c });
      const rows = X.towns.filter((t) => !st.c || t.c === st.c).map((t) => {
        const v = t[st.k]?.t?.[st.r];
        return v && { id: t.id, name: townName(t), s: share(v, st.b), mid: v[3], area: v[6], n: v[0], unit: t[st.k].m };
      }).filter(Boolean);
      const ok = rows.filter((r) => r.s >= 50).sort((a, b) => b.unit - a.unit);
      const near = rows.filter((r) => r.s >= 10 && r.s < 50).sort((a, b) => b.s - a.s);
      const room = st.r === "4" ? "4 房以上" : `${st.r} 房`;
      const head = `${K.int(st.b)} 萬買 ${room}${KIND[st.k]}`;
      $("#bg-head").textContent = rows.length
        ? `${head}：${st.c || "全台"} ${rows.length} 個行政區裡，${ok.length} 個有一半以上成交在預算內`
        : `${st.c || "全台"}近一年 ${room}${KIND[st.k]}成交太少，無法估算`;
      $("#bg-best").innerHTML = ok.length
        ? `買得到的最高價地段是 <a href="${areaUrl(ok[0].id)}">${K.esc(ok[0].name)}</a>，${shareText(ok[0].s)}的 ${room}成交在 ${K.int(st.b)} 萬以內。`
        : near.length ? `最有機會的是 <a href="${areaUrl(near[0].id)}">${K.esc(near[0].name)}</a>，${shareText(near[0].s)}的成交在預算內。` : (st.k === "p" ? "試試提高預算、減少房數，或改看中古大樓。" : "試試提高預算、減少房數，或換個縣市。");
      const sh = $("#bg-share");
      sh.dataset.share = ok.length ? `${head}，買得到的最高價地段是${ok[0].name}。你的預算呢？` : `${head}，買得到哪裡？`;
      sh.dataset.url = url;
      const item = (r) => `<a class="fit" href="${areaUrl(r.id)}">
        <b>${K.esc(r.name)}</b><span class="fit-bar" aria-hidden="true"><i style="width:${r.s}%"></i></span>
        <span class="fit-s">${shareText(r.s)}</span><span class="fit-d">中位 ${K.int(r.mid)} 萬，${K.num(r.area, 1)} 坪，${K.num(r.unit, 1)} 萬/坪，${K.int(r.n)} 筆</span></a>`;
      const limit = st.all ? 999 : 15;
      $("#bg-ok").innerHTML = ok.slice(0, limit).map(item).join("") || `<p class="skeleton">沒有行政區符合</p>`;
      $("#bg-near").innerHTML = near.slice(0, limit).map(item).join("") || `<p class="skeleton">沒有行政區符合</p>`;
      $("#bg-more").hidden = st.all || Math.max(ok.length, near.length) <= 15;
    };
    const setBudget = (v, from) => {
      st.b = Math.max(100, Math.min(30000, Math.round(v) || 0));
      if (from !== num) num.value = st.b;
      if (from !== range) range.value = Math.min(6000, st.b);
      draw();
    };
    num.oninput = () => { if (+num.value >= 100) setBudget(+num.value, num); };
    range.oninput = () => setBudget(+range.value, range);
    city.onchange = () => { st.c = city.value; draw(); };
    segment($("#bg-kind"), st.k, (v) => { st.k = v; draw(); });
    segment($("#bg-rooms"), st.r, (v) => { st.r = v; draw(); });
    $("#bg-more").onclick = () => { st.all = true; draw(); };
    $("#bg-calc").onclick = () => {
      const down = +$("#bg-down").value, pay = +$("#bg-pay").value, rate = +$("#bg-rate").value / 1200, ltv = +$("#bg-ltv").value / 100;
      if (!(down > 0 && pay > 0 && rate > 0 && ltv > 0 && ltv < 1)) {
        $("#bg-calc-out").textContent = "請填入自備款、月付金、利率與貸款成數。";
        return;
      }
      const loan = pay * (1 - (1 + rate) ** -360) / rate / 10000;
      const total = Math.floor(Math.min(down / (1 - ltv), down + loan) / 10) * 10;
      $("#bg-calc-out").textContent = `總價上限約 ${K.int(total)} 萬，貸款 ${K.int(total - down)} 萬。${down / (1 - ltv) < down + loan ? "目前卡在自備款。" : "目前卡在月付金。"}還要另外準備稅費與裝潢。`;
      setBudget(total);
    };
    setBudget(st.b);
  }

  // ---------- 建案排行 ----------
  const SORTS = {
    hot: { f: (p) => p.r, label: "近 90 天賣最多" }, year: { f: (p) => p.n, label: "近一年賣最多" },
    high: { f: (p) => p.m, label: "單價最高" }, cheap: { f: (p) => -p.p, label: "總價最低" },
    up: { f: (p) => p.y, label: "同案漲最多", need: (p) => p.y > 0 }, down: { f: (p) => -p.y, label: "同案跌最多", need: (p) => p.y < 0 },
  };
  function renderRank(params) {
    const st = { s: SORTS[params.get("s")] ? params.get("s") : "hot", c: params.get("c") || "", q: params.get("q") || "" };
    const cities = [...new Set(X.towns.map((t) => t.c))];
    if (!cities.includes(st.c)) st.c = "";
    const city = $("#rk-city"), q = $("#rk-q");
    city.innerHTML = `<option value="">全台灣</option>${cities.map((c) => `<option ${c === st.c ? "selected" : ""}>${K.esc(c)}</option>`).join("")}`;
    q.value = st.q;
    const draw = () => {
      const url = setHash("rank", st);
      const sort = SORTS[st.s];
      const key = norm(st.q);
      const list = X.projects.filter((p) => {
        const t = towns.get(p.t);
        return (!st.c || t.c === st.c) && (!key || norm(p.s).includes(key) || norm(townName(t)).includes(key)) && (!sort.need || sort.need(p));
      }).sort((a, b) => sort.f(b) - sort.f(a));
      $("#rk-count").textContent = `${st.c || "全台"}${sort.label}，共 ${K.int(list.length)} 案${list.length > 100 ? "，顯示前 100" : ""}`;
      const sh = $("#rk-share");
      sh.dataset.share = list.length ? `${st.c || "全台"}預售建案${sort.label}：第一名 ${list[0].s}（${townName(towns.get(list[0].t))}）` : "全台預售建案排行";
      sh.dataset.url = url;
      K.renderTable($("#rk-table"), [
        { key: "i", label: "#", num: true },
        { key: "s", label: "建案", render: (r) => `<b>${K.esc(r.s)}</b>` },
        { key: "town", label: "行政區", render: (r) => `<a href="${areaUrl(r.t)}">${K.esc(r.town)}</a>` },
        { key: "r", label: "近90天", num: true, render: (r) => K.int(r.r) },
        { key: "n", label: "近一年", num: true, render: (r) => K.int(r.n) },
        { key: "m", label: "中位單價", num: true, render: (r) => `<b>${K.num(r.m, 1)}</b>` },
        { key: "lo", label: "常見區間", num: true, render: (r) => `${K.int(r.lo)}–${K.int(r.hi)}` },
        { key: "p", label: "總價(萬)", num: true, render: (r) => K.int(r.p) },
        { key: "a", label: "坪數", num: true, render: (r) => K.num(r.a, 1) },
        { key: "y", label: "同案年變動", num: true, render: (r) => K.fmtPct(r.y) },
      ], list.slice(0, 100).map((p, i) => ({ ...p, i: i + 1, town: townName(towns.get(p.t)) })));
    };
    segment($("#rk-sort"), st.s, (v) => { st.s = v; draw(); });
    city.onchange = () => { st.c = city.value; draw(); };
    q.oninput = () => { st.q = q.value.trim(); draw(); };
    draw();

    const drawTowns = (kind) => K.renderTable($("#rk-towns"), [
      { key: "name", label: "行政區", render: (r) => `<a href="${areaUrl(r.id)}"><b>${K.esc(r.name)}</b></a>` },
      { key: "m", label: "中位單價", num: true, render: (r) => K.num(r.m, 1) },
      { key: "y", label: "中位數年變動", num: true, render: (r) => K.fmtPct(r.y) },
      ...(kind === "p" ? [{ key: "same", label: "同建案年變動", num: true, render: (r) => K.fmtPct(r.same) }] : []),
      { key: "n", label: "筆數", num: true, render: (r) => K.int(r.n) },
      { key: "ny", label: "成交量年變動", num: true, render: (r) => K.fmtPct(r.ny) },
    ], X.towns.filter((t) => t[kind]).map((t) => ({ id: t.id, name: townName(t), ...t[kind], same: t.same?.v ?? null })), { defaultSort: "n" });
    segment($("#rk-tkind"), "p", drawTowns);
    drawTowns("p");
  }

  return { init, renderHome, renderBudget, renderRank, townById: (id) => towns.get(id) };
})();
