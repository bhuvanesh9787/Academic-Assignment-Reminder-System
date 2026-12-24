(() => {
  // 1. Theme Management
  const themeStyle = document.getElementById("theme-style");
  const themeToggle = document.getElementById("themeToggle");

  function applyTheme(mode) {
    const isLight = mode === "light";
    if (themeStyle) {
      const lightHref = themeStyle.getAttribute("data-light-href");
      const darkHref = themeStyle.getAttribute("data-dark-href");
      themeStyle.href = isLight ? lightHref : darkHref;
    }
    document.documentElement.setAttribute("data-bs-theme", isLight ? "light" : "dark");
    document.body.classList.toggle("dark-theme", !isLight);
    if (themeToggle) {
      themeToggle.innerHTML = isLight
        ? '<i class="bi bi-sun-fill"></i>'
        : '<i class="bi bi-moon-fill"></i>';
      themeToggle.setAttribute(
        "aria-label",
        isLight ? "Switch to dark theme" : "Switch to light theme"
      );
    }
    localStorage.setItem("theme", isLight ? "light" : "dark");
    window.dispatchEvent(new CustomEvent("theme:changed", { detail: { mode: isLight ? "light" : "dark" } }));
  }

  const savedTheme = localStorage.getItem("theme") || "dark";
  applyTheme(savedTheme);

  if (themeToggle) {
    themeToggle.addEventListener("click", () => {
      const next = localStorage.getItem("theme") === "dark" ? "light" : "dark";
      applyTheme(next);
    });
  }

  // 2. Sidebar Collapse Persistence
  const sidebarToggle = document.getElementById("sidebarToggle");
  if (localStorage.getItem("sidebarCollapsed") === "1") {
    document.body.classList.add("sidebar-collapsed");
  }
  if (sidebarToggle) {
    sidebarToggle.addEventListener("click", () => {
      document.body.classList.toggle("sidebar-collapsed");
      localStorage.setItem(
        "sidebarCollapsed",
        document.body.classList.contains("sidebar-collapsed") ? "1" : "0"
      );
    });
  }

  // 3. Tooltips & Toasts Init
  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach((el) => {
      new bootstrap.Tooltip(el);
    });
    document.querySelectorAll(".toast[data-auto-show='true']").forEach((el) => {
      new bootstrap.Toast(el, { delay: 4500 }).show();
    });
  });

  // 4. Password Visibility Toggles
  document.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-toggle-password]");
    if (!btn) return;
    const input = document.getElementById(btn.getAttribute("data-toggle-password"));
    if (!input) return;
    const toText = input.type === "password";
    input.type = toText ? "text" : "password";
    btn.innerHTML = toText ? '<i class="bi bi-eye-slash"></i>' : '<i class="bi bi-eye"></i>';
  });

  // 5. Prevent Double Submission & Show Loading State
  document.addEventListener("submit", (e) => {
    const form = e.target;
    if (!(form instanceof HTMLFormElement) || form.hasAttribute("data-no-loading")) return;
    if (form.dataset.submitting === "1") {
      e.preventDefault();
      return;
    }
    const submitBtn = form.querySelector('button[type="submit"], input[type="submit"]');
    if (submitBtn && !submitBtn.disabled) {
      form.dataset.submitting = "1";
      submitBtn.disabled = true;
      if (submitBtn.tagName === "BUTTON") {
        const label = submitBtn.getAttribute("data-loading-text") || "Working...";
        submitBtn.innerHTML = `<span class="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span>${label}`;
      }
    }
  });

  // 6. Confirmation Modal for Destructive Actions
  let pendingConfirmForm = null;
  const confirmModalEl = document.getElementById("arConfirmModal");
  const confirmTitleEl = document.getElementById("arConfirmTitle");
  const confirmBodyEl = document.getElementById("arConfirmBody");
  const confirmBtnEl = document.getElementById("arConfirmActionBtn");

  document.addEventListener("click", (e) => {
    const trigger = e.target.closest("[data-confirm]");
    if (!trigger || !confirmModalEl) return;
    const form = trigger.closest("form");
    if (!form) return;

    e.preventDefault();
    pendingConfirmForm = form;
    confirmTitleEl.textContent = trigger.getAttribute("data-confirm-title") || "Confirm Action";
    confirmBodyEl.textContent = trigger.getAttribute("data-confirm") || "Are you sure?";
    const variant = trigger.getAttribute("data-confirm-variant") || "danger";
    confirmBtnEl.className = `btn btn-${variant}`;
    confirmBtnEl.textContent = trigger.getAttribute("data-confirm-cta") || "Confirm";
    bootstrap.Modal.getOrCreateInstance(confirmModalEl).show();
  });

  if (confirmBtnEl) {
    confirmBtnEl.addEventListener("click", () => {
      if (pendingConfirmForm) {
        const formToSubmit = pendingConfirmForm;
        pendingConfirmForm = null;
        formToSubmit.submit();
      }
    });
  }

  // 7. Character Counters
  document.querySelectorAll("[data-char-count]").forEach((textarea) => {
    const counterId = textarea.getAttribute("data-char-count");
    const counterEl = document.getElementById(counterId);
    const maxLen = textarea.getAttribute("maxlength") || "5000";
    if (!counterEl) return;
    const updateCount = () => {
      counterEl.textContent = `${textarea.value.length} / ${maxLen}`;
    };
    textarea.addEventListener("input", updateCount);
    updateCount();
  });

  // 8. Clear Search Button
  document.addEventListener("click", (e) => {
    const clearBtn = e.target.closest("[data-clear-search]");
    if (!clearBtn) return;
    const input = document.getElementById(clearBtn.getAttribute("data-clear-search"));
    if (input) {
      input.value = "";
      const form = input.closest("form");
      if (form) form.submit();
    }
  });

  // 9. Sortable Table Headers (client-side current page sort)
  document.querySelectorAll("[data-sortable-table]").forEach((table) => {
    const headers = table.querySelectorAll("th[data-sort-col]");
    headers.forEach((th) => {
      th.classList.add("th-sortable");
      th.setAttribute("tabindex", "0");
      const sortRows = () => {
        const colIdx = parseInt(th.getAttribute("data-sort-col"), 10);
        const asc = th.getAttribute("data-sort-dir") !== "asc";
        th.setAttribute("data-sort-dir", asc ? "asc" : "desc");
        const tbody = table.querySelector("tbody");
        if (!tbody) return;
        const rows = Array.from(tbody.querySelectorAll("tr"));
        rows.sort((a, b) => {
          const aVal = (a.children[colIdx]?.getAttribute("data-sort-val") || a.children[colIdx]?.textContent || "").trim().toLowerCase();
          const bVal = (b.children[colIdx]?.getAttribute("data-sort-val") || b.children[colIdx]?.textContent || "").trim().toLowerCase();
          return asc ? aVal.localeCompare(bVal) : bVal.localeCompare(aVal);
        });
        rows.forEach((r) => tbody.appendChild(r));
      };
      th.addEventListener("click", sortRows);
      th.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          sortRows();
        }
      });
    });
  });

  // 10. Student Multi-Select Picker & Live Assignment Preview
  const picker = document.getElementById("studentPicker");
  if (picker) {
    const searchInput = document.getElementById("studentPickerSearch");
    const sectionSelect = document.getElementById("assignmentSectionSelect");
    const selectAllBtn = document.getElementById("studentSelectAll");
    const clearAllBtn = document.getElementById("studentClearAll");
    const countBadge = document.getElementById("selectedStudentsCount");
    const previewRecipients = document.getElementById("previewRecipients");

    const getCheckboxes = () => Array.from(picker.querySelectorAll('input[type="checkbox"]'));

    const updateSelectedCount = () => {
      const checkedCount = getCheckboxes().filter((cb) => cb.checked).length;
      if (countBadge) countBadge.textContent = `${checkedCount} selected`;
      if (previewRecipients) previewRecipients.textContent = `${checkedCount} student(s)`;
    };

    const filterStudentPicker = () => {
      const term = (searchInput?.value || "").trim().toLowerCase();
      const secVal = sectionSelect ? sectionSelect.value : "0";
      picker.querySelectorAll("[data-student-item]").forEach((row) => {
        const text = row.getAttribute("data-student-item") || "";
        const rowSec = row.getAttribute("data-section-id") || "0";
        const matchesTerm = term === "" || text.includes(term);
        const matchesSec = !secVal || secVal === "0" || rowSec === secVal;
        row.classList.toggle("d-none", !(matchesTerm && matchesSec));
      });
    };

    if (searchInput) {
      searchInput.addEventListener("input", filterStudentPicker);
    }
    if (sectionSelect) {
      sectionSelect.addEventListener("change", filterStudentPicker);
    }

    if (selectAllBtn) {
      selectAllBtn.addEventListener("click", () => {
        picker.querySelectorAll("[data-student-item]:not(.d-none) input[type='checkbox']").forEach((cb) => {
          cb.checked = true;
        });
        updateSelectedCount();
      });
    }

    if (clearAllBtn) {
      clearAllBtn.addEventListener("click", () => {
        getCheckboxes().forEach((cb) => {
          if (!cb.hasAttribute("data-locked")) {
            cb.checked = false;
          }
        });
        updateSelectedCount();
      });
    }

    picker.addEventListener("change", updateSelectedCount);
    updateSelectedCount();
  }

  // Live assignment preview
  const previewTitleInput = document.getElementById("title");
  const previewSubjectInput = document.getElementById("subject");
  const previewPriorityInput = document.getElementById("priority");
  const previewDeadlineInput = document.getElementById("deadline");
  if (previewTitleInput && document.getElementById("assignmentPreviewCard")) {
    const pTitle = document.getElementById("previewTitle");
    const pSubject = document.getElementById("previewSubject");
    const pPriority = document.getElementById("previewPriority");
    const pDeadline = document.getElementById("previewDeadline");

    const syncPreview = () => {
      if (pTitle) pTitle.textContent = previewTitleInput.value.trim() || "Untitled Assignment";
      if (pSubject) pSubject.textContent = previewSubjectInput?.value.trim() || "General";
      if (pPriority && previewPriorityInput) {
        pPriority.textContent = previewPriorityInput.value.toUpperCase();
      }
      if (pDeadline && previewDeadlineInput) {
        if (previewDeadlineInput.value) {
          const d = new Date(previewDeadlineInput.value);
          pDeadline.textContent = Number.isNaN(d.getTime())
            ? previewDeadlineInput.value
            : d.toLocaleString();
        } else {
          pDeadline.textContent = "Not set";
        }
      }
    };

    [previewTitleInput, previewSubjectInput, previewPriorityInput, previewDeadlineInput]
      .filter(Boolean)
      .forEach((el) => el.addEventListener("input", syncPreview));
    syncPreview();
  }

  // 11. Student Quick-Submit Modal Binding
  const quickSubmitModal = document.getElementById("studentSubmitModal");
  if (quickSubmitModal) {
    document.addEventListener("click", (e) => {
      const btn = e.target.closest("[data-open-submit-modal]");
      if (!btn) return;
      const form = quickSubmitModal.querySelector("form");
      const titleEl = document.getElementById("modalAssignmentTitle");
      const textEl = document.getElementById("modalSubmissionText");
      const resubmitEl = document.getElementById("modalAllowResubmit");
      if (form) form.action = btn.getAttribute("data-submit-url") || "";
      if (titleEl) titleEl.textContent = btn.getAttribute("data-assignment-title") || "Submit Assignment";
      if (textEl) {
        textEl.value = btn.getAttribute("data-existing-text") || "";
        textEl.dispatchEvent(new Event("input"));
      }
      if (resubmitEl) {
        resubmitEl.value = btn.getAttribute("data-is-resubmit") || "0";
      }
      bootstrap.Modal.getOrCreateInstance(quickSubmitModal).show();
    });
  }

  // 12. Unified Login Role Switcher Button Gradient Sync
  const roleRadios = document.querySelectorAll('input[name="selected_role"]');
  const loginSubmitBtn = document.getElementById("loginSubmitBtn");
  if (roleRadios.length > 0 && loginSubmitBtn) {
    const syncSubmitGradient = () => {
      const checked = document.querySelector('input[name="selected_role"]:checked');
      const isStaffHod = checked && checked.value === "staff_hod";
      loginSubmitBtn.classList.toggle("ar-grad-staff", Boolean(isStaffHod));
      loginSubmitBtn.classList.toggle("ar-grad-student", !isStaffHod);
    };
    roleRadios.forEach((radio) => radio.addEventListener("change", syncSubmitGradient));
    syncSubmitGradient();
  }
})();
