document.addEventListener("DOMContentLoaded", () => {
  const el = document.getElementById("trend");
  if (!el || typeof Chart === "undefined") return;
  const d = JSON.parse(document.getElementById("trend-data").textContent);
  const color = { 預售屋: "#d1542e", 中古大樓: "#00809a" };
  Chart.defaults.font.family = '"Noto Sans TC", system-ui, sans-serif';
  new Chart(el, {
    type: "line",
    data: { labels: d.labels, datasets: d.series.map((s) => ({
      label: s.label, data: s.data, borderColor: color[s.label], backgroundColor: color[s.label],
      borderWidth: 2, pointRadius: 2, pointHoverRadius: 5, tension: 0.2, spanGaps: true,
    })) },
    options: {
      responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
      plugins: { legend: { display: d.series.length > 1, position: "bottom", labels: { usePointStyle: true, boxWidth: 7, boxHeight: 7 } },
        tooltip: { callbacks: { label: (c) => `${c.dataset.label} ${c.parsed.y.toFixed(1)} 萬/坪` } } },
      scales: { x: { grid: { display: false }, ticks: { maxTicksLimit: 8, maxRotation: 0 } }, y: { grid: { color: "rgba(120,110,95,.14)" } } },
    },
  });
});
