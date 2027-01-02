document.addEventListener("DOMContentLoaded", () => {
  const svg = document.getElementById("trend-svg");
  const dataEl = document.getElementById("trend-data");
  const readout = document.getElementById("trend-readout");
  if (!svg || !dataEl || !readout) return;

  const d = JSON.parse(dataEl.textContent);
  const labels = d.labels || [];
  const series = d.series || [];
  const n = labels.length;
  if (!n || !series.length) return;

  const [x0, x1] = (svg.dataset.plot || "48,662").split(",").map(Number);
  const vbWidth = svg.viewBox.baseVal.width || 680;
  const guide = svg.querySelector(".trend-guide");
  const dots = Array.from(svg.querySelectorAll(".trend-dot"));
  const defaultText = readout.dataset.default || readout.textContent || "";
  const lastValid = (() => {
    for (let i = n - 1; i >= 0; i -= 1) {
      if (series.some((s) => s.data[i] !== null && s.data[i] !== undefined)) return i;
    }
    return n - 1;
  })();

  let current = -1;

  const xAt = (idx) => (n === 1 ? (x0 + x1) / 2 : x0 + (idx / (n - 1)) * (x1 - x0));

  function show(idx) {
    const clamped = Math.max(0, Math.min(n - 1, idx));
    if (clamped === current) return;
    current = clamped;
    const x = xAt(clamped).toFixed(1);
    if (guide) {
      guide.setAttribute("x1", x);
      guide.setAttribute("x2", x);
      guide.classList.add("is-active");
    }
    const target = String(clamped);
    for (const dot of dots) {
      const active = dot.dataset.i === target;
      dot.classList.toggle("is-active", active);
      dot.setAttribute("r", active ? "5.5" : "3.2");
    }
    const parts = series
      .map((s) => (s.data[clamped] === null || s.data[clamped] === undefined ? null : `${s.label} ${Number(s.data[clamped]).toFixed(1)} 萬/坪`))
      .filter(Boolean);
    readout.textContent = `${labels[clamped]}：${parts.length ? parts.join(" · ") : "單季不足 5 筆"}`;
  }

  function clear() {
    current = -1;
    if (guide) guide.classList.remove("is-active");
    for (const dot of dots) {
      dot.classList.remove("is-active");
      dot.setAttribute("r", "3.2");
    }
    readout.textContent = defaultText;
  }

  function pickFromPointer(event) {
    const rect = svg.getBoundingClientRect();
    if (!rect.width) return;
    const vx = ((event.clientX - rect.left) / rect.width) * vbWidth;
    const ratio = n === 1 ? 0 : (vx - x0) / (x1 - x0);
    show(Math.round(ratio * (n - 1)));
  }

  svg.addEventListener("pointermove", pickFromPointer);
  svg.addEventListener("pointerdown", pickFromPointer);
  svg.addEventListener("pointerleave", clear);
  svg.addEventListener("focus", () => show(current >= 0 ? current : lastValid));
  svg.addEventListener("blur", clear);
  svg.addEventListener("keydown", (event) => {
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      show((current < 0 ? lastValid : current) - 1);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      show((current < 0 ? lastValid : current) + 1);
    } else if (event.key === "Home") {
      event.preventDefault();
      show(0);
    } else if (event.key === "End") {
      event.preventDefault();
      show(n - 1);
    } else if (event.key === "Escape") {
      clear();
    }
  });
});
