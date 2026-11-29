// Loaded in <head> so the saved theme applies before the page is drawn.
const root = document.documentElement;
try {
  if (localStorage.getItem("theme") === "light") root.dataset.theme = "light";
} catch {
  // Storage can be blocked; the dark theme is then used.
}

function label(button) {
  const light = root.dataset.theme === "light";
  button.textContent = light ? "🌙 Dark" : "☀️ Light";
  document.querySelector('meta[name="theme-color"]').content = light ? "#ffffff" : "#181a20";
}

addEventListener("DOMContentLoaded", () => {
  const button = document.getElementById("theme");
  label(button);
  button.onclick = () => {
    const theme = root.dataset.theme === "light" ? "dark" : "light";
    root.dataset.theme = theme;
    try {
      localStorage.setItem("theme", theme);
    } catch {
      // The choice then lasts only until the page is reloaded.
    }
    label(button);
  };
});
