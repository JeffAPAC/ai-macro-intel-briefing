// 我的自選股: the reader picks stocks, and the page shows only what is about them.
// The list stays in this browser. Nothing is sent anywhere; the page downloads news for every stock and picks here.
(() => {
  "use strict";
  const { el, link, when } = window.BRIEF_TOOLS || {};
  if (!el) return; // the brief itself did not load
  const $ = (id) => document.getElementById(id);
  const KEY = "intel_stocks";
  const LIMIT = 30;
  const SUGGESTED = [["2330", "台積電"], ["2317", "鴻海"], ["2454", "聯發科"], ["0050", "元大台灣50"], ["NVDA", "輝達"]];
  const input = $("mine-input");
  const options = $("mine-options");
  const note = "名單只存在這台裝置的瀏覽器，不會上傳。";

  let mine = read();
  let data = null;
  let loading = null;
  let byCode = new Map();
  let details = new Map();
  let loadedShards = new Set();
  const shardCalls = new Map();
  let matches = [];
  let active = 0;

  function read() {
    try {
      const saved = JSON.parse(localStorage.getItem(KEY));
      return Array.isArray(saved) ? [...new Set(saved.filter((c) => typeof c === "string" && /^[0-9A-Z.-]{1,8}$/.test(c)))].slice(0, LIMIT) : [];
    } catch { return []; }
  }
  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(mine)); return true; } catch { return false; }
  }

  const shardOf = (code) => {
    let h = 0;
    for (let i = 0; i < code.length; i += 1) h = (h * 31 + code.charCodeAt(i)) >>> 0;
    return h % data.shards;
  };
  const missingShards = (codes) => (data?.shards
    ? [...new Set(codes.filter((c) => byCode.get(c)?.hasDetail).map(shardOf).filter((id) => !loadedShards.has(id)))]
    : []);

  function hydrateFull(json) {
    data = { ...json, shards: 0 };
    byCode = new Map(json.stocks.map((s) => [s.code, s]));
    details = new Map();
    for (const [code, idxs] of Object.entries(json.newsByCode || {})) {
      details.set(code, { news: idxs.map((i) => json.news[i]).filter(Boolean), notices: [] });
    }
    for (const n of json.notices || []) {
      const entry = details.get(n.code) || { news: [], notices: [] };
      entry.notices.push(n);
      details.set(n.code, entry);
    }
  }

  // Load the compact search/price index first (~88 KB); fetch sharded news & notices only for saved stocks that have updates.
  function load() {
    loading ||= fetch("src/data/stocks-index.json", { cache: "no-cache" }).then(async (response) => {
      if (response.status === 404) {
        const full = await fetch("src/data/stocks.json", { cache: "no-cache" });
        if (!full.ok) throw new Error(full.status);
        hydrateFull(await full.json());
        return;
      }
      if (!response.ok) throw new Error(response.status);
      const idx = await response.json();
      const boards = idx.boards || [];
      const stocks = idx.stocks.map(([code, name, price, change, board, hasDetail]) => (
        { code, name, price, change, board: boards[board] || "", hasDetail: Boolean(hasDetail) }
      ));
      data = { ...idx, stocks };
      byCode = new Map(stocks.map((s) => [s.code, s]));
      details = new Map();
      loadedShards = new Set();
    }).catch((error) => { loading = null; throw error; });
    return loading;
  }

  function loadShards(ids) {
    const ver = data.updated ? `?v=${encodeURIComponent(data.updated)}` : "";
    return Promise.all(ids.map((id) => {
      if (loadedShards.has(id)) return Promise.resolve();
      let call = shardCalls.get(id);
      if (!call) {
        call = fetch(`src/data/stocks/${String(id).padStart(2, "0")}.json${ver}`).then((response) => {
          if (!response.ok) throw new Error(response.status);
          return response.json();
        }).then((shard) => {
          for (const [code, entry] of Object.entries(shard)) details.set(code, entry);
          loadedShards.add(id);
        }).catch((error) => { shardCalls.delete(id); throw error; });
        shardCalls.set(id, call);
      }
      return call;
    }));
  }

  const plain = (text) => text.toUpperCase().replaceAll("臺", "台").replace(/\s+/g, "");
  function search(text) {
    const wanted = plain(text);
    if (!wanted) return [];
    const score = (s) => {
      const name = plain(s.name);
      if (s.code === wanted || name === wanted) return 0;
      if (s.code.startsWith(wanted)) return 1;
      if (name.startsWith(wanted)) return 2;
      return name.includes(wanted) ? 3 : 9;
    };
    // Among equals, stocks people trade most come first; ETFs with long codes last.
    const busy = new Map(data.newsCodes.map((code, place) => [code, place]));
    return data.stocks.map((s) => [score(s), busy.get(s.code) ?? 999, s]).filter(([points]) => points < 9)
      .sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2].code.localeCompare(b[2].code)).slice(0, 7).map(([, , s]) => s);
  }

  function close() {
    matches = [];
    options.hidden = true;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
  }
  function paintOptions() {
    options.replaceChildren(...matches.map((s, i) => el("li", {
      role: "option", id: `mine-option-${i}`, "aria-selected": String(i === active),
      onmousedown: (event) => event.preventDefault(), // keep the focus in the box
      onclick: () => add(s.code),
    }, el("b", {}, s.code), el("span", {}, s.name), el("span", {}, mine.includes(s.code) ? "已加入" : s.board))));
    options.hidden = !matches.length;
    input.setAttribute("aria-expanded", String(matches.length > 0));
    if (matches.length) input.setAttribute("aria-activedescendant", `mine-option-${active}`);
    else input.removeAttribute("aria-activedescendant");
  }
  async function suggest() {
    try { await load(); } catch { $("mine-status").textContent = "股票清單沒有載入，請稍後再試。"; return; }
    matches = search(input.value);
    active = 0;
    paintOptions();
    $("mine-status").textContent = input.value.trim() && !matches.length ? "找不到這檔。目前有上市、上櫃股票、ETF 和 30 檔常見美股。" : "";
  }

  async function add(code) {
    input.value = "";
    close();
    if (mine.includes(code)) { $("mine-status").textContent = "這檔已經在名單裡。"; return; }
    if (mine.length >= LIMIT) { $("mine-status").textContent = `最多放 ${LIMIT} 檔，請先移除一檔。`; return; }
    mine.push(code);
    $("mine-status").textContent = save() ? "" : "這個瀏覽器不允許儲存，關掉頁面後名單會消失。";
    await show();
  }
  function remove(code) {
    mine = mine.filter((c) => c !== code);
    save();
    $("mine-status").textContent = `已移除 ${byCode.get(code)?.name || code}。`;
    show();
    input.focus({ preventScroll: true });
  }

  function newsOf(code) {
    return details.get(code)?.news || [];
  }
  function noticesOf(code) {
    return details.get(code)?.notices || [];
  }
  function card(code) {
    const stock = byCode.get(code);
    const drop = el("button", { type: "button", onclick: () => remove(code), "aria-label": `移除 ${stock?.name || code}` }, "移除");
    if (!stock) return el("article", { class: "stock" }, el("div", { class: "stock-head" }, el("h3", {}, code), drop), el("p", { class: "none" }, "這次的資料裡沒有這檔，可能已下市或改代號。"));
    const news = newsOf(code);
    const notices = noticesOf(code).slice(0, 5);
    const change = stock.change;
    const direction = change > 0 ? "up" : change < 0 ? "down" : "";
    const head = el("div", { class: "stock-head" }, el("h3", {}, stock.name, el("small", {}, code)),
      el("span", {}, stock.price === null ? "沒有成交價" : `${stock.board === "美股" ? "$" : ""}${stock.price.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`),
      change === null ? null : el("b", { class: direction }, `${change > 0 ? "▲" : change < 0 ? "▼" : ""} ${Math.abs(change).toFixed(2)}%`), drop);
    const items = [
      ...news.map((n) => el("li", {}, n.who && !n.title.includes(n.who) ? `${n.who}：` : "", link(n.url, n.title.length > 160 ? `${n.title.slice(0, 90)}…` : n.title),
        el("span", { class: "meta" }, n.who ? el("b", {}, "名人發言 ") : null, `${when(n.at)}，${n.source}${n.outlets > 1 ? `等 ${n.outlets} 家` : ""}`))),
      ...notices.map((n) => el("li", {}, n.text ? el("details", {}, el("summary", {}, n.title), el("p", {}, n.text)) : link("https://mops.twse.com.tw/mops/#/web/t05st02", n.title),
        el("span", { class: "meta" }, el("b", {}, "公司公告"), ` ${when(n.at)}`))),
    ];
    const more = link(`https://news.google.com/search?q=${encodeURIComponent(stock.board === "美股" ? stock.name : `${stock.name.replace(/\*|-KY.*$/g, "")} ${code}`)}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant`, "到 Google 新聞找");
    const unread = (data.newsUnread || []).includes(code); // the search itself failed, which is not the same as no news
    const searched = data.newsCodes.includes(code) && !unread;
    return el("article", { class: "stock" }, head, items.length ? el("ul", {}, ...items) : null,
      items.length && (news.length || searched) ? null
        : el("p", { class: "none" }, searched ? "過去 24 小時沒有看到相關新聞或公告。" : `${items.length ? "" : "近幾天沒有公告。"}${unread ? "今天的新聞搜尋沒有成功" : "這檔不在成交值前幾百大，沒有自動找新聞"}，可以`, searched ? null : more, searched ? null : "。"));
  }

  function paint() {
    const empty = !mine.length;
    $("mine-try").hidden = !empty;
    $("mine-list").hidden = empty;
    if (empty) {
      $("mine-try").replaceChildren("加入你的股票，每天先看到跟它有關的消息：",
        ...SUGGESTED.map(([code, name]) => el("button", { type: "button", onclick: () => add(code) }, name)));
      $("mine-stamp").textContent = "";
      $("mine-note").textContent = note;
      $("mine-brief")?.remove();
      return;
    }
    if (!data) return;
    // Stocks with something to read come first; otherwise the reader's own order.
    const count = (code) => newsOf(code).length + noticesOf(code).length;
    const withNews = mine.filter((code) => count(code));
    $("mine-list").replaceChildren(...withNews.map(card), ...mine.filter((code) => !count(code)).map(card));
    const old = Date.now() - Date.parse(data.updated) >= 26 * 36e5;
    $("mine-stamp").textContent = `${when(data.updated)} 更新${old ? "，今天的還沒更新" : ""}`;
    const day = (iso) => (iso ? `${Number(iso.slice(5, 7))}/${Number(iso.slice(8))}` : "未知");
    const held = new Set(mine.map((code) => byCode.get(code)?.board).filter(Boolean));
    const prices = Object.entries(data.priceDates).filter(([board]) => held.has(board)).map(([board, date]) => `${board} ${day(date)}`);
    const taiwan = held.has("上市") || held.has("上櫃");
    $("mine-note").textContent = [prices.length ? `股價是${prices.join("、")} 的收盤或最新價。` : "",
      taiwan && data.noticesThrough ? `公司公告來自公開資訊觀測站，目前到 ${day(data.noticesThrough)}。` : "",
      "新聞依標題有沒有提到公司名稱挑選，可能有漏。", note].join("");

    // One line in the summary at the top, so the reader knows before scrolling.
    const line = withNews.length ? `${withNews.slice(0, 4).map((code) => byCode.get(code)?.name || code).join("、")}${withNews.length > 4 ? `等 ${withNews.length} 檔` : ""}有新消息` : "你的股票沒有新消息";
    $("mine-brief")?.remove();
    $("brief").prepend(el("div", { id: "mine-brief" }, el("dt", {}, "自選股"), el("dd", {}, el("a", { href: "#mine" }, line))));
  }

  async function show() {
    if (!mine.length) { paint(); return; }
    if (data && !missingShards(mine).length) { paint(); return; }
    const status = $("mine-status");
    const keep = status.textContent;
    if (!keep) status.textContent = "讀取你的股票消息…";
    try {
      if (!data) await load();
      const need = missingShards(mine);
      if (need.length) await loadShards(need);
      if (status.textContent === "讀取你的股票消息…") status.textContent = "";
      paint();
    } catch {
      status.textContent = "自選股的消息沒有載入，請重新整理。";
    }
  }

  input.addEventListener("focus", () => { load().catch(() => {}); });
  input.addEventListener("input", (event) => { if (!event.isComposing) suggest(); });
  input.addEventListener("compositionend", suggest); // Chinese input methods
  input.addEventListener("blur", close);
  input.addEventListener("keydown", (event) => {
    if (event.isComposing) return;
    if (event.key === "Escape") close();
    else if (event.key === "Enter" && matches.length) { event.preventDefault(); add(matches[active].code); }
    else if ((event.key === "ArrowDown" || event.key === "ArrowUp") && matches.length) {
      event.preventDefault();
      active = (active + (event.key === "ArrowDown" ? 1 : matches.length - 1)) % matches.length;
      paintOptions();
    }
  });
  window.addEventListener("storage", (event) => { if (event.key === KEY) { mine = read(); show(); } }); // another tab
  show();
})();
