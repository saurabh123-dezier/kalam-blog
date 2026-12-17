/* Kalam Notion/Ghost style rich blog editor */

(() => {
  const form = document.getElementById("editor-form");
  const editorBody = document.getElementById("editor-body");
  const hiddenHtml = document.getElementById("content-html-input");
  const titleInput = document.getElementById("title-input");
  const subtitleInput = document.getElementById("subtitle-input");
  const categorySelect = document.getElementById("category-input");
  const tagsInput = document.getElementById("tags-input");
  const statsLabel = document.getElementById("editor-stats-label");
  const saveStatusLabel = document.getElementById("save-status-label");
  const coverZone = document.getElementById("cover-zone");
  const coverFileInput = document.getElementById("cover-file-input");
  const coverUrlInput = document.getElementById("cover-image-url");
  const removeCoverInput = document.getElementById("remove-cover-input");
  const inlineImageInput = document.getElementById("inline-image-input");

  if (!form || !editorBody || !hiddenHtml) return;

  const csrfToken =
    document.querySelector('meta[name="csrf-token"]')?.getAttribute("content") || "";

  let currentPostId = form.dataset.postId ? Number(form.dataset.postId) : null;
  let isDirty = false;
  let isSubmitting = false;

  /* ---------- Auto-resize Title & Subtitle ---------- */
  function autoResize(el) {
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight}px`;
  }
  [titleInput, subtitleInput].forEach((el) => {
    if (!el) return;
    autoResize(el);
    el.addEventListener("input", () => {
      autoResize(el);
      markDirty();
    });
  });

  /* ---------- Word Count & Read-Time Stats ---------- */
  function updateWordStats() {
    const text = (editorBody.innerText || "").trim();
    const words = text ? text.split(/\s+/).length : 0;
    const mins = Math.max(1, Math.round(words / 200));
    if (statsLabel) {
      statsLabel.textContent = `${words} shabd · ~${mins} min read`;
    }
  }
  updateWordStats();

  function markDirty() {
    isDirty = true;
    if (saveStatusLabel) saveStatusLabel.textContent = "Unsaved changes";
  }

  editorBody.addEventListener("input", () => {
    updateWordStats();
    markDirty();
  });

  /* ---------- Clean Paste (Strip External Inline Styling Bloat) ---------- */
  editorBody.addEventListener("paste", (e) => {
    const html = e.clipboardData?.getData("text/html");
    const plain = e.clipboardData?.getData("text/plain") || "";
    if (!html) return; // Default browser plain-text paste is already safe.

    e.preventDefault();
    const parser = new DOMParser();
    const doc = parser.parseFromString(html, "text/html");
    const allowed = new Set([
      "P", "BR", "H1", "H2", "H3", "H4", "STRONG", "B", "EM", "I",
      "U", "S", "BLOCKQUOTE", "PRE", "CODE", "UL", "OL", "LI", "A", "HR",
    ]);

    function cleanNode(node) {
      if (node.nodeType === Node.TEXT_NODE) return node.cloneNode();
      if (node.nodeType !== Node.ELEMENT_NODE) return document.createTextNode("");
      const tag = node.tagName;
      const frag = document.createDocumentFragment();
      if (allowed.has(tag)) {
        const cleanEl = document.createElement(tag === "H1" ? "h2" : tag.toLowerCase());
        if (tag === "A") {
          const href = node.getAttribute("href") || "";
          if (/^https?:\/\//i.test(href) || /^mailto:/i.test(href)) {
            cleanEl.setAttribute("href", href);
            cleanEl.setAttribute("rel", "noopener noreferrer");
          }
        }
        node.childNodes.forEach((c) => cleanEl.appendChild(cleanNode(c)));
        return cleanEl;
      }
      node.childNodes.forEach((c) => frag.appendChild(cleanNode(c)));
      return frag;
    }

    const container = document.createElement("div");
    doc.body.childNodes.forEach((c) => container.appendChild(cleanNode(c)));
    const cleanedHtml = container.innerHTML.trim() || plain;
    document.execCommand("insertHTML", false, cleanedHtml);
    updateWordStats();
    markDirty();
  });

  /* ---------- Editor Toolbar Commands ---------- */
  function insertHtmlAtCursor(htmlStr) {
    editorBody.focus();
    document.execCommand("insertHTML", false, htmlStr);
    updateWordStats();
    markDirty();
  }

  function toggleBlock(tagName) {
    editorBody.focus();
    const current = (document.queryCommandValue("formatBlock") || "").toLowerCase();
    const target = current === tagName.toLowerCase() ? "p" : tagName;
    document.execCommand("formatBlock", false, target);
    markDirty();
  }

  function insertCodeBlock() {
    editorBody.focus();
    const sel = window.getSelection();
    const selectedText = sel ? sel.toString().trim() : "";
    const escaped = (selectedText || "// Code yahan likhein...")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
    insertHtmlAtCursor(`<pre><code>${escaped}</code></pre><p><br></p>`);
  }

  document.querySelectorAll(".tb-btn[data-cmd]").forEach((btn) => {
    btn.addEventListener("mousedown", (e) => {
      e.preventDefault(); // Keep editor cursor selection intact
    });
    btn.addEventListener("click", () => {
      const cmd = btn.dataset.cmd;
      if (cmd === "h2" || cmd === "h3" || cmd === "blockquote") {
        toggleBlock(cmd);
      } else if (cmd === "code") {
        insertCodeBlock();
      } else if (cmd === "hr") {
        insertHtmlAtCursor("<hr><p><br></p>");
      } else if (cmd === "link") {
        const rawUrl = window.prompt("Link URL dalein (e.g. https://example.com):");
        if (!rawUrl) return;
        let cleanUrl = rawUrl.trim();
        if (!/^https?:\/\//i.test(cleanUrl) && !/^mailto:/i.test(cleanUrl)) {
          cleanUrl = `https://${cleanUrl}`;
        }
        editorBody.focus();
        const sel = window.getSelection();
        if (sel && sel.isCollapsed) {
          insertHtmlAtCursor(
            `<a href="${cleanUrl}" target="_blank" rel="noopener noreferrer">${cleanUrl}</a>`
          );
        } else {
          document.execCommand("createLink", false, cleanUrl);
        }
        markDirty();
      } else if (cmd === "image") {
        inlineImageInput?.click();
      } else {
        editorBody.focus();
        document.execCommand(cmd, false, null);
        markDirty();
      }
    });
  });

  /* ---------- Notion-style Markdown Line Shortcuts ---------- */
  editorBody.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
      e.preventDefault();
      saveDraftAjax();
      return;
    }

    // Tab indentation inside code blocks
    if (e.key === "Tab") {
      const sel = window.getSelection();
      const inPre = sel?.anchorNode?.parentElement?.closest("pre");
      if (inPre) {
        e.preventDefault();
        document.execCommand("insertText", false, "  ");
      }
      return;
    }

    if (e.key === " ") {
      const sel = window.getSelection();
      if (!sel || !sel.isCollapsed) return;
      const node = sel.anchorNode;
      if (!node || node.nodeType !== Node.TEXT_NODE) return;
      const prefix = node.textContent?.slice(0, sel.anchorOffset) || "";
      const shortcuts = {
        "##": () => toggleBlock("h2"),
        "###": () => toggleBlock("h3"),
        ">": () => toggleBlock("blockquote"),
        "-": () => document.execCommand("insertUnorderedList"),
        "*": () => document.execCommand("insertUnorderedList"),
        "1.": () => document.execCommand("insertOrderedList"),
      };
      if (Object.prototype.hasOwnProperty.call(shortcuts, prefix)) {
        e.preventDefault();
        const range = document.createRange();
        range.setStart(node, 0);
        range.setEnd(node, prefix.length);
        sel.removeAllRanges();
        sel.addRange(range);
        document.execCommand("delete");
        shortcuts[prefix]();
        markDirty();
      }
    }
  });

  /* ---------- Async Image Upload Helper ---------- */
  async function uploadImageFile(file, kind) {
    const fd = new FormData();
    fd.append("image", file);
    fd.append("kind", kind);
    const res = await fetch("/api/upload-image", {
      method: "POST",
      headers: {
        "X-CSRF-Token": csrfToken,
        Accept: "application/json",
      },
      body: fd,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || "Image upload fail ho gaya.");
    }
    return data.url;
  }

  inlineImageInput?.addEventListener("change", async () => {
    const file = inlineImageInput.files?.[0];
    if (!file) return;
    try {
      window.kalamToast?.("Image upload ho rahi hai...");
      const url = await uploadImageFile(file, "editor");
      insertHtmlAtCursor(`<figure><img src="${url}" alt="Blog image"></figure><p><br></p>`);
      window.kalamToast?.("Image add ho gayi!");
    } catch (err) {
      window.kalamToast?.(err.message);
    } finally {
      inlineImageInput.value = "";
    }
  });

  /* ---------- Cover Image Preview & Upload ---------- */
  function renderCoverPreview(url) {
    if (!coverZone) return;
    if (!url) {
      coverZone.innerHTML = `
        <button type="button" class="btn btn-secondary btn-sm" id="add-cover-btn">
          + Cover Image Add Karein
        </button>
      `;
      return;
    }
    coverZone.innerHTML = `
      <div class="cover-preview-wrap">
        <img src="${url}" alt="Blog cover preview">
        <div class="cover-overlay-actions">
          <button type="button" class="btn btn-secondary btn-sm" id="add-cover-btn">Badlein</button>
          <button type="button" class="btn btn-secondary btn-sm" id="remove-cover-btn">Hataein</button>
        </div>
      </div>
    `;
  }

  coverZone?.addEventListener("click", (e) => {
    if (e.target.closest("#add-cover-btn")) {
      coverFileInput?.click();
    } else if (e.target.closest("#remove-cover-btn")) {
      if (coverUrlInput) coverUrlInput.value = "";
      if (removeCoverInput) removeCoverInput.value = "1";
      if (coverFileInput) coverFileInput.value = "";
      renderCoverPreview("");
      markDirty();
    }
  });

  coverFileInput?.addEventListener("change", async () => {
    const file = coverFileInput.files?.[0];
    if (!file) return;
    try {
      window.kalamToast?.("Cover image upload ho rahi hai...");
      const url = await uploadImageFile(file, "cover");
      if (coverUrlInput) coverUrlInput.value = url;
      if (removeCoverInput) removeCoverInput.value = "0";
      coverFileInput.value = "";
      renderCoverPreview(url);
      markDirty();
      window.kalamToast?.("Cover image upload ho gayi!");
    } catch (err) {
      window.kalamToast?.(err.message);
    }
  });

  /* ---------- Async Draft Save (Ctrl+S & Draft Button) ---------- */
  async function saveDraftAjax() {
    if (saveStatusLabel) saveStatusLabel.textContent = "Saving draft...";
    const endpoint = currentPostId ? `/edit/${currentPostId}` : "/write";
    const payload = {
      title: titleInput?.value.trim() || "",
      subtitle: subtitleInput?.value.trim() || "",
      content_html: editorBody.innerHTML,
      category: categorySelect?.value || "Vichaar",
      tags: tagsInput?.value || "",
      action: "draft",
      cover_image_url: coverUrlInput?.value || "",
      remove_cover: removeCoverInput?.value || "0",
    };

    try {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json",
          "X-Requested-With": "XMLHttpRequest",
          "X-CSRF-Token": csrfToken,
        },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        if (saveStatusLabel) saveStatusLabel.textContent = "Save error";
        window.kalamToast?.(data.error || "Draft save nahi ho saka.");
        return;
      }
      isDirty = false;
      currentPostId = data.post_id;
      form.dataset.postId = String(currentPostId);
      form.action = data.edit_url;
      if (window.location.pathname === "/write" && data.edit_url) {
        window.history.replaceState({}, "", data.edit_url);
      }
      if (saveStatusLabel) saveStatusLabel.textContent = "Draft saved";
      window.kalamToast?.("Draft save ho gaya!");
    } catch {
      if (saveStatusLabel) saveStatusLabel.textContent = "Offline / error";
      window.kalamToast?.("Network error — draft save nahi ho saka.");
    }
  }

  document.getElementById("btn-save-draft")?.addEventListener("click", (e) => {
    e.preventDefault();
    saveDraftAjax();
  });

  /* ---------- Sync Editor Content on Publish Form Submit ---------- */
  form.addEventListener("submit", () => {
    hiddenHtml.value = editorBody.innerHTML;
    isSubmitting = true;
    isDirty = false;
  });

  window.addEventListener("beforeunload", (e) => {
    if (isDirty && !isSubmitting) {
      e.preventDefault();
      e.returnValue = "";
    }
  });
})();
