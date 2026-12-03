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

  const draftKey = "fieldnotes-post-draft-v1";
  if (document.querySelector(".message.clear-post-draft")) {
    localStorage.removeItem(draftKey);
  }

  const form = document.querySelector("[data-post-submission]");
  if (!form) return;

  const preview = form.querySelector("[data-markdown-preview]");
  const body = form.querySelector("[data-markdown-editor]");
  const savedFields = ["title", "post_type", "category", "tags", "excerpt", "body"];
  const getField = (name) =>
    name === "body" ? body : form.querySelector(`[name="${name}"]`);

  function escapeHtml(value) {
    return value.replace(/[&<>"']/g, (character) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    })[character]);
  }

  function renderInline(markdown) {
    let safe = escapeHtml(markdown);
    safe = safe.replace(/`([^`]+)`/g, "<code>$1</code>");
    safe = safe.replace(
      /\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,
      '<a href="$2" rel="nofollow ugc">$1</a>',
    );
    safe = safe.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    safe = safe.replace(/\*(.+?)\*/g, "<em>$1</em>");
    return safe;
  }

  function renderPreview(markdown) {
    const blocks = markdown.trim().split(/\r?\n\s*\r?\n/).filter(Boolean);
    if (!blocks.length) {
      preview.innerHTML = '<p class="muted-copy">Your preview will appear here.</p>';
      return;
    }

    preview.innerHTML = blocks.map((block) => {
      const heading = block.match(/^(#{1,6})\s+(.+)$/);
      if (heading) {
        const level = heading[1].length;
        return `<h${level}>${renderInline(heading[2])}</h${level}>`;
      }
      if (/^```/.test(block)) {
        return `<pre><code>${escapeHtml(block.replace(/^```[^\n]*\n?/, "").replace(/\n?```$/, ""))}</code></pre>`;
      }
      const listItems = block.split(/\r?\n/);
      if (listItems.every((line) => /^\s*[-*]\s+/.test(line))) {
        return `<ul>${listItems.map((line) => `<li>${renderInline(line.replace(/^\s*[-*]\s+/, ""))}</li>`).join("")}</ul>`;
      }
      return `<p>${block.split(/\r?\n/).map(renderInline).join("<br>")}</p>`;
    }).join("");
  }

  function saveDraft() {
    const values = {};
    savedFields.forEach((name) => {
      const field = getField(name);
      if (field) values[name] = field.value;
    });
    localStorage.setItem(draftKey, JSON.stringify(values));
  }

  if (form.dataset.bound !== "true") {
    const savedDraft = localStorage.getItem(draftKey);
    if (savedDraft) {
      try {
        const values = JSON.parse(savedDraft);
        if (values && typeof values === "object" && !Array.isArray(values)) {
          savedFields.forEach((name) => {
            const field = getField(name);
            if (field && typeof values[name] === "string") field.value = values[name];
          });
        }
      } catch (error) {
        if (error instanceof SyntaxError) localStorage.removeItem(draftKey);
        else throw error;
      }
    }
  }

  form.addEventListener("input", saveDraft);
  form.addEventListener("change", saveDraft);
  renderPreview(body ? body.value : "");
})();
