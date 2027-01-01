(() => {
  "use strict";

  const DATA = window.TW_KOLS_DATA;
  if (!DATA || !Array.isArray(DATA.profiles)) {
    document.body.innerHTML = "<main style='padding:40px;font-family:sans-serif'>無法載入台灣財經 YT 資料集（src/data/tw-kols.js）。</main>";
    return;
  }

  function loadJson(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch {
      return fallback;
    }
  }

  function saveJson(key, value) {
    try {
      localStorage.setItem(key, JSON.stringify(value));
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

  // Only http(s) links reach the page, even if a data file is ever wrong (AGENTS.md: link only to http(s)).
  function safeUrl(url) {
    return /^https?:\/\//i.test(String(url ?? "")) ? url : "#";
  }

  const state = {
    category: "all",
    stance: "all",
    starredOnly: false,
    profileQuery: "",
    feedChannel: "all",
    feedTopic: "all",
    hideShorts: false,
    feedQuery: "",
    starredKols: loadJson("twkol_starred_v1", {}),
    kolNotes: loadJson("twkol_notes_v1", {}),
    personalLogs: loadJson("twkol_personal_logs_v1", []),
  };

  function tagToneClass(tag) {
    if (tag.includes("政策") || tag.includes("警報") || tag.includes("資安")) return "tag-crimson";
    if (tag.includes("AI") || tag.includes("半導體") || tag.includes("必追")) return "tag-emerald";
    if (tag.includes("央行") || tag.includes("ETF") || tag.includes("總經")) return "tag-amber";
    return "";
  }

  function stanceBadgeClass(stance) {
    if (stance === "bullish") return "stance-beneficiary";
    if (stance === "bearish") return "stance-eroded";
    return "stance-warning";
  }

  // "2026-12-22" as "12/22"
  function shortDate(iso) {
    const [, month, day] = String(iso || "").split("-");
    return day ? `${Number(month)}/${Number(day)}` : "";
  }

  function stanceDate(p) {
    return p.stanceDate || (p.featuredVideos || []).map((v) => v.date).sort().pop() || "";
  }

  // Why the stance carries the date it does, after the latest weekly review.
  function stanceNote(p) {
    const date = shortDate(stanceDate(p));
    const reviewed = p.stanceCheck && p.stanceCheck.on === DATA.stanceReview?.on ? p.stanceCheck.status : "";
    if (reviewed === "no-video") return `沒有新影片，沿用 ${date} 的看法`;
    if (reviewed === "unclear") return `新影片沒談後市，沿用 ${date} 的看法`;
    if (reviewed === "unsure" || reviewed === "failed") return `新影片還無法確認，沿用 ${date} 的看法`;
    return `依 ${date} 影片`;
  }

  function changeText(p) {
    if (!p.stanceChange) return "";
    const label = (key) => STANCE_GROUPS.find((g) => g.key === key)?.label || "";
    return `${label(p.stanceChange.from)} → ${label(p.stanceChange.to)}`;
  }

  function initScrollTracking() {
    const bar = document.getElementById("reading-progress");
    const links = Array.from(document.querySelectorAll(".nav-link[data-section]"));
    const sections = links.map((a) => document.getElementById(a.dataset.section)).filter(Boolean);

    function onScroll() {
      const docHeight = document.documentElement.scrollHeight - window.innerHeight;
      const pct = docHeight > 0 ? Math.min(100, Math.max(0, (window.scrollY / docHeight) * 100)) : 0;
      bar.style.width = `${pct.toFixed(1)}%`;

      let activeId = sections[0]?.id;
      for (const sec of sections) {
        if (sec.getBoundingClientRect().top <= 145) activeId = sec.id;
      }
      links.forEach((a) => {
        const current = a.dataset.section === activeId;
        a.classList.toggle("active", current);
        if (current) a.setAttribute("aria-current", "location");
        else a.removeAttribute("aria-current");
      });
    }

    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  function renderKpis() {
    const profiles = DATA.profiles || [];
    const videos = DATA.recentVideos || [];
    const mustWatch = profiles.filter((p) => p.signalTier === "每日必追").length;
    const starredCount = Object.values(state.starredKols).filter(Boolean).length;

    const navVidCount = document.getElementById("nav-kol-video-count");
    if (navVidCount) navVidCount.textContent = String(videos.length);

    const kpis = [
      { label: "精選追蹤台灣頻道", value: String(profiles.length), delta: "官方 YouTube RSS 驗證", tone: "navy" },
      { label: "自動收錄最新影片", value: String(videos.length), delta: "每日隨晨報滾動更新", tone: "emerald" },
      { label: "每日必追一線頻道", value: String(mustWatch), delta: "游庭皓 / M平方 / 股癌 / 財女珍妮", tone: "crimson" },
      { label: "我收藏的必看頻道", value: String(starredCount), delta: "點擊卡片 ☆ 收藏保存本機", tone: "amber" },
      { label: "我的收看分析筆記", value: String(state.personalLogs.length), delta: "支援一鍵匯出 JSON 備份", tone: "navy" },
    ];

    document.getElementById("twkol-kpi-strip").innerHTML = kpis
      .map(
        (k) => `
        <div class="kpi-card tone-${k.tone}">
          <div class="kpi-label">${escapeHtml(k.label)}</div>
          <div class="kpi-value">${escapeHtml(k.value)}</div>
          <div class="kpi-delta">${escapeHtml(k.delta)}</div>
        </div>`
      )
      .join("");
  }

  function topicCell(p, key) {
    const date = p.topicDates?.[key];
    const older = date && date < stanceDate(p) ? `<span class="stance-date">${shortDate(date)} 的看法</span>` : "";
    return `<td>${escapeHtml(p.topicStances?.[key] || "")}${older}</td>`;
  }

  function renderStaticSections() {
    document.getElementById("twkol-period-note").textContent = DATA.periodNote || "";
    document.getElementById("twkol-updated-at").textContent = `RSS 最後同步：${DATA.updatedAt || ""}`;

    const cs = DATA.consensusSummary || {};
    document.getElementById("twkol-consensus-title").textContent = cs.consensusTitle || "本週台灣財經圈共識";
    document.getElementById("twkol-divergence-title").textContent = cs.divergenceTitle || "反直覺分歧與警訊";
    document.getElementById("twkol-consensus-list").innerHTML = (cs.consensusPoints || [])
      .map((pt, i) => `<div class="kol-item"><div class="kol-creator">共識 0${i + 1}</div><p>${escapeHtml(pt)}</p></div>`)
      .join("");
    document.getElementById("twkol-divergence-list").innerHTML = (cs.divergencePoints || [])
      .map((pt, i) => `<div class="kol-item"><div class="kol-creator">分歧 0${i + 1}</div><p>${escapeHtml(pt)}</p></div>`)
      .join("");

    const profiles = DATA.profiles || [];
    document.getElementById("twkol-matrix-body").innerHTML = profiles
      .map(
        (p) => `
        <tr>
          <td>
            <a href="#kol-card-${escapeHtml(p.id)}" class="matrix-jump-link">${escapeHtml(p.name)}</a><br/>
            <span class="tag-pill ${p.signalTier === "每日必追" ? "tag-crimson" : "tag-emerald"}">${escapeHtml(p.signalTier)}</span>
          </td>
          <td>
            <span class="stance-badge ${stanceBadgeClass(p.stance)}">${escapeHtml(p.stanceLabel)}</span>
            ${p.stanceChange ? `<span class="stance-changed">改變看法：${escapeHtml(changeText(p))}</span>` : ""}
            <span class="stance-date">${escapeHtml(stanceNote(p))}</span>
          </td>
          ${["aiSemis", "taiwanStock", "ratesBonds", "housingEtf"].map((key) => topicCell(p, key)).join("")}
        </tr>`
      )
      .join("");

    document.getElementById("twkol-datalist").innerHTML = profiles
      .map((p) => `<option value="${escapeHtml(p.name)}"></option>`)
      .join("");

    document.getElementById("twkol-feed-channel-select").innerHTML =
      `<option value="all">全部 ${profiles.length} 個頻道</option>` +
      profiles.map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.name)}</option>`).join("");
  }

  // Left to right on the map, most cautious first.
  const STANCE_GROUPS = [
    { key: "bearish", label: "偏空", hint: "先保守", icon: "M12 4v15M5 12l7 7 7-7" },
    { key: "cautious", label: "謹慎", hint: "有疑慮，先小心", icon: "M12 4v10M12 19v.5" },
    { key: "neutral", label: "中性", hint: "只看數據", icon: "M5 9h14M5 15h14" },
    { key: "hold", label: "長線持有", hint: "不猜短期漲跌", icon: "M4 12h15M13 6l6 6-6 6" },
    { key: "bullish", label: "偏多", hint: "看好後市", icon: "M12 20V5M5 12l7-7 7 7" },
  ];

  function renderStanceMap() {
    const profiles = (DATA.profiles || []).filter((p) => p.stanceMap);
    const groups = STANCE_GROUPS.map((g) => ({ ...g, people: profiles.filter((p) => p.stanceMap.group === g.key) }));

    document.getElementById("twkol-stance-summary").textContent =
      `${profiles.length} 位裡：` + groups.filter((g) => g.people.length).reverse().map((g) => `${g.people.length} 位${g.label}`).join("、") + "。";

    const reviewed = DATA.stanceReview?.on;
    const changed = profiles.filter((p) => p.stanceChange);
    document.getElementById("twkol-stance-changes").innerHTML = !reviewed
      ? ""
      : changed.length
        ? `<strong>這次有 ${changed.length} 位改變看法：</strong>` +
          changed.map((p) => `${escapeHtml(p.stanceMap.name)}（${escapeHtml(changeText(p))}）`).join("、")
        : "這次沒有人改變看法。";
    const waiting = reviewed ? profiles.filter((p) => p.stanceCheck?.on !== reviewed || p.stanceCheck.status === "failed").length : 0;
    if (waiting) document.getElementById("twkol-stance-changes").append(`（還有 ${waiting} 位的新影片等待整理）`);
    document.getElementById("twkol-stance-updated").textContent =
      "立場每週末更新" + (reviewed ? `，上次 ${shortDate(reviewed)}。` : "。");

    document.getElementById("twkol-stance-map").innerHTML = groups
      .map(
        (g) => `
        <section class="stance-col stance-col-${g.key}">
          <header class="stance-col-head">
            <svg class="stance-col-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${g.icon}"/></svg>
            <h3>${g.label}<span>${g.people.length} 位</span></h3>
            <p>${g.hint}</p>
          </header>
          ${g.people
            .map(
              (p) => `
              <a class="stance-person ${p.stanceChange ? "is-changed" : ""}" href="#kol-card-${escapeHtml(p.id)}">
                <strong>${escapeHtml(p.stanceMap.name)}</strong>
                <span>${escapeHtml(p.stanceMap.why)}</span>
                ${p.stanceChange ? `<em>改變看法：${escapeHtml(changeText(p))}</em>` : ""}
                <small>${escapeHtml(stanceNote(p))}</small>
              </a>`
            )
            .join("")}
        </section>`
      )
      .join("");
  }

  // One row per channel: a hit rate once there are enough results, and a mark for every scored view.
  function renderScorecard() {
    const card = window.TW_SCORECARD;
    if (!card) return document.getElementById("kol-scorecard").remove();
    const weeks = card.days / 7;
    const scored = card.calls.filter((c) => c.group === "bullish" || c.group === "bearish");
    const settled = scored.filter((c) => "hit" in c);
    const percent = (part, all) => `${Math.round((part / all) * 100)}%`;
    const signed = (n) => `${n > 0 ? "+" : ""}${n.toFixed(1)}%`;
    const dueDate = (c) => {
      const day = new Date(`${c.date}T00:00:00Z`);
      day.setUTCDate(day.getUTCDate() + card.days);
      return day.toISOString().slice(0, 10);
    };

    const rows = (DATA.profiles || []).map((p) => {
      const calls = scored.filter((c) => c.id === p.id).sort((a, b) => a.date.localeCompare(b.date));
      const done = calls.filter((c) => "hit" in c);
      const hits = done.filter((c) => c.hit).length;
      return { p, calls, done: done.length, hits, rate: done.length >= card.minimum ? hits / done.length : -1 };
    });
    rows.sort((a, b) => b.rate - a.rate || b.done - a.done || b.calls.length - a.calls.length);

    const next = scored.filter((c) => !("hit" in c)).map(dueDate).sort()[0];
    document.getElementById("twkol-score-summary").textContent = settled.length
      ? `已對答案 ${settled.length} 次，說中 ${settled.filter((c) => c.hit).length} 次。如果每次都猜漲，會中 ${settled.filter((c) => c.change > 0).length} 次。`
      : scored.length
        ? `已記下 ${scored.length} 次看多或看空，${shortDate(next)} 起開始對答案。`
        : `剛開始記錄。每週末記下誰看多、誰看空，${weeks} 週後對答案。`;

    const leans = (p) => p.stanceMap?.group === "bullish" || p.stanceMap?.group === "bearish";
    const groupLabel = (p) => STANCE_GROUPS.find((g) => g.key === p.stanceMap?.group)?.label || "";
    const unscored = rows.filter((r) => !r.calls.length && !leans(r.p)).map((r) => `${r.p.stanceMap?.name || r.p.name}（${groupLabel(r.p)}）`);
    document.getElementById("twkol-score-unscored").textContent = unscored.length
      ? `目前不計分：${unscored.join("、")}。他們沒有說會漲或會跌，改口後就開始記。` : "";

    document.getElementById("twkol-score-list").innerHTML = rows
      .filter((r) => r.calls.length || leans(r.p))
      .map(({ p, calls, done, hits, rate }) => {
        const marks = calls.map((c) => {
          const up = c.group === "bullish";
          const state = "hit" in c ? (c.hit ? "hit" : "miss") : "wait";
          const result = state === "wait" ? `${shortDate(dueDate(c))} 對答案` : state === "hit" ? "說中" : "沒說中";
          const move = "change" in c ? `，大盤${state === "wait" ? "目前" : ""} ${signed(c.change)}` : "";
          const text = `${shortDate(c.date)} ${up ? "看多" : "看空"}，${result}${move}`;
          return `<a class="score-mark is-${state}" href="${escapeHtml(safeUrl(c.url))}" target="_blank" rel="noopener noreferrer" title="${escapeHtml(`${text}。他說：${c.said}`)}" aria-label="${escapeHtml(text)}">
            <b>${state === "hit" ? "✓" : state === "miss" ? "✗" : "…"}</b>${up ? "看多" : "看空"}<small>${shortDate(c.date)}</small></a>`;
        });
        const value = rate >= 0 ? percent(hits, done) : done ? `${done} 次中 ${hits}` : calls.length ? "等待對答案" : `目前${groupLabel(p)}`;
        const note = rate >= 0 ? `${done} 次說中 ${hits} 次` : done ? `滿 ${card.minimum} 次才算命中率` : "";
        return `
          <li class="score-row">
            <div class="score-who"><strong>${escapeHtml(p.stanceMap?.name || p.name)}</strong><small>對照${escapeHtml(card.markets[card.channels[p.id]] || "")}</small></div>
            <div class="score-value ${rate >= 0 ? "has-rate" : ""}">${value}${note ? `<small>${note}</small>` : ""}</div>
            <div class="score-marks">${marks.join("") || `<span class="score-empty">等週末整理新影片，確認後開始記</span>`}</div>
          </li>`;
      })
      .join("");

    document.getElementById("twkol-score-rules").innerHTML = [
      "只記影片裡親口說過、找得到時間點的看法，每人每週最多一次。早期只看標題整理的立場不算。",
      `從影片當天的大盤收盤價算起，${weeks} 週後看多而大盤漲，或看空而大盤跌，就算說中。`,
      "專講美股的頻道對照那斯達克指數，其他人對照台股加權指數。",
      "「謹慎」「中性」「長線持有」沒有說會漲或會跌，所以不計分。",
      `滿 ${card.minimum} 次才顯示命中率。次數少時，運氣的影響很大。`,
      "立場由 AI 看影片判斷，可能有誤，點每次紀錄可以看原片。這不是投資建議。",
    ].map((rule) => `<li>${rule}</li>`).join("");
  }

  function renderProfiles() {
    const q = state.profileQuery.trim().toLowerCase();
    const filtered = (DATA.profiles || []).filter((p) => {
      if (state.category !== "all" && p.category !== state.category) return false;
      if (state.stance !== "all" && p.stance !== state.stance) return false;
      if (state.starredOnly && !state.starredKols[p.id]) return false;
      if (q) {
        const hay = [
          p.name, p.categoryLabel, p.style, p.worthWatching, p.watchOut,
          ...(p.featuredVideos || []).flatMap((v) => [v.title, ...(v.highlights || [])]),
        ].join(" ").toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const grid = document.getElementById("twkol-profiles-grid");
    if (!filtered.length) {
      grid.innerHTML = `<p class="subsection-note">沒有符合目前篩選條件的台灣財經 YouTuber。</p>`;
      return;
    }

    grid.innerHTML = filtered
      .map((p) => {
        const starred = Boolean(state.starredKols[p.id]);
        const noteVal = state.kolNotes[p.id] || "";
        return `
          <article class="tw-kol-card ${starred ? "is-starred" : ""}" id="kol-card-${escapeHtml(p.id)}">
            <div class="tw-kol-head">
              <div>
                <h3 class="tw-kol-title">${escapeHtml(p.name)}</h3>
                <div class="tw-kol-badges">
                  <span class="tag-pill ${p.signalTier === "每日必追" ? "tag-crimson" : "tag-emerald"}">${escapeHtml(p.signalTier)}</span>
                  <span class="tag-pill">${escapeHtml(p.categoryLabel)}</span>
                  <span class="stance-badge ${stanceBadgeClass(p.stance)}">${escapeHtml(p.stanceLabel)}</span>
                </div>
              </div>
              <div class="tw-kol-actions">
                <button type="button" class="btn-star ${starred ? "active" : ""}" data-star-kol="${escapeHtml(p.id)}" aria-pressed="${starred}" aria-label="${starred ? "取消收藏" : "收藏"} ${escapeHtml(p.name)}">
                  ${starred ? "★ 已收藏" : "☆ 收藏"}
                </button>
                <a class="btn-ghost" href="${escapeHtml(safeUrl(p.channelUrl))}" target="_blank" rel="noopener noreferrer">頻道 ↗</a>
              </div>
            </div>

            <div class="tw-kol-summary-grid">
              <div>${escapeHtml(p.style)}</div>
              <div class="tw-kol-why"><strong>為什麼值得看：</strong>${escapeHtml(p.worthWatching)}</div>
              <div class="tw-kol-blindspot"><strong>閱讀盲區提醒：</strong>${escapeHtml(p.watchOut)}</div>
            </div>

            ${(p.stanceEvidence || []).length ? `
            <div class="tw-kol-evidence">
              <strong>為什麼歸在「${escapeHtml(STANCE_GROUPS.find((g) => g.key === p.stanceMap?.group)?.label || "")}」？</strong>
              <ul>
                ${p.stanceEvidence
                  .map(
                    (e) => `<li>${escapeHtml(e.said)}（<a href="${escapeHtml(safeUrl(e.url))}" target="_blank" rel="noopener noreferrer" title="${escapeHtml(e.title)}">${shortDate(e.date)} 影片 ${escapeHtml(e.at)} ↗</a>）</li>`
                  )
                  .join("")}
              </ul>
            </div>` : ""}

            <div class="tw-kol-videos">
              <h4 class="tw-kol-videos-heading">近期說了什麼</h4>
              ${(p.featuredVideos || [])
                .map(
                  (v) => `
                  <div class="kol-video-item">
                    <div class="kol-video-top">
                      <a class="kol-video-link" href="${escapeHtml(safeUrl(v.url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(v.title)}</a>
                      <span class="kol-video-date">${escapeHtml(v.date)}</span>
                    </div>
                    <ul class="kol-video-bullets">
                      ${(v.highlights || []).map((h) => `<li>${escapeHtml(h)}</li>`).join("")}
                    </ul>
                  </div>`
                )
                .join("")}
            </div>

            <details class="kol-note-details" ${noteVal ? "open" : ""}>
              <summary>📝 我的專屬收看筆記${noteVal ? "（已儲存）" : ""}</summary>
              <textarea class="kol-note-textarea" rows="2" data-kol-note="${escapeHtml(p.id)}" aria-label="${escapeHtml(p.name)} 的專屬收看筆記" placeholder="記下你對 ${escapeHtml(p.name)} 觀點的驗證或想法（自動存檔於本機）…">${escapeHtml(noteVal)}</textarea>
            </details>
          </article>`;
      })
      .join("");

    grid.querySelectorAll("[data-star-kol]").forEach((btn, idx) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.starKol;
        state.starredKols[id] = !state.starredKols[id];
        saveJson("twkol_starred_v1", state.starredKols);
        renderKpis();
        renderProfiles();
        const buttons = Array.from(grid.querySelectorAll("[data-star-kol]"));
        const target = buttons.find((b) => b.dataset.starKol === id) || buttons[Math.min(idx, buttons.length - 1)] || document.getElementById("twkol-starred-only");
        target?.focus({ preventScroll: true });
      });
    });

    grid.querySelectorAll("[data-kol-note]").forEach((ta) => {
      ta.addEventListener("input", (e) => {
        state.kolNotes[e.target.dataset.kolNote] = e.target.value;
        saveJson("twkol_notes_v1", state.kolNotes);
      });
    });
  }

  function renderPersonalLogs() {
    const list = document.getElementById("personal-logs-list");
    if (!state.personalLogs.length) {
      list.innerHTML = `<p class="subsection-note">尚未新增個人收看筆記。你可以在上方表單隨時記錄聽到的金句與後續驗證點。</p>`;
      return;
    }

    list.innerHTML = state.personalLogs
      .map(
        (item) => `
        <article class="log-entry-card">
          <div class="log-entry-top">
            <span class="tag-pill">${escapeHtml(item.kolName)}</span>
            <span class="tag-pill tag-amber">${escapeHtml(item.stance)}</span>
            <span class="kol-video-date">${escapeHtml(item.date)}</span>
            <button type="button" class="btn-delete-log" data-del-log="${escapeHtml(item.id)}" aria-label="刪除 ${escapeHtml(item.kolName)} 的筆記：${escapeHtml(item.title)}">刪除</button>
          </div>
          <h4 class="wire-title">
            ${
              item.url
                ? `<a href="${escapeHtml(safeUrl(item.url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(item.title)} ↗</a>`
                : escapeHtml(item.title)
            }
          </h4>
          <p class="wire-summary">${escapeHtml(item.notes)}</p>
        </article>`
      )
      .join("");

    list.querySelectorAll("[data-del-log]").forEach((btn, idx) => {
      btn.addEventListener("click", () => {
        state.personalLogs = state.personalLogs.filter((x) => x.id !== btn.dataset.delLog);
        saveJson("twkol_personal_logs_v1", state.personalLogs);
        renderKpis();
        renderPersonalLogs();
        const buttons = Array.from(list.querySelectorAll("[data-del-log]"));
        const target = buttons[Math.min(idx, buttons.length - 1)] || document.getElementById("log-kol-name");
        target?.focus({ preventScroll: true });
      });
    });
  }

  function renderLiveFeed() {
    const videos = DATA.recentVideos || [];
    const q = state.feedQuery.trim().toLowerCase();

    const filtered = videos.filter((v) => {
      if (state.feedChannel !== "all" && v.kolId !== state.feedChannel) return false;
      if (state.feedTopic !== "all" && v.topicTag !== state.feedTopic) return false;
      if (state.hideShorts && v.isShort) return false;
      if (q && !v.title.toLowerCase().includes(q) && !v.kolName.toLowerCase().includes(q) && !(v.summary || "").toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });

    document.getElementById("twkol-feed-status").textContent =
      `顯示 ${filtered.length} / ${videos.length} 支最新自動收錄影片（最後同步：${DATA.updatedAt || ""}）`;

    const grid = document.getElementById("twkol-live-feed-grid");
    if (!filtered.length) {
      grid.innerHTML = `<p class="subsection-note">查無符合條件的最新上架影片。</p>`;
      return;
    }

    grid.innerHTML = filtered
      .map(
        (v) => `
        <article class="wire-card">
          <div class="wire-meta">
            <span class="tag-pill">${escapeHtml(v.kolName)}</span>
            <span class="tag-pill ${tagToneClass(v.topicTag || "")}">${escapeHtml(v.topicTag || "市場綜合")}</span>
            ${v.isShort ? `<span class="tag-pill tag-amber">Shorts</span>` : ""}
            <span class="wire-date">${escapeHtml(v.publishedAt || "")}</span>
          </div>
          <h4 class="wire-title">
            <a href="${escapeHtml(safeUrl(v.url))}" target="_blank" rel="noopener noreferrer">${escapeHtml(v.title)}</a>
          </h4>
          <p class="wire-summary">${escapeHtml(v.summary || "")}</p>
        </article>`
      )
      .join("");
  }

  function exportLogsJson() {
    const payload = {
      exportedAt: new Date().toISOString(),
      starredKols: state.starredKols,
      kolNotes: state.kolNotes,
      personalLogs: state.personalLogs,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `tw-kol-notes-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  function bindControls() {
    const activate = (selector, current) => {
      document.querySelectorAll(selector).forEach((b) => {
        const on = b === current;
        b.classList.toggle("active", on);
        b.setAttribute("aria-pressed", String(on));
      });
    };

    document.querySelectorAll("#twkol-cat-filters .chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        activate("#twkol-cat-filters .chip", btn);
        state.category = btn.dataset.cat;
        renderProfiles();
      });
    });

    document.querySelectorAll("#twkol-stance-filters .chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        activate("#twkol-stance-filters .chip", btn);
        state.stance = btn.dataset.kolStance;
        renderProfiles();
      });
    });

    const starredBtn = document.getElementById("twkol-starred-only");
    starredBtn.addEventListener("click", () => {
      state.starredOnly = !state.starredOnly;
      starredBtn.classList.toggle("active", state.starredOnly);
      starredBtn.setAttribute("aria-pressed", String(state.starredOnly));
      renderProfiles();
    });

    document.getElementById("twkol-profile-search").addEventListener("input", (e) => {
      state.profileQuery = e.target.value;
      renderProfiles();
    });

    document.getElementById("twkol-feed-channel-select").addEventListener("change", (e) => {
      state.feedChannel = e.target.value;
      renderLiveFeed();
    });

    document.querySelectorAll("#twkol-feed-topic-filters .chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        activate("#twkol-feed-topic-filters .chip", btn);
        state.feedTopic = btn.dataset.topic;
        renderLiveFeed();
      });
    });

    document.getElementById("twkol-hide-shorts").addEventListener("change", (e) => {
      state.hideShorts = e.target.checked;
      renderLiveFeed();
    });

    document.getElementById("twkol-feed-search").addEventListener("input", (e) => {
      state.feedQuery = e.target.value;
      renderLiveFeed();
    });

    const dateInput = document.getElementById("log-date");
    if (dateInput && !dateInput.value) dateInput.value = new Date().toISOString().slice(0, 10);

    document.getElementById("kol-log-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const entry = {
        id: `log-${Date.now()}`,
        kolName: document.getElementById("log-kol-name").value.trim(),
        date: document.getElementById("log-date").value,
        stance: document.getElementById("log-stance").value,
        title: document.getElementById("log-title").value.trim(),
        url: document.getElementById("log-url").value.trim(),
        notes: document.getElementById("log-notes").value.trim(),
      };
      if (!entry.kolName || !entry.title || !entry.notes) return;
      state.personalLogs.unshift(entry);
      saveJson("twkol_personal_logs_v1", state.personalLogs);
      e.target.reset();
      if (dateInput) dateInput.value = new Date().toISOString().slice(0, 10);
      renderKpis();
      renderPersonalLogs();
    });

    document.getElementById("export-kol-logs-btn").addEventListener("click", exportLogsJson);
  }

  renderStaticSections();
  renderStanceMap();
  renderScorecard();
  renderKpis();
  renderProfiles();
  renderPersonalLogs();
  renderLiveFeed();
  bindControls();
  initScrollTracking();
})();
