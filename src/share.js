// Copy buttons: <button data-copy="https://…">
document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-copy]");
  if (!button) return;
  const label = button.textContent;
  try {
    await navigator.clipboard.writeText(button.dataset.copy);
    button.textContent = "已複製";
    setTimeout(() => { button.textContent = label; }, 2000);
  } catch {
    window.prompt("複製這個連結", button.dataset.copy);
  }
});
