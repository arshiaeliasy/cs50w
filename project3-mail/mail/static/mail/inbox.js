/**
 * Mail - a single page email client.
 *
 * The page never navigates: every mailbox, every email and the compose form
 * are rendered into one of three <section> elements by the functions below,
 * and all data comes from the JSON API over `fetch`.
 *
 * API used by this file:
 *   GET    /emails/<mailbox>     list a mailbox (inbox | sent | archive)
 *   GET    /emails/<id>          fetch one email
 *   POST   /emails               send an email
 *   PUT    /emails/<id>          update read / archived
 */

"use strict";

/* -------------------------------------------------------------------------
 * State
 * ---------------------------------------------------------------------- */

const state = {
  /** Mailbox currently displayed: "inbox", "sent" or "archive". */
  mailbox: "inbox",
  /** Id of the email currently open, if any. */
  emailId: null,
  /** Email address of the signed-in user, injected by the template. */
  userEmail: null,
};

/* -------------------------------------------------------------------------
 * Tiny helpers
 * ---------------------------------------------------------------------- */

const $ = (selector) => document.querySelector(selector);

/** Read the CSRF token Django rendered into the page. */
function csrfToken() {
  const meta = $('meta[name="csrf-token"]');
  return meta ? meta.content : "";
}

/** Show a banner above the views. `kind` is "success" or "error". */
function showNotice(message, kind = "success") {
  const notice = $("#notice");
  notice.textContent = message;
  notice.className = `notice notice-${kind}`;
  notice.hidden = false;
}

function clearNotice() {
  const notice = $("#notice");
  notice.textContent = "";
  notice.hidden = true;
}

/** Trim a long string for a one line preview. */
function truncate(text, limit = 90) {
  const flat = String(text || "").replace(/\s+/g, " ").trim();
  return flat.length > limit ? `${flat.slice(0, limit - 1)}\u2026` : flat;
}

/** Return a `<span class="...">text</span>` element (text is escaped). */
function makeSpan(className, text) {
  const span = document.createElement("span");
  span.className = className;
  span.textContent = text;
  return span;
}

/** Build one element with attributes, text and children. */
function makeElement(tag, options = {}, children = []) {
  const element = document.createElement(tag);
  for (const [key, value] of Object.entries(options)) {
    if (key === "className") {
      element.className = value;
    } else if (key === "text") {
      element.textContent = value;
    } else if (key === "html") {
      element.innerHTML = value;
    } else if (key.startsWith("data-")) {
      element.setAttribute(key, value);
    } else if (key in element) {
      element[key] = value;
    } else {
      element.setAttribute(key, value);
    }
  }
  for (const child of children) {
    if (child !== null && child !== undefined) element.append(child);
  }
  return element;
}

const mailboxTitle = (mailbox) =>
  mailbox.charAt(0).toUpperCase() + mailbox.slice(1);

/* -------------------------------------------------------------------------
 * API client
 * ---------------------------------------------------------------------- */

/**
 * Call the JSON API.
 *
 * Returns the decoded body on success. On a non-2xx response it throws an
 * Error carrying the server's message, the status code and the response body.
 */
async function api(url, { method = "GET", body = null } = {}) {
  const options = {
    method,
    headers: {
      "X-CSRFToken": csrfToken(),
      Accept: "application/json",
    },
  };

  if (body !== null) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }

  const response = await fetch(url, options);
  const raw = await response.text();

  let payload = null;
  if (raw) {
    try {
      payload = JSON.parse(raw);
    } catch {
      payload = raw;
    }
  }

  if (!response.ok) {
    const message =
      payload && typeof payload === "object" && payload.error
        ? payload.error
        : `Request failed (HTTP ${response.status}).`;
    const error = new Error(message);
    error.status = response.status;
    error.payload = payload;
    throw error;
  }

  return payload;
}

/* -------------------------------------------------------------------------
 * Views
 * ---------------------------------------------------------------------- */

const VIEW_IDS = ["#emails-view", "#email-view", "#compose-view"];

/** Hide every view, then show the requested one. */
function showView(id) {
  for (const viewId of VIEW_IDS) {
    const view = $(viewId);
    if (view) view.hidden = viewId !== id;
  }
}

/** Highlight the button of the mailbox currently on screen. */
function highlightNav(mailbox) {
  document.querySelectorAll(".nav-btn[data-mailbox]").forEach((button) => {
    button.classList.toggle(
      "is-active",
      mailbox !== null && button.dataset.mailbox === mailbox
    );
  });
  $("#compose-btn").classList.toggle("is-active", mailbox === null);
}

