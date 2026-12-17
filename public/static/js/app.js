/* Kalam global UI interactions: theme toggle, live search, AJAX engagement & comments */

(() => {
  const csrfToken =
    document.querySelector('meta[name="csrf-token"]')?.getAttribute("content") || "";

  /* ---------- Toast Notifications ---------- */
  function showToast(message) {
    const container = document.getElementById("toast-container");
    if (!container) return;
    const toast = document.createElement("div");
    toast.className = "toast";
    toast.textContent = message;
    container.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transition = "opacity 0.2s";
      setTimeout(() => toast.remove(), 220);
    }, 2800);
  }
  window.kalamToast = showToast;

  /* ---------- Theme Toggle ---------- */
  const themeBtn = document.getElementById("theme-toggle");
  const sunIcon = document.getElementById("icon-sun");
  const moonIcon = document.getElementById("icon-moon");

  function syncThemeIcons() {
    const current = document.documentElement.getAttribute("data-theme") || "light";
    if (sunIcon && moonIcon) {
      sunIcon.style.display = current === "dark" ? "block" : "none";
      moonIcon.style.display = current === "dark" ? "none" : "block";
    }
  }
  syncThemeIcons();

  themeBtn?.addEventListener("click", () => {
    const current = document.documentElement.getAttribute("data-theme") || "light";
    const next = current === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    localStorage.setItem("kalam-theme", next);
    syncThemeIcons();
  });

  /* ---------- User Dropdown ---------- */
  const menuBtn = document.getElementById("user-menu-btn");
  const menuDropdown = document.getElementById("user-dropdown");
  if (menuBtn && menuDropdown) {
    menuBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      const open = menuDropdown.classList.toggle("open");
      menuBtn.setAttribute("aria-expanded", String(open));
    });
    document.addEventListener("click", (e) => {
      if (!menuDropdown.contains(e.target) && !menuBtn.contains(e.target)) {
        menuDropdown.classList.remove("open");
        menuBtn.setAttribute("aria-expanded", "false");
      }
    });
  }

  /* ---------- Flash Alert Close ---------- */
  document.addEventListener("click", (e) => {
    const closeBtn = e.target.closest(".alert-close");
    if (closeBtn) {
      closeBtn.closest(".alert")?.remove();
    }
  });

  /* ---------- Reading Progress Bar ---------- */
  const progressBar = document.getElementById("read-progress");
  const articleProse = document.getElementById("article-prose");
  if (progressBar && articleProse) {
    const updateProgress = () => {
      const rect = articleProse.getBoundingClientRect();
      const total = Math.max(1, articleProse.offsetHeight - window.innerHeight * 0.5);
      const passed = Math.min(total, Math.max(0, -rect.top + 120));
      progressBar.style.width = `${Math.round((passed / total) * 100)}%`;
    };
    window.addEventListener("scroll", updateProgress, { passive: true });
    updateProgress();
  }

  /* ---------- Live Search on Explore Feed ---------- */
  const searchForm = document.getElementById("explore-search-form");
  const searchInput = document.getElementById("search-input");
  const searchClear = document.getElementById("search-clear");
  const feedResults = document.getElementById("feed-results");
  const sortSelect = document.getElementById("sort-select");

  if (searchForm && searchInput && feedResults) {
    let searchTimer = null;

    const toggleClearBtn = () => {
      if (searchClear) {
        searchClear.classList.toggle("visible", searchInput.value.trim().length > 0);
      }
    };
    toggleClearBtn();

    const runLiveFetch = async () => {
      const params = new URLSearchParams(new FormData(searchForm));
      params.delete("page");
      const cleanUrl = params.toString() ? `/?${params.toString()}` : "/";
      params.set("ajax", "1");
      try {
        const res = await fetch(`/?${params.toString()}`, {
          headers: { "X-Requested-With": "XMLHttpRequest" },
        });
        if (res.ok) {
          feedResults.innerHTML = await res.text();
          window.history.replaceState({}, "", cleanUrl);
        }
      } catch {
        // Fallback silently; normal form submit remains available.
      }
    };

    searchInput.addEventListener("input", () => {
      toggleClearBtn();
      clearTimeout(searchTimer);
      searchTimer = setTimeout(runLiveFetch, 260);
    });

    searchClear?.addEventListener("click", () => {
      searchInput.value = "";
      toggleClearBtn();
      runLiveFetch();
      searchInput.focus();
    });

    sortSelect?.addEventListener("change", () => {
      runLiveFetch();
    });
  }

  /* ---------- Helper for JSON POST Requests ---------- */
  async function postJson(url, body = null) {
    const res = await fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        "X-Requested-With": "XMLHttpRequest",
        "X-CSRF-Token": csrfToken,
      },
      body: body ? JSON.stringify(body) : null,
    });
    const data = await res.json().catch(() => ({}));
    return { ok: res.ok, status: res.status, data };
  }

  /* ---------- Engagement Buttons (Likes, Bookmarks, Follow, Copy Link) ---------- */
  document.addEventListener("click", async (e) => {
    const likeBtn = e.target.closest('[data-action="like"]');
    if (likeBtn) {
      e.preventDefault();
      const postId = likeBtn.dataset.postId;
      const { ok, status, data } = await postJson(`/api/posts/${postId}/like`);
      if (status === 401) {
        showToast("Like karne ke liye pehle login karein.");
        return;
      }
      if (!ok) {
        showToast(data.error || "Kuch galat ho gaya.");
        return;
      }
      document
        .querySelectorAll(`[data-action="like"][data-post-id="${postId}"]`)
        .forEach((btn) => {
          btn.classList.toggle("is-liked", data.liked);
          const countEl = btn.querySelector(".like-count");
          if (countEl) countEl.textContent = data.likes_count;
        });
      return;
    }

    const bmBtn = e.target.closest('[data-action="bookmark"]');
    if (bmBtn) {
      e.preventDefault();
      const postId = bmBtn.dataset.postId;
      const { ok, status, data } = await postJson(`/api/posts/${postId}/bookmark`);
      if (status === 401) {
        showToast("Save karne ke liye pehle login karein.");
        return;
      }
      if (!ok) {
        showToast(data.error || "Kuch galat ho gaya.");
        return;
      }
      document
        .querySelectorAll(`[data-action="bookmark"][data-post-id="${postId}"]`)
        .forEach((btn) => {
          btn.classList.toggle("is-bookmarked", data.bookmarked);
          const label = btn.querySelector(".bm-label");
          if (label) label.textContent = data.bookmarked ? "Saved" : "Save Karein";
        });
      showToast(data.bookmarked ? "Saved Blogs mein add ho gaya!" : "Saved list se hataya gaya.");
      return;
    }

    const followBtn = e.target.closest('[data-action="follow"]');
    if (followBtn) {
      e.preventDefault();
      const username = followBtn.dataset.username;
      const { ok, status, data } = await postJson(`/api/users/${username}/follow`);
      if (status === 401) {
        showToast("Follow karne ke liye pehle login karein.");
        return;
      }
      if (!ok) {
        showToast(data.error || "Follow update nahi ho saka.");
        return;
      }
      document
        .querySelectorAll(`[data-action="follow"][data-username="${username}"]`)
        .forEach((btn) => {
          btn.textContent = data.following ? "Following" : "Follow Karein";
          btn.classList.toggle("btn-primary", !data.following);
          btn.classList.toggle("btn-secondary", data.following);
        });
      document
        .querySelectorAll(`[data-followers-for="${username}"]`)
        .forEach((el) => {
          el.textContent = data.followers_count;
        });
      showToast(data.following ? `@${username} ko follow kiya!` : `@${username} ko unfollow kiya.`);
      return;
    }

    const copyBtn = e.target.closest('[data-action="copy-link"]');
    if (copyBtn) {
      e.preventDefault();
      try {
        await navigator.clipboard.writeText(window.location.href);
        showToast("Blog link copy ho gaya!");
      } catch {
        showToast("URL address bar se copy karein.");
      }
    }
  });

  /* ---------- Comments: Submit, Reply, Delete ---------- */
  const commentForm = document.getElementById("comment-form");
  const commentList = document.getElementById("comment-list");
  const parentInput = document.getElementById("comment-parent-id");
  const replyBanner = document.getElementById("reply-banner");
  const replyTargetName = document.getElementById("reply-target-name");
  const cancelReplyBtn = document.getElementById("cancel-reply-btn");
  const commentBodyInput = document.getElementById("comment-body");

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
  }

  function formatInitials(name) {
    const parts = (name || "K").trim().split(/\s+/);
    if (parts.length >= 2) {
      return (parts[0][0] + parts[1][0]).toUpperCase();
    }
    return (parts[0] || "K").slice(0, 2).toUpperCase();
  }

  function renderCommentNode(comment, isReply = false) {
    const avatarHtml = comment.author_avatar
      ? `<img src="${escapeHtml(comment.author_avatar)}" alt="" class="avatar avatar-sm">`
      : `<span class="avatar avatar-sm">${escapeHtml(formatInitials(comment.author_name))}</span>`;

    const replyBtnHtml = !isReply
      ? `<button type="button" class="btn btn-ghost btn-sm" data-reply-id="${comment.id}" data-reply-name="${escapeHtml(comment.author_name)}">Reply</button>`
      : "";

    const verifiedHtml = comment.author_verified
      ? `<span class="verified-badge" title="Verified Account" aria-label="Verified Account"><svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 2l2.39 1.98 3.06-.35.97 2.93 2.75 1.4-.52 3.04L22 13.7l-1.92 2.43.39 3.06-2.92.99-1.36 2.77-3.04-.49L10.4 23l-2.43-1.92-3.06.39-.99-2.92-2.77-1.36.49-3.04L1 11.4l1.92-2.43-.39-3.06 2.92-.99L6.81 2.15l3.04.49L12 2zm-1.2 13.4l5.6-5.6-1.4-1.4-4.2 4.2-2.1-2.1-1.4 1.4 3.5 3.5z"/></svg></span>`
      : "";

    const el = document.createElement("div");
    el.className = "comment-item";
    el.dataset.commentId = String(comment.id);
    el.innerHTML = `
      <div class="comment-head">
        <a href="/u/${escapeHtml(comment.author_username)}" class="post-author-link">
          ${avatarHtml}
          <span>${escapeHtml(comment.author_name)}</span>
          ${verifiedHtml}
          <span style="font-weight:400; color:var(--text-soft);">@${escapeHtml(comment.author_username)}</span>
        </a>
        <div style="display:flex; align-items:center; gap:6px;">
          <span style="font-size:0.78rem; color:var(--text-soft);">Abhi</span>
          ${replyBtnHtml}
          <button type="button" class="btn btn-danger btn-sm" data-delete-comment="${comment.id}">Delete</button>
        </div>
      </div>
      <p class="comment-body">${escapeHtml(comment.body)}</p>
      ${isReply ? "" : '<div class="comment-replies" style="display:none;"></div>'}
    `;
    return el;
  }

  cancelReplyBtn?.addEventListener("click", () => {
    if (parentInput) parentInput.value = "";
    if (replyBanner) replyBanner.style.display = "none";
  });

  document.addEventListener("click", async (e) => {
    const replyBtn = e.target.closest("[data-reply-id]");
    if (replyBtn && parentInput && commentBodyInput) {
      parentInput.value = replyBtn.dataset.replyId || "";
      if (replyTargetName) replyTargetName.textContent = replyBtn.dataset.replyName || "";
      if (replyBanner) replyBanner.style.display = "flex";
      commentBodyInput.focus();
      commentForm?.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }

    const delBtn = e.target.closest("[data-delete-comment]");
    if (delBtn) {
      const cid = delBtn.dataset.deleteComment;
      const { ok, data } = await postJson(`/api/comments/${cid}/delete`);
      if (!ok) {
        showToast(data.error || "Comment delete nahi ho saka.");
        return;
      }
      delBtn.closest(".comment-item")?.remove();
      document.querySelectorAll(".comments-count-val").forEach((el) => {
        el.textContent = data.comments_count;
      });
      showToast("Comment delete ho gaya.");
    }
  });

  commentForm?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!commentBodyInput) return;
    const body = commentBodyInput.value.trim();
    if (!body) {
      showToast("Pehle apna comment likhein.");
      return;
    }
    const postId = commentForm.dataset.postId;
    const parentId = parentInput?.value || null;
    const { ok, data } = await postJson(`/api/posts/${postId}/comments`, {
      body,
      parent_id: parentId,
    });
    if (!ok) {
      showToast(data.error || "Comment post nahi ho saka.");
      return;
    }
    const emptyNote = document.getElementById("comments-empty");
    if (emptyNote) emptyNote.remove();

    if (commentList && data.comment) {
      if (data.comment.parent_id) {
        const parentItem = commentList.querySelector(
          `[data-comment-id="${data.comment.parent_id}"]`
        );
        const repliesWrap = parentItem?.querySelector(".comment-replies");
        if (repliesWrap) {
          repliesWrap.style.display = "flex";
          repliesWrap.appendChild(renderCommentNode(data.comment, true));
        } else {
          commentList.appendChild(renderCommentNode(data.comment, false));
        }
      } else {
        commentList.appendChild(renderCommentNode(data.comment, false));
      }
    }
    document.querySelectorAll(".comments-count-val").forEach((el) => {
      el.textContent = data.comments_count;
    });
    commentBodyInput.value = "";
    if (parentInput) parentInput.value = "";
    if (replyBanner) replyBanner.style.display = "none";
    showToast("Comment add ho gaya!");
  });

  /* ---------- Password Visibility Toggle ---------- */
  document.addEventListener("click", (e) => {
    const toggle = e.target.closest(".pw-toggle");
    if (!toggle) return;
    const input = toggle.previousElementSibling;
    if (!input) return;
    const showing = input.type === "text";
    input.type = showing ? "password" : "text";
    toggle.textContent = showing ? "Dekhein" : "Chhupayein";
  });
})();
