// Re-initialize Lucide icons on initial load and after HTMX swaps
document.addEventListener("DOMContentLoaded", () => {
  if (window.lucide) {
    window.lucide.createIcons();
  }
});

document.body.addEventListener("htmx:afterSwap", () => {
  if (window.lucide) {
    window.lucide.createIcons();
  }
});

// Dark / Light theme toggle with localStorage persistence
window.toggleAethermindTheme = function () {
  const html = document.documentElement;
  const isLight = html.classList.toggle("light");
  if (isLight) {
    html.classList.remove("dark");
    localStorage.setItem("aethermind_theme", "light");
  } else {
    html.classList.add("dark");
    localStorage.setItem("aethermind_theme", "dark");
  }
  if (window.lucide) {
    window.lucide.createIcons();
  }
};
