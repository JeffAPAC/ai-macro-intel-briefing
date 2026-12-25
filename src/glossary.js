// 財經小辭典: link the first mention of each term in 昨晚總結, 數字與重點 and the price tiles to glossary.html, with its meaning on hover.
// glossary.json is written by scripts/morning/glossary_page.py at build time. Without it the brief stays as it is.
(() => {
  "use strict";
  const boxes = [document.getElementById("summary"), ...document.querySelectorAll("#brief dd, #tiles span")].filter(Boolean);
  if (!boxes.length) return;

  // Latin terms (ADR, CPI, Fed…) must stand alone, so "PCE" never links inside "PCEPI".
  const latin = /[A-Za-z]/;
  const found = (text, word) => {
    for (let at = text.indexOf(word); at >= 0; at = text.indexOf(word, at + 1)) {
      const before = text[at - 1] || "";
      const after = text[at + word.length] || "";
      if (!latin.test(word[0]) || (!latin.test(before) && !latin.test(after))) return at;
    }
    return -1;
  };

  function textNodes() {
    const nodes = [];
    for (const box of boxes) {
      const walk = document.createTreeWalker(box, NodeFilter.SHOW_TEXT, {
        acceptNode: (node) => (node.parentElement.closest("a") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
      });
      while (walk.nextNode()) nodes.push(walk.currentNode);
    }
    return nodes;
  }

  function linkFirst(word, term) {
    for (const node of textNodes()) {
      const at = found(node.data, word);
      if (at < 0) continue;
      const rest = node.splitText(at);
      rest.splitText(word.length);
      const a = document.createElement("a");
      a.className = "term";
      a.href = `glossary.html#${term.id}`;
      a.title = `${term.term}：${term.short}`;
      a.textContent = word;
      rest.replaceWith(a);
      return true;
    }
    return false;
  }

  fetch("glossary.json")
    .then((response) => (response.ok ? response.json() : []))
    .then((terms) => {
      // Longest words first, so "美債 10 年殖利率" wins over "美債 10 年".
      const words = terms.flatMap((term) => term.aliases.map((word) => ({ word, term }))).sort((a, b) => b.word.length - a.word.length);
      const done = new Set();
      for (const { word, term } of words) {
        if (!done.has(term.id) && linkFirst(word, term)) done.add(term.id);
      }
    })
    .catch(() => { /* the brief reads fine without links */ });
})();
