(() => {
  const root = document.documentElement;
  const menuToggle = document.querySelector(".menu-toggle");
  const menu = document.querySelector(".navigation-panel");
  const menuOverlay = document.querySelector(".menu-overlay");
  const languageForm = document.querySelector("[data-language-switcher]");
  const languageSelect = languageForm?.querySelector('select[name="language"]');

  if (languageForm && languageSelect) {
    languageSelect.addEventListener("change", () => languageForm.requestSubmit());
  }

  if (menuToggle && menu && menuOverlay) {
    let previousBodyOverflow = "";
    const focusableSelector =
      'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

    function getMenuFocusables() {
      return [
        menuToggle,
        ...menu.querySelectorAll(focusableSelector),
      ].filter((element) => element.getClientRects().length > 0);
    }

    function setMenuOpen(isOpen) {
      menu.classList.toggle("is-open", isOpen);
      menuToggle.setAttribute("aria-expanded", String(isOpen));
      menuToggle.setAttribute(
        "aria-label",
        isOpen ? menuToggle.dataset.closeLabel : menuToggle.dataset.openLabel,
      );
      menu.setAttribute("aria-hidden", String(!isOpen));
      menuOverlay.hidden = !isOpen;

      if (isOpen) {
        previousBodyOverflow = document.body.style.overflow;
        document.body.style.overflow = "hidden";
        requestAnimationFrame(() => {
          menu.querySelector(focusableSelector)?.focus();
        });
      } else {
        document.body.style.overflow = previousBodyOverflow;
        menuToggle.focus();
      }
    }

    menuToggle.addEventListener("click", () => {
      setMenuOpen(menuToggle.getAttribute("aria-expanded") !== "true");
    });
    menuOverlay.addEventListener("click", () => setMenuOpen(false));
    menu.addEventListener("click", (event) => {
      if (event.target.closest("a")) setMenuOpen(false);
    });
    menu.addEventListener("submit", () => setMenuOpen(false));
    document.addEventListener("keydown", (event) => {
      if (menuToggle.getAttribute("aria-expanded") !== "true") return;
      if (event.key === "Escape") {
        event.preventDefault();
        setMenuOpen(false);
        return;
      }
      if (event.key !== "Tab") return;

      const focusables = getMenuFocusables();
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (!first || !last) return;

      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      } else if (!menu.contains(document.activeElement) && document.activeElement !== menuToggle) {
        event.preventDefault();
        (event.shiftKey ? last : first).focus();
      }
    });
  }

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

  const categoryFilter = document.querySelector("[data-category-filter]");
  if (categoryFilter) {
    categoryFilter.addEventListener("input", () => {
      const needle = categoryFilter.value.trim().toLocaleLowerCase();
      document.querySelectorAll("[data-category-name]").forEach((item) => {
        const name = (item.dataset.categoryName || "").toLocaleLowerCase();
        item.hidden =
          needle !== "" && item.dataset.categoryAll !== "true" && !name.includes(needle);
      });
    });
  }

  document.querySelectorAll("[data-post-relation]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const error = form.querySelector(".interaction-error");
      const button = form.querySelector("button");
      error.textContent = "";
      fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        headers: { Accept: "application/json" },
      })
        .then((response) => {
          if (response.redirected) {
            window.location.assign(response.url);
            return null;
          }
          if (!response.ok) throw new Error(form.dataset.actionError);
          return response.json();
        })
        .then((result) => {
          if (!result) return;
          const isActive = result[form.dataset.relation === "like" ? "liked" : "bookmarked"];
          button.setAttribute("aria-pressed", String(isActive));
          const label = button.querySelector("[data-relation-label]");
          label.textContent = isActive
            ? label.dataset.activeLabel
            : label.dataset.inactiveLabel;
          const count = button.querySelector("[data-relation-count]");
          if (count) count.textContent = result.count;
        })
        .catch((failure) => {
          error.textContent = failure.message || form.dataset.actionError;
        });
    });
  });

  document.querySelectorAll("[data-copy-link]").forEach((link) => {
    link.addEventListener("click", async (event) => {
      event.preventDefault();
      const status = link.parentElement.querySelector("[data-copy-status]");
      try {
        await navigator.clipboard.writeText(link.href);
        status.textContent = link.dataset.copySuccess;
      } catch {
        window.prompt(link.dataset.copyPrompt, link.href);
      }
    });
  });

  const draftKey = "fieldnotes-post-draft-v1";
  if (document.querySelector(".message.clear-post-draft")) {
    localStorage.removeItem(draftKey);
  }

  const form = document.querySelector("[data-post-submission]");
  if (!form) return;

  const preview = form.querySelector("[data-markdown-preview]");
  const emptyPreview = preview.querySelector("[data-preview-empty]").cloneNode(true);
  const body = form.querySelector("[data-markdown-editor]");
  const savedFields = ["title", "category", "tags", "excerpt", "body"];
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
      preview.replaceChildren(
        emptyPreview.cloneNode(true),
      );
      return;
    }

    preview.innerHTML = blocks.map((block) => {
      const heading = block.match(/^(#{1,6})\s+(.+)$/);
      if (heading) {
        const level = heading[1].length;
        return `<h${level}>${renderInline(heading[2])}</h${level}>`;
      }
      if (/^```/.test(block)) {
        return `<pre dir="ltr"><code dir="ltr">${escapeHtml(block.replace(/^```[^\n]*\n?/, "").replace(/\n?```$/, ""))}</code></pre>`;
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