/** Build the row for a single email in a mailbox listing. */
function buildEmailRow(email, mailbox) {
  const row = makeElement("div", { className: "email-row" });
  row.classList.toggle("is-read", Boolean(email.read));
  row.classList.toggle("is-unread", !email.read);
  row.dataset.emailId = email.id;
  row.tabIndex = 0;
  row.setAttribute("role", "button");

  // Who the row is "from" depends on the mailbox being viewed.
  const peer = mailbox === "sent" ? email.recipients.join(", ") : email.sender;
  const peerLabel = mailbox === "sent" ? "To" : "From";

  const sender = makeElement("div", { className: "email-sender" }, [
    makeSpan("email-peer-label", `${peerLabel} `),
    makeSpan("email-peer", peer || "(no recipients)"),
  ]);

  const subject = makeElement("div", { className: "email-subject" }, [
    makeSpan("email-subject-text", email.subject || "(no subject)"),
    makeSpan("email-preview", truncate(email.body)),
  ]);

  const meta = makeElement("div", { className: "email-meta" }, [
    makeSpan("email-timestamp", email.timestamp),
  ]);

  // Recipients may archive straight from the listing; sent mail cannot.
  if (mailbox === "inbox" || mailbox === "archive") {
    const label = mailbox === "archive" ? "Unarchive" : "Archive";
    const action = makeElement("button", {
      type: "button",
      className: "row-action",
      text: label,
    });
    action.addEventListener("click", async (event) => {
      event.stopPropagation();
      await setArchived(email.id, mailbox !== "archive", mailbox);
    });
    meta.append(action);
  }

  row.append(sender, subject, meta);
  row.addEventListener("click", () => loadEmail(email.id, { mailbox }));
  return row;
}

/** Render a mailbox listing fetched from `GET /emails/<mailbox>`. */
async function loadMailbox(mailbox, { silent = false } = {}) {
  state.mailbox = mailbox;
  showView("#emails-view");
  highlightNav(mailbox);
  if (!silent) clearNotice();

  $("#mailbox-title").textContent = mailboxTitle(mailbox);
  const list = $("#emails-list");
  list.replaceChildren(makeElement("p", { className: "loading", text: "Loading\u2026" }));

  let emails;
  try {
    emails = await api(`/emails/${mailbox}`);
  } catch (error) {
    list.replaceChildren();
    showNotice(error.message, "error");
    return;
  }

  list.replaceChildren();

  if (!Array.isArray(emails) || emails.length === 0) {
    const messages = {
      inbox: "Your inbox is empty.",
      sent: "You have not sent any email yet.",
      archive: "You have not archived any email yet.",
    };
    list.append(
      makeElement("p", { className: "empty-state", text: messages[mailbox] })
    );
    return;
  }

  for (const email of emails) {
    list.append(buildEmailRow(email, mailbox));
  }
}

/** Build the action buttons for the single-email view. */
function buildEmailActions(email, mailbox) {
  const actions = makeElement("div", { className: "email-actions" });

  const reply = makeElement("button", {
    type: "button",
    className: "btn btn-primary",
    text: "Reply",
  });
  reply.addEventListener("click", () => composeEmail({ replyTo: email }));
  actions.append(reply);

  // Archiving only makes sense for received mail. The label follows the
  // email's own state, so it stays correct however the email was opened.
  if (mailbox === "inbox" || mailbox === "archive" || email.archived) {
    const toggle = makeElement("button", {
      type: "button",
      className: "btn",
      text: email.archived ? "Unarchive" : "Archive",
    });
    toggle.addEventListener("click", () =>
      setArchived(email.id, !email.archived, state.mailbox)
    );
    actions.append(toggle);
  }

  return actions;
}

