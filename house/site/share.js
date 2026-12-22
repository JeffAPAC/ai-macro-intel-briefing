/* 分享按鈕：手機用系統分享面板，桌機複製文字與連結 */
(() => {
  function toast(msg) {
    let el = document.querySelector(".toast");
    if (!el) {
      el = document.createElement("div");
      el.className = "toast";
      el.setAttribute("role", "status");
      document.body.append(el);
    }
    el.textContent = msg;
    el.classList.add("on");
    clearTimeout(toast.t);
    toast.t = setTimeout(() => el.classList.remove("on"), 2400);
  }
  document.addEventListener("click", async (ev) => {
    const btn = ev.target.closest("[data-share]");
    if (!btn) return;
    const text = btn.dataset.share;
    const url = btn.dataset.url || location.href;
    const touch = matchMedia("(pointer: coarse)").matches;
    if (touch && navigator.share) {
      try { await navigator.share({ title: document.title, text, url }); } catch { /* 使用者取消 */ }
      return;
    }
    try {
      await navigator.clipboard.writeText(`${text}\n${url}`);
      toast("已複製，可以直接貼上");
    } catch {
      window.prompt("複製這段文字", `${text} ${url}`);
    }
  });
})();
