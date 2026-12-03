/*
 * Benutzerverwaltung (nur für Admins eingebunden, nach main.js).
 * Nutzt die globalen Helfer aus main.js: $, el, api, setMessage, adminCsrf.
 *
 * Abschnitte: Liste · Aktionen (API) · Menü „⋯“ · Rückfrage-Dialog ·
 * Einzelaktionen · Startpasswort · Seitenleiste „Benutzer anlegen“ · Protokoll.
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

  /* ---------------------------------------------------------------- */
  /* Liste                                                             */
  /* ---------------------------------------------------------------- */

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
    if (!user.can_manage) return cell;
    const button = el("button", "user-menu-button", "⋯");
    button.type = "button";
    button.dataset.userId = user.id;
    button.setAttribute("aria-haspopup", "menu");
    button.setAttribute("aria-expanded", "false");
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

  // Liefert true, wenn diese Anfrage die Liste erfolgreich neu gezeichnet hat.
  async function load() {
    const request = ++list.request;
    const message = $("users-list-message");
    closeMenu(false);
    setMessage(message, "Benutzer werden geladen …");
    try {
      const users = await api("/api/admin/users");
      if (request !== list.request) return false;
      if (!Array.isArray(users)) throw new Error("Ungültige Antwort der Benutzer-API.");
      list.users = users;
      setMessage(message, "");
      render();
      return true;
    } catch (error) {
      if (request !== list.request) return false;
      list.users = [];
      $("users-chips").replaceChildren();
      $("users-table-body").replaceChildren();
      setMessage(message, `Benutzer konnten nicht geladen werden: ${error.message}`, "error");
      return false;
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

  /* ---------------------------------------------------------------- */
  /* Aktionen (API)                                                    */
  /* ---------------------------------------------------------------- */

  function findUser(id) {
    return list.users.find((user) => user.id === id);
  }

  function adminRequest(path, method, body) {
    const headers = { "X-CSRF-Token": adminCsrf };
    const options = { method, headers };
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    return api(`/api/admin/users${path}`, options);
  }

  function userPath(user, suffix = "") {
    return `/${encodeURIComponent(user.id)}${suffix}`;
  }

  // Fokus nach Dialogen und Neuzeichnen zurück an den „⋯“-Knopf der Zeile.
  function restoreFocus(userId) {
    const button = userId
      ? [...document.querySelectorAll(".user-menu-button")].find((node) => node.dataset.userId === userId)
      : null;
    (button || $("user-create-open")).focus();
  }

  // Nach jeder erfolgreichen Aktion: Liste und Protokoll neu laden, Meldung zeigen.
  async function finishAction(text, userId) {
    window.UserAdmin?.reloadAudit?.();
    const loaded = await load();
    if (loaded) setMessage($("users-list-message"), text, "success");
    if (!$("temporary-password-dialog").open) restoreFocus(userId);
  }

  /* ---------------------------------------------------------------- */
  /* Menü „⋯“                                                          */
  /* ---------------------------------------------------------------- */

  const menuState = { node: null, button: null, user: null };

  function menuItems() {
    return menuState.node ? [...menuState.node.querySelectorAll(".user-menu-item:not([hidden])")] : [];
  }

  function positionMenu() {
    const { node, button } = menuState;
    const rect = button.getBoundingClientRect();
    const margin = 8;
    const width = node.offsetWidth;
    const height = node.offsetHeight;
    const left = Math.min(Math.max(margin, rect.right - width), window.innerWidth - width - margin);
    const below = rect.bottom + 4;
    const top = below + height > window.innerHeight - margin && rect.top - height - 4 > margin
      ? rect.top - height - 4
      : below;
    node.style.left = `${left}px`;
    node.style.top = `${top}px`;
  }

  function openMenu(button, focusLast = false) {
    const user = findUser(button.dataset.userId);
    if (!user) return;
    closeMenu(false);

    const node = $("user-menu-template").content.firstElementChild.cloneNode(true);
    node.id = "user-menu";
    node.setAttribute("aria-label", `Aktionen für ${displayName(user)}`);
    const visible = {
      unlock: user.status === "gesperrt",
      disable: user.enabled !== false,
      enable: user.enabled === false,
    };
    node.querySelectorAll(".user-menu-item").forEach((item) => {
      if (item.dataset.action in visible) item.hidden = !visible[item.dataset.action];
    });
    document.body.appendChild(node);

    menuState.node = node;
    menuState.button = button;
    menuState.user = user;
    button.setAttribute("aria-expanded", "true");
    button.setAttribute("aria-controls", node.id);
    positionMenu();

    const items = menuItems();
    items[focusLast ? items.length - 1 : 0].focus();
  }

  function closeMenu(returnFocus = true) {
    if (!menuState.node) return;
    const { node, button } = menuState;
    node.remove();
    button.setAttribute("aria-expanded", "false");
    button.removeAttribute("aria-controls");
    menuState.node = null;
    menuState.button = null;
    menuState.user = null;
    if (returnFocus) button.focus();
  }

  function moveMenuFocus(step) {
    const items = menuItems();
    const index = items.indexOf(document.activeElement);
    const next = step === "first" ? 0
      : step === "last" ? items.length - 1
        : (index + step + items.length) % items.length;
    items[next].focus();
  }

  function onMenuKeydown(event) {
    switch (event.key) {
      case "ArrowDown": moveMenuFocus(1); break;
      case "ArrowUp": moveMenuFocus(-1); break;
      case "Home": moveMenuFocus("first"); break;
      case "End": moveMenuFocus("last"); break;
      case "Escape": closeMenu(true); break;
      case "Tab": closeMenu(true); break;
      default: return;
    }
    event.preventDefault();
  }

  function onMenuClick(event) {
    const item = event.target.closest(".user-menu-item");
    if (!item) return;
    const user = menuState.user;
    closeMenu(true);
    ACTIONS[item.dataset.action]?.(user);
  }

  $("users-table-body").addEventListener("click", (event) => {
    const button = event.target.closest(".user-menu-button");
    if (!button) return;
    if (menuState.button === button) closeMenu(true);
    else openMenu(button);
  });

  $("users-table-body").addEventListener("keydown", (event) => {
    const button = event.target.closest(".user-menu-button");
    if (!button || (event.key !== "ArrowDown" && event.key !== "ArrowUp")) return;
    event.preventDefault();
    openMenu(button, event.key === "ArrowUp");
  });

  document.addEventListener("keydown", (event) => {
    if (menuState.node?.contains(event.target)) onMenuKeydown(event);
  });

  document.addEventListener("click", (event) => {
    if (!menuState.node) return;
    if (menuState.node.contains(event.target)) onMenuClick(event);
    else if (!menuState.button.contains(event.target)) closeMenu(false);
  });

  window.addEventListener("resize", () => closeMenu(false));
  window.addEventListener("scroll", () => {
    if (menuState.node) positionMenu();
  }, true);

  /* ---------------------------------------------------------------- */
  /* Rückfrage- und Formular-Dialog                                    */
  /* ---------------------------------------------------------------- */

  const actionDialog = $("user-action-dialog");
  const dialogState = { busy: false, userId: null };

  /*
   * Baut den gemeinsamen Dialog neu auf.
   * options: title, user, lead (Text oder Knoten), content (Knoten),
   * confirmLabel, danger, canConfirm(), run() -> Ergebnis, done(Ergebnis).
   */
  function openActionDialog(options) {
    const canConfirm = options.canConfirm || (() => true);
    const form = el("form", "user-dialog-form");
    const title = el("h3", null, options.title);
    title.id = "user-action-title";
    form.appendChild(title);
    if (options.lead) {
      const lead = el("p", "user-dialog-lead");
      lead.append(options.lead);
      form.appendChild(lead);
    }
    if (options.content) form.appendChild(options.content);

    const message = el("p", "form-message user-dialog-message");
    message.setAttribute("role", "alert");
    const cancel = el("button", "secondary-button", "Abbrechen");
    cancel.type = "button";
    const confirm = el("button", options.danger ? "action-button is-danger" : "action-button", options.confirmLabel);
    confirm.type = "submit";
    const actions = el("div", "user-dialog-actions");
    actions.append(cancel, confirm);
    form.append(message, actions);

    const update = () => {
      confirm.disabled = dialogState.busy || !canConfirm();
    };
    form.addEventListener("input", update);
    form.addEventListener("change", update);
    cancel.addEventListener("click", () => {
      if (!dialogState.busy) actionDialog.close();
    });
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (dialogState.busy || !canConfirm()) return;
      dialogState.busy = true;
      cancel.disabled = true;
      confirm.textContent = "Bitte warten …";
      update();
      setMessage(message, "");
      let result;
      try {
        result = await options.run();
      } catch (error) {
        setMessage(message, error.message, "error");
        dialogState.busy = false;
        cancel.disabled = false;
        confirm.textContent = options.confirmLabel;
        update();
        return;
      }
      dialogState.busy = false;
      actionDialog.close();
      await options.done(result);
    });

    dialogState.userId = options.user?.id || null;
    actionDialog.replaceChildren(form);
    update();
    actionDialog.showModal();
    (form.querySelector("input:not([type=radio]), input:checked") || cancel).focus();
  }

  actionDialog.addEventListener("cancel", (event) => {
    if (dialogState.busy) event.preventDefault();
  });

  actionDialog.addEventListener("close", () => {
    restoreFocus(dialogState.userId);
  });

  function field(labelText, input, help) {
    const wrapper = el("div", "form-field");
    const label = el("label", null, labelText);
    input.id = `user-dialog-${input.name}`;
    label.htmlFor = input.id;
    wrapper.append(label, input);
    if (help) wrapper.appendChild(help);
    return wrapper;
  }

  function input(name, value, type = "text") {
    const node = el("input");
    node.name = name;
    node.type = type;
    node.value = value || "";
    node.autocomplete = "off";
    return node;
  }

  // Satz mit hervorgehobenem Namen: „Text <strong>Name</strong> Text“.
  function sentence(before, name, after) {
    const fragment = document.createDocumentFragment();
    fragment.append(before, el("strong", null, name), after);
    return fragment;
  }

  /* ---------------------------------------------------------------- */
  /* Einzelaktionen                                                    */
  /* ---------------------------------------------------------------- */

  const GROUP_OPTIONS = [
    { value: "Lesend", label: "Lesend", help: "Einrichtungen ansehen, suchen und E-Mails vorbereiten." },
    { value: "Redaktion", label: "Redaktion", help: "Zusätzlich Einrichtungen anlegen, bearbeiten und deaktivieren." },
    { value: "Admins", label: "Admins", help: "Zusätzlich Benutzerkonten verwalten." },
    { value: "", label: "Keine Gruppe (kein Zugriff)", help: "Das Konto bleibt bestehen, hat aber keinen Zugriff." },
  ];

  function changeGroup(user) {
    const name = displayName(user);
    const fieldset = el("fieldset", "user-group-options");
    fieldset.appendChild(el("legend", "visually-hidden", "Gruppe"));
    GROUP_OPTIONS.forEach((option) => {
      const label = el("label", "user-group-option");
      const radio = input("group", option.value, "radio");
      radio.checked = (user.group || "") === option.value;
      const text = el("span");
      text.append(el("strong", null, option.label), el("span", "field-help", option.help));
      label.append(radio, text);
      fieldset.appendChild(label);
    });
    const demotion = el("p", "notice user-dialog-notice",
      `${name} verliert damit die Admin-Rechte und kann keine Benutzer mehr verwalten.`);
    demotion.hidden = true;
    const content = el("div");
    content.append(fieldset, demotion, el("p", "field-help", "Die Person wird dabei auf allen Geräten abgemeldet."));

    const selected = () => fieldset.querySelector("input:checked")?.value ?? (user.group || "");
    openActionDialog({
      title: "Gruppe ändern",
      user,
      lead: sentence("Neue Zugriffsgruppe für ", name, ":"),
      content,
      confirmLabel: "Gruppe speichern",
      canConfirm: () => {
        demotion.hidden = !(user.group === "Admins" && selected() !== "Admins");
        return selected() !== (user.group || "");
      },
      run: () => adminRequest(userPath(user, "/group"), "PUT", { group: selected() || null }),
      done: () => finishAction(
        selected() ? `${name} ist jetzt in der Gruppe ${selected()}.` : `${name} hat jetzt keine Gruppe und keinen Zugriff mehr.`,
        user.id,
      ),
    });
  }

  function editUser(user) {
    const fields = {
      firstName: input("firstName", user.firstName),
      lastName: input("lastName", user.lastName),
      email: input("email", user.email, "email"),
    };
    fields.firstName.maxLength = 100;
    fields.lastName.maxLength = 100;
    fields.email.maxLength = 254;
    fields.email.required = true;
    fields.email.spellcheck = false;

    const content = el("div");
    const names = el("div", "user-form-row");
    names.append(field("Vorname", fields.firstName), field("Nachname", fields.lastName));
    const username = el("p", "field-help");
    username.append("Benutzername: ", el("strong", null, user.username), " (nicht änderbar)");
    content.append(names, field("E-Mail", fields.email), username);

    const changes = () => {
      const result = {};
      Object.entries(fields).forEach(([key, node]) => {
        const value = node.value.trim();
        if (value !== (user[key] || "")) result[key] = value;
      });
      return result;
    };
    openActionDialog({
      title: "Benutzer bearbeiten",
      user,
      content,
      confirmLabel: "Speichern",
      canConfirm: () => Object.keys(changes()).length > 0,
      run: () => adminRequest(userPath(user), "PATCH", changes()),
      done: () => finishAction(`Die Angaben von ${displayName(user)} wurden gespeichert.`, user.id),
    });
  }

  function identityLead(user) {
    return sentence("Identität von ", displayName(user), " geprüft?");
  }

  function resetPassword(user) {
    const name = displayName(user);
    openActionDialog({
      title: "Passwort zurücksetzen",
      user,
      lead: identityLead(user),
      content: el("p", "field-help",
        "Es wird ein neues Startpasswort erzeugt. Das alte Passwort ist sofort ungültig, offene Sitzungen werden beendet."),
      confirmLabel: "Ja, Passwort zurücksetzen",
      run: () => adminRequest(userPath(user, "/reset-password"), "POST"),
      done: (result) => {
        showTemporaryPassword(name, result, user.id);
        return finishAction(`Das Passwort von ${name} wurde zurückgesetzt.`, user.id);
      },
    });
  }

  function resetOtp(user) {
    const name = displayName(user);
    openActionDialog({
      title: "OTP zurücksetzen",
      user,
      lead: identityLead(user),
      content: el("p", "field-help",
        "Die Zwei-Faktor-Anmeldung wird entfernt und beim nächsten Anmelden neu eingerichtet. Offene Sitzungen werden beendet."),
      confirmLabel: "Ja, OTP zurücksetzen",
      run: () => adminRequest(userPath(user, "/reset-otp"), "POST"),
      done: () => finishAction(`Die Zwei-Faktor-Anmeldung von ${name} wurde zurückgesetzt.`, user.id),
    });
  }

  function logoutUser(user) {
    const name = displayName(user);
    openActionDialog({
      title: "Sitzungen beenden",
      user,
      lead: sentence("", name, " wird auf allen Geräten abgemeldet."),
      confirmLabel: "Sitzungen beenden",
      run: () => adminRequest(userPath(user, "/logout"), "POST"),
      done: () => finishAction(`${name} wurde auf allen Geräten abgemeldet.`, user.id),
    });
  }

  function disableUser(user) {
    const name = displayName(user);
    openActionDialog({
      title: "Konto deaktivieren",
      user,
      lead: sentence("", name, " kann sich danach nicht mehr anmelden und wird sofort abgemeldet."),
      content: el("p", "field-help", "Das Konto bleibt erhalten und kann jederzeit wieder aktiviert werden."),
      confirmLabel: "Deaktivieren",
      danger: true,
      run: () => adminRequest(userPath(user, "/enabled"), "PUT", { enabled: false }),
      done: () => finishAction(`Das Konto von ${name} wurde deaktiviert.`, user.id),
    });
  }

  // Entsperren und Aktivieren sind unkritisch und laufen ohne Rückfrage.
  async function directAction(user, path, body, text) {
    const message = $("users-list-message");
    setMessage(message, "Bitte warten …");
    try {
      await adminRequest(userPath(user, path), body ? "PUT" : "POST", body);
    } catch (error) {
      setMessage(message, error.message, "error");
      restoreFocus(user.id);
      return;
    }
    await finishAction(text, user.id);
  }

  function deleteUser(user) {
    const name = displayName(user);
    const confirmInput = input("confirm_username", "");
    confirmInput.spellcheck = false;
    const help = el("p", "field-help");
    help.append("Zum Löschen ", el("code", "user-dialog-code", user.username), " eingeben.");
    const content = field("Zum Bestätigen Benutzernamen eintippen", confirmInput, help);
    const matches = () =>
      confirmInput.value.trim().toLocaleLowerCase("de-DE") === (user.username || "").toLocaleLowerCase("de-DE");
    openActionDialog({
      title: "Benutzer löschen",
      user,
      lead: sentence("Das Konto von ", name, " wird endgültig gelöscht. Das lässt sich nicht rückgängig machen."),
      content,
      confirmLabel: "Endgültig löschen",
      danger: true,
      canConfirm: matches,
      run: () => adminRequest(userPath(user), "DELETE", { confirm_username: confirmInput.value.trim() }),
      done: () => finishAction(`Das Konto von ${name} wurde gelöscht.`, null),
    });
  }

  const ACTIONS = {
    group: changeGroup,
    edit: editUser,
    "reset-password": resetPassword,
    "reset-otp": resetOtp,
    unlock: (user) => directAction(user, "/unlock", undefined, `${displayName(user)} wurde entsperrt.`),
    logout: logoutUser,
    disable: disableUser,
    enable: (user) => directAction(user, "/enabled", { enabled: true }, `Das Konto von ${displayName(user)} ist wieder aktiv.`),
    delete: deleteUser,
  };

  /* ---------------------------------------------------------------- */
  /* Startpasswort                                                     */
  /* ---------------------------------------------------------------- */

  const passwordDialog = $("temporary-password-dialog");
  const passwordValue = $("temporary-password-value");
  const passwordCopy = $("temporary-password-copy");
  const passwordWarning = $("temporary-password-warning");
  const passwordState = { userId: null };

  function showTemporaryPassword(name, result, userId) {
    passwordState.userId = userId;
    $("temporary-password-user").textContent = `Für ${name}`;
    passwordValue.value = result?.temporary_password || "";
    passwordWarning.textContent = result?.warning ? `Hinweis: ${result.warning}.` : "";
    passwordWarning.hidden = !result?.warning;
    passwordCopy.textContent = "Kopieren";
    if (actionDialog.open) actionDialog.close();
    passwordDialog.showModal();
    passwordCopy.focus();
  }

  passwordCopy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(passwordValue.value);
      passwordCopy.textContent = "Kopiert ✓";
    } catch {
      // Ohne Zwischenablage-Zugriff: Passwort markieren, damit es kopiert werden kann.
      passwordValue.focus();
      passwordValue.select();
      passwordCopy.textContent = "Bitte manuell kopieren";
    }
  });

  passwordDialog.addEventListener("close", () => {
    passwordValue.value = "";
    passwordWarning.textContent = "";
    passwordWarning.hidden = true;
    passwordCopy.textContent = "Kopieren";
    $("temporary-password-user").textContent = "";
    restoreFocus(passwordState.userId);
  });

  /* ---------------------------------------------------------------- */
  /* Seitenleiste „Benutzer anlegen“                                   */
  /* ---------------------------------------------------------------- */

  const drawer = $("user-drawer");
  const createForm = $("user-create-form");
  const createOpen = $("user-create-open");
  const createMessage = $("user-create-message");
  const drawerState = { busy: false };

  function openDrawer() {
    closeMenu(false);
    createForm.reset();
    setMessage(createMessage, "");
    drawer.hidden = false;
    createOpen.setAttribute("aria-expanded", "true");
    document.body.classList.add("user-drawer-open");
    createForm.elements.firstName.focus();
  }

  function closeDrawer() {
    if (drawer.hidden || drawerState.busy) return;
    drawer.hidden = true;
    createForm.reset();
    setMessage(createMessage, "");
    createOpen.setAttribute("aria-expanded", "false");
    document.body.classList.remove("user-drawer-open");
    createOpen.focus();
  }

  createOpen.addEventListener("click", () => {
    if (drawer.hidden) openDrawer();
    else closeDrawer();
  });

  drawer.addEventListener("click", (event) => {
    if (event.target.closest("[data-drawer-close]")) closeDrawer();
  });

  drawer.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      closeDrawer();
      return;
    }
    // Fokus bleibt innerhalb der Seitenleiste.
    if (event.key !== "Tab") return;
    const focusable = [...drawer.querySelectorAll("button, input, select")].filter((node) => !node.disabled);
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });

  createForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (drawerState.busy) return;
    const data = Object.fromEntries(
      [...new FormData(createForm)].map(([key, value]) => [key, String(value).trim()])
    );
    const body = { username: data.username, email: data.email, group: data.group };
    if (data.firstName) body.firstName = data.firstName;
    if (data.lastName) body.lastName = data.lastName;

    const submit = createForm.querySelector("button[type=submit]");
    drawerState.busy = true;
    submit.disabled = true;
    submit.textContent = "Wird angelegt …";
    setMessage(createMessage, "");
    let result;
    try {
      result = await adminRequest("", "POST", body);
    } catch (error) {
      setMessage(createMessage, error.message, "error");
      return;
    } finally {
      drawerState.busy = false;
      submit.disabled = false;
      submit.textContent = "Benutzer anlegen";
    }
    const name = [body.firstName, body.lastName].filter(Boolean).join(" ") || body.username;
    closeDrawer();
    showTemporaryPassword(name, result, result?.id || null);
    await finishAction(`${name} wurde angelegt.`, result?.id || null);
  });

  /* ---------------------------------------------------------------- */
  /* Protokoll                                                         */
  /* ---------------------------------------------------------------- */

  const AUDIT_PAGE = 20;
  const AUDIT_TEXTS = {
    create_user: "hat angelegt:",
    update_group: "hat Gruppe geändert:",
    update_profile: "hat bearbeitet:",
    reset_password: "hat Passwort zurückgesetzt:",
    reset_otp: "hat OTP zurückgesetzt:",
    unlock_user: "hat entsperrt:",
    logout_user: "hat Sitzungen beendet:",
    disable_user: "hat deaktiviert:",
    enable_user: "hat aktiviert:",
    delete_user: "hat gelöscht:",
  };
  const audit = { oldestId: null, request: 0 };

  // „TT.MM. HH:MM“ in Ortszeit; ungültige Zeitangaben bleiben leer.
  function formatAuditTime(iso) {
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return "";
    const two = (value) => String(value).padStart(2, "0");
    return `${two(date.getDate())}.${two(date.getMonth() + 1)}. ${two(date.getHours())}:${two(date.getMinutes())}`;
  }

  function auditRow(entry) {
    const text = [
      entry.actor_username,
      AUDIT_TEXTS[entry.action] || entry.action,
      entry.target_username,
      entry.detail,
    ].filter(Boolean).join(" ");
    const item = el("li", "users-audit-item");
    item.append(el("span", "users-audit-time", formatAuditTime(entry.created_at)), ` · ${text}`);
    return item;
  }

  // append=false: Protokoll von vorn laden; append=true: ältere Einträge anhängen.
  async function loadAudit(append) {
    const request = ++audit.request;
    const message = $("users-audit-message");
    const more = $("users-audit-more");
    const query = new URLSearchParams({ limit: String(AUDIT_PAGE) });
    if (append && audit.oldestId !== null) query.set("before", String(audit.oldestId));
    more.disabled = true;
    try {
      const entries = await api(`/api/admin/audit?${query}`);
      if (request !== audit.request) return;
      if (!Array.isArray(entries)) throw new Error("Ungültige Antwort der Protokoll-API.");
      const listNode = $("users-audit-list");
      if (!append) listNode.replaceChildren();
      listNode.append(...entries.map(auditRow));
      if (entries.length) audit.oldestId = Math.min(...entries.map((entry) => entry.id));
      else if (!append) audit.oldestId = null;
      setMessage(message, listNode.children.length ? "" : "Noch keine Einträge im Protokoll.");
      more.hidden = entries.length < AUDIT_PAGE;
    } catch (error) {
      if (request !== audit.request) return;
      setMessage(message, `Protokoll konnte nicht geladen werden: ${error.message}`, "error");
    } finally {
      if (request === audit.request) more.disabled = false;
      audit.section.hidden = false;
    }
  }

  audit.section = $("users-audit-more").closest(".users-audit");
  $("users-audit-more").addEventListener("click", () => loadAudit(true));

  window.UserAdmin = { load, reloadAudit: () => loadAudit(false) };

  // main.js zeigt die Startansicht, bevor dieses Skript läuft.
  if (!view.hidden) {
    load();
    loadAudit(false);
  }
})();
