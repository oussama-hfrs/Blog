(() => {
  const root = document.documentElement;
  const toggle = document.querySelector(".theme-toggle");
  const savedTheme = localStorage.getItem("fieldnotes-theme");
  const preferredDark = window.matchMedia("(prefers-color-scheme: dark)").matches;

  function setTheme(theme) {
    root.dataset.theme = theme;
    toggle.setAttribute("aria-pressed", String(theme === "dark"));
  }

  setTheme(savedTheme || (preferredDark ? "dark" : "light"));
  toggle.addEventListener("click", () => {
    const theme = root.dataset.theme === "dark" ? "light" : "dark";
    localStorage.setItem("fieldnotes-theme", theme);
    setTheme(theme);
  });
})();