/** Render one email fetched from `GET /emails/<id>`. */
async function loadEmail(emailId, { mailbox = null } = {}) {
  if (mailbox) state.mailbox = mailbox;
  state.emailId = emailId;
  showView("#email-view");
  clearNotice();

  const container = $("#email-view");
  container.replaceChildren(
    makeElement("p", { className: "loading", text: "Loading\u2026" })
  );

  let email;
  try {
    email = await api(`/emails/${emailId}`);
  } catch (error) {
    container.replaceChildren();
    // The email may have been removed from this mailbox; show the listing.
    showNotice(error.message, "error");
    return;
  }

  // Opening a received email marks it read.
  const isMine = state.userEmail && email.sender === state.userEmail;
  if (!email.read && !isMine) {
    try {
      await api(`/emails/${emailId}`, { method: "PUT", body: { read: true } });
      email.read = true;
    } catch (error) {
      showNotice(`Could not mark the email as read: ${error.message}`, "error");
    }
  }

  const header = makeElement("div", { className: "email-detail-header" }, [
    makeElement("h2", { className: "email-detail-subject", text: email.subject || "(no subject)" }),
    makeElement("div", { className: "email-detail-field" }, [
      makeSpan("field-label", "From"),
      makeSpan("field-value", email.sender),
    ]),
    makeElement("div", { className: "email-detail-field" }, [
      makeSpan("field-label", "To"),
      makeSpan("field-value", email.recipients.join(", ")),
    ]),
    makeElement("div", { className: "email-detail-field" }, [
      makeSpan("field-label", "Date"),
      makeSpan("field-value", email.timestamp),
    ]),
  ]);

  const body = makeElement("pre", { className: "email-detail-body", text: email.body });

  container.replaceChildren(header, buildEmailActions(email, state.mailbox), body);
}

/** Show the compose form, optionally pre-filled to reply to `replyTo`. */
function composeEmail({ replyTo = null } = {}) {
  showView("#compose-view");
  highlightNav(null);
  clearNotice();

  const recipients = $("#compose-recipients");
  const subject = $("#compose-subject");
  const body = $("#compose-body");

  if (replyTo) {
    recipients.value = replyTo.sender;
    subject.value = /^re:/i.test(replyTo.subject.trim())
      ? replyTo.subject
      : `Re: ${replyTo.subject}`;
    // Quoted original message, in the spirit of a normal mail client.
    body.value =
      `\n\nOn ${replyTo.timestamp} ${replyTo.sender} wrote:\n` +
      `${replyTo.body}`;
    $("#compose-form").dataset.replyTo = String(replyTo.id);
  } else {
    recipients.value = "";
    subject.value = "";
    body.value = "";
    delete $("#compose-form").dataset.replyTo;
  }

  recipients.focus();
}

/* -------------------------------------------------------------------------
 * Actions
 * ---------------------------------------------------------------------- */

/** PUT a new archived flag, then return to the Inbox (per the spec). */
async function setArchived(emailId, archived, fromMailbox = "inbox") {
  try {
    await api(`/emails/${emailId}`, { method: "PUT", body: { archived } });
  } catch (error) {
    showNotice(error.message, "error");
    return;
  }
  showNotice(
    archived ? "Email archived." : "Email moved back to the inbox.",
    "success"
  );
  await loadMailbox("inbox", { silent: true });
}

/** POST the compose form, then show the Sent mailbox on success. */
async function submitCompose(event) {
  event.preventDefault();

  const recipients = $("#compose-recipients").value.trim();
  const subject = $("#compose-subject").value;
  const body = $("#compose-body").value;

  if (!recipients) {
    showNotice("Please enter at least one recipient.", "error");
    return;
  }

  const sendButton = $("#compose-form button[type='submit']");
  sendButton.disabled = true;

  try {
    const result = await api("/emails", {
      method: "POST",
      body: { recipients, subject, body },
    });
    // Reloading the mailbox clears the notice, so re-show it afterwards.
    await loadMailbox("sent");
    showNotice(result && result.message ? result.message : "Email sent.", "success");
  } catch (error) {
    showNotice(error.message, "error");
  } finally {
    sendButton.disabled = false;
  }
}

/* -------------------------------------------------------------------------
 * Wiring
 * ---------------------------------------------------------------------- */

function wireUp() {
  document.querySelectorAll(".nav-btn[data-mailbox]").forEach((button) => {
    button.addEventListener("click", () => loadMailbox(button.dataset.mailbox));
  });

  $("#compose-btn").addEventListener("click", () => composeEmail());
  $("#compose-cancel").addEventListener("click", () => loadMailbox(state.mailbox));
  $("#compose-form").addEventListener("submit", submitCompose);

  // Escape returns from an open email to its mailbox.
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !$("#email-view").hidden) {
      loadMailbox(state.mailbox);
    }
  });
}

document.addEventListener("DOMContentLoaded", () => {
  state.userEmail = document.body.dataset.userEmail || null;
  wireUp();
  loadMailbox("inbox");
});
