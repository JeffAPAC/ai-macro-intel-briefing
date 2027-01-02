/* #view-outlook：台灣房仲怎麼看 2026、2027（data/broker_outlook.json，人工整理、每句附來源） */
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const safeUrl = (u) => (/^https?:\/\//i.test(String(u || "")) ? String(u) : "");
  const link = (url, text) => {
    const u = safeUrl(url);
    return u ? `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(text)}</a>` : esc(text);
  };
  const TABLE_COLS = [["price", "2027 房價"], ["volume", "2027 交易量"], ["presale", "預售屋"], ["resale", "中古屋"]];

  let data = null;
  let year = "all";
  let rendered = false;

  function renderHead() {
    $("#ol-title").textContent = data.title;
    $("#ol-lede").textContent = data.lede;
    $("#ol-updated").textContent = `整理日期 ${data.updated}・${data.brokers.length} 組看法`;
    $("#ol-bg").innerHTML = (data.background || []).map((b) =>
      `<li>${esc(b.text)} <span class="ol-src">${esc(b.date)}・${link(b.url, b.src)}</span></li>`).join("");
    $("#ol-consensus").innerHTML = (data.consensus || []).map((t) => `<li>${esc(t)}</li>`).join("");
    $("#ol-disagree").innerHTML = (data.disagreements || []).map((d) =>
      `<li><b>${esc(d.topic)}</b>：${esc(d.text)}</li>`).join("");
  }

  function renderTable() {
    const head = `<tr><th scope="col">誰說的</th><th scope="col">一句話</th>${TABLE_COLS.map(([, t]) => `<th scope="col">${esc(t)}</th>`).join("")}</tr>`;
    const rows = data.brokers.map((b) => `<tr>
        <td><a href="#outlook" data-jump="ol-${esc(b.id)}"><b>${esc(b.name)}</b></a><br><span class="tag ${esc(b.tone)}">${esc(b.stance)}</span></td>
        <td>${esc(b.summary2027)}</td>
        ${TABLE_COLS.map(([k]) => `<td>${esc(b.table?.[k] || "—")}</td>`).join("")}
      </tr>`).join("");
    $("#ol-table").innerHTML = `<table class="plain ol-table"><thead>${head}</thead><tbody>${rows}</tbody></table>`;
  }

  function renderScorecard() {
    const sc = data.scorecard;
    if (!sc) return;
    $("#ol-score").innerHTML = `
      <table class="plain ol-table"><thead><tr><th scope="col">誰</th><th scope="col">事前怎麼看 2026</th><th scope="col">實際</th><th scope="col">對照</th></tr></thead>
      <tbody>${sc.rows.map((r) => `<tr><td><b>${esc(r.who)}</b></td><td>${esc(r.said)}</td><td>${esc(r.actual)}</td><td>${esc(r.verdict)}</td></tr>`).join("")}</tbody></table>
      <p class="note">${esc(sc.note)} 數字來源：${sc.sources.map((s) => link(s.url, s.src)).join("、")}</p>`;
  }

  function renderCards() {
    $("#ol-cards").innerHTML = data.brokers.map((b) => {
      const views = b.views.filter((v) => year === "all" || v.year === year);
      if (!views.length) return "";
      return `<article class="card ol-card" id="ol-${esc(b.id)}">
        <div class="row between"><h3>${esc(b.name)}</h3><span class="tag ${esc(b.tone)}">${esc(b.stance)}</span></div>
        <p class="note ol-people">${esc(b.people)}</p>
        <ul class="ol-views">${views.map((v) => `<li>
          <span class="tag">${esc(v.year)}・${esc(v.topic)}</span>
          <p>${esc(v.text)}</p>
          <span class="ol-src">${esc(v.date)}・${link(v.url, v.src)}</span>
        </li>`).join("")}</ul>
      </article>`;
    }).join("");
    $("#ol-missing").textContent = data.missing || "";
  }

  function bind() {
    $("#ol-year")?.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-v]");
      if (!b) return;
      year = b.dataset.v;
      [...$("#ol-year").children].forEach((x) => {
        const on = x === b;
        x.classList.toggle("on", on);
        x.setAttribute("aria-pressed", String(on));
      });
      renderCards();
    });
    $("#ol-table")?.addEventListener("click", (e) => {
      const a = e.target.closest("a[data-jump]");
      if (!a) return;
      e.preventDefault();
      document.getElementById(a.dataset.jump)?.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }

  async function onShow() {
    if (rendered) return;
    try {
      const res = await fetch("data/broker_outlook.json", { cache: "no-cache" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      data = await res.json();
      renderHead();
      renderTable();
      renderScorecard();
      renderCards();
      bind();
      rendered = true;
    } catch (e) {
      console.error(e);
      $("#ol-cards").innerHTML = `<div class="card load-error">房仲觀點載入失敗（${esc(e.message)}）。請重新整理頁面。</div>`;
    }
  }

  window.OutlookView = { onShow };
})();
