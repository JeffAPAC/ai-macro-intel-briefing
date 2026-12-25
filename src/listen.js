// 聽晨報: read 昨晚總結 and 數字與重點 aloud with the browser's own speech, for readers getting ready in the morning.
// Nothing is sent anywhere; the device speaks. Browsers without speech never show the buttons.
(() => {
  "use strict";
  const box = document.getElementById("listen");
  const speech = window.speechSynthesis;
  if (!box || !speech || typeof SpeechSynthesisUtterance === "undefined") return;

  const say = (id) => (document.getElementById(id)?.textContent || "").trim();
  // Symbols that speech engines read badly.
  const tidy = (text) => text
    .replace(/NT\$/g, "新台幣 ")
    .replace(/US\$|\$/g, "美元 ")
    .replace(/([+-]?\d+)\s*bps/g, "$1 個基點")
    .replace(/[▲▼]/g, "");

  function script() {
    const parts = [say("stamp"), say("headline"), "昨晚總結。", say("summary")];
    for (const row of document.querySelectorAll("#brief > div")) {
      const label = row.querySelector("dt")?.textContent.trim();
      const text = row.querySelector("dd")?.textContent.trim();
      if (label && text) parts.push(`${label}：${text}`);
    }
    parts.push("以上是今天的醒來就知道。");
    // Short pieces, because some browsers stop a single long utterance after about 15 seconds.
    return parts.filter(Boolean).map(tidy).join("。").split(/(?<=[。！？；])/).map((s) => s.replace(/^。+/, "").trim()).filter((s) => s.length > 1);
  }

  function voice() {
    const voices = speech.getVoices();
    return voices.find((v) => /zh[-_]TW/i.test(v.lang)) || voices.find((v) => /zh[-_](HK|Hant)/i.test(v.lang)) || voices.find((v) => /^zh/i.test(v.lang)) || null;
  }

  const play = document.createElement("button");
  const stop = document.createElement("button");
  const status = document.createElement("span");
  play.type = stop.type = "button";
  stop.textContent = "停止";
  status.className = "listen-status";
  status.setAttribute("aria-live", "polite");
  let state = "idle";

  function paint(next) {
    state = next;
    play.textContent = state === "playing" ? "暫停" : state === "paused" ? "繼續聽" : "聽今天的晨報";
    play.setAttribute("aria-pressed", String(state === "playing"));
    stop.hidden = state === "idle";
    status.textContent = state === "playing" ? "正在朗讀…" : state === "paused" ? "已暫停" : "";
  }

  function start() {
    speech.cancel();
    const pieces = script();
    const chosen = voice();
    pieces.forEach((text, i) => {
      const u = new SpeechSynthesisUtterance(text);
      u.lang = chosen ? chosen.lang : "zh-TW";
      if (chosen) u.voice = chosen;
      if (i === pieces.length - 1) u.onend = () => { if (state !== "idle") paint("idle"); };
      u.onerror = (event) => { if (event.error !== "interrupted" && event.error !== "canceled") paint("idle"); };
      speech.speak(u);
    });
    paint("playing");
  }

  play.addEventListener("click", () => {
    if (state === "idle") start();
    else if (state === "playing") { speech.pause(); paint("paused"); }
    else { speech.resume(); paint("playing"); }
  });
  stop.addEventListener("click", () => { paint("idle"); speech.cancel(); });
  window.addEventListener("pagehide", () => speech.cancel());

  box.append(play, stop, status);
  box.hidden = false;
  paint("idle");
})();
