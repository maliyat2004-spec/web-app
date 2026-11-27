/* SpendWise dashboard – talks to the Flask JSON API. */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const csrfToken = $('meta[name="csrf-token"]').content;
  const currency = document.body.dataset.currency || "BDT";

  let money;
  try {
    money = new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 2 });
  } catch {
    money = new Intl.NumberFormat(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  const fmt = (n) => money.format(Number(n) || 0);

  const today = () => {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  };
  const monthLabel = (ym) => {
    const [y, m] = ym.split("-").map(Number);
    return new Date(y, m - 1, 1).toLocaleDateString(undefined, { month: "long", year: "numeric" });
  };
  const shortMonth = (ym) => {
    const [y, m] = ym.split("-").map(Number);
    return new Date(y, m - 1, 1).toLocaleDateString(undefined, { month: "short" });
  };
  const prettyDate = (iso) => {
    const [y, m, d] = iso.split("-").map(Number);
    return new Date(y, m - 1, d).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
  };

  const state = {
    month: today().slice(0, 7),
    categories: [],
    transactions: [],
    editingId: null,
    deletingId: null,
  };

  // ------------------------------------------------------------------ API
  async function api(path, { method = "GET", body } = {}) {
    const res = await fetch(path, {
      method,
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", Accept: "application/json", "X-CSRFToken": csrfToken },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (res.status === 401) {
      window.location.href = "/login";
      throw new Error("Your session expired. Please log in again.");
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `Request failed (${res.status})`);
    return data;
  }

  // ---------------------------------------------------------------- toast
  let toastTimer;
  function toast(message, kind = "success") {
    const el = $("#toast");
    el.textContent = message;
    el.className = `toast show toast-${kind}`;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (el.className = "toast"), 2800);
  }

  // ------------------------------------------------------------- summary
  async function loadSummary() {
    const s = await api(`/api/summary?month=${state.month}`);

    const balanceEl = $("#stat-balance");
    balanceEl.textContent = fmt(s.balance);
    balanceEl.classList.toggle("negative", s.balance < 0);
    $("#stat-income").textContent = fmt(s.month_income);
    $("#stat-expense").textContent = fmt(s.month_expense);
    const netEl = $("#stat-net");
    netEl.textContent = fmt(s.month_net);
    netEl.className = s.month_net < 0 ? "expense" : "income";
    $("#stat-month-label").textContent = monthLabel(s.month);

    const bar = $("#budget-bar");
    if (s.budget) {
      const pct = s.budget.amount > 0 ? (s.budget.spent / s.budget.amount) * 100 : 0;
      $("#stat-budget").textContent = fmt(s.budget.amount);
      bar.style.width = `${Math.min(pct, 100)}%`;
      bar.className = "progress-bar" + (pct >= 100 ? " over" : pct >= 80 ? " warn" : "");
      $("#budget-note").textContent = s.budget.remaining >= 0
        ? `${fmt(s.budget.remaining)} left · ${Math.round(pct)}% used`
        : `${fmt(-s.budget.remaining)} over budget`;
      $("#btn-budget").textContent = "Edit";
      $("#budget-amount").value = s.budget.amount;
    } else {
      $("#stat-budget").textContent = "Not set";
      bar.style.width = "0";
      bar.className = "progress-bar";
      $("#budget-note").textContent = "Set a budget to track your spending.";
      $("#btn-budget").textContent = "Set";
      $("#budget-amount").value = "";
    }

    renderBreakdown(s.by_category, s.month_expense);
    renderTrend(s.trend);
  }

  function renderBreakdown(rows, total) {
    const box = $("#category-breakdown");
    box.replaceChildren();
    if (!rows.length) {
      box.innerHTML = '<p class="muted empty-note">No expenses recorded this month.</p>';
      return;
    }
    rows.forEach((r, i) => {
      const pct = total > 0 ? (r.amount / total) * 100 : 0;
      const row = document.createElement("div");
      row.className = "bd-row";
      row.innerHTML = `
        <div class="bd-top"><span class="bd-name"></span><span class="bd-amount"></span></div>
        <div class="bd-track"><div class="bd-fill"></div></div>`;
      $(".bd-name", row).textContent = r.category;
      $(".bd-amount", row).textContent = `${fmt(r.amount)} · ${pct.toFixed(0)}%`;
      const fill = $(".bd-fill", row);
      fill.style.width = `${pct}%`;
      fill.style.setProperty("--hue", (i * 47 + 210) % 360);
      box.appendChild(row);
    });
  }

  function renderTrend(trend) {
    const box = $("#trend-chart");
    box.replaceChildren();
    const max = Math.max(1, ...trend.flatMap((t) => [t.income, t.expense]));
    trend.forEach((t) => {
      const col = document.createElement("div");
      col.className = "trend-col" + (t.month === state.month ? " current" : "");
      col.title = `${monthLabel(t.month)}\nIncome: ${fmt(t.income)}\nExpenses: ${fmt(t.expense)}`;
      col.innerHTML = `
        <div class="trend-bars">
          <div class="trend-bar income"></div>
          <div class="trend-bar expense"></div>
        </div>
        <span class="trend-label"></span>`;
      $(".trend-bar.income", col).style.height = `${(t.income / max) * 100}%`;
      $(".trend-bar.expense", col).style.height = `${(t.expense / max) * 100}%`;
      $(".trend-label", col).textContent = shortMonth(t.month);
      box.appendChild(col);
    });
  }

  // ----------------------------------------------------------- categories
  async function loadCategories() {
    const data = await api("/api/categories");
    state.categories = data.categories;
    const filter = $("#f-category");
    const current = filter.value;
    filter.replaceChildren(new Option("All categories", ""));
    ["expense", "income"].forEach((type) => {
      const group = document.createElement("optgroup");
      group.label = type === "expense" ? "Expenses" : "Income";
      state.categories.filter((c) => c.type === type).forEach((c) => group.appendChild(new Option(c.name, c.id)));
      filter.appendChild(group);
    });
    filter.value = current;
  }

  function fillCategorySelect(type, selectedId) {
    const sel = $("#tx-category");
    sel.replaceChildren();
    state.categories.filter((c) => c.type === type).forEach((c) => sel.appendChild(new Option(c.name, c.id)));
    if (selectedId) sel.value = String(selectedId);
  }

  // --------------------------------------------------------- transactions
  function filterParams() {
    const p = new URLSearchParams();
    const search = $("#f-search").value.trim();
    if (search) p.set("search", search);
    if ($("#f-type").value) p.set("type", $("#f-type").value);
    if ($("#f-category").value) p.set("category_id", $("#f-category").value);
    const scope = $("#f-scope").value;
    if (scope === "month") p.set("month", state.month);
    if (scope === "custom") {
      if ($("#f-start").value) p.set("start", $("#f-start").value);
      if ($("#f-end").value) p.set("end", $("#f-end").value);
    }
    p.set("sort", $("#f-sort").value);
    return p;
  }

  async function loadTransactions() {
    const params = filterParams();
    $("#btn-export").href = `/api/transactions/export.csv?${params}`;
    const data = await api(`/api/transactions?${params}`);
    state.transactions = data.transactions;
    renderTable();
  }

  function renderTable() {
    const body = $("#tx-body");
    body.replaceChildren();
    $("#tx-count").textContent = state.transactions.length ? `(${state.transactions.length})` : "";
    $("#tx-empty").hidden = state.transactions.length > 0;

    state.transactions.forEach((t) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td data-label="Date" class="nowrap"></td>
        <td data-label="Description" class="desc"></td>
        <td data-label="Category"><span class="chip"></span></td>
        <td data-label="Type"><span class="badge"></span></td>
        <td data-label="Amount" class="num amount"></td>
        <td class="actions">
          <button class="icon-btn" data-action="edit" title="Edit" aria-label="Edit">✎</button>
          <button class="icon-btn danger" data-action="delete" title="Delete" aria-label="Delete">🗑</button>
        </td>`;
      tr.dataset.id = t.id;
      tr.children[0].textContent = prettyDate(t.date);
      tr.children[1].textContent = t.description || "—";
      $(".chip", tr).textContent = t.category;
      const badge = $(".badge", tr);
      badge.textContent = t.type === "income" ? "Income" : "Expense";
      badge.classList.add(t.type);
      const amt = tr.children[4];
      amt.textContent = (t.type === "income" ? "+" : "−") + fmt(t.amount);
      amt.classList.add(t.type);
      body.appendChild(tr);
    });
  }

  // ---------------------------------------------------------------- modal
  function currentType() {
    return $('#tx-form input[name="type"]:checked').value;
  }

  function showFormError(el, message) {
    el.textContent = message;
    el.hidden = !message;
  }

  function openTxModal(tx = null) {
    state.editingId = tx ? tx.id : null;
    $("#tx-modal-title").textContent = tx ? "Edit transaction" : "Add transaction";
    $("#tx-submit").textContent = tx ? "Save changes" : "Add transaction";
    const type = tx ? tx.type : "expense";
    $(`#tx-form input[name="type"][value="${type}"]`).checked = true;
    fillCategorySelect(type, tx && tx.category_id);
    $("#tx-amount").value = tx ? tx.amount : "";
    $("#tx-date").value = tx ? tx.date : today();
    $("#tx-description").value = tx ? tx.description : "";
    $("#new-cat-name").value = "";
    $(".new-cat").open = false;
    showFormError($("#tx-error"), "");
    $("#tx-modal").showModal();
    $("#tx-amount").focus();
  }

  async function submitTx(e) {
    e.preventDefault();
    const errEl = $("#tx-error");
    const payload = {
      type: currentType(),
      amount: $("#tx-amount").value,
      date: $("#tx-date").value,
      category_id: $("#tx-category").value,
      description: $("#tx-description").value.trim(),
    };
    if (!(Number(payload.amount) > 0)) return showFormError(errEl, "Enter an amount greater than zero.");
    if (!payload.date) return showFormError(errEl, "Choose a date.");
    if (!payload.category_id) return showFormError(errEl, "Choose a category.");

    const btn = $("#tx-submit");
    btn.disabled = true;
    try {
      if (state.editingId) {
        await api(`/api/transactions/${state.editingId}`, { method: "PUT", body: payload });
        toast("Transaction updated");
      } else {
        await api("/api/transactions", { method: "POST", body: payload });
        toast("Transaction added");
      }
      $("#tx-modal").close();
      await refresh();
    } catch (err) {
      showFormError(errEl, err.message);
    } finally {
      btn.disabled = false;
    }
  }

  async function addCategory() {
    const name = $("#new-cat-name").value.trim();
    if (!name) return;
    try {
      const { category } = await api("/api/categories", { method: "POST", body: { name, type: currentType() } });
      await loadCategories();
      fillCategorySelect(category.type, category.id);
      $("#new-cat-name").value = "";
      $(".new-cat").open = false;
      toast(`Category “${category.name}” added`);
    } catch (err) {
      showFormError($("#tx-error"), err.message);
    }
  }

  function openDelete(tx) {
    state.deletingId = tx.id;
    $("#delete-text").textContent =
      `${tx.type === "income" ? "Income" : "Expense"} of ${fmt(tx.amount)} on ${prettyDate(tx.date)}` +
      (tx.description ? ` (“${tx.description}”)` : "") + ". This can't be undone.";
    $("#delete-modal").showModal();
  }

  async function confirmDelete() {
    const btn = $("#btn-confirm-delete");
    btn.disabled = true;
    try {
      await api(`/api/transactions/${state.deletingId}`, { method: "DELETE" });
      $("#delete-modal").close();
      toast("Transaction deleted");
      await refresh();
    } catch (err) {
      toast(err.message, "error");
    } finally {
      btn.disabled = false;
    }
  }

  async function submitBudget(e) {
    e.preventDefault();
    const amount = $("#budget-amount").value;
    if (amount === "" || Number(amount) < 0) return showFormError($("#budget-error"), "Enter 0 or a positive amount.");
    try {
      await api("/api/budget", { method: "PUT", body: { month: state.month, amount } });
      $("#budget-modal").close();
      toast(Number(amount) === 0 ? "Budget removed" : "Budget saved");
      await loadSummary();
    } catch (err) {
      showFormError($("#budget-error"), err.message);
    }
  }

  // --------------------------------------------------------------- wiring
  async function refresh() {
    try {
      await Promise.all([loadSummary(), loadTransactions()]);
    } catch (err) {
      toast(err.message, "error");
    }
  }

  function debounce(fn, ms) {
    let t;
    return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
  }

  function bindEvents() {
    const monthInput = $("#month");
    monthInput.value = state.month;
    monthInput.addEventListener("change", () => {
      if (!monthInput.value) { monthInput.value = state.month; return; }
      state.month = monthInput.value;
      refresh();
    });

    $("#btn-add").addEventListener("click", () => openTxModal());
    $('[data-action="add"]').addEventListener("click", () => openTxModal());
    $("#tx-form").addEventListener("submit", submitTx);
    $$('#tx-form input[name="type"]').forEach((r) =>
      r.addEventListener("change", () => fillCategorySelect(currentType())));
    $("#btn-add-cat").addEventListener("click", addCategory);
    $("#new-cat-name").addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); addCategory(); }
    });

    $("#tx-body").addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-action]");
      if (!btn) return;
      const id = Number(btn.closest("tr").dataset.id);
      const tx = state.transactions.find((t) => t.id === id);
      if (!tx) return;
      if (btn.dataset.action === "edit") openTxModal(tx);
      if (btn.dataset.action === "delete") openDelete(tx);
    });
    $("#btn-confirm-delete").addEventListener("click", confirmDelete);

    $("#btn-budget").addEventListener("click", () => {
      $("#budget-month-label").textContent = monthLabel(state.month);
      showFormError($("#budget-error"), "");
      $("#budget-modal").showModal();
      $("#budget-amount").focus();
    });
    $("#budget-form").addEventListener("submit", submitBudget);

    $$("dialog").forEach((d) => {
      $$("[data-close]", d).forEach((b) => b.addEventListener("click", () => d.close()));
      d.addEventListener("click", (e) => { if (e.target === d) d.close(); }); // click backdrop
    });

    const reload = () => loadTransactions().catch((err) => toast(err.message, "error"));
    $("#f-search").addEventListener("input", debounce(reload, 300));
    ["#f-type", "#f-category", "#f-sort", "#f-start", "#f-end"].forEach((s) => $(s).addEventListener("change", reload));
    $("#f-scope").addEventListener("change", () => {
      $$(".custom-range").forEach((el) => (el.hidden = $("#f-scope").value !== "custom"));
      reload();
    });
    $("#btn-clear-filters").addEventListener("click", () => {
      $("#f-search").value = "";
      $("#f-type").value = "";
      $("#f-category").value = "";
      $("#f-scope").value = "month";
      $("#f-start").value = "";
      $("#f-end").value = "";
      $("#f-sort").value = "desc";
      $$(".custom-range").forEach((el) => (el.hidden = true));
      reload();
    });

    // Hide server flash messages after a few seconds.
    setTimeout(() => $$(".flash").forEach((f) => f.classList.add("fade")), 4000);
  }

  async function init() {
    bindEvents();
    try {
      await loadCategories();
    } catch (err) {
      toast(err.message, "error");
    }
    await refresh();
  }

  init();
})();
