(() => {
  "use strict";
  const day = window.DAILY_BRIEF;
  const $ = (id) => document.getElementById(id);
  if (!day) {
    $("headline").textContent = "今天的晨報沒有載入，請重新整理。";
    return;
  }

  const KIND = { primary: "本人貼文", statement: "發言", coverage: "相關報導" };
  const outletCount = (item) => (Array.isArray(item.outlets) ? item.outlets.length : item.outlets || 1);
  const ZONE = { timeZone: "Asia/Taipei" };
  const clock = (iso) => new Date(iso).toLocaleTimeString("zh-TW", { ...ZONE, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  const dateText = (iso) => new Date(iso).toLocaleDateString("zh-TW", { ...ZONE, month: "numeric", day: "numeric" });
  const when = (iso) => `${dateText(iso)} ${clock(iso)}`;

  // Feed text only ever enters the page as text nodes, and links must be http(s).
  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs)) {
      if (value === undefined || value === null || value === false) continue;
      if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value === true ? "" : value);
    }
    node.append(...children.filter((child) => child !== null && child !== undefined && child !== ""));
    return node;
  }
  const link = (url, text) =>
    /^https?:\/\//i.test(url || "") ? el("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, text) : document.createTextNode(text);
  const safeHref = (url, text) => {
    if (/^https?:\/\//i.test(url || "")) return link(url, text);
    if (typeof url === "string" && url && !url.startsWith("/") && !url.startsWith(".") && !url.split("/").includes("..")
      && /^(?:[a-zA-Z0-9._-]+\/)*[a-zA-Z0-9._-]*(?:#[a-zA-Z0-9._-]+)?$/.test(url)) {
      return el("a", { href: url }, text);
    }
    return document.createTextNode(text);
  };

  function remember(key, value) {
    try { localStorage.setItem(key, value); } catch { /* private mode */ }
  }

  function toggle(button, attribute, storageKey, labels) {
    const root = document.documentElement;
    const [first, second] = Object.keys(labels);
    const paint = () => { button.textContent = labels[root.dataset[attribute]]; };
    button.addEventListener("click", () => {
      root.dataset[attribute] = root.dataset[attribute] === first ? second : first;
      remember(storageKey, root.dataset[attribute]);
      paint();
    });
    paint();
  }

  function renderLead() {
    const built = new Date(day.generatedAt);
    const hours = Math.floor((Date.now() - built) / 36e5);
    if (hours >= 26) {
      $("stale").hidden = false;
      $("stale").textContent = `這份晨報是 ${Math.floor(hours / 24)} 天前產生的，今天的還沒更新。`;
    }
    const lead = document.querySelector(".lead");
    if (lead?.dataset.ssr && lead.dataset.ssr === day.generatedAt) return;
    const full = built.toLocaleDateString("zh-TW", { ...ZONE, year: "numeric", month: "long", day: "numeric", weekday: "long" });
    $("stamp").textContent = `${full}，${clock(day.generatedAt)} 更新`;
    $("headline").replaceChildren(day.headlineUrl ? link(day.headlineUrl, day.headline) : day.headline);
    $("summary").textContent = day.summary;
    if (day.writtenBy !== "rules") {
      $("by").hidden = false;
      $("by").textContent = "總結與翻譯由 AI 根據新聞標題整理，可能有誤，請以原文為準。";
    }
    renderShare();
    const tiles = day.tiles || [];
    $("tiles").hidden = !tiles.length;
    $("tiles").replaceChildren(...tiles.map((t) => el("li", { class: `${t.dir} l${t.level}` },
      el("span", {}, t.name), el("b", {}, t.change), el("small", {}, t.note || t.price))));
    // The tiles already show these numbers. After a US holiday the sentence stays, because it says which day the prices are from.
    const covered = tiles.length ? ["資金", ...(day.night.us ? ["美股"] : [])] : [];
    const brief = day.brief.filter((line) => !covered.includes(line.label));
    const lines = day.watch ? [...brief, { label: "今天留意", text: day.watch }] : brief;
    $("brief").replaceChildren(...lines.map((line) =>
      el("div", {}, el("dt", {}, line.label), el("dd", {}, line.url ? link(line.url, line.text) : line.text))));
  }

  // Links lead to the page of this day, so what a friend opens tomorrow is still what was shared.
  function renderShare() {
    const url = new URL(`daily/${day.date}.html`, document.querySelector('link[rel="canonical"]').href).href;
    const target = encodeURIComponent(url);
    const text = encodeURIComponent(`${day.headline}｜醒來就知道`);
    $("share").replaceChildren(
      link(`https://social-plugins.line.me/lineit/share?url=${target}`, "LINE 分享"),
      link(`https://www.threads.com/intent/post?text=${text}&url=${target}`, "Threads 分享"),
      el("button", { type: "button", "data-copy": url }, "複製連結"));
  }

  // A whole Truth Social post can run to a thousand characters; show its start and let the reader open the rest.
  const LONG = 160;
  const short = (text) => (text.length > LONG ? `${text.slice(0, 90)}…` : text);
  function headlineOf(item) {
    const text = item.titleZh || item.title;
    const original = item.titleZh ? el("span", { class: "orig" }, item.title) : null;
    if (text.length <= LONG) return [link(item.url, text), original];
    return [el("details", {}, el("summary", {}, short(text)), el("p", {}, link(item.url, text)), original)];
  }

  function renderNight() {
    const from = Date.parse(day.night.from);
    const to = Date.parse(day.night.to);
    const x = (iso) => ((Date.parse(iso) - from) / (to - from)) * 100;
    const sky = $("sky");
    sky.append(el("div", { class: "ground" }));

    for (let hour = 0; hour <= 14; hour += 2) {
      const at = new Date(from + hour * 36e5).toISOString();
      const edge = hour === 0 ? " first" : hour === 14 ? " last" : hour % 4 === 2 || hour === 12 ? " minor" : "";
      sky.append(el("span", { class: `tick${edge}`, style: `left:${x(at)}%` }, clock(at)));
    }
    if (day.night.us) {
      const left = x(day.night.us.open);
      const right = day.night.us.close ? x(day.night.us.close) : 100;
      sky.append(el("div", { class: "session", style: `left:${left}%;width:${right - left}%` }, "美股交易中"));
    }

    const seen = new Set();
    const events = [];
    const add = (item, type, who) => {
      const position = x(item.publishedAt);
      if (position < 0 || position > 100 || seen.has(item.url)) return;
      seen.add(item.url);
      events.push({ ...item, type, who, position });
    };
    day.voices.forEach((voice) => voice.items.filter((i) => i.kind !== "coverage").forEach((i) => add(i, "voice", voice.name)));
    day.stories.filter((s) => s.topic !== "creators").forEach((s) => add(s, "story", ""));
    events.sort((a, b) => a.position - b.position);

    const caught = $("caught");
    const show = (event, dot) => {
      sky.querySelectorAll(".dot").forEach((d) => d.setAttribute("aria-pressed", String(d === dot)));
      caught.replaceChildren(el("span", {}, clock(event.publishedAt)), event.who && !(event.titleZh || event.title).includes(event.who) ? `${event.who}：` : "", link(event.url, short(event.titleZh || event.title)));
    };
    if (!events.length) {
      caught.textContent = "這段時間沒有收到新的發言或新聞。";
      return;
    }

    // Stack dots that would overlap, like sand settling on the horizon.
    const width = sky.clientWidth || 1000;
    const placed = [];
    let firstVoice = null;
    for (const event of events) {
      const px = (event.position / 100) * width;
      let level = 0;
      while (level < 7 && placed.some((p) => p.level === level && Math.abs(p.px - px) < 17)) level += 1;
      placed.push({ px, level });
      const dot = el("button", {
        type: "button", class: `dot ${event.type}`, "aria-pressed": "false",
        style: `left:clamp(8px, ${event.position}%, calc(100% - 8px));bottom:${46 + level * 17}px`,
        "aria-label": `${clock(event.publishedAt)} ${event.who} ${short(event.titleZh || event.title)}`,
      });
      dot.addEventListener("mouseenter", () => show(event, dot));
      dot.addEventListener("focus", () => show(event, dot));
      dot.addEventListener("click", () => show(event, dot));
      sky.append(dot);
      if (event.type === "voice" || !firstVoice) firstVoice = [event, dot];
    }
    show(...firstVoice);
  }

  function voiceCard(voice) {
    return el("article", { class: "person" },
      el("h3", {}, voice.name), el("span", { class: "role" }, voice.role),
      voice.note ? el("p", { class: "note-line" }, voice.note) : null,
      el("ul", {}, ...voice.items.map((item) => {
        const count = outletCount(item);
        const more = count > 1 ? `，另有 ${count - 1} 家報導` : "";
        const kind = item.kind === "coverage" ? KIND.coverage : el("b", {}, KIND[item.kind]);
        return el("li", {}, ...headlineOf(item), el("span", { class: "meta" }, kind, ` ${when(item.publishedAt)}，${item.source}${more}`));
      })));
  }

  function renderVoices(group = "all", all = false) {
    const inGroup = day.voices.filter((v) => group === "all" || v.group === group);
    const weight = (v) => v.items.filter((i) => i.kind !== "coverage").length * 100 + v.mentions;
    const active = inGroup.filter((v) => v.items.length).sort((a, b) => weight(b) - weight(a));
    const quiet = inGroup.filter((v) => !v.items.length);
    const shown = all || group !== "all" ? active : active.slice(0, 8);
    $("voices").replaceChildren(...shown.map(voiceCard));
    $("more").hidden = shown.length === active.length;
    $("more").textContent = `再看 ${active.length - shown.length} 位`;
    $("quiet").textContent = quiet.length ? `過去 24 小時沒有新消息：${quiet.map((v) => v.name).join("、")}。` : "";
  }

  function renderTabs() {
    const tabs = [{ id: "all", label: "全部" }, ...day.groups];
    $("voice-tabs").replaceChildren(...tabs.map((tab) => el("button", {
      type: "button", "aria-pressed": String(tab.id === "all"),
      onclick: (event) => {
        $("voice-tabs").querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b === event.currentTarget)));
        renderVoices(tab.id);
      },
    }, tab.label)));
  }

  function sparkline(quote) {
    const values = quote.closes || [];
    if (values.length < 2) return "";
    const low = Math.min(...values);
    const span = Math.max(...values) - low || 1;
    const path = values.map((v, i) => `${i ? "L" : "M"}${((i / (values.length - 1)) * 76).toFixed(1)} ${(22 - ((v - low) / span) * 20).toFixed(1)}`).join("");
    const label = `${quote.name}近 ${values.length} 個交易日，最低 ${low.toLocaleString()}，最高 ${(low + span).toLocaleString()}`;
    const holder = el("div");
    holder.innerHTML = `<svg class="spark" viewBox="0 0 76 24" role="img"><title></title><path d="${path}"/></svg>`;
    holder.querySelector("title").textContent = label;
    return holder.firstChild;
  }

  function changeCell(value, display) {
    const direction = value > 0 ? "up" : value < 0 ? "down" : "";
    return el("td", { class: direction || null }, `${value > 0 ? "▲" : value < 0 ? "▼" : ""} ${String(display).replace(/^[+-]/, "")}`);
  }

  function renderBoard() {
    const { quotes, coverage } = day.market;
    const groups = [...new Set(quotes.map((q) => q.group))];
    $("board").replaceChildren(...groups.map((group) => el("table", {},
      el("caption", {}, group),
      el("thead", {}, el("tr", {}, ...["", "價格", "單日", "五日", "近一個月"].map((h) => el("th", { scope: "col" }, h)))),
      el("tbody", {}, ...quotes.filter((q) => q.group === group).map((q) => el("tr", {},
        el("td", { title: `報價時間 ${q.quoteAsOf ? when(q.quoteAsOf) : "未知"}` }, q.name,
          q.status === "cached" ? el("span", { class: "old" }, `沿用 ${q.quoteAsOf ? when(q.quoteAsOf) : "舊值"}`) : null),
        el("td", {}, q.priceDisplay), changeCell(q.change1d, q.change1dDisplay), changeCell(q.change5d, q.change5dDisplay),
        el("td", {}, sparkline(q))))))));
    const trouble = coverage.cached + coverage.missing + coverage.unknown;
    $("coverage").textContent = `${quotes.length} 項報價來自 Yahoo Finance，可能延遲。` +
      (trouble ? `其中 ${trouble} 項這次沒抓到新報價。` : "") + "游標停在名稱上可看報價時間。";
  }

  function renderNews() {
    $("news").replaceChildren(...day.topics.map((topic) => {
      const stories = day.stories.filter((s) => s.topic === topic.id);
      if (!stories.length) return "";
      return el("section", {}, el("h3", {}, topic.label), el("ul", {}, ...stories.map((s) => el("li", {},
        link(s.url, s.titleZh || s.title), s.titleZh ? el("span", { class: "orig", lang: "en" }, s.title) : null,
        el("span", { class: "meta" }, `${when(s.publishedAt)}，${s.source}${outletCount(s) > 1 ? `等 ${outletCount(s)} 家` : ""}`)))));
    }).filter(Boolean));
  }

  // The housing data has its own schedule; build-site.py pre-renders it so normal loads skip the extra fetch and avoid hero CLS.
  async function renderHouse() {
    const section = $("house");
    if (section?.dataset.ssr) {
      const lead = section.dataset.lead;
      if (lead && !$("brief")?.querySelector('a[href="#house"]')) {
        $("brief").append(el("div", {}, el("dt", {}, "房市"), el("dd", {}, el("a", { href: "#house" }, lead))));
      }
      return;
    }
    const response = await fetch("house/data/home.json", { cache: "no-cache" });
    if (!response.ok) return;
    const house = await response.json();
    $("house-stamp").textContent = `${when(house.updated)} 更新`;
    $("house-facts").replaceChildren(...house.facts.map((fact) => el("div", {}, el("dt", {}, fact.label),
      el("dd", { class: "value" }, safeHref(fact.href, fact.value)), el("dd", { class: "text" }, fact.text))));
    $("house-news").replaceChildren(...house.news.map((item) => el("li", {}, link(item.link, item.title),
      el("span", { class: "meta" }, `${when(item.published)}，${item.source}`))));
    section.hidden = false;
    if (house.lead && !$("brief")?.querySelector('a[href="#house"]')) {
      $("brief").append(el("div", {}, el("dt", {}, "房市"), el("dd", {}, el("a", { href: "#house" }, house.lead))));
    }
  }

  function renderWeekly() {
    const edition = day.weekly;
    if (!edition) return;
    const section = $("weekly");
    if (section?.dataset.ssr === `${edition.period}|${edition.title}`) return;
    section.hidden = false;
    section.replaceChildren(
      el("img", { src: edition.image, alt: "", loading: "lazy", decoding: "async", width: 1344, height: 756 }),
      el("div", {}, el("p", { class: "meta" }, `每週深度，${edition.period}`), el("h2", {}, edition.title),
        el("p", {}, edition.subtitle), el("a", { class: "go", href: "weekly.html" }, "讀這一期")));
  }

  window.BRIEF_TOOLS = { el, link, when }; // for mine.js

  toggle($("updown"), "updown", "intel_updown", { tw: "改成綠漲紅跌", us: "改成紅漲綠跌" });
  renderLead();
  renderNight();
  renderTabs();
  renderVoices();
  $("more").addEventListener("click", () => {
    const firstNew = $("voices").children.length;
    renderVoices("all", true);
    const next = $("voices").children[firstNew];
    if (next) {
      next.tabIndex = -1;
      next.focus();
    }
  });
  renderBoard();
  renderNews();
  renderWeekly();
  renderHouse().catch(() => { /* the brief stands on its own */ });
})();
