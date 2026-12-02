/*
 * Benutzerverwaltung (nur für Admins eingebunden, nach main.js).
 * Nutzt die globalen Helfer aus main.js: $, el, api, setMessage.
 */
(() => {
  "use strict";

  const view = $("view-benutzer");
  if (!view) return;

  const STATUS_LABELS = {
    aktiv: "Aktiv",
    einrichtung_offen: "Einrichtung offen",
    gesperrt: "Gesperrt",
    deaktiviert: "Deaktiviert",
  };

  // Filter-Chips; "optional" erscheint nur, wenn es Treffer gibt.
  const FILTERS = [
    { key: "alle", label: "Alle", match: () => true },
    { key: "Admins", label: "Admins", match: (u) => u.group === "Admins" },
    { key: "Redaktion", label: "Redaktion", match: (u) => u.group === "Redaktion" },
    { key: "Lesend", label: "Lesend", match: (u) => u.group === "Lesend" },
    { key: "einrichtung_offen", label: "⚠ Einrichtung offen", match: (u) => u.status === "einrichtung_offen" },
    { key: "gesperrt", label: "Gesperrt", match: (u) => u.status === "gesperrt", optional: true },
    { key: "ohne_gruppe", label: "Ohne Gruppe", match: (u) => !u.group, optional: true },
  ];

  const DAY_MS = 24 * 60 * 60 * 1000;
  const accountUrl = view.dataset.accountUrl || "";
  const list = { users: [], filter: "alle", query: "", request: 0 };

  function displayName(user) {
    const name = [user.firstName, user.lastName].filter(Boolean).join(" ").trim();
    return name || user.username || "–";
  }

  function lastLoginText(value) {
    if (!value) return "–";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "–";
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const day = new Date(date);
    day.setHours(0, 0, 0, 0);
    const days = Math.max(0, Math.round((today - day) / DAY_MS));
    if (days === 0) return "heute";
    if (days === 1) return "gestern";
    if (days < 30) return `vor ${days} Tagen`;
    return date.toLocaleDateString("de-DE", { day: "2-digit", month: "2-digit", year: "numeric" });
  }

  function matchesQuery(user) {
    if (!list.query) return true;
    const text = [user.firstName, user.lastName, user.username, user.email]
      .filter(Boolean)
      .join(" ")
      .toLocaleLowerCase("de-DE");
    return text.includes(list.query);
  }

  function renderChips() {
    const chips = $("users-chips");
    const visible = FILTERS
      .map((filter) => ({ ...filter, count: list.users.filter(filter.match).length }))
      .filter((filter) => !filter.optional || filter.count > 0);
    if (!visible.some((filter) => filter.key === list.filter)) list.filter = "alle";

    chips.replaceChildren(
      ...visible.map((filter) => {
        const chip = el("button", "users-chip");
        chip.type = "button";
        chip.dataset.filter = filter.key;
        chip.setAttribute("aria-pressed", String(filter.key === list.filter));
        chip.append(el("span", null, filter.label), el("span", "users-chip-count", filter.count));
        return chip;
      })
    );
  }

  function nameCell(user) {
    const cell = el("td");
    const line = el("div", "user-name-line");
    line.appendChild(el("strong", "user-name", displayName(user)));
    if (user.is_self) line.appendChild(el("span", "user-pill is-self", "Du"));
    cell.appendChild(line);
    if (displayName(user) !== user.username) cell.appendChild(el("span", "user-username", user.username));
    return cell;
  }

  function actionCell(user) {
    const cell = el("td", "user-actions");
    if (user.is_self) {
      if (accountUrl) {
        const link = el("a", "user-account-link", "Mein Konto");
        link.href = accountUrl;
        cell.appendChild(link);
      }
      return cell;
    }
    const button = el("button", "user-menu-button", "⋯");
    button.type = "button";
    button.dataset.userId = user.id;
    button.setAttribute("aria-haspopup", "menu");
    button.setAttribute("aria-label", `Aktionen für ${displayName(user)}`);
    cell.appendChild(button);
    return cell;
  }

  function userRow(user) {
    const row = el("tr");
    row.appendChild(nameCell(user));

    const group = el("td");
    group.appendChild(user.group
      ? el("span", "user-pill is-group", user.group)
      : el("span", "user-pill is-none", "Ohne Gruppe"));
    row.appendChild(group);

    const status = el("td");
    status.appendChild(el("span", `user-pill status-${user.status}`, STATUS_LABELS[user.status] || user.status));
    row.appendChild(status);

    const login = el("td", "user-last-login", lastLoginText(user.last_login));
    if (user.last_login) login.title = new Date(user.last_login).toLocaleString("de-DE");
    row.appendChild(login);

    row.appendChild(actionCell(user));
    return row;
  }

  function renderTable() {
    const body = $("users-table-body");
    const filter = FILTERS.find((item) => item.key === list.filter) || FILTERS[0];
    const rows = list.users.filter((user) => filter.match(user) && matchesQuery(user));
    if (!rows.length) {
      const row = el("tr");
      const cell = el("td", "empty-cell", list.users.length ? "Keine Benutzer gefunden." : "Noch keine Benutzer vorhanden.");
      cell.colSpan = 5;
      row.appendChild(cell);
      body.replaceChildren(row);
      return;
    }
    body.replaceChildren(...rows.map(userRow));
  }

  function render() {
    renderChips();
    renderTable();
  }

  async function load() {
    const request = ++list.request;
    const message = $("users-list-message");
    setMessage(message, "Benutzer werden geladen …");
    try {
      const users = await api("/api/admin/users");
      if (request !== list.request) return;
      if (!Array.isArray(users)) throw new Error("Ungültige Antwort der Benutzer-API.");
      list.users = users;
      setMessage(message, "");
      render();
    } catch (error) {
      if (request !== list.request) return;
      list.users = [];
      $("users-chips").replaceChildren();
      $("users-table-body").replaceChildren();
      setMessage(message, `Benutzer konnten nicht geladen werden: ${error.message}`, "error");
    }
  }

  $("users-chips").addEventListener("click", (event) => {
    const chip = event.target.closest(".users-chip");
    if (!chip) return;
    list.filter = chip.dataset.filter;
    render();
    // Fokus bleibt nach dem Neuzeichnen auf dem gewählten Chip.
    $("users-chips").querySelector(`[data-filter="${list.filter}"]`)?.focus();
  });

  $("users-search").addEventListener("input", (event) => {
    list.query = event.target.value.trim().toLocaleLowerCase("de-DE");
    renderTable();
  });

  window.UserAdmin = { load };

  // main.js zeigt die Startansicht, bevor dieses Skript läuft.
  if (!view.hidden) load();
})();
