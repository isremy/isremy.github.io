// Two-state light/dark theme toggle (no intermediate "system" state)
let determineThemeSetting = () => {
  let saved = localStorage.getItem("theme");
  if (saved === "dark" || saved === "light") {
    return saved;
  }
  const prefersDark =
    window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  return prefersDark ? "dark" : "light";
};

let determineComputedTheme = () => determineThemeSetting();

let transTheme = () => {
  document.documentElement.classList.add("transition");
  window.setTimeout(() => {
    document.documentElement.classList.remove("transition");
  }, 500);
};

let setHighlight = (theme) => {
  const lightEl = document.getElementById("highlight_theme_light");
  const darkEl = document.getElementById("highlight_theme_dark");
  if (!lightEl || !darkEl) return;
  if (theme === "dark") {
    lightEl.media = "none";
    darkEl.media = "";
  } else {
    darkEl.media = "none";
    lightEl.media = "";
  }
};

let applyTheme = () => {
  let theme = determineComputedTheme();
  transTheme();
  setHighlight(theme);
  document.documentElement.setAttribute("data-theme", theme);

  let tables = document.getElementsByTagName("table");
  for (let i = 0; i < tables.length; i++) {
    if (theme === "dark") {
      tables[i].classList.add("table-dark");
    } else {
      tables[i].classList.remove("table-dark");
    }
  }
};

let setThemeSetting = (theme) => {
  const normalized = theme === "dark" ? "dark" : "light";
  localStorage.setItem("theme", normalized);
  document.documentElement.setAttribute("data-theme-setting", normalized);
  applyTheme();
};

let toggleThemeSetting = () => {
  let current = determineThemeSetting();
  setThemeSetting(current === "dark" ? "light" : "dark");
};

let initTheme = () => {
  let theme = determineThemeSetting();
  document.documentElement.setAttribute("data-theme-setting", theme);
  document.documentElement.setAttribute("data-theme", theme);
  setHighlight(theme);

  document.addEventListener("DOMContentLoaded", () => {
    applyTheme();
    const toggle = document.getElementById("light-toggle");
    if (toggle) {
      toggle.addEventListener("click", () => {
        toggleThemeSetting();
      });
    }
  });
};
